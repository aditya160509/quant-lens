"use client";

import { useState, type ReactNode } from "react";
import { PopMenu, type MenuAt } from "@/workspace/ui";
import { Loader2 } from "@/kit/icons";

/** A button that opens a menu under itself. */
export function Menu({ label, className = "btn", width = 220, sticky, children, title, disabled }: { label: ReactNode; className?: string; width?: number; sticky?: boolean; children: ReactNode | ((close: () => void) => ReactNode); title?: string; disabled?: boolean }) {
  const [at, setAt] = useState<MenuAt | null>(null), close = () => setAt(null);
  return <>
    <button type="button" className={className} aria-haspopup="menu" aria-expanded={Boolean(at)} aria-label={title} title={title} disabled={disabled} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.right - r.left > width ? r.left : Math.min(r.left, window.innerWidth - width - 12), y: r.bottom + 4 }); }}>{label}</button>
    <PopMenu at={at} onClose={close} width={width} sticky={sticky}>{typeof children === "function" ? children(close) : children}</PopMenu>
  </>;
}

/** What a page says when it has nothing, with the one thing to do about it. */
export function Nothing({ said, children }: { said: string; children?: ReactNode }) {
  return <div className="rs-nothing"><p>{said}</p>{children}</div>;
}

export const Busy = ({ said }: { said?: string }) => <span className="rs-busy" role="status"><Loader2 size={14} className="spin" aria-hidden />{said}</span>;

/** A line of text that becomes a field when pressed. */
export function EditText({ value, onSave, label, className = "", multiline, placeholder }: { value: string; onSave: (v: string) => void; label: string; className?: string; multiline?: boolean; placeholder?: string }) {
  const [draft, setDraft] = useState<string | null>(null);
  if (draft === null) return <button type="button" className={`rs-edit ${className}`} aria-label={`${label}, press to change`} onClick={() => setDraft(value)}>{value || <span className="rs-faint">{placeholder ?? label}</span>}</button>;
  const done = () => { if (draft.trim() !== value) onSave(draft.trim()); setDraft(null); };
  const same = { className: `rs-edit ${className}`, "aria-label": label, value: draft, autoFocus: true, onBlur: done };
  return multiline ? <textarea {...same} rows={Math.max(2, draft.split("\n").length)} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") setDraft(null); }} />
    : <input {...same} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") done(); if (e.key === "Escape") setDraft(null); }} />;
}
