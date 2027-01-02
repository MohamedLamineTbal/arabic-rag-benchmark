/**
 * A passage's page numbers, linked to that page of the document in Datasets. It opens a new
 * tab, so the results on this page stay. Without `config`, Datasets uses the server's default.
 */
export function PageLink({ docId, start, end = start, config }: { docId: string; start: number; end?: number; config?: string }) {
  const params = new URLSearchParams({ ...(config ? { config } : {}), doc: docId, page: String(start) });
  return (
    <a href={`/datasets?${params}`} target="_blank" rel="noopener" title={`Open page ${start} of ${docId} in a new tab`}>
      p. {start}
      {end !== start ? `–${end}` : ""}
    </a>
  );
}
