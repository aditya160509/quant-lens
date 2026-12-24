"use client";

import { ChevronDown } from "@/kit/icons";
import type { ReactNode } from "react";

/** A toolbar button with a menu under it. The menu sits in the top layer, so no scrolling bar clips it and no filter on the page moves it; choosing a radio item closes it, a checkbox keeps it open. */
export function Pop({ label, icon, text, on, end, up, bare, children }: { label: string; icon?: ReactNode; text?: ReactNode; on?: boolean; end?: boolean; up?: boolean; /** No arrow: the icon alone says menu. */ bare?: boolean; children: ReactNode }) {
  return (
    <details className="dv-view ch-pop" onToggle={(e) => {
      const d = e.currentTarget, r = d.getBoundingClientRect(), m = d.querySelector<HTMLElement>(".dv-menu"); if (!m) return;
      if (!d.open) { if (m.matches(":popover-open")) m.hidePopover(); return; }
      if (!m.matches(":popover-open")) m.showPopover?.();
      const left = end ? r.right - m.offsetWidth : r.left;
      Object.assign(m.style, { left: `${Math.max(8, Math.min(left, innerWidth - m.offsetWidth - 8))}px`, ...(up ? { top: "auto", bottom: `${innerHeight - r.top + 6}px` } : { top: `${r.bottom + 6}px`, maxHeight: `${innerHeight - r.bottom - 20}px` }) });
      m.querySelector<HTMLElement>("[aria-checked=true], button, input")?.focus({ preventScroll: true });
    }} onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}
      onKeyDown={(e) => {
        const d = e.currentTarget; if (!d.open) return;
        if (e.key === "Escape") { e.stopPropagation(); d.open = false; d.querySelector("summary")?.focus(); }
        if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
        const items = [...d.querySelectorAll<HTMLElement>(".dv-menu button:not(:disabled)")], i = items.indexOf(document.activeElement as HTMLElement); e.preventDefault();
        items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
      }}>
      <summary className="ch-btn" aria-label={label} title={label} data-on={on || undefined}>{icon}{text}{bare ? null : <ChevronDown size={11} aria-hidden />}</summary>
      <div className="dv-menu" role="menu" popover="manual" tabIndex={-1} onClick={(e) => { const b = (e.target as HTMLElement).closest("button"); if (b && b.getAttribute("role") !== "menuitemcheckbox") e.currentTarget.closest("details")!.open = false; }}>{children}</div>
    </details>
  );
}
