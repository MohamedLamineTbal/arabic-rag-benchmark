import type { Metadata } from "next";
import { Reports } from "@/components/Reports";

export const metadata: Metadata = { title: "Reports" };

type Search = Promise<Record<string, string | string[] | undefined>>;

export default async function ReportsPage({ searchParams }: { searchParams: Search }) {
  const { a } = await searchParams;
  return (
    <>
      <h1>Reports</h1>
      <p className="lede">
        Compare two systems from one run or two, per question category with confidence intervals, inspect every
        failure by cause, and export the comparison and the failures as Markdown or CSV.
      </p>
      <Reports initialA={Array.isArray(a) ? a[0] : a} />
    </>
  );
}
