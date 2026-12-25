"use client";

import { useState } from "react";
import { Plus, X } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { useFactors } from "./api";
import { Find } from "./FactorPick";
import { partsOf, textOf, Weight } from "./OwnFactor";
import { SendTo } from "./SendTo";

const FIXED = [["equal", "Equal"], ["swings", "Equal swings"], ["risk", "Equal risk"], ["least", "Least risk"], ["typed", "My weights"]];

/** The factors of the mix and how they are weighed. */
export function MixPick({ run }: { run: FeatureRun }) {
  const us = useFactors("usa"), india = useFactors("india", String(run.form.factors ?? "").includes("ind")), [find, setFind] = useState(false), parts = partsOf(run.form.factors), typed = run.form.fixed === "typed";
  const put = (next: typeof parts) => run.setForm((f) => ({ ...f, factors: textOf(next) })), name = (k: string) => us.data?.find((f) => f.key === k)?.name ?? india.data?.find((f) => f.key === k)?.name ?? k;
  return <div className="fa-parts" role="group" aria-label="Factors in the mix">
    {parts.map((p, i) => <span key={p.key} className="fa-part"><span>{name(p.key)}</span>{typed ? <Weight label={`Weight of ${name(p.key)}`} value={p.weight} onChange={(weight) => put(parts.map((q, j) => (j === i ? { ...q, weight } : q)))} /> : null}
      {parts.length > 2 ? <button type="button" aria-label={`Remove ${name(p.key)}`} onClick={() => put(parts.filter((_, j) => j !== i))}><X size={12} /></button> : null}</span>)}
    {parts.length < 15 ? <button type="button" className="btn sm ghost" onClick={() => setFind(true)}><Plus size={13} />Factor</button> : null}
    <select className="input sm" aria-label="Weights" value={String(run.form.fixed ?? "equal")} onChange={(e) => run.setForm((f) => ({ ...f, fixed: e.target.value }))}>{FIXED.map(([k, text]) => <option key={k} value={k}>{text}</option>)}</select>
    <SendTo run={run} name="My mix" mix />
    {find ? <Find current="" any onClose={() => setFind(false)} take={(f) => { if (!parts.some((p) => p.key === f.key)) put([...parts, { key: f.key, weight: 1 }]); }} /> : null}
  </div>;
}
