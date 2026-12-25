import { Suspense, type ReactNode } from "react";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { WorkspaceShell } from "@/workspace/WorkspaceShell";
import { FactorsApp } from "@/modules/factors/FactorsApp";

export const metadata = { title: "Factors · ATLAS" };

/** The shared workspace renders the whole module; route segments only select the page. */
export default function FactorsLayout({ children }: { children: ReactNode }) {
  return (
    <WorkspaceShell module="factors" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <Suspense><FactorsApp /></Suspense>
      {children}
    </WorkspaceShell>
  );
}
