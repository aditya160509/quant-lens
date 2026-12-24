"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import toast from "react-hot-toast";
import { ArrowUp, Play, X } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Segmented } from "@/workspace/ui";
import { studio } from "../../api";
import { metaOf, paramText } from "./shared";
import "../run/run.css";
import "./choice.css";

type Sweep = { name: string; job_id?: string; status: string; reason?: string };
type Found = { job_id: string; status: string; progress?: number; reason?: string | null; setting?: Record<string, number>; sharpe?: number; unseen_sharpe?: number | null; pbo?: number | null; verdict?: string; state?: string; grade?: string | null };
const PLACES = [{ name: "Top 20 names", top_n: 20, symbols: [] }, { name: "Top 100 names", top_n: 100, symbols: [] }, { name: "Top 300 names", top_n: 300, symbols: [] }, { name: "Index funds", symbols: ["SPY", "QQQ", "IWM", "DIA"] },
  { name: "First half of the period", half: 0 }, { name: "Second half of the period", half: 1 }];
const KEY = "studio:sweep-many";

/** The same sweep in other places, or for other strategies: a table of what survived. Each line is a sweep that can be opened. */
export function Elsewhere({ result }: ViewProps) {
  const m = metaOf(result), id = m.run?.id ?? "", payload = m.run?.payload, [mode, setMode] = useState<"places" | "strategies">("places");
  const at = `${KEY}:${id}:${mode}`, [saved, setSaved] = useState<Record<string, Sweep[]>>({});
  const stored = saved[at] ?? (() => { try { return JSON.parse(sessionStorage.getItem(at) ?? "[]") as Sweep[]; } catch { return []; } })();
  const ids = stored.map((s) => s.job_id).filter(Boolean).join(",");
  const found = useQuery({ queryKey: ["studio", "sweep-many", ids], enabled: !!ids, queryFn: () => studio<Found[]>("GET", `/optimise/many?ids=${ids}`), refetchInterval: (q) => (q.state.data?.every((r) => !["queued", "running"].includes(r.status)) ? false : 1500) });
  const strategies = useQuery({ queryKey: ["studio", "strategies"], enabled: mode === "strategies", queryFn: () => studio<{ id: string; name: string }[] | { strategies: { id: string; name: string }[] }>("GET", "/strategies") });
  const list = Array.isArray(strategies.data) ? strategies.data : strategies.data?.strategies ?? [], [off, setOff] = useState<Set<string>>(new Set()), [busy, setBusy] = useState(false);
  if (!payload || !(m as unknown as { period?: unknown }).period) return <span className="bd-meta">Run the sweep again to repeat it elsewhere</span>;
  const [from, to] = (m as unknown as { period: [string, string] }).period, middle = new Date((new Date(from).getTime() + new Date(to).getTime()) / 2).toISOString().slice(0, 10);
  const names = mode === "places" ? PLACES.map((p) => ({ id: p.name, name: p.name })) : list.filter((s) => s.id !== m.strategy?.id);
  const go = () => {
    setBusy(true);
    const places = PLACES.filter((p) => !off.has(p.name)).map(({ half, ...p }) => (half === undefined ? p : { ...p, ...(half ? { start: middle } : { end: middle }) }));
    void studio<{ sweeps: Sweep[] }>("POST", "/optimise/many", { payload: { ...payload, tests: [] }, ...(mode === "places" ? { places } : { strategies: names.filter((s) => !off.has(s.id)).map((s) => s.id) }) })
      .then((r) => { setSaved((s) => ({ ...s, [at]: r.sweeps })); try { sessionStorage.setItem(at, JSON.stringify(r.sweeps)); } catch { /* storage blocked */ } }, (e: Error) => toast.error(e.message)).finally(() => setBusy(false));
  };
  const rows = stored.map((s) => ({ ...s, ...(found.data?.find((f) => f.job_id === s.job_id) ?? {}) })) as (Sweep & Partial<Found>)[];
  return (
    <div className="rs">
      <Queue />
      <div className="rs-bar"><Segmented label="Repeat for" value={mode} onChange={(v) => setMode(v)} options={[{ value: "places", label: "Other markets and dates" }, { value: "strategies", label: "Other strategies" }]} />
        <button type="button" className="btn sm" disabled={busy || !names.some((n) => !off.has(n.id))} onClick={go}><Play size={12} />Run the same sweep</button></div>
      {!rows.length ? <div className="ch-tick">{names.map((n) => <label key={n.id}><input type="checkbox" checked={!off.has(n.id)} onChange={() => setOff((o) => { const next = new Set(o); if (!next.delete(n.id)) next.add(n.id); return next; })} />{n.name}</label>)}{!names.length ? <span className="bd-meta">No other strategies</span> : null}</div>
        : <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">{mode === "places" ? "Where" : "Strategy"}</th><th scope="col" className="ch-set">Setting</th><th scope="col">Sharpe</th><th scope="col">Unseen</th><th scope="col">Overfit</th><th scope="col" className="ch-set">Tuning</th></tr></thead>
          <tbody>{rows.map((r) => <tr key={r.name + (r.job_id ?? "")}><th scope="row">{r.status === "completed" && r.job_id ? <Link href={`/studio/optimise?run=${r.job_id}`}>{r.name}</Link> : r.name}</th>
            {r.status === "completed" ? <><td className="ch-set">{r.setting ? paramText(r.setting) : "–"}</td><td>{isNum(r.sharpe) ? r.sharpe.toFixed(2) : "–"}</td><td data-tone={isNum(r.unseen_sharpe) && r.unseen_sharpe < 0 ? "down" : undefined}>{isNum(r.unseen_sharpe) ? r.unseen_sharpe.toFixed(2) : "–"}</td><td>{isNum(r.pbo) ? pct(r.pbo, 0) : "–"}</td><td className="ch-set" data-tone={r.state === "paid" ? "up" : r.state === "lost" ? "down" : undefined}>{r.state === "paid" ? "Paid" : r.state === "lost" ? "Made it worse" : "No clear gain"}</td></>
              : <td colSpan={5} className="ch-none">{r.status === "running" ? `Running, ${Math.round(r.progress ?? 0)}%` : r.status === "queued" ? "Waiting" : r.reason ?? r.status}</td>}</tr>)}</tbody></table></div>}
    </div>
  );
}

type Waiting = { job_id: string; status: string; feature_id: string | null; name: string; progress: number | null; paused: boolean };
/** Every run under way or waiting, shown only while there is more than one. */
export function Queue() {
  const q = useQuery({ queryKey: ["studio", "queue"], queryFn: () => studio<Waiting[]>("GET", "/queue"), refetchInterval: 2000 }), rows = q.data ?? [];
  if (rows.length < 2) return null;
  const act = (path: string) => () => void studio("POST", path).then(() => q.refetch(), (e: Error) => toast.error(e.message));
  let next = true;
  return (
    <ul className="ch-queue" aria-label="Queue">{rows.map((r) => { const waits = r.status === "queued", first = waits && next; if (waits) next = false; return (
      <li key={r.job_id}><b>{r.name}</b><span className="num">{waits ? "Waiting" : r.paused ? "Paused" : `${Math.round(r.progress ?? 0)}%`}</span>
        {waits && !first ? <button type="button" className="icon-btn" title="Run next" aria-label={`Run ${r.name} next`} onClick={act(`/queue/${r.job_id}/first`)}><ArrowUp size={13} /></button> : <i />}
        <button type="button" className="icon-btn" title="Cancel" aria-label={`Cancel ${r.name}`} onClick={act(`/jobs/${r.job_id}/cancel`)}><X size={13} /></button></li>); })}</ul>
  );
}
