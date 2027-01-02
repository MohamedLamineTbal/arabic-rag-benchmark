import type { Metadata } from "next";
import { Suspense } from "react";
import { Datasets } from "@/components/Datasets";

export const metadata: Metadata = { title: "Datasets" };

export default function DatasetsPage() {
  return (
    <>
      <h1>Datasets</h1>
      <p className="lede">
        The benchmark&apos;s documents and collections of uploaded PDFs: provenance, extracted pages with quality flags,
        chunks, and questions written by a person with the passages that answer them.
      </p>
      {/* The choices are in the address, which Next.js reads only in the browser for a page built ahead. */}
      <Suspense>
        <Datasets />
      </Suspense>
    </>
  );
}
