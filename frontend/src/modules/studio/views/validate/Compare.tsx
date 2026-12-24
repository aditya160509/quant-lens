"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { Check, Play, Plus, Save, SlidersHorizontal, X } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { Setups, useAsk, useKept, useKeptLists, useWork } from "./ask";
import { f2, payloadOf, vmeta, type Row, type Test, type VMeta } from "./shared";
import { Questions, Reasons } from "./Verdict";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

type Saved = { id: string; name: string };
/** The other saved strategies. */
function useOthers(result: ViewProps["result"]): Saved[] {
  const id = vmeta(result).strategy?.id, q = useQuery({ queryKey: ["studio", "strategies"], queryFn: () => studio<Saved[] | { strategies: Saved[] }>("GET", "/strategies") });
  return (Array.isArray(q.data) ? q.data : q.data?.strategies ?? []).filter((s) => s.id !== id);
}

/** A menu of strategies to tick. */
function PickStrategies({ list, on, onChange, most }: { list: Saved[]; on: string[]; onChange: (ids: string[]) => void; most: number }) {
  return <Pop label="Strategies" text={on.length ? `${on.length} ${on.length === 1 ? "strategy" : "strategies"}` : "Strategies"} on={on.length > 0}>{list.length ? list.map((s) => { const at = on.includes(s.id); return <button key={s.id} type="button" role="menuitemcheckbox" aria-checked={at} disabled={!at && on.length >= most} onClick={() => onChange(at ? on.filter((x) => x !== s.id) : [...on, s.id])}>{at ? <Check size={13} /> : <span style={{ width: 13 }} />}{s.name}</button>; }) : <span className="bd-meta">No other saved strategy</span>}</Pop>;
}

type Rival = { name: string; sharpe: number; gap: number; low: number; high: number; better: number; same: boolean; years: number; of: number; together: number };
const TONES = ["var(--accent)", "var(--text-4)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s7)", "var(--s8)"];
/** The chance that this strategy beats each other one on the same names and days. */
export function Versus({ result }: ViewProps) {
  const list = useOthers(result), [o, set] = useKept<{ off: string[] }>("versus", { off: [] }), on = list.filter((s) => !o.off.includes(s.id)).slice(0, 8).map((s) => s.id);
  const q = useAsk<{ sharpe: number; rows: Rival[]; failed: { name: string; reason: string }[]; line: Row[]; needed: number }>("versus", result, { strategies: on }), r = q.data;
  if (!r) return q.error ? <p className="bd-find error" role="alert">{q.error.message}</p> : <span className="bd-meta">Working it out</span>;
  const edge = Math.max(0.2, ...r.rows.flatMap((x) => [Math.abs(x.low), Math.abs(x.high)])), at = (v: number) => `${50 + (v / edge) * 50}%`;
  const say = (x: Rival) => (x.same ? "The same trades" : x.better >= r.needed ? "Better" : 1 - x.better >= r.needed ? "Worse" : "Cannot tell");
  return (
    <div className="rs" aria-busy={q.isFetching || undefined}>
      {list.length ? <div className="rs-bar"><PickStrategies list={list} on={on} most={8} onChange={(ids) => set({ off: list.filter((s) => !ids.includes(s.id)).map((s) => s.id) })} /></div> : null}
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Against</th><th scope="col" className="ch-set">Verdict</th><th scope="col">Chance it is better</th><th scope="col" className="ch-set">Sharpe apart, nine in ten</th><th scope="col">Years ahead</th><th scope="col">Moves together</th></tr></thead>
        <tbody>{r.rows.map((x) => <tr key={x.name}><th scope="row">{x.name}</th><td className="ch-set" data-tone={say(x) === "Better" ? "up" : say(x) === "Worse" ? "down" : undefined}>{say(x)}</td><td className="num">{pct(x.better, 0)}</td><td className="ch-set tr-gap"><i style={{ left: at(x.low), right: `${100 - parseFloat(at(x.high))}%` }} /><u /><b style={{ left: at(x.gap) }} title={`${x.gap >= 0 ? "+" : "−"}${f2(Math.abs(x.gap))}, from ${f2(x.low)} to ${f2(x.high)}`} /></td><td>{x.years} of {x.of}</td><td>{f2(x.together)}</td></tr>)}
          {r.failed.map((x) => <tr key={x.name}><th scope="row">{x.name}</th><td colSpan={5} className="ch-set">{x.reason}</td></tr>)}</tbody></table></div>
      <TimeSeries data={r.line} height={230} refLines={[{ y: 1 }]} format={(v) => `${v.toFixed(2)}×`} series={["This strategy", ...r.rows.map((x) => x.name)].map((label, i) => ({ key: `s${i}`, label, color: TONES[i % 9], width: i ? 1.4 : 2.2 }))} />
    </div>
  );
}

