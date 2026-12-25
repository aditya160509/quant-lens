"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import toast from "react-hot-toast";
import { Copy, Search, SlidersHorizontal } from "@/kit/icons";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useVol, VOL_BASE } from "./api";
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

/** The main actions from the search box, and a key for each: F find a name, N what holds on every page, C copy the day. */
export function Palette() {
  const { registerPalette } = useWorkspace(), router = useRouter();
  useEffect(() => {
    const find = () => { router.push("/volatility/name"); useFind.getState().set(true); }, common = () => useVol.getState().setOpen(true);
    registerPalette("volatility-do", [
      { id: "vo-find", group: "Actions", icon: Search, label: "Find a name", meta: "F", run: find },
      { id: "vo-common", group: "Actions", icon: SlidersHorizontal, label: "Units, measure and my money", meta: "N", keywords: ["yearly", "daily", "parkinson", "portfolio"], run: common },
      { id: "vo-copy", group: "Actions", icon: Copy, label: "Copy the day in words", meta: "C", keywords: ["report", "assistant"], run: () => void copyToday() },
    ]);
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.defaultPrevented || t.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open], [role='menu']:not([popover]), [role='dialog']:not([popover]), :popover-open")) return;
      const does = ({ f: find, n: common, c: () => void copyToday() } as Record<string, () => void>)[e.key.toLowerCase()];
      if (does) { e.preventDefault(); does(); }
    };
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); registerPalette("volatility-do", []); };
  }, [registerPalette, router]);
  return null;
}
