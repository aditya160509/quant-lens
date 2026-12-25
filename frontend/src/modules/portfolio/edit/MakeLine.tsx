"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { call, useDo, usePanel, useSeries, KEY } from "../api";
import toast from "react-hot-toast";
import { day, f2, pct, Say } from "../views/parts";
import { Box } from "../views/Moves";
import { Dialog } from "./Dialog";
import { TickerField } from "./TickerField";

type Ask = { ref: string; name: string; times: number; fee: number; borrow: number; most: number | null; least: number | null; lag: number; before: string };
type Got = { from: string; yearly: number; volatility: number; fall: number; fit?: { days: number; correlation: number; beta: number; apart: number; lead: number; added: number } };
const called = (r: string) => r.replace(/_/g, "-");

export function MakeLine() {
  const { panel, open } = usePanel();
  return panel?.kind === "line" ? <Window onClose={() => open(null)} /> : null;
}

/** A ticker changed before use: borrowed, with a fee, capped, late, or with a stand-in for the years before it began. Kept as a series of the reader's own. */
function Window({ onClose }: { onClose: () => void }) {
  const [a, setA] = useState<Ask>({ ref: "", name: "", times: 1, fee: 0, borrow: 0.015, most: null, least: null, lag: 0, before: "" }), [asked, setAsked] = useState(""), [busy, setBusy] = useState(false), series = useSeries().data ?? [], client = useQueryClient(), { fresh } = useDo();
  const now = JSON.stringify(a), set = (c: Partial<Ask>) => setA({ ...a, ...c }), share = (t: string) => (t.trim() === "" || !Number.isFinite(Number(t)) ? null : Number(t) / 100);
  useEffect(() => { const t = setTimeout(() => setAsked(now), 250); return () => clearTimeout(t); }, [now]);
  const body = asked ? (JSON.parse(asked) as Ask) : null, q = useQuery({ queryKey: [KEY, "made", asked], enabled: Boolean(body?.ref), retry: false, staleTime: 300_000, placeholderData: keepPreviousData, queryFn: () => call<Got>("POST", "/series/made", body) }), d = a.ref ? q.data : undefined, error = a.ref ? (q.error as Error | null)?.message : undefined;
  const save = async () => { setBusy(true); try { await call("POST", "/series/made", { ...a, save: true }); await client.invalidateQueries({ queryKey: [KEY, "series"] }); await fresh(); toast.success("Kept with your own series"); onClose(); } catch (e) { toast.error(e instanceof Error ? e.message : "Not kept"); } finally { setBusy(false); } };
  return (
    <Dialog wide title="Change a line before use" onClose={onClose} foot={<><button type="button" className="btn" onClick={onClose}>Cancel</button><button type="button" className="btn primary" disabled={busy || !a.ref || Boolean(error)} onClick={() => void save()}>Keep as a series</button></>}>
      <div className="pf-foot">{a.ref ? <button type="button" className="btn sm" onClick={() => set({ ref: "" })}>{called(a.ref)}</button> : <TickerField label="Ticker" onPick={(ref) => set({ ref })} />}{!a.ref && series.length ? <select className="input sm pf-self" aria-label="Own series" value="" onChange={(e) => set({ ref: e.target.value })}><option value="">or your own series</option>{series.map((s) => <option key={s.id} value={`x:${s.id}`}>{s.name}</option>)}</select> : null}</div>
      <div className="pf-form"><label className="field"><span>Times</span><Box label="Times" value={a.times} width={90} onChange={(t) => set({ times: Number(t) || 1 })} /></label>
        <label className="field"><span>Borrowing above cash, a year</span><Box label="Borrowing" value={a.borrow * 100} width={90} unit="%" onChange={(t) => set({ borrow: Number(t) / 100 || 0 })} /></label>
        <label className="field"><span>Fee a year</span><Box label="Fee" value={a.fee * 100} width={90} unit="%" onChange={(t) => set({ fee: Number(t) / 100 || 0 })} /></label>
        <label className="field"><span>Best day counted, at most</span><Box label="Best day" value={a.most === null ? "" : a.most * 100} width={90} unit="%" onChange={(t) => { const v = share(t); set({ most: v && v > 0 ? v : null }); }} /></label>
        <label className="field"><span>Worst day counted, at least</span><Box label="Worst day" value={a.least === null ? "" : a.least * 100} width={90} unit="%" onChange={(t) => { const v = share(t); set({ least: v ? -Math.abs(v) : null }); }} /></label>
        <label className="field"><span>Read later by</span><Box label="Days later" value={a.lag} width={90} unit="days" onChange={(t) => set({ lag: Math.max(0, Math.min(252, Math.round(Number(t)) || 0)) })} /></label>
        <label className="field"><span>Name</span><input className="input" maxLength={80} placeholder={a.ref ? `${called(a.ref)}, changed` : ""} value={a.name} onChange={(e) => set({ name: e.target.value })} /></label></div>
      <div className="pf-foot"><span>Before it began, use</span>{a.before ? <button type="button" className="btn sm" onClick={() => set({ before: "" })}>{called(a.before)}</button> : <TickerField label="A stand-in" onPick={(before) => set({ before })} />}</div>
      {error ? <p className="pf-say" data-tone="down" role="alert">{error}</p> : d ? <><div className="pf-tried"><div><b className="num">{pct(d.yearly, 1)}</b><span>A year</span></div><div><b className="num">{pct(d.volatility, 1)}</b><span>Volatility</span></div><div><b className="num">{pct(d.fall, 0)}</b><span>Worst fall</span></div>
        {d.fit ? <><div><b className="num">{f2(d.fit.correlation)}</b><span>Correlation with the stand-in</span></div><div><b className="num">{pct(d.fit.apart, 1)}</b><span>Tracking error</span></div></> : null}</div>
        {d.fit ? <Say>{`${d.fit.added.toLocaleString("en-US")} days added before ${day(d.from)}, judged on the ${d.fit.days.toLocaleString("en-US")} days both have.${d.fit.correlation < 0.9 ? " A poor fit: the added years are a guess." : ""}`}</Say> : null}</> : null}
    </Dialog>
  );
}
