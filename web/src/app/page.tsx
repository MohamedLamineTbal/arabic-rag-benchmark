import { Playground } from "@/components/Playground";

type Search = Promise<Record<string, string | string[] | undefined>>;

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

export default async function PlaygroundPage({ searchParams }: { searchParams: Search }) {
  const params = await searchParams;
  return (
    <>
      <h1>Retrieval Playground</h1>
      <p className="lede">
        Ask one question, compare methods side by side, and see where each passage moved and whether the
        labelled evidence was found.
      </p>
      <Playground
        initialQuery={first(params.q)}
        initialRelevant={first(params.relevant)}
        initialConfig={first(params.config)}
      />
    </>
  );
}
