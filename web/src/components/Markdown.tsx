import type { ReactNode } from "react";

const HEADING = /^(#{1,3}) (.+)$/;
const BULLET = /^- (.+)$/;
const TABLE_RULE = /^\|(\s*:?-+:?\s*\|)+\s*$/;

/** Text with its `code` words; every other mark stays as written. */
function inline(text: string): ReactNode[] {
  return text.split(/(`[^`]+`)/).map((part, i) => (/^`[^`]+`$/.test(part) ? <code key={i}>{part.slice(1, -1)}</code> : part));
}

function cells(line: string): string[] {
  return line
    .trim()
    .replace(/^\||\|$/g, "")
    .split("|")
    .map((c) => c.trim());
}

function Table({ head, rule, rows }: { head: string; rule: string; rows: string[] }) {
  const align = cells(rule).map((c) => (c.endsWith(":") ? "num" : undefined));
  return (
    <div className="table-wrap pinned">
      <table>
        <thead>
          <tr>
            {cells(head).map((c, i) => (
              <th key={i} className={align[i]}>
                {inline(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={r}>
              {cells(row).map((c, i) => (
                <td key={i} className={align[i]} dir="auto">
                  {inline(c)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function blocks(text: string): ReactNode[] {
  const lines = text.split("\n");
  const out: ReactNode[] = [];
  const startsTable = (i: number) => (lines[i] ?? "").startsWith("|") && TABLE_RULE.test(lines[i + 1] ?? "");
  let i = 0;
  /** The lines from `i` on while `more` holds; moves `i` past them. */
  const take = (more: (line: string) => boolean) => {
    const start = i;
    while (i < lines.length && more(lines[i] ?? "")) i++;
    return lines.slice(start, i);
  };
  while (i < lines.length) {
    const line = lines[i] ?? "";
    const key = i;
    const heading = HEADING.exec(line);
    if (line.trim() === "") {
      i++;
    } else if (heading) {
      // The page has its own h1, so "#" becomes h2.
      const Tag = (["h2", "h3", "h4"] as const)[(heading[1] ?? "#").length - 1] ?? "h4";
      out.push(<Tag key={key}>{inline(heading[2] ?? "")}</Tag>);
      i++;
    } else if (startsTable(i)) {
      const [head = "", rule = "", ...rows] = take((l) => l.startsWith("|"));
      out.push(<Table key={key} head={head} rule={rule} rows={rows} />);
    } else if (BULLET.test(line)) {
      const items = take((l) => BULLET.test(l));
      out.push(
        <ul key={key}>
          {items.map((item, n) => (
            <li key={n} dir="auto">
              {inline(item.slice(2))}
            </li>
          ))}
        </ul>,
      );
    } else {
      const words = take((l) => l.trim() !== "" && !HEADING.test(l) && !BULLET.test(l) && !startsTable(i));
      out.push(
        <p key={key} dir="auto">
          {inline(words.join(" "))}
        </p>,
      );
    }
  }
  return out;
}

/**
 * A report this app wrote, with its original text one click away. It knows only what those reports
 * use (headings, tables, "-" lists, `code`); anything else stays plain text, so nothing is hidden.
 */
export function Markdown({ text }: { text: string }) {
  return (
    <div className="card report">
      {blocks(text)}
      <details>
        <summary>As written</summary>
        <pre dir="auto">{text}</pre>
      </details>
    </div>
  );
}
