import { render, screen, within } from "@testing-library/react";
import { Markdown } from "./Markdown";

const report = `# Ingestion report

Flags mark pages whose
text is not trustworthy.

## Per document

| Document | Pages |
|---|---:|
| \`labor_ar\` | 41 |
| pdpl | |

### Examples

- \`empty\`, page 1: التقرير
- plain

أجر العامل

1. **first**
<b>html</b>
| not a table |
`;

describe("Markdown", () => {
  it("shows headings below the page title, paragraphs and lists", () => {
    render(<Markdown text={report} />);
    expect(screen.getAllByRole("heading").map((h) => `${h.tagName} ${h.textContent}`)).toEqual([
      "H2 Ingestion report",
      "H3 Per document",
      "H4 Examples",
    ]);
    expect(screen.getByText("Flags mark pages whose text is not trustworthy.")).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").map((li) => li.textContent)).toEqual(["empty, page 1: التقرير", "plain"]);
    expect(screen.getByText("empty").tagName).toBe("CODE");
    expect(screen.getByText("أجر العامل")).toHaveAttribute("dir", "auto");
  });

  it("shows a table, keeping empty cells and right-aligned numbers", () => {
    render(<Markdown text={report} />);
    const [head, ...rows] = within(screen.getByRole("table")).getAllByRole("row");
    expect(within(head!).getAllByRole("columnheader").map((c) => c.textContent)).toEqual(["Document", "Pages"]);
    expect(rows.map((r) => within(r).getAllByRole("cell").map((c) => c.textContent))).toEqual([
      ["labor_ar", "41"],
      ["pdpl", ""],
    ]);
    expect(screen.getByRole("cell", { name: "41" })).toHaveClass("num");
  });

  it("keeps anything else as plain text, and the original one click away", () => {
    const { container } = render(<Markdown text={report} />);
    expect(screen.getByText("1. **first** <b>html</b> | not a table |")).toBeInTheDocument();
    expect(container.querySelector("b")).toBeNull();
    expect(container.querySelector("details pre")?.textContent).toBe(report);
    expect(container.querySelector("details")).not.toHaveAttribute("open");
  });
});
