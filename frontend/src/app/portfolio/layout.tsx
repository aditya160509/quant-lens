import { Suspense, type ReactNode } from "react";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { WorkspaceShell } from "@/workspace/WorkspaceShell";
import { PortfolioApp } from "@/modules/portfolio/PortfolioApp";

export const metadata = { title: "Portfolio · ATLAS" };

/** The shared workspace renders the whole module; route segments only select the page. */
export default function PortfolioLayout({ children }: { children: ReactNode }) {
  return (
    <WorkspaceShell module="portfolio" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <Suspense><PortfolioApp /></Suspense>
      {children}
    </WorkspaceShell>
  );
}
