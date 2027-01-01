import type { Metadata } from "next";
import { Suspense } from "react";
import { Reports } from "@/components/Reports";

export const metadata: Metadata = { title: "Reports" };

export default function ReportsPage() {
  return (
    <>
      <h1>Reports</h1>
      <p className="lede">
        Compare two systems from one run or two, per question category with confidence intervals, inspect every
        failure by cause, and export the comparison and the failures as Markdown or CSV.
      </p>
      {/* The choices are in the address, which Next.js reads only in the browser for a page built ahead. */}
      <Suspense>
        <Reports />
      </Suspense>
    </>
  );
}
