"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import toast from "react-hot-toast";
import { ClipboardPaste, Copy, Download, FileText, Pencil, PieChart, Redo2, Sigma, SlidersHorizontal, Undo2 } from "@/kit/icons";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useDo, useOverview, usePanel } from "./api";
import { PORTFOLIO_BASE } from "./base";
import { useSlices } from "./card";
import { usePages } from "./home/pages";
import { useChosen } from "./Picker";
import { dollars, pct } from "./views/parts";

/** What can be done to a portfolio, from the search box, and a key for each main thing: N new, I import, E edit, T try, F filter off, H hide sums. */
export function Palette() {
  const { registerPalette } = useWorkspace(), router = useRouter(), { id, set, cards } = useChosen(), open = usePanel((s) => s.open), act = useDo(), pages = usePages((s) => s.pages), slices = useSlices(), held = useOverview(id).data?.tables.holdings as { ref: string; name: string; value: number; weight: number }[] | undefined;
  useEffect(() => {
    const go = (href: string) => () => router.push(href), group = "Portfolio";
    registerPalette("portfolio-do", [
      { id: "pf-new", group, icon: ClipboardPaste, label: "New portfolio", meta: "N", run: () => open({ kind: "import", into: null }) },
      { id: "pf-import", group, icon: ClipboardPaste, label: "Import into this portfolio", meta: "I", run: () => open({ kind: "import", into: id }) },
      { id: "pf-edit", group, icon: Pencil, label: "Edit holdings, limits and trades", meta: "E", run: () => open({ kind: "edit", id }) },
      { id: "pf-try", group, icon: SlidersHorizontal, label: "Try other weights", meta: "T", run: go("/portfolio/try") },
      { id: "pf-undo", group, icon: Undo2, label: "Undo the last change to the portfolio", run: () => { if (id) void act.undo(id); } },
      { id: "pf-redo", group, icon: Redo2, label: "Bring back what was undone", run: () => { if (id) void act.redo(id); } },
      { id: "pf-measures", group, icon: Sigma, label: "Your own measures", run: () => open({ kind: "measures" }) },
      { id: "pf-presets", group, icon: SlidersHorizontal, label: "Where settings start: costs, tax, benchmark", run: () => open({ kind: "presets" }) },
      { id: "pf-line", group, icon: SlidersHorizontal, label: "Change a line before use", run: () => open({ kind: "line" }) },
      { id: "pf-hide", group, icon: PieChart, label: slices.hide ? "Show sums in money" : "Show sums as shares", meta: "H", run: () => slices.setHide(!slices.hide) },
      { id: "pf-xlsx", group, icon: Download, label: "Download as a workbook with formulas", run: () => { if (id) location.assign(`${PORTFOLIO_BASE}/portfolios/${id}/workbook`); } },
      { id: "pf-text", group, icon: FileText, label: "Copy as text for an assistant", run: () => { if (id) void copyText(id); } },
      ...cards.map((c) => ({ id: `pf-open-${c.id}`, group: "Portfolios", icon: PieChart, label: c.name, run: () => { set(c.id); router.push(`/portfolio?p=${c.id}`); } })),
      ...pages.map((p) => ({ id: `pf-page-${p.id}`, group: "Your pages", icon: Copy, label: p.name, run: go(`/portfolio?show=${p.id}`) })),
      ...(held ?? []).filter((h) => h.ref).map((h) => ({ id: `pf-held-${h.ref}`, group: "Holdings", icon: PieChart, label: h.name, meta: `${pct(h.weight, 1)}, ${dollars(h.value)}`, run: () => { if (id) { slices.set(id, { ref: [h.ref] }); router.push("/portfolio"); } } })),
    ]);
    return () => registerPalette("portfolio-do", []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [registerPalette, router, id, cards, pages, held, slices.hide]);
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement;
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey || e.defaultPrevented || t.closest("input, textarea, select, [contenteditable]") || document.querySelector("dialog[open], [role='menu']:not([popover]), [role='dialog']:not([popover]), :popover-open")) return;
      const does: Record<string, () => void> = { n: () => open({ kind: "import", into: null }), i: () => open({ kind: "import", into: id }), e: () => open({ kind: "edit", id }), t: () => router.push("/portfolio/try"), h: () => slices.setHide(!slices.hide), f: () => { if (id) slices.set(id, {}); } }, run = does[e.key.toLowerCase()];
      if (run) { e.preventDefault(); run(); }
    };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [open, id, router, slices]);
  return null;
}

export async function copyText(id: string) {
  try { const r = await fetch(`${PORTFOLIO_BASE}/portfolios/${id}/text`); if (!r.ok) throw new Error("Could not write it"); await navigator.clipboard.writeText(await r.text()); toast.success("Copied, without sums of money"); } catch (e) { toast.error(e instanceof Error ? e.message : "Not copied"); }
}
