"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useActive, useCards } from "@/modules/portfolio/api";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { STUDIO_BASE } from "@/modules/studio/base";
import { Plus, X } from "@/kit/icons";
import { ask, useFactors } from "./api";
import { Find } from "./FactorPick";

type Field = { value: unknown; onChange: (v: unknown) => void };
/** One of the portfolios saved in Portfolio. */
export function SavedPortfolio({ value, onChange }: Field) {
  const cards = useCards().data?.filter((c) => c.holdings) ?? [];
  return <select className="input" aria-label="Portfolio" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">None</option>{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>;
}
export function SectorSelect({ value, onChange }: Field) {
  const q = useQuery({ queryKey: ["factors", "sectors"], staleTime: Infinity, queryFn: () => ask<{ sectors: string[] }>("GET", "/sectors") });
  return <select className="input" aria-label="Sector" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">All</option>{q.data?.sectors.map((s) => <option key={s} value={s}>{s}</option>)}</select>;
}

/** Factors added one at a time: those built here, and where a page can use any line, published ones and the reader's own. */
export function FactorList({ field, value, onChange }: Field & { field: { key: string; label: string } }) {
  const [find, setFind] = useState(false), list = useFactors("usa"), keys = String(value ?? "").split(",").map((k) => k.trim()).filter(Boolean);
  return <div className="fa-parts" role="group" aria-label={field.label}>{keys.map((k) => { const name = list.data?.find((f) => f.key === k)?.name ?? k; return <span key={k} className="fa-part"><span>{name}</span><button type="button" aria-label={`Remove ${name}`} onClick={() => onChange(keys.filter((x) => x !== k).join(", "))}><X size={12} /></button></span>; })}
    <button type="button" className="btn sm ghost" onClick={() => setFind(true)}><Plus size={13} />Factor</button>
    {find ? <Find current="" any={field.key === "factors"} onClose={() => setFind(false)} take={(f) => { if (!keys.includes(f.key)) onChange([...keys, f.key].join(", ")); }} /> : null}</div>;
}
/** Exposure starts with the portfolio open in Portfolio, or with the market's fund where none is saved. True once there is something to look at. */
export function useStart(on: boolean, run: FeatureRun) {
  const cards = useCards(), active = useActive((s) => s.id), chosen = Boolean(run.form.list || run.form.portfolio_id), { setForm } = run;
  useEffect(() => {
    if (!on || chosen || cards.isLoading) return;
    const have = cards.data?.filter((c) => c.holdings) ?? [], first = have.find((c) => c.id === active) ?? have[0];
    setForm((f) => ({ ...f, ...(first ? { portfolio_id: first.id } : { list: "SPY" }) }));
  }, [on, chosen, cards.isLoading, cards.data, active, setForm]);
  return !on || chosen;
}
const strategies = () => fetch(`${STUDIO_BASE}/strategies`).then((r) => (r.ok ? r.json() : { strategies: [] })).then((d: { strategies: { id: string; name: string }[] }) => d.strategies);
/** What the page is about: a saved portfolio, a strategy of Studio, or tickers with weights. Typing tickers takes the others' place. */
export function SubjectPick({ run }: { run: FeatureRun }) {
  const cards = useCards().data?.filter((c) => c.holdings) ?? [], made = useQuery({ queryKey: ["studio", "strategies", "names"], staleTime: 60_000, queryFn: strategies }).data ?? [], list = String(run.form.list ?? ""), one = /^s:\S+$/.test(list), [typed, setTyped] = useState<string | null>(null);
  const take = (text: string) => { setTyped(null); if (text.trim() !== list && !(one && !text.trim())) run.setForm((f) => ({ ...f, list: text.trim(), ...(text.trim() ? { portfolio_id: "" } : {}) })); };
  const pick = (v: string) => run.setForm((f) => ({ ...f, ...(v.startsWith("s:") ? { list: v, portfolio_id: "" } : { portfolio_id: v, list: "" }) }));
  return <>{cards.length || made.length ? <select className="input" aria-label="Portfolio or strategy" value={one ? list : list ? "" : String(run.form.portfolio_id ?? "")} onChange={(e) => pick(e.target.value)}><option value="" disabled={!list || one}>Tickers</option>
    {cards.length ? <optgroup label="Portfolios">{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</optgroup> : null}{made.length ? <optgroup label="Strategies">{made.map((c) => <option key={c.id} value={`s:${c.id}`}>{c.name}</option>)}</optgroup> : null}</select> : null}
    <input className="input fa-tickers" aria-label="Tickers" placeholder="AAPL 40, MSFT 60" value={typed ?? (one ? "" : list)} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} /></>;
}
