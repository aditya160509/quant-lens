"use client";

import { useState } from "react";
import { useJob } from "./api";
import { boardOf, cardId, isOwn, ownItem, usePins, type Pin } from "./cardPrefs";
import { metaFor } from "./catalog";
import { Cell } from "./Cells";
import { owns } from "./lab";
import { layoutFor } from "./layouts";
import { OutputCard } from "./OutputCard";
import { useExplore } from "./outputs/explore";
import type { FeatureSpec } from "./types";

const key = (p: Pin) => `${p.featureId}|${p.card}`;
/** Cards from any page side by side, each drawn from the run it was taken from. Without a name, every board's cards. */
export function BoardView({ board, features, still }: { board?: string; features: FeatureSpec[]; /** For paper: nothing to grab. */ still?: boolean }) {
  const pins = usePins((s) => s.pins).filter((p) => owns(p.featureId) && (board === undefined || boardOf(p) === board)), move = usePins((s) => s.move), change = usePins((s) => s.change);
  if (!pins.length || !features.length) return null;
  return (
    <div className="out-grid">{pins.map((p) => (
      <Cell key={`${key(p)}|${boardOf(p)}`} id={key(p)} span={p.span ?? 6} onPlace={still ? undefined : (from, after) => { const a = pins.find((x) => key(x) === from); if (a) move(a, p, after); }} onSpan={still ? undefined : (span) => change(p, { span })}><PinnedCard pin={p} features={features} /></Cell>))}</div>
  );
}

function PinnedCard({ pin, features }: { pin: Pin; features: FeatureSpec[] }) {
  const feature = features.find((f) => f.id === pin.featureId), job = useJob(pin.jobId), remove = usePins((s) => s.remove), change = usePins((s) => s.change), move = usePins((s) => s.move), all = usePins((s) => s.pins), [big, setBig] = useState(false), off = () => { remove(pin.card, pin.featureId, boardOf(pin)); if (isOwn(pin.card)) useExplore.getState().set(`${pin.featureId}:${pin.card}:`, null); };
  const found = feature ? (isOwn(pin.card) ? ownItem(pin.card, pin.span) : layoutFor(feature).sections.flatMap((s) => s.items).find((i) => cardId(i) === pin.card || (i.copy === undefined && pin.card.startsWith(`${cardId(i)}#`)))) : undefined;
  const item = found && pin.card.includes("#") ? { ...found, copy: Number(pin.card.split("#")[1]) } : found, result = job.data?.status === "completed" ? job.data.result : null;
  if (!feature || !item) return null;
  const near = (d: -1 | 1) => { const mine = all.filter((p) => boardOf(p) === boardOf(pin)), to = mine[mine.indexOf(pin) + d]; if (to) move(pin, to, d > 0); };
  if (!result) return (
    <section className="card"><header className="card-h"><h3>{item.title ?? metaFor(feature.id, feature.name).name}</h3></header>
      <div className="card-b"><p className="chart-empty">{job.isLoading ? "Loading" : "This run is no longer on the server"}</p>{job.isLoading ? null : <button className="btn sm ghost" onClick={off}>Remove</button>}</div></section>
  );
  const from = (result.meta as { strategy?: { name?: string } }).strategy?.name;
  return <OutputCard item={{ ...item, span: pin.span ?? item.span, title: `${item.title ?? feature.outputs.find((o) => o.key === item.keys[0])?.title ?? item.keys[0]}${from ? `, ${from}` : ""}` }} feature={feature} result={result} maximized={big} onToggleMax={() => setBig(!big)} onHide={off} onSpan={(span) => change(pin, { span })} onMove={near} scope={`${feature.id}:${pin.jobId}`} />;
}
