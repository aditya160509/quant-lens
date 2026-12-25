"use client";

import { ChevronDown } from "@/kit/icons";
import { floating, place } from "@/kit/place";
import { useEffect, useRef, type ReactNode } from "react";

/** A button with a menu under it. The menu sits in the top layer, so no scrolling bar clips it and no filter on the page moves it. Choosing a radio item closes it, a checkbox keeps it open; Escape, a press outside or scrolling the page closes it. */
export function Pop({ label, icon, text, on, end, up, bare, children, className = "ch-btn", panel, title, onOpen }: { label: string; icon?: ReactNode; text?: ReactNode; on?: boolean; end?: boolean; up?: boolean; /** No arrow: the icon alone says menu. */ bare?: boolean; children: ReactNode; className?: string; /** Holds something to read or set, not a list of actions. */ panel?: boolean; title?: string; onOpen?: () => void }) {
  const root = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const away = (e: Event) => { const d = root.current; if (d?.open && !d.contains(e.target as Node) && !floating(e.target)) d.open = false; };
    document.addEventListener("pointerdown", away, true); document.addEventListener("scroll", away, true); window.addEventListener("resize", away);
    return () => { document.removeEventListener("pointerdown", away, true); document.removeEventListener("scroll", away, true); window.removeEventListener("resize", away); };
  }, []);
  return (
    <details ref={root} className="dv-view ch-pop" onToggle={(e) => {
      const d = e.currentTarget, m = d.querySelector<HTMLElement>(".dv-menu"); if (e.target !== d || !m) return;
      if (!d.open) { if (m.matches(":popover-open")) m.hidePopover(); return; }
      onOpen?.();
      if (!m.matches(":popover-open")) m.showPopover?.();
      place(d.getBoundingClientRect(), m, { end, up });
      (m.querySelector<HTMLElement>(panel ? "input:not([type=file]), select, textarea" : "[aria-checked=true], button, input") ?? m).focus({ preventScroll: true });
    }} onBlur={(e) => { if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget) && !floating(e.relatedTarget)) e.currentTarget.open = false; }}
      onKeyDown={(e) => {
        const d = e.currentTarget, from = e.target as HTMLElement; if (!d.open || from.closest("option")) return;
        if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); d.open = false; d.querySelector("summary")?.focus(); }
        // In a field the arrows belong to the field.
        if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key) || from.matches("input:not([type=checkbox], [type=radio]), select, textarea, option")) return;
        const items = [...d.querySelectorAll<HTMLElement>(".dv-menu :is(button, a):not(:disabled)")], i = items.indexOf(document.activeElement as HTMLElement); if (!items.length) return; e.preventDefault();
        items[e.key === "Home" ? 0 : e.key === "End" ? items.length - 1 : (i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]?.focus();
      }}>
      <summary className={className} aria-label={typeof text === "string" && text ? (text === label ? undefined : `${label}, ${text}`) : label} title={title ?? (typeof text === "string" && text === label ? undefined : label)} data-on={on || undefined}>{icon}{text}{bare ? null : <ChevronDown size={11} aria-hidden />}</summary>
      <div className="dv-menu" role={panel ? "dialog" : "menu"} aria-label={label} popover="manual" tabIndex={-1} data-panel-menu={panel || undefined} onClick={(e) => { const b = (e.target as HTMLElement).closest("button"); if (!panel && b && b.getAttribute("role") !== "menuitemcheckbox") e.currentTarget.closest("details")!.open = false; }}>{children}</div>
    </details>
  );
}
