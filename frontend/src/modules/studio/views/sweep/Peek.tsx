"use client";

import { useId, type FocusEvent, type PointerEvent } from "react";
import { createPortal } from "react-dom";
import { ReadoutRow } from "@/charts/core";
import { isNum } from "@/modules/research/format";
import type { FeatureResult } from "@/modules/research/types";
import { chosenOf, fmt, indexOf, labelOf, metaOf, paramsOf, paramText, presentOf } from "./shared";
import { useGoal, useMarks, usePeek } from "./state";

/** Shows the card for a setting beside a point or an element. `on` finds it from `data-trial` under the pointer or the focus, so a table or a map needs one handler and not one per row. */
export function usePeeking() {
  const owner = useId();
  const show = (trial: number | null | undefined, at: { x: number; y: number } | Element) => {
    if (!trial) { if (usePeek.getState().owner) usePeek.setState({ owner: null }); return; }
    const box = at instanceof Element ? at.getBoundingClientRect() : null;
    usePeek.setState({ owner, trial, ...(box ? { x: Math.min(box.right, box.left + 240), y: box.bottom } : (at as { x: number; y: number })) });
  };
  const hide = () => show(null, { x: 0, y: 0 });
  const trialAt = (t: EventTarget) => { const el = (t as Element).closest<HTMLElement>("[data-trial]"); return el?.dataset.trial ? Number(el.dataset.trial) : null; };
  return { owner, show, hide, on: {
    onPointerMove: (e: PointerEvent) => { if (e.pointerType !== "touch") show(trialAt(e.target), { x: e.clientX, y: e.clientY }); }, onPointerLeave: hide, onPointerDown: hide,
    onFocus: (e: FocusEvent) => { if ((e.target as Element).matches(":focus-visible")) show(trialAt(e.target), e.target); }, onBlur: hide,
  } };
}

const W = 216, H = 52;
/** One setting at a glance: its equity line and the numbers that matter. Never takes the pointer. */
export function Peek({ result, owner }: { result: FeatureResult; owner: string }) {
  const p = usePeek(), [goal] = useGoal(result), marks = useMarks(result);
  if (p.owner !== owner || typeof document === "undefined") return null;
  const cell = indexOf(result).cells.get(p.trial), v = indexOf(result).curves.get(p.trial), m = metaOf(result), dates = m.curve_dates ?? [];
  if (!cell) return null;
  const lo = Math.min(1, ...(v ?? [])), hi = Math.max(1, ...(v ?? [])), x = (i: number) => (i / Math.max(1, (v?.length ?? 1) - 1)) * W, y = (t: number) => H - 2 - ((t - lo) / (hi - lo || 1)) * (H - 4), cut = m.unseen_from ? dates.findIndex((d) => d >= m.unseen_from!) : -1;
  const role = p.trial === chosenOf(result) ? "Chosen" : p.trial === presentOf(result) ? "In use now" : null, note = marks.of(cell).note, wide = W + 24, tall = v ? 230 : 170;
  return createPortal(
    <div className="sw-peek" role="status" style={{ width: wide, left: p.x + 16 + wide > innerWidth ? Math.max(8, p.x - 16 - wide) : p.x + 16, top: Math.max(8, Math.min(p.y + 12, innerHeight - tall)) }}>
      <b className="num">{paramText(paramsOf(result, cell))}{role ? <em>{role}</em> : null}</b>
      {v ? <svg viewBox={`0 0 ${W} ${H}`} aria-hidden>
        {cut > 0 ? <rect x={x(cut)} width={W - x(cut)} height={H} /> : null}
        <line x1={0} x2={W} y1={y(1)} y2={y(1)} /><path d={v.map((t, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(t).toFixed(1)}`).join("")} />
      </svg> : null}
      {[...new Set([goal, "score", "unseen_sharpe", "total_return", "unseen_return", "max_drawdown", "trades"])].filter((k) => isNum(cell[k])).map((k) => <ReadoutRow key={k} label={labelOf(k, result)} value={fmt(k, result)(cell[k] as number)} />)}
      {cell.excluded ? <ReadoutRow label="Ruled out" value={String(cell.excluded)} /> : null}
      {note ? <p>{note}</p> : null}
    </div>, document.querySelector(".ws") ?? document.body);
}
