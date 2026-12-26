"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import toast from "react-hot-toast";
import { RunContext } from "@/modules/research/FeatureView";
import { isNum, pct } from "@/modules/research/format";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import type { FeatureSpec, InputSpec, Row } from "@/modules/research/types";
import { ChevronDown } from "@/kit/icons";
import { studio, useHome, type Ledger } from "./api";
import { Pop } from "./chart/Pop";
import { EvidenceChip, type Evidence } from "./Honest";
import { metaOf, type LimitRow } from "./types";
import { RunVerdict } from "./views/run/Across";
import { ParamButton, type Param } from "./views/sweep/ParamPanel";
import { SweepEstimate } from "./views/sweep/SearchSpace";
import { OutOfDate, RepeatSweep, SweepsMenu } from "./views/sweep/Sweeps";
import { metaOf as sweepOf } from "./views/sweep/shared";
import "./studio.css";

const show = (row: LimitRow, v: number | null) => (v === null ? "–" : row.format === "pct" ? pct(v, 0) : row.format === "int" ? String(Math.round(v)) : v.toFixed(1));

/** "Drawdown 22% of 25% limit: 12% room": the condition nearest to failing, or the one that failed by most. */
export function closestCall(row: LimitRow | null): string | null {
  if (!row || row.value === null) return null;
  return `${row.limit} ${show(row, row.value)} of ${show(row, row.bound)} limit${isNum(row.room) ? `: ${row.room >= 0 ? `${pct(row.room, 0)} room` : `over by ${pct(-row.room, 0)}`}` : ""}`;
}

