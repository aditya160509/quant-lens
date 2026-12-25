import { Suspense, type ReactNode } from "react";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { WorkspaceShell } from "@/workspace/WorkspaceShell";
import { VolApp } from "@/modules/volatility/VolApp";

export const metadata = { title: "Volatility · ATLAS" };

/** The shared workspace renders the whole module; route segments only select the page. */
export default function VolatilityLayout({ children }: { children: ReactNode }) {
  return (
    <WorkspaceShell module="volatility" className={`${GeistSans.variable} ${GeistMono.variable}`}>
      <Suspense><VolApp /></Suspense>
      {children}
    </WorkspaceShell>
  );
}
