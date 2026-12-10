"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export const PAGES = [
  { href: "/", label: "Playground" },
  { href: "/lab", label: "Experiment Lab" },
  { href: "/datasets", label: "Datasets" },
  { href: "/reports", label: "Reports" },
  { href: "/runs", label: "Runs" },
] as const;

export function Nav() {
  const path = usePathname();
  return (
    <nav aria-label="Sections">
      {PAGES.map((p) => {
        const active = p.href === "/" ? path === "/" : path.startsWith(p.href);
        return (
          <Link key={p.href} href={p.href} aria-current={active ? "page" : undefined}>
            {p.label}
          </Link>
        );
      })}
    </nav>
  );
}
