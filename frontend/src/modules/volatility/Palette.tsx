"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import toast from "react-hot-toast";
import { Copy, FileText, Search, SlidersHorizontal, Waves } from "@/kit/icons";
import { STARTS, uid, usePages } from "@/modules/portfolio/home/pages";
import { useViews } from "@/workspace/views";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useNames, useOpenName, useVol, VOL_BASE } from "./api";
import { useFind } from "./NamePick";

/** The day in words, for an assistant or a note. */
async function copyToday() {
  const s = useVol.getState();
  try {
    const r = await fetch(`${VOL_BASE}/today`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ payload: { common: s.common } }) });
    if (!r.ok) throw new Error("Not answered");
    await navigator.clipboard.writeText(await r.text()); toast.success("Copied");
  } catch (e) { toast.error((e as Error).message || "Not copied"); }
}

/** Every name and action from the search box, and a key for each main thing: F find a name, N what holds on every page, C copy the day, 1 to 9 a kept view. */
export function Palette() {
  const { registerPalette } = useWorkspace(), router = useRouter(), go = useOpenName(), names = useNames("", true, 10_000).data, pages = usePages((s) => s.pages), add = usePages((s) => s.add), views = useViews((s) => s.views);
  useEffect(() => {
    const find = () => { router.push("/volatility/name"); useFind.getState().set(true); }, common = () => useVol.getState().setOpen(true);
    const make = () => { const start = STARTS.find(([n]) => n === "Volatility today")!, had = pages.find((p) => p.name === start[0]), id = had?.id ?? uid(); if (!had) add({ id, name: start[0], cards: start[1]() }); router.push(`/portfolio?show=${id}`); };
    registerPalette("volatility-do", [
      { id: "vo-find", group: "Actions", icon: Search, label: "Find a name", meta: "F", run: find },
      { id: "vo-common", group: "Actions", icon: SlidersHorizontal, label: "Units, measure and my money", meta: "N", keywords: ["yearly", "daily", "parkinson", "portfolio"], run: common },
      { id: "vo-copy", group: "Actions", icon: Copy, label: "Copy the day in words", meta: "C", keywords: ["report", "assistant"], run: () => void copyToday() },
      { id: "vo-page", group: "Actions", icon: FileText, label: "Make a page of the day, to print or share", keywords: ["report", "pdf"], run: make },
      ...(names ?? []).map((n) => ({ id: `vo-${n.name}`, group: "Names", icon: Waves, label: n.said === n.name ? n.name : `${n.name}, ${n.said}`, meta: n.family, run: () => go(n.name) })),
    ]);
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.defaultPrevented || t.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open], [role='menu']:not([popover]), [role='dialog']:not([popover]), :popover-open")) return;
      const view = /^[1-9]$/.test(e.key) ? views.filter((v) => v.featureId?.startsWith("vo"))[Number(e.key) - 1] : undefined;
      const does = ({ f: find, n: common, c: () => void copyToday() } as Record<string, () => void>)[e.key.toLowerCase()] ?? (view ? () => window.dispatchEvent(new CustomEvent("workspace:view", { detail: view.id })) : undefined);
      if (does) { e.preventDefault(); does(); }
    };
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); registerPalette("volatility-do", []); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [registerPalette, router, names, pages, add, views]);
  return null;
}
