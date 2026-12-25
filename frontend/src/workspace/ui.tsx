"use client";

import * as RT from "@radix-ui/react-tooltip";
import { motion } from "framer-motion";
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactElement, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { floating } from "@/kit/place";

export type Tone = "up" | "down" | "warn" | "accent" | "neutral";

/** Tooltip rendered inside the workspace tree so it inherits the theme tokens. */
export function Tooltip({ label, side = "bottom", children }: { label: ReactNode; side?: "top" | "right" | "bottom" | "left"; children: ReactElement }) {
  return (
    <RT.Provider delayDuration={350} skipDelayDuration={150}>
      <RT.Root>
        {/* Focus given back by a closing menu is not a question; only a reader tabbing to the control asks. */}
        <RT.Trigger asChild onFocus={(e) => { if (!e.currentTarget.matches(":focus-visible")) e.preventDefault(); }}>{children}</RT.Trigger>
        <RT.Content className="tip" side={side} sideOffset={6} collisionPadding={8}>{label}</RT.Content>
      </RT.Root>
    </RT.Provider>
  );
}

export function Chip({ tone = "neutral", children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return <span className={`chip${tone === "neutral" ? "" : ` ${tone}`}`} title={title}>{children}</span>;
}

export function Dot({ tone, live = false }: { tone?: Tone | null; live?: boolean }) {
  return <span className={`dot${live ? " live" : tone && tone !== "neutral" && tone !== "accent" ? ` ${tone}` : ""}`} aria-hidden />;
}

export function Segmented<T extends string | number>({ value, options, onChange, label }: {
  value: T;
  options: { value: T; label: ReactNode }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div className="seg" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={String(o.value)} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}

/** Pill tabs that keep the selected tab scrolled into view and move with the arrow keys (WAI-ARIA tabs pattern). */
export function Tabs<T extends string>({ value, tabs, onChange }: { value: T; tabs: { id: T; label: string; count?: number }[]; onChange: (id: T) => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const pill = useId();
  useEffect(() => {
    const strip = ref.current;
    const sel = strip?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!strip || !sel) return;
    const left = sel.offsetLeft - strip.offsetLeft, right = left + sel.offsetWidth;
    if (left < strip.scrollLeft) strip.scrollTo({ left: left - 16, behavior: "smooth" });
    else if (right > strip.scrollLeft + strip.clientWidth) strip.scrollTo({ left: right - strip.clientWidth + 16, behavior: "smooth" });
  }, [value, tabs.length]);
  const onKey = (e: React.KeyboardEvent) => {
    const i = tabs.findIndex((t) => t.id === value);
    const next = e.key === "ArrowRight" ? i + 1 : e.key === "ArrowLeft" ? i - 1 : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : null;
    if (next === null || !tabs.length) return;
    e.preventDefault();
    const t = tabs[(next + tabs.length) % tabs.length];
    onChange(t.id);
    ref.current?.querySelector<HTMLElement>(`[data-tab="${CSS.escape(t.id)}"]`)?.focus();
  };
  return (
    <div className="tabs" role="tablist" ref={ref} onKeyDown={onKey}>
      {tabs.map((t) => (
        <button key={t.id} role="tab" type="button" data-tab={t.id} aria-selected={t.id === value} tabIndex={t.id === value ? 0 : -1} onClick={() => onChange(t.id)}>
          {t.id === value ? <motion.span className="tab-pill" layoutId={pill} transition={{ type: "spring", stiffness: 520, damping: 40, mass: 0.6 }} /> : null}
          {t.label}
          {t.count !== undefined ? <span className="count">{t.count}</span> : null}
        </button>
      ))}
    </div>
  );
}

export function Skeleton({ w = "100%", h = 12, style }: { w?: number | string; h?: number | string; style?: React.CSSProperties }) {
  return <div className="skel" style={{ width: w, height: h, ...style }} />;
}

export type MenuAt = { x: number; y: number };

// Where the last press landed, so a menu knows which control opened it.
let lastPress: Element | null = null;
if (typeof window !== "undefined") window.addEventListener("pointerdown", (e) => { lastPress = e.target as Element; }, true);

/** A small positioned menu (right-click or button anchored). Closes on an outside press, Escape, or when the page under it scrolls. */
export function PopMenu({ at, onClose, children, width = 220, sticky = false }: { at: MenuAt | null; onClose: () => void; children: ReactNode; width?: number; sticky?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  const [h, setH] = useState(0);
  useLayoutEffect(() => { if (at && ref.current) setH(ref.current.offsetHeight); }, [at, children]);
  useEffect(() => {
    if (!at) return;
    // The button that opened the menu toggles it: its next click only closes, it doesn't reopen.
    const opener = lastPress?.closest("button, [role=button], summary");
    const down = (e: Event) => {
      if (ref.current?.contains(e.target as Node) || floating(e.target)) return;
      if (opener?.contains(e.target as Node)) {
        const eat = (c: Event) => { c.stopPropagation(); c.preventDefault(); };
        opener.addEventListener("click", eat, { capture: true, once: true });
        setTimeout(() => opener.removeEventListener("click", eat, true), 600);
      }
      onClose();
    };
    const key = (e: KeyboardEvent) => { // Escape in an open list closes that list, not the menu it sits in.
      if (e.key === "Escape" && !(e.target as Element).closest?.("option, [data-float]")) { e.preventDefault(); onClose(); } };
    window.addEventListener("mousedown", down);
    window.addEventListener("keydown", key);
    const scrolled = (e: Event) => { if (!ref.current?.contains(e.target as Node) && !floating(e.target)) onClose(); };
    window.addEventListener("resize", onClose);
    window.addEventListener("scroll", scrolled, true);
    return () => { window.removeEventListener("scroll", scrolled, true); window.removeEventListener("mousedown", down); window.removeEventListener("keydown", key); window.removeEventListener("resize", onClose); };
  }, [at, onClose]);
  // Opens on its first item and gives focus back when it closes, so a menu is usable without a mouse.
  const shown = !!at;
  useEffect(() => {
    if (!shown) return;
    const from = document.activeElement as HTMLElement | null, menu = ref.current;
    menu?.querySelector<HTMLElement>("[role^=menuitem]:not(:disabled)")?.focus({ preventScroll: true });
    return () => { if (!document.activeElement || document.activeElement === document.body || menu?.contains(document.activeElement)) from?.focus({ preventScroll: true }); };
  }, [shown]);
  const arrows = (e: React.KeyboardEvent) => {
    if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
    const items = [...ref.current!.querySelectorAll<HTMLElement>("[role^=menuitem]:not(:disabled)")], i = items.indexOf(document.activeElement as HTMLElement); if (!items.length) return;
    e.preventDefault(); items[(i + (e.key === "ArrowDown" ? 1 : -1) + items.length) % items.length]!.focus();
  };
  if (!at) return null;
  const x = Math.max(8, Math.min(at.x, window.innerWidth - width - 8));
  // Long menus stay inside the window: shift up as far as needed, then scroll. Rendered at the shell root so sticky bars never cover it.
  const top = Math.max(8, Math.min(at.y, window.innerHeight - h - 8));
  const menu = <div ref={ref} className="pop" role="menu" onKeyDown={arrows} style={{ position: "fixed", left: x, top, width, maxHeight: window.innerHeight - 16, overflowY: "auto", zIndex: 95 }} onClick={sticky ? undefined : onClose}>{children}</div>;
  return createPortal(menu, document.querySelector(".ws") ?? document.body);
}

export function MenuItem({ icon, onClick, danger, children, hint, disabled }: { icon?: ReactNode; onClick: () => void; danger?: boolean; children: ReactNode; hint?: string; disabled?: boolean }) {
  return <button type="button" role="menuitem" className={`item${danger ? " danger" : ""}`} onClick={onClick} disabled={disabled}>{icon}<span style={{ flex: 1 }}>{children}</span>{hint ? <span className="kbd">{hint}</span> : null}</button>;
}

/** Small choices of one kind on a line of a menu: a name, then what it can be. */
export function MenuRow({ label, items }: { label: string; items: ([text: string, run: () => void, on?: boolean] | null)[] }) {
  return <div className="menu-row" role="group" aria-label={label}><span>{label}</span>{items.map((i) => i && <button key={i[0]} type="button" role={i[2] === undefined ? "menuitem" : "menuitemradio"} aria-checked={i[2]} onClick={i[1]}>{i[0]}</button>)}</div>;
}