type Trial = { run_hash: string; actor: string; kind: string; sharpe: number | null; at: number };
const tried = (l: Ledger) => `${l.raw.toLocaleString()} ${l.raw === 1 ? "try" : "tries"}, worth ${l.effective.toLocaleString(undefined, { maximumFractionDigits: 1 })} independent`;
/** Every recorded try on a strategy, newest first. Asked for once, when `open`. */
function Trials({ ledger, strategyId, open }: { ledger: Ledger; strategyId: string; open: boolean }) {
  const rows = useQuery({ queryKey: ["studio", "ledger", strategyId], enabled: open, staleTime: 30_000, queryFn: async () => (await studio<{ trials: Trial[] }>("GET", `/strategies/${strategyId}/ledger`)).trials }).data;
  const by = Object.entries(ledger.by_actor).map(([k, v]) => `${k.replace("_", " ")} ${v}`).join(", ");
  return (
    <div className="st-trials">
      {by ? <p>{by}</p> : null}
      {(rows ?? []).slice().reverse().map((t) => (
        <div key={t.run_hash} className="st-row"><span>{new Date(t.at * 1000).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span><span>{t.kind}</span><span>{t.actor}</span><b className="num">{isNum(t.sharpe) ? t.sharpe.toFixed(2) : "–"}</b></div>
      ))}
      {rows ? null : <p>Loading…</p>}
    </div>
  );
}
export function TrialChip({ ledger, strategyId }: { ledger: Ledger; strategyId: string }) {
  const [open, setOpen] = useState(false);
  return <Pop className="rh-btn" panel onOpen={() => setOpen(true)} label="Tries on this strategy" text={tried(ledger)}><Trials ledger={ledger} strategyId={strategyId} open={open} /></Pop>;
}

const Dot = ({ tone }: { tone: "up" | "down" | "warn" }) => <i className="rh-dot" data-tone={tone} aria-hidden />;

/** The line under a page's title. On the left what ran; on the right what to make of it. A filled control opens something, an underline goes somewhere, plain words are facts. */
export function StudioContext({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const r = run.result;
  const m = r ? metaOf(r) : null;
  const oneOff = feature.id === "st01" ? (r?.meta as { run?: { payload?: { params?: Record<string, number> } } } | undefined)?.run?.payload?.params : undefined;
  const sweep = feature.id === "st02" && r ? sweepOf(r) : null;
  const limits = (r?.tables.my_limits ?? []) as LimitRow[], my = m?.my_limits, near = closestCall(my?.closest ?? null);
  const printed = (r?.tables.limits ?? []) as Row[], [about, setAbout] = useState(false);
  return (
    <div className="rh" data-testid={m ? "studio-strip" : undefined}>
      <div className="rh-side">
        {feature.id !== "st05" && m?.strategy?.id ? <Link className="rh-link" href={`/studio/build/${m.strategy.id}`} title="Edit this strategy">{m.strategy.name} v{m.strategy.version}</Link> : null}
        {feature.id !== "st05" && m?.period ? <span className="rh-fact num" title={sweep?.holdout_from ? `Sealed from ${sweep.holdout_from}` : undefined}>{m.period[0]} to {m.period[1]}</span> : null}
        <RunContext feature={feature} run={run} />
        {feature.id === "st01" && r ? <MoveParameter meta={r.meta} oneOff={oneOff} /> : null}
        {oneOff ? <span className="rh-fact num" title="Run with these values; the saved strategy is unchanged"><Dot tone="warn" />{Object.entries(oneOff).map(([k, v]) => `${k} ${v}`).join(", ")}</span> : null}
        {sweep?.strategy?.id && sweep.run?.id ? <OutOfDate strategyId={sweep.strategy.id} job={sweep.run.id} /> : null}
        {feature.id === "st02" ? <SweepEstimate feature={feature} run={run} /> : null}
      </div>
      <div className="rh-side">
        {feature.id === "st02" ? <SweepsMenu run={run} /> : null}
        {feature.id === "st01" && r ? <RunVerdict result={r} /> : null}
        {my?.of ? (
          <Pop className="rh-btn" panel end label="My limits" title={near ?? undefined} text={<><Dot tone={my.passed === my.of ? "up" : "down"} /><span data-testid="my-limits">Passes {my.passed} of {my.of} limits</span></>}>
            {limits.map((x) => <div key={x.limit} className="st-row"><span>{x.limit}</span><b className="num">{show(x, x.value)}</b><span className="num">limit {show(x, x.bound)}</span><i className={x.pass === null ? "" : x.pass ? "up" : "down"}>{x.pass === null ? "–" : x.pass ? "pass" : "fail"}</i></div>)}
          </Pop>
        ) : null}
        {m?.costs_off ? <span className="rh-fact" data-testid="costs-off"><Dot tone="warn" />Costs off</span> : null}
        {m?.few_trades ? <span className="rh-fact" title="Fewer than 30 trades: every statistic here is weak"><Dot tone="warn" />Few trades</span> : null}
        {(r?.meta as { evidence?: Evidence } | undefined)?.evidence ? <EvidenceChip e={(r!.meta as unknown as { evidence: Evidence }).evidence} sid={m?.strategy?.id} /> : null}
        {m ? <Link className="rh-link rh-said" href="/studio/validate" data-testid="verdict-chip">{m.verdict_chip ?? "Not validated"}</Link> : null}
        {m ? (
          <Pop className="rh-btn" panel end label="About this run" text={<><span data-testid="limits-pill">About this run</span>{m.freshness && m.freshness.tone !== "ok" ? <Dot tone={m.freshness.tone === "red" ? "down" : "warn"} /> : null}</>}>
            <div className="st-about">
              {m.freshness ? <div className="st-limit"><b>Data</b><span data-testid="freshness" data-tone={m.freshness.tone === "red" ? "down" : m.freshness.tone === "amber" ? "warn" : undefined}>{m.freshness.label}</span></div> : null}
              {m.ledger ? <div className="st-limit"><b>Tries</b>{m.strategy?.id ? <details onToggle={() => setAbout(true)}><summary data-testid="trials">{tried(m.ledger)}<ChevronDown size={11} aria-hidden /></summary><Trials ledger={m.ledger} strategyId={m.strategy.id} open={about} /></details> : <span data-testid="trials">{tried(m.ledger)}</span>}</div> : null}
              {sweep?.run?.id && !sweep.source ? <RepeatSweep job={sweep.run.id} /> : null}
              {printed.map((x) => <div key={String(x.limit)} className="st-limit"><b>{String(x.limit)}</b><span>{String(x.detail).replace(`${String(x.limit)}: `, "").replace(/^./, (c) => c.toUpperCase())}</span></div>)}
            </div>
          </Pop>
        ) : null}
      </div>
    </div>
  );
}

/** The parameters of a backtest: any of them can be moved to see its line and its curve, and the value run. */
function MoveParameter({ meta, oneOff }: { meta: object; oneOff?: Record<string, number> }) {
  const { spec, run } = meta as { spec?: { params?: Record<string, Param> }; run?: { payload?: Record<string, unknown> } }, router = useRouter();
  const params = Object.fromEntries(Object.entries(spec?.params ?? {}).map(([k, p]) => [k, { ...p, value: oneOff?.[k] ?? p.value }])), names = Object.keys(params);
  if (!names.length || !run?.payload) return null;
  const { _actor, ...payload } = run.payload; void _actor;
  return <ParamButton className="rh-btn" title="Move a parameter" payload={payload} params={params} start={names[0]} onUse={(n, v) => void studio<{ job_id: string }>("POST", "/feature/st01/jobs", { payload: { ...payload, params: { ...oneOff, [n]: v } } }).then((j) => router.push(`/studio/backtest?run=${j.job_id}`), (e: Error) => toast.error(e.message))}>Parameters<ChevronDown size={11} aria-hidden /></ParamButton>;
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

/** Several strategies: ticked boxes, stored as space-separated ids (up to 12). */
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
