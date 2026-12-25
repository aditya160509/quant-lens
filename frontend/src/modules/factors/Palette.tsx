"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import toast from "react-hot-toast";
import { Copy, FileText, FlaskConical, Layers, PieChart, Search, SlidersHorizontal } from "@/kit/icons";
import { STARTS, uid, usePages } from "@/modules/portfolio/home/pages";
import { useStudies } from "@/modules/research/store";
import { useViews } from "@/workspace/views";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { askText, ask, useFactors, useIdeas, useOwn } from "./api";
import { useFind, useOpenFactor } from "./FactorPick";
import { useCommon, viewNow } from "./shared";

/** The day in words, for an assistant or a note. */
export async function copyToday() {
  try { await navigator.clipboard.writeText(await askText("/today", { payload: { ...(useStudies.getState().forms.fanow ?? {}), ...viewNow() } })); toast.success("Copied"); } catch (e) { toast.error((e as Error).message || "Not copied"); }
}

/** Every factor, share, saved idea and action from the search box, and a key for each main thing: F factor, N names and dates, C copy the day, 1 to 9 a kept view. */
export function Palette() {
  const { registerPalette } = useWorkspace(), router = useRouter(), go = useOpenFactor(), usa = useFactors("usa").data, india = useFactors("india").data, ideas = useIdeas().data, pages = usePages((s) => s.pages), add = usePages((s) => s.add), views = useViews((s) => s.views);
  const names = useQuery({ queryKey: ["factors", "names"], staleTime: Infinity, queryFn: () => ask<{ names: [string, string][] }>("GET", "/names").then((d) => d.names) }).data;
  useEffect(() => {
    const share = (t: string) => { useStudies.getState().setForm("faexposure", (f) => ({ ...f, list: t, portfolio_id: "" }), {}); router.push("/factors/exposure"); };
    const make = () => { const start = STARTS.find(([n]) => n === "Factors today")!, had = pages.find((p) => p.name === start[0]), id = had?.id ?? uid(); if (!had) add({ id, name: start[0], cards: start[1]() }); router.push(`/portfolio?show=${id}`); };
    registerPalette("factors-do", [
      { id: "fa-find", group: "Actions", icon: Search, label: "Find a factor", meta: "F", run: () => { router.push("/factors/factor"); useFind.getState().set(true); } },
      { id: "fa-common", group: "Actions", icon: SlidersHorizontal, label: "Names, days and starting settings", meta: "N", keywords: ["universe", "costs", "defaults", "dates"], run: () => useCommon.getState().setOpen(true) },
      { id: "fa-copy", group: "Actions", icon: Copy, label: "Copy the day in words", meta: "C", keywords: ["report", "assistant"], run: () => void copyToday() },
      { id: "fa-page", group: "Actions", icon: FileText, label: "Make a page of the day, to print or share", keywords: ["report", "pdf"], run: make },
      ...pages.map((p) => ({ id: `fa-own-${p.id}`, group: "Your pages", icon: FileText, label: p.name, run: () => router.push(`/portfolio?show=${p.id}`) })),
      ...(ideas ?? []).map((i) => ({ id: `fa-idea-${i.id}`, group: "Your factors", icon: FlaskConical, label: i.name, run: () => { useOwn.getState().set(i.id); router.push("/factors/test"); } })),
      ...[...(usa ?? []), ...(india ?? [])].filter((f) => f.ready).map((f) => ({ id: `fa-${f.key}`, group: "Factors", icon: Layers, label: f.name, meta: f.theme, keywords: [f.paper], run: () => go(f.key) })),
      ...(names ?? []).map(([t, n]) => ({ id: `fa-share-${t}`, group: "Shares", icon: PieChart, label: n ? `${t}, ${n}` : t, meta: "Exposure", run: () => share(t) })),
    ]);
    return () => registerPalette("factors-do", []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [registerPalette, router, usa, india, ideas, names, pages, add]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.defaultPrevented || t.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open], [role='menu']:not([popover]), [role='dialog']:not([popover]), :popover-open")) return;
      const does: Record<string, () => void> = { f: () => { router.push("/factors/factor"); useFind.getState().set(true); }, n: () => useCommon.getState().setOpen(true), c: () => void copyToday() }, view = /^[1-9]$/.test(e.key) ? views.filter((v) => v.featureId?.startsWith("fa"))[Number(e.key) - 1] : undefined;
      const run = does[e.key.toLowerCase()] ?? (view ? () => window.dispatchEvent(new CustomEvent("workspace:view", { detail: view.id })) : undefined);
      if (run) { e.preventDefault(); run(); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [router, views]);
  return null;
}
