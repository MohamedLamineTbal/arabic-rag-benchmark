import "@fontsource/noto-naskh-arabic/400.css";
import "@fontsource/noto-naskh-arabic/700.css";
import "./globals.css";

import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Nav } from "@/components/Nav";
import { ThemeToggle } from "@/components/ThemeToggle";
import { THEME_BOOT_SCRIPT } from "@/lib/theme";

export const metadata: Metadata = {
  title: { default: "Arabic RAG Benchmark", template: "%s · Arabic RAG Benchmark" },
  description: "Evaluate retrieval on Arabic, English and mixed enterprise documents.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT_SCRIPT }} />
      </head>
      <body>
        <header className="topbar">
          <span className="brand">Arabic RAG Benchmark</span>
          <Nav />
          <ThemeToggle />
        </header>
        <main className="shell">{children}</main>
      </body>
    </html>
  );
}
