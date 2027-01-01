import type { Metadata } from "next";
import { RunView } from "@/components/RunView";

type Params = Promise<{ id: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { id } = await params;
  return { title: decodeURIComponent(id) };
}

export default async function RunPage({ params }: { params: Params }) {
  const { id } = await params;
  const runId = decodeURIComponent(id);
  return (
    <>
      <h1 className="mono">{runId}</h1>
      <RunView runId={runId} />
    </>
  );
}
