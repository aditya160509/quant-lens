"use client";

import { useRef, useState, type ReactNode } from "react";

/** A place in the card grid. The card is dragged by its title and resized by its right edge; the card's menu does the same without a mouse. */
export function Cell({ id, span, onPlace, onSpan, children }: { id: string; span: number; onPlace?: (from: string, after: boolean) => void; onSpan?: (span: number) => void; children: ReactNode }) {
  const box = useRef<HTMLDivElement>(null), [grab, setGrab] = useState(false), [dragging, setDragging] = useState(false), [drop, setDrop] = useState<"before" | "after" | null>(null), [trial, setTrial] = useState<number | null>(null), now = trial ?? span;
  const spanAt = (x: number) => { const el = box.current!, grid = el.parentElement!.getBoundingClientRect(); return Math.min(12, Math.max(3, Math.round(((x - el.getBoundingClientRect().left) / grid.width) * 12))); };
  const wanted = (e: React.DragEvent) => Boolean(onPlace) && e.dataTransfer.types.includes("application/x-card");
  return (
    <div ref={box} className="cell" data-dragging={dragging || undefined} data-drop={drop ?? undefined} style={{ gridColumn: `span ${now}` }} draggable={grab}
      onPointerDown={(e) => setGrab(Boolean(onPlace) && Boolean((e.target as HTMLElement).closest(".card-h h3")))} onPointerUp={() => setGrab(false)}
      onDragStart={(e) => { if (!grab) return; e.dataTransfer.setData("application/x-card", id); e.dataTransfer.effectAllowed = "move"; setDragging(true); }} onDragEnd={() => { setDragging(false); setGrab(false); }}
      onDragOver={(e) => { if (!wanted(e) || dragging) return; e.preventDefault(); const r = e.currentTarget.getBoundingClientRect(); setDrop(e.clientX > r.left + r.width / 2 ? "after" : "before"); }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDrop(null); }}
      onDrop={(e) => { if (!wanted(e)) return; e.preventDefault(); const from = e.dataTransfer.getData("application/x-card"), after = drop === "after"; setDrop(null); if (from && from !== id) onPlace?.(from, after); }}>
      {children}
      {onSpan ? <span className="cell-size" aria-hidden onPointerDown={(e) => { e.preventDefault(); e.currentTarget.setPointerCapture(e.pointerId); setTrial(span); }} onPointerMove={(e) => { if (trial !== null) setTrial(spanAt(e.clientX)); }} onPointerUp={() => { if (trial !== null && trial !== span) onSpan(trial); setTrial(null); }} onPointerCancel={() => setTrial(null)} /> : null}
    </div>
  );
}
