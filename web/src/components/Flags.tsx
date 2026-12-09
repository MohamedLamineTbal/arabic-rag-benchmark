/** Extraction problems are shown, never hidden (decision 001). */
export function Flags({ flags }: { flags: string[] }) {
  if (flags.length === 0) return null;
  return (
    <>
      {flags.map((f) => (
        <span key={f} className="badge warn" title="Extraction problem flagged on this page">
          {f}
        </span>
      ))}
    </>
  );
}
