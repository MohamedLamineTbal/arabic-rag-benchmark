import { Datasets } from "@/components/Datasets";

export default function DatasetsPage() {
  return (
    <>
      <h1>Datasets</h1>
      <p className="lede">
        Collections of uploaded PDFs: provenance, extracted pages with quality flags, chunks, and questions written by a
        person with the passages that answer them.
      </p>
      <Datasets />
    </>
  );
}