type Round = { name: string; from: number; to: number; needs: string | string[]; tests: string[] };
type Went = { round: string; from: string; to: string; entered: number; left: number; fresh: number; asks: string[] };
type Candidate = { name: string; strategy: string | null; params: Record<string, number>; spec: Record<string, unknown>; fell_in: string | null; round: number; reason: string | null; last: { sharpe: number | null; skill: number; trades: number; max_drawdown: number } | null };
type RoundsAnswer = { rounds: Went[]; candidates: Candidate[]; tries: number; survived: number; by_luck: number | null };
const text = (needs: string | string[]) => (Array.isArray(needs) ? needs.join(", ") : needs);
/** Settings and strategies put through rounds, each on its own days with its own bars. */
export function Rounds({ result }: ViewProps) {
  const m = vmeta(result), lists = useKeptLists(), plans = lists.data?.rounds as unknown as { name: string; rounds: Round[] }[] | undefined, others = useOthers(result);
  const [o, set] = useKept<{ rounds: Round[] | null; settings: number; strategies: string[] }>("rounds", { rounds: null, settings: 16, strategies: [] }), work = useWork<RoundsAnswer>(`rounds:${m.run?.id}`), [all, setAll] = useState(false);
  const defs = useQuery({ queryKey: ["studio", "policy"], staleTime: 60_000, queryFn: () => studio<{ tests: { key: string; name: string }[] }>("GET", "/validation/policy") }).data?.tests.filter((t) => !["members", "together", "invariants"].includes(t.key)) ?? [];
  const rounds = o.rounds ?? plans?.[0]?.rounds ?? [], change = (i: number, c: Partial<Round>) => set({ rounds: rounds.map((r, j) => (j === i ? { ...r, ...c } : r)) }), known = o.strategies.filter((s) => others.some((x) => x.id === s)), r = work.result;
  const name = plans?.find((p) => JSON.stringify(p.rounds) === JSON.stringify(rounds))?.name, percent = (v: string) => Math.min(100, Math.max(0, Math.round(Number(v)) || 0));
  const save = async (c: Candidate) => { try { const { latest } = await studio<{ latest: number }>("PUT", `/strategies/${c.strategy}`, { spec: c.spec }); toast.success(`Saved as version ${latest}`); } catch (e) { toast.error((e as Error).message); } };
  if (!plans) return <span className="bd-meta">Loading</span>;
  return (
    <div className="rs">
      <Setups ready={plans.slice(0, 1).map((p) => p.name)} mine={plans.slice(1).map((p) => p.name)} on={name} onPick={(n) => set({ rounds: plans.find((p) => p.name === n)?.rounds ?? null })} onReset={null} keepLabel="Keep these rounds" onKeep={(n) => void lists.keep("rounds", { name: n, rounds: rounds.map((x) => ({ ...x, needs: text(x.needs) })) })} onForget={(n) => void lists.forget("rounds", n)} />
      <ol className="tr-rounds">{rounds.map((x, i) => { const went = r?.rounds[i], span = went && went.entered ? went.left / went.entered : null; return (
        <li key={i}>
          <div className="tr-round"><input className="input sm tr-title" aria-label={`Round ${i + 1}, name`} value={x.name} onChange={(e) => change(i, { name: e.target.value })} />
            <span className="tr-span"><input className="input sm num" type="number" min={0} max={100} aria-label="From, percent of the past" value={x.from} onChange={(e) => change(i, { from: percent(e.target.value) })} />to<input className="input sm num" type="number" min={0} max={100} aria-label="To, percent of the past" value={x.to} onChange={(e) => change(i, { to: percent(e.target.value) })} />%</span>
            <input className="input sm" aria-label="Needs" placeholder="sharpe > 0.5, trades >= 30" title={`Any of: ${lists.data?.statistics.join(", ")}`} spellCheck={false} value={text(x.needs)} onChange={(e) => change(i, { needs: e.target.value })} />
            <Pop label="Tests" end text={x.tests.length ? `${x.tests.length} ${x.tests.length === 1 ? "test" : "tests"}` : "Tests"} on={x.tests.length > 0}>{defs.map((t) => <button key={t.key} type="button" role="menuitemcheckbox" aria-checked={x.tests.includes(t.key)} onClick={() => change(i, { tests: x.tests.includes(t.key) ? x.tests.filter((k) => k !== t.key) : [...x.tests, t.key] })}>{x.tests.includes(t.key) ? <Check size={13} /> : <span style={{ width: 13 }} />}{t.name}</button>)}</Pop>
            <button type="button" className="icon-btn" aria-label={`Remove ${x.name}`} title="Remove" disabled={rounds.length < 2} onClick={() => set({ rounds: rounds.filter((_, j) => j !== i) })}><X size={13} /></button></div>
          <span className="tr-past" aria-hidden><i style={{ left: `${x.from}%`, right: `${100 - x.to}%` }} /></span>
          {span !== null && went ? <span className="tr-went"><i style={{ width: `${span * 100}%` }} /><b className="num">{went.left} of {went.entered}</b>{went.fresh < 0.5 ? <em title="An earlier round already chose on these days, so surviving here says less">{pct(went.fresh, 0)} new days</em> : null}</span> : null}</li>); })}</ol>
      <div className="rs-bar"><button type="button" className="btn sm ghost" disabled={rounds.length >= 8} onClick={() => set({ rounds: [...rounds, { name: `Round ${rounds.length + 1}`, from: 0, to: 100, needs: "sharpe > 0", tests: [] }] })}><Plus size={13} />Round</button>
        <label className="rs-field">Settings<input className="input sm num" type="number" min={0} max={60} value={o.settings} onChange={(e) => set({ settings: Math.min(60, Math.max(0, Math.round(Number(e.target.value)) || 0)) })} /></label><PickStrategies list={others} on={known} most={20} onChange={(strategies) => set({ strategies })} />
        {work.busy ? <button type="button" className="btn sm" onClick={work.stop}>Stop, {Math.round(work.progress)}%</button> : <button type="button" className="btn sm primary" onClick={() => work.start("/validation/rounds", { payload: payloadOf(result), rounds: rounds.map((x) => ({ ...x, needs: text(x.needs) })), settings: o.settings, strategies: known })}><Play size={12} />Run the rounds</button>}</div>
      {work.busy && work.note ? <span className="bd-meta" role="status">{work.note}</span> : work.error ? <p className="bd-find error" role="alert">{work.error}</p> : null}
      {r ? <><p className="ch-say" data-tone={r.survived ? "up" : undefined}>{r.survived ? `${r.survived} of ${r.tries} came through` : `None of ${r.tries} came through`}{r.by_luck !== null && r.by_luck >= 0.05 ? `, where luck alone would leave about ${r.by_luck < 10 ? r.by_luck.toFixed(1) : Math.round(r.by_luck)}` : ""}</p>
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Candidate</th><th scope="col" className="ch-set">Out in</th><th scope="col">Skill</th><th scope="col">Sharpe</th><th scope="col">Trades</th><th scope="col" className="ch-set">Why</th><th /></tr></thead>
          <tbody>{(all ? r.candidates : r.candidates.slice(0, 12)).map((c, i) => <tr key={c.name + i} data-on={!c.fell_in || undefined}><th scope="row">{c.name}</th><td className="ch-set" data-tone={c.fell_in ? undefined : "up"}>{c.fell_in ?? "Came through"}</td><td>{f2(c.last?.skill)}</td><td>{f2(c.last?.sharpe)}</td><td>{c.last?.trades ?? "–"}</td><td className="ch-set va-why" title={c.reason ?? undefined}>{c.reason}</td><td>{!c.fell_in && c.strategy && Object.keys(c.params).length ? <button type="button" className="icon-btn" aria-label={`Save ${c.name} to the strategy`} title="Save to strategy" onClick={() => void save(c)}><Save size={13} /></button> : null}</td></tr>)}</tbody></table></div>
        {!all && r.candidates.length > 12 ? <button type="button" className="btn sm ghost" style={{ justifySelf: "start" }} onClick={() => setAll(true)}>All {r.candidates.length}</button> : null}</> : null}
    </div>
  );
}

