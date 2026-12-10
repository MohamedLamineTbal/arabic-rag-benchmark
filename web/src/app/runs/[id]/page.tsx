import { RunView } from "@/components/RunView";

export default async function RunPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const runId = decodeURIComponent(id);
  return (
    <>
      <h1 className="mono">{runId}</h1>
      <RunView runId={runId} />
    </>
  );
}
