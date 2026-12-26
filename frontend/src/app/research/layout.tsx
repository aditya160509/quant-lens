import type { ReactNode } from "react";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { WorkspaceShell } from "@/workspace/WorkspaceShell";
import { ResearchApp } from "@/modules/research/ResearchApp";

export const metadata = { title: "Research · ATLAS" };

export default function ResearchLayout({ children }: { children: ReactNode }) {
  return <WorkspaceShell module="research" className={`${GeistSans.variable} ${GeistMono.variable}`}><ResearchApp />{children}</WorkspaceShell>;
}