type SetAnswer = { grade: VMeta["grade"]; tiles: Test[]; members: { strategy: string; name: string; weight: number; sharpe: number; skill: number; without: number }[]; together: { when: string; correlation: number }[]; sharpe: number; skill: number; max_drawdown: number; return: number; line: Row[] };
const MIX: [string, string][] = [["equal", "Equal parts"], ["fixed", "My weights"], ["inverse_vol", "Calmer gets more"], ["risk_parity", "Equal risk"], ["hrp", "By family tree"], ["min_variance_shrunk", "Calmest mix"], ["max_diversification", "Most spread"], ["max_sharpe", "Best past Sharpe"]];
/** This strategy and others held as one, put through the same verdict. */
export function StrategySet({ result }: ViewProps) {
  const m = vmeta(result), sid = m.strategy?.id, others = useOthers(result), work = useWork<SetAnswer>(`set:${m.run?.id}`), r = work.result;
  const [o, set] = useKept<{ off: string[]; method: string; weights: Record<string, number> }>("set", { off: [], method: "equal", weights: {} }), on = others.filter((s) => !o.off.includes(s.id)).slice(0, 11);
  if (!sid || !others.length) return <Skipped reason={sid ? "no other saved strategy" : "save the strategy to hold it with others"} />;
  const members = [{ id: sid, name: m.strategy!.name }, ...on];
  return (
    <div className="rs">
      <div className="rs-bar"><PickStrategies list={others} on={on.map((s) => s.id)} most={11} onChange={(ids) => set({ off: others.filter((s) => !ids.includes(s.id)).map((s) => s.id) })} />
        <Pop label="Weights" icon={<SlidersHorizontal size={14} />} text={MIX.find(([k]) => k === o.method)?.[1] ?? o.method}>{MIX.map(([k, label]) => <button key={k} type="button" role="menuitemradio" aria-checked={o.method === k} onClick={() => set({ method: k })}>{label}</button>)}</Pop>
        {work.busy ? <button type="button" className="btn sm" onClick={work.stop}>Stop, {Math.round(work.progress)}%</button> : <button type="button" className="btn sm primary" disabled={members.length < 2} onClick={() => work.start("/validation/set", { payload: payloadOf(result), strategies: members.map((s) => s.id), method: o.method, weights: o.weights })}><Play size={12} />Grade them together</button>}</div>
      {o.method === "fixed" ? <div className="ch-tick">{members.map((s) => <label key={s.id} className="rs-field">{s.name}<input className="input sm num" type="number" min={0} step={0.1} value={o.weights[s.id] ?? 1} onChange={(e) => set({ weights: { ...o.weights, [s.id]: Math.max(0, Number(e.target.value) || 0) } })} /></label>)}</div> : null}
      {work.busy && work.note ? <span className="bd-meta" role="status">{work.note}</span> : work.error ? <p className="bd-find error" role="alert">{work.error}</p> : null}
      {r ? <><div className="va-head"><b className="va-grade" data-g={r.grade.grade}>{r.grade.grade}</b><p>{r.grade.reason.replace(/^./, (c) => c.toUpperCase())}</p></div><Reasons grade={r.grade} />
        <div className="ch-split"><TimeSeries data={r.line} height={240} refLines={[{ y: 1 }]} format={(v) => `${v.toFixed(2)}×`} series={[{ key: "set", label: "Together", color: "var(--text)", width: 1.6 }, { key: "market", label: "Market, same size", color: "var(--text-4)", width: 1.4 }, { key: "skill", label: "Skill", color: "var(--accent)", width: 2.2 }]} />
          <div className="rs"><table className="ch-rows"><thead><tr><th scope="col">Member</th><th scope="col">Weight</th><th scope="col">Skill</th><th scope="col">Set without it</th></tr></thead><tbody>{r.members.map((x) => <tr key={x.strategy}><th scope="row">{x.name}</th><td>{pct(x.weight, 0)}</td><td>{f2(x.skill)}</td><td data-tone={x.without > Math.max(r.skill, 0) + 0.005 ? "up" : undefined}>{f2(x.without)}</td></tr>)}</tbody><tfoot><tr><th scope="row">Together</th><td /><td>{f2(r.skill)}</td><td /></tr></tfoot></table>
            <table className="ch-rows"><thead><tr><th scope="col">Members move together</th><th scope="col">Correlation</th></tr></thead><tbody>{r.together.map((x) => <tr key={x.when}><th scope="row">{x.when}</th><td data-tone={x.correlation > 0.7 ? "down" : undefined}>{isNum(x.correlation) ? f2(x.correlation) : "–"}</td></tr>)}</tbody></table></div></div>
        <Questions grade={r.grade} tiles={r.tiles} /></> : null}
    </div>
  );
}
