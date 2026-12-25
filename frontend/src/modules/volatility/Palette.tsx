"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { Search, SlidersHorizontal } from "@/kit/icons";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useVol } from "./api";
import { useFind } from "./NamePick";

/** The main actions from the search box, and a key for each: F find a name, N what holds on every page. */
export function Palette() {
  const { registerPalette } = useWorkspace(), router = useRouter();
  useEffect(() => {
    const find = () => { router.push("/volatility/name"); useFind.getState().set(true); }, common = () => useVol.getState().setOpen(true);
    registerPalette("volatility-do", [
      { id: "vo-find", group: "Actions", icon: Search, label: "Find a name", meta: "F", run: find },
      { id: "vo-common", group: "Actions", icon: SlidersHorizontal, label: "Units, measure and my money", meta: "N", keywords: ["yearly", "daily", "parkinson", "portfolio"], run: common },
    ]);
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.defaultPrevented || t.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open], [role='menu']:not([popover]), [role='dialog']:not([popover]), :popover-open")) return;
      const does = { f: find, n: common }[e.key.toLowerCase()];
      if (does) { e.preventDefault(); does(); }
    };
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("keydown", key); registerPalette("volatility-do", []); };
  }, [registerPalette, router]);
  return null;
}
