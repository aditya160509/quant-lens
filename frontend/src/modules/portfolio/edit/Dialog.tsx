"use client";

import { useEffect, useRef, type ReactNode } from "react";
import { X } from "@/kit/icons";

/** A window over the page. Esc and a click outside close it. */
export function Dialog({ title, onClose, children, foot, wide }: { title: string; onClose: () => void; children: ReactNode; foot: ReactNode; wide?: boolean }) {
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => { const d = box.current; if (d && !d.open) d.showModal(); }, []);
  return (
    <dialog ref={box} className="pf-dialog" data-wide={wide || undefined} aria-label={title} onCancel={(e) => { e.preventDefault(); onClose(); }} onPointerDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div><header><h2>{title}</h2><button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><X size={15} /></button></header>
        <div className="pf-dialog-body">{children}</div><footer>{foot}</footer></div>
    </dialog>
  );
}
