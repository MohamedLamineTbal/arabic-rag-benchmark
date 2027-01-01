import type { Metadata } from "next";
import { Lab } from "@/components/Lab";

export const metadata: Metadata = { title: "Experiment Lab" };

export default function LabPage() {
  return (
    <>
      <h1>Experiment Lab</h1>
      <p className="lede">
        Copy a config, choose chunking, methods, embedding models and the reranker, save it as a new config file, then
        run it and open what it found. Documents, questions and labels always come from the base config.
      </p>
      <Lab />
    </>
  );
}
