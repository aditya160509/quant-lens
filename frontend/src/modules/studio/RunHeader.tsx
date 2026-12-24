"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { RunContext } from "@/modules/research/FeatureView";
import { isNum, pct } from "@/modules/research/format";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import type { FeatureSpec, InputSpec, Row } from "@/modules/research/types";
import { studio, useHome, type Freshness, type Ledger } from "./api";
import { metaOf, type LimitRow } from "./types";
import { ParamButton, type Param } from "./views/sweep/ParamPanel";
import { SweepEstimate } from "./views/sweep/SearchSpace";
import { OutOfDate, RepeatSweep, SweepsMenu } from "./views/sweep/Sweeps";
import { metaOf as sweepOf } from "./views/sweep/shared";
import "./studio.css";

const show = (row: LimitRow, v: number | null) => (v === null ? "—" : row.format === "pct" ? pct(v, 0) : row.format === "int" ? String(Math.round(v)) : v.toFixed(1));

/** "Drawdown 22% of 25% limit: 12% room": the condition nearest to failing, or the one that failed by most. */
export function closestCall(row: LimitRow | null): string | null {
  if (!row || row.value === null) return null;
  return `${row.limit} ${show(row, row.value)} of ${show(row, row.bound)} limit${isNum(row.room) ? `: ${row.room >= 0 ? `${pct(row.room, 0)} room` : `over by ${pct(-row.room, 0)}`}` : ""}`;
}

export function FreshnessPill({ f }: { f: Freshness }) {
  return <span className={`chip ${f.tone === "red" ? "down" : f.tone === "amber" ? "warn" : ""}`} data-testid="freshness">{f.label}</span>;
}

export function TrialChip({ ledger, strategyId }: { ledger: Ledger; strategyId?: string | null }) {
  const by = Object.entries(ledger.by_actor).map(([k, v]) => `${k.replace("_", " ")} ${v}`).join(", ");
  const text = `${ledger.raw.toLocaleString()} trials, ${ledger.effective.toLocaleString(undefined, { maximumFractionDigits: 1 })} effective`;
  const [rows, setRows] = useState<{ run_hash: string; actor: string; kind: string; sharpe: number | null; at: number }[] | null>(null);
  if (!strategyId) return <span className="chip" data-testid="trials">{text}</span>;
  return (
    <details className="st-pop" onToggle={(e) => { if ((e.target as HTMLDetailsElement).open && !rows) void studio<{ trials: NonNullable<typeof rows> }>("GET", `/strategies/${strategyId}/ledger`).then((d) => setRows(d.trials), () => setRows([])); }}>
      <summary className="chip" data-testid="trials">{text}</summary>
      <div className="st-pop-b" style={{ maxHeight: 360, overflow: "auto" }}>
        {by ? <div className="st-row"><span>{by}</span></div> : null}
        {(rows ?? []).slice().reverse().map((t) => (
          <div key={t.run_hash} className="st-row"><span>{new Date(t.at * 1000).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span><span>{t.kind}</span><span>{t.actor}</span><b className="num">{isNum(t.sharpe) ? t.sharpe.toFixed(2) : "—"}</b></div>
        ))}
        {rows === null ? <div className="st-row"><span>Loading…</span></div> : null}
      </div>
    </details>
  );
}

/** Above every result, before the hero: My limits with the closest call, the cost ladder, and the pills every run carries. */
export function StudioContext({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const r = run.result;
  const m = r ? metaOf(r) : null;
  const oneOff = feature.id === "st01" ? (r?.meta as { run?: { payload?: { params?: Record<string, number> } } } | undefined)?.run?.payload?.params : undefined;
  const sweep = feature.id === "st02" && r ? sweepOf(r) : null;
  const limits = (r?.tables.my_limits ?? []) as LimitRow[];
  const printed = (r?.tables.limits ?? []) as Row[];
  return (
    <>
      <RunContext feature={feature} run={run} />
      {feature.id === "st02" ? <SweepEstimate feature={feature} run={run} /> : null}
      {feature.id === "st02" && !m ? <SweepsMenu run={run} /> : null}
      {feature.id === "st04" ? <MemberChips run={run} /> : null}
      {m && r ? (
        <div className="st-strip" data-testid="studio-strip">
          {m.my_limits?.of ? (
            <details className="st-pop">
              <summary className={`chip ${m.my_limits.passed === m.my_limits.of ? "up" : "down"}`} data-testid="my-limits">Passes {m.my_limits.passed} of {m.my_limits.of}{closestCall(m.my_limits.closest) ? `, ${closestCall(m.my_limits.closest)}` : ""}</summary>
              <div className="st-pop-b">
                {limits.map((x) => <div key={x.limit} className="st-row"><span>{x.limit}</span><b className="num">{show(x, x.value)}</b><span className="num">limit {show(x, x.bound)}</span><i className={x.pass === null ? "" : x.pass ? "up" : "down"}>{x.pass === null ? "—" : x.pass ? "pass" : "fail"}</i></div>)}
              </div>
            </details>
          ) : null}
          {(feature.id === "st01" || feature.id === "st02") && m.strategy?.id ? <Link className="chip" href={`/studio/build/${m.strategy.id}`} title="Edit this strategy">{m.strategy.name} v{m.strategy.version}</Link> : null}
          {oneOff ? <span className="chip warn num" title="Run with these values; the saved strategy is unchanged">{Object.entries(oneOff).map(([k, v]) => `${k} ${v}`).join(", ")}</span> : null}
          {feature.id === "st01" ? <MoveParameter meta={r.meta} oneOff={oneOff} /> : null}
          {(feature.id === "st01" || feature.id === "st02") && m.period ? <span className="chip num" title={sweep?.holdout_from ? `Sealed from ${sweep.holdout_from}` : undefined}>{m.period[0]} to {m.period[1]}</span> : null}
          {sweep?.strategy?.id && sweep.run?.id ? <OutOfDate strategyId={sweep.strategy.id} job={sweep.run.id} /> : null}
          <span style={{ flex: 1 }} />
          {feature.id === "st02" ? <SweepsMenu run={run} /> : null}
          {m.costs_off ? <span className="chip warn" data-testid="costs-off">costs off</span> : null}
          {m.few_trades ? <span className="chip warn" title="Fewer than 30 trades: every statistic here is weak">few trades</span> : null}
          <details className="st-pop right">
            <summary className="chip" data-testid="limits-pill">{m.freshness && m.freshness.tone !== "ok" ? <i className={`dot ${m.freshness.tone === "red" ? "down" : "warn"}`} /> : null}About this run</summary>
            <div className="st-pop-b wide">
              {m.freshness ? <div className="st-limit"><b>Data</b><FreshnessPill f={m.freshness} /></div> : null}
              {m.ledger && feature.id !== "st04" ? <div className="st-limit"><b>Tries</b><TrialChip ledger={m.ledger} strategyId={m.strategy?.id} /></div> : null}
              {sweep?.run?.id && !sweep.source ? <RepeatSweep job={sweep.run.id} /> : null}
              {printed.map((x) => <div key={String(x.limit)} className="st-limit"><b>{String(x.limit)}</b><span>{String(x.detail)}</span></div>)}
            </div>
          </details>
          {feature.id !== "st04" ? <Link className="chip" href="/studio/validate" data-testid="verdict-chip">{m.verdict_chip ?? "Not validated"}</Link> : null}
        </div>
      ) : null}
    </>
  );
}

/** The parameters of a backtest: any of them can be moved to see its line and its curve, and the value run. */
function MoveParameter({ meta, oneOff }: { meta: object; oneOff?: Record<string, number> }) {
  const { spec, run } = meta as { spec?: { params?: Record<string, Param> }; run?: { payload?: Record<string, unknown> } }, router = useRouter();
  const params = Object.fromEntries(Object.entries(spec?.params ?? {}).map(([k, p]) => [k, { ...p, value: oneOff?.[k] ?? p.value }])), names = Object.keys(params);
  if (!names.length || !run?.payload) return null;
  const { _actor, ...payload } = run.payload; void _actor;
  return <ParamButton className="chip num" title="Move a parameter" payload={payload} params={params} start={names[0]} onUse={(n, v) => void studio<{ job_id: string }>("POST", "/feature/st01/jobs", { payload: { ...payload, params: { ...oneOff, [n]: v } } }).then((j) => router.push(`/studio/backtest?run=${j.job_id}`), (e: Error) => toast.error(e.message))}>{names.slice(0, 3).map((n) => `${n} ${params[n].value}`).join(", ")}</ParamButton>;
}

/** The strategy this run uses: every saved strategy, latest version. */
export function StrategyPicker({ field, value, onChange }: { field: InputSpec; value: unknown; onChange: (v: unknown) => void }) {
  const own = field.key === "strategy_id"; // the page's own strategy, not one to compare with or switch off
  const home = useHome();
  const list = home.data?.strategies ?? [];
  // An empty picker takes the last strategy used on any Studio page, else the most recently edited one.
  useEffect(() => {
    if ((typeof value === "string" && value) || !own) return;
    let last: string | null = null;
    try { last = localStorage.getItem("studio:strategy"); } catch { /* storage blocked */ }
    const pick = list.find((s) => s.id === last)?.id ?? list[0]?.id;
    if (pick) onChange(pick);
  }, [value, list, onChange, own]);
  return (
    <select className="input" aria-label={field.label} value={typeof value === "string" ? value : ""} onChange={(e) => { if (own) try { localStorage.setItem("studio:strategy", e.target.value); } catch { /* storage blocked */ } onChange(e.target.value); }}>
      <option value="">{home.isLoading ? "Loading…" : list.length ? "Pick a strategy" : "No saved strategy yet"}</option>
      {list.map((s) => <option key={s.id} value={s.id}>{s.name}, v{s.version}</option>)}
    </select>
  );
}

/** Several strategies for Portfolio: ticked boxes, stored as space-separated ids (up to 12). */
export function StrategiesPicker({ value, onChange }: { field: InputSpec; value: unknown; onChange: (v: unknown) => void }) {
  const home = useHome();
  const list = home.data?.strategies ?? [];
  const picked = new Set(typeof value === "string" ? value.split(/[\s,]+/).filter(Boolean) : []);
  const toggle = (id: string) => {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id); else if (next.size < 12) next.add(id);
    onChange([...next].join(" "));
  };
  return (
    <div style={{ display: "grid", gap: 4 }}>
      {list.map((s) => (
        <label key={s.id} style={{ display: "flex", gap: 8, alignItems: "center", fontSize: 12.5 }}>
          <input type="checkbox" checked={picked.has(s.id)} onChange={() => toggle(s.id)} />{s.name}, v{s.version}
        </label>
      ))}
      {!list.length ? <span className="bd-meta">{home.isLoading ? "Loading…" : "No saved strategy yet"}</span> : null}
    </div>
  );
}

/** Portfolio's members, picked in the strip (the inspector starts closed). */
function MemberChips({ run }: { run: FeatureRun }) {
  const home = useHome();
  const raw = run.form.strategy_ids;
  const picked = new Set(typeof raw === "string" ? raw.split(/[\s,]+/).filter(Boolean) : []);
  const toggle = (id: string) => run.setForm((cur) => {
    const was = cur.strategy_ids;
    const next = new Set(typeof was === "string" ? was.split(/[\s,]+/).filter(Boolean) : []); // read the latest form, not this render's copy
    if (next.has(id)) next.delete(id); else if (next.size < 12) next.add(id);
    return { ...cur, strategy_ids: [...next].join(" ") };
  });
  return (
    <div className="st-strip">
      {(home.data?.strategies ?? []).map((s) => (
        <button key={s.id} type="button" className={`chip${picked.has(s.id) ? " up" : ""}`} aria-pressed={picked.has(s.id)} onClick={() => toggle(s.id)}>{picked.has(s.id) ? "✓ " : ""}{s.name} v{s.version}</button>
      ))}
    </div>
  );
}
