"use client";

import { useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { DatePick } from "@/kit/DatePick";
import { Check, Play, Plus, Save, SlidersHorizontal, X } from "@/kit/icons";
import { Th, useSort } from "@/kit/useSort";
import { isNum, label, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { usePolicy, usePublish } from "./card";
import { Dial, Setups, useAsk, useKept, useKeptLists, useWork } from "./ask";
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

type Rival = { name: string; result: number; gap: number; low: number; high: number; better: number; same: boolean; years: number; of: number; together: number };
const TONES = ["var(--accent)", "var(--text-4)", "var(--s2)", "var(--s3)", "var(--s4)", "var(--s5)", "var(--s6)", "var(--s1)", "var(--c7)"];
const READS: [string, string][] = [["sharpe", "Sharpe"], ["skill", "Skill Sharpe"], ["return", "Return a year"], ["fall", "Worst fall"], ["calmar", "Return over worst fall"]];
const NO_RIVALS: Rival[] = [], NO_CANDIDATES: Candidate[] = [];
type VersusSet = { off: string[]; read: string; start: string; end: string; wrong: number };
/** The chance that this strategy beats each other one on the same names and days. */
export function Versus({ result, chart }: ViewProps) {
  const list = useOthers(result), [o, set] = useKept<VersusSet>("versus", { off: [], read: "sharpe", start: "", end: "", wrong: 0.05 }), on = list.filter((s) => !o.off.includes(s.id)).slice(0, 12).map((s) => s.id), [first, last] = vmeta(result).period;
  const q = useAsk<{ result: number; rows: Rival[]; failed: { name: string; reason: string }[]; line: Row[]; needed: number }>("versus", result, { strategies: on, read: o.read, start: o.start || null, end: o.end || null, wrong: o.wrong }), r = q.data, share = o.read === "return" || o.read === "fall", show = (v: number) => (share ? pct(v, 1) : f2(v));
  const [rivals, sort] = useSort(r?.rows ?? NO_RIVALS, { name: (x) => x.name, better: (x) => x.better, result: (x) => x.result, gap: (x) => x.gap, years: (x) => x.years, together: (x) => x.together });
  const names = useMemo(() => (r ? ["This strategy", ...r.rows.map((x) => x.name)] : []), [r]);
  usePublish(result, useMemo(() => (r ? { versus: r.rows, versus_lines: r.line.map((x) => ({ date: x.date, ...Object.fromEntries(names.map((n, i) => [n, x[`s${i}`]])) })) } : null), [r, names]));
  const bar = <div className="rs-bar">{list.length ? <PickStrategies list={list} on={on} most={12} onChange={(ids) => set({ off: list.filter((s) => !ids.includes(s.id)).map((s) => s.id) })} /> : null}
    <select className="input sm" aria-label="Compare by" value={o.read} onChange={(e) => set({ read: e.target.value })}>{READS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
    <Pop panel label="Dates and certainty" icon={<SlidersHorizontal size={14} />} bare on={Boolean(o.start || o.end || o.wrong !== 0.05)}><div className="vs-set"><label className="tr-pick">From<DatePick sm label="From" empty="Start" min={first} max={last} value={o.start} onChange={(start) => set({ start })} /></label><label className="tr-pick">To<DatePick sm label="To" empty="End" min={first} max={last} value={o.end} onChange={(end) => set({ end })} /></label><Dial label="Wrong this often" value={o.wrong} min={0.5} max={30} step={0.5} times={100} unit="%" onChange={(wrong) => set({ wrong })} /><div className="vs-foot"><span /><button type="button" className="btn sm ghost" onClick={() => set({ start: "", end: "", wrong: 0.05 })}>Reset</button></div></div></Pop></div>;
  if (!r) return <div className="rs">{bar}{q.error ? <p className="bd-find error" role="alert">{q.error.message}</p> : <span className="bd-meta">Working it out</span>}</div>;
  const edge = Math.max(share ? 0.02 : 0.2, ...r.rows.flatMap((x) => [Math.abs(x.low), Math.abs(x.high)])), at = (v: number) => `${50 + (v / edge) * 50}%`;
  const say = (x: Rival) => (x.same ? "The same trades" : x.better >= r.needed ? "Better" : 1 - x.better >= r.needed ? "Worse" : "Cannot tell");
  return (
    <div className="rs" aria-busy={q.isFetching || undefined}>{bar}{q.error ? <p className="bd-find error" role="alert">{q.error.message}</p> : null}
      {chart ?? <><div className="rs-scroll"><table className="ch-rows"><thead><tr><Th s={sort} k="name">Against</Th><th scope="col" className="ch-set">This strategy is</th><Th s={sort} k="better">Sure</Th><Th s={sort} k="result">{READS.find(([k]) => k === o.read)?.[1]}</Th><Th s={sort} k="gap" className="ch-set">Apart, nine in ten</Th><Th s={sort} k="years">Years ahead</Th><Th s={sort} k="together">Moves together</Th></tr></thead>
        <tbody>{rivals.map((x) => <tr key={x.name}><th scope="row">{x.name}</th><td className="ch-set" data-tone={say(x) === "Better" ? "up" : say(x) === "Worse" ? "down" : undefined}>{say(x)}</td><td className="num">{pct(Math.max(x.better, 1 - x.better), 0)}</td><td>{show(x.result)}</td><td className="ch-set tr-gap"><i style={{ left: at(x.low), right: `${100 - parseFloat(at(x.high))}%` }} /><u /><b style={{ left: at(x.gap) }} title={`${x.gap >= 0 ? "+" : "−"}${show(Math.abs(x.gap))}, from ${show(x.low)} to ${show(x.high)}`} /></td><td>{x.years} of {x.of}</td><td>{f2(x.together)}</td></tr>)}
          <tr data-on><th scope="row">This strategy</th><td className="ch-set" /><td /><td>{show(r.result)}</td><td colSpan={3} /></tr>
          {r.failed.map((x) => <tr key={x.name}><th scope="row">{x.name}</th><td colSpan={6} className="ch-set">{x.reason}</td></tr>)}</tbody></table></div>
      <TimeSeries data={r.line} log height={260} refLines={[{ y: 1, dash: false, color: "var(--line-3)" }]} format={(v) => `${v < 10 ? v.toFixed(2) : v.toFixed(1)}×`} series={names.map((label, i) => ({ key: `s${i}`, label, color: TONES[i % TONES.length], width: i ? 1.4 : 2.4 }))} /></>}
    </div>
  );
}

type Round = { name: string; from: number; to: number; needs: string | string[]; tests: string[] };
type Went = { round: string; from: string; to: string; entered: number; left: number; fresh: number; asks: string[] };
type Candidate = { name: string; strategy: string | null; params: Record<string, number>; spec: Record<string, unknown>; fell_in: string | null; round: number; reason: string | null; last: { sharpe: number | null; skill: number; trades: number; max_drawdown: number } | null };
type RoundsAnswer = { rounds: Went[]; candidates: Candidate[]; tries: number; survived: number; by_luck: number | null };
const text = (needs: string | string[]) => (Array.isArray(needs) ? needs.join(", ") : needs);
const SIGNS: [string, string][] = [[">", "over"], [">=", "at least"], ["<", "under"], ["<=", "at most"]];
/** The rules of a round: picked from lists, or typed as a formula. */
function Needs({ value, known, name, onChange }: { value: string; known: string[]; name: string; onChange: (v: string) => void }) {
  const [typing, setTyping] = useState(false), [stat, setStat] = useState("sharpe"), [sign, setSign] = useState(">"), [at, setAt] = useState(""), rules = value.split(",").map((x) => x.trim()).filter(Boolean);
  const plain = (x: string) => { const m = /^(\w+)\s*(>=|<=|>|<)\s*(-?[\d.]+)$/.exec(x); return m && known.includes(m[1]) ? `${label(m[1])} ${SIGNS.find(([s]) => s === m[2])![1]} ${m[3]}` : x; };
  if (typing) return <input className="input sm" autoFocus aria-label={`${name}, rules`} placeholder="sharpe > 0.5, trades >= 30" title={`Any of: ${known.join(", ")}`} spellCheck={false} value={value} onChange={(e) => onChange(e.target.value)} onBlur={() => setTyping(false)} onKeyDown={(e) => { if (e.key === "Enter" || e.key === "Escape") setTyping(false); }} />;
  return (
    <div className="tr-needs">{rules.map((x) => <span key={x} className="tr-chip"><button type="button" title="Type the rules" onClick={() => setTyping(true)}>{plain(x)}</button><button type="button" aria-label={`Remove ${plain(x)}`} onClick={() => onChange(rules.filter((r) => r !== x).join(", "))}><X size={11} /></button></span>)}
      <Pop panel label={`Add a rule to ${name}`} text={rules.length ? undefined : "Rule"} icon={<Plus size={13} />} bare><form className="vs-set" onSubmit={(e) => { e.preventDefault(); if (at.trim() && Number.isFinite(Number(at))) { onChange([...rules, `${stat} ${sign} ${Number(at)}`].join(", ")); setAt(""); e.currentTarget.closest("details")!.open = false; } }}><select className="input sm" aria-label="Statistic" value={stat} onChange={(e) => setStat(e.target.value)}>{known.map((k) => <option key={k} value={k}>{label(k)}</option>)}</select><select className="input sm" aria-label="Sign" value={sign} onChange={(e) => setSign(e.target.value)}>{SIGNS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select><input className="input sm num" inputMode="decimal" aria-label="Value" placeholder="0.5" value={at} onChange={(e) => setAt(e.target.value)} /><div className="vs-foot"><button type="button" className="btn sm ghost" onClick={(e) => { e.currentTarget.closest("details")!.open = false; setTyping(true); }}>Type it</button><button className="btn sm">Add</button></div></form></Pop></div>
  );
}

/** Settings and strategies put through rounds, each on its own days with its own bars. */
export function Rounds({ result, chart }: ViewProps) {
  const m = vmeta(result), lists = useKeptLists(), plans = lists.data?.rounds as unknown as { name: string; rounds: Round[] }[] | undefined, others = useOthers(result);
  const [o, set] = useKept<{ rounds: Round[] | null; settings: number; strategies: string[] }>("rounds", { rounds: null, settings: 16, strategies: [] }), work = useWork<RoundsAnswer>(`rounds:${m.run?.id}`), [all, setAll] = useState(false);
  const defs = usePolicy().data?.tests.filter((t) => !["members", "together", "invariants", "survivors"].includes(t.key)) ?? [];
  const rounds = o.rounds ?? plans?.[0]?.rounds ?? [], change = (i: number, c: Partial<Round>) => set({ rounds: rounds.map((r, j) => (j === i ? { ...r, ...c } : r)) }), known = o.strategies.filter((s) => others.some((x) => x.id === s)), r = work.result;
  usePublish(result, useMemo(() => (r ? { rounds: r.candidates.map((c) => ({ name: c.name, out: c.fell_in ?? "Came through", round: c.round, skill: c.last?.skill ?? null, sharpe: c.last?.sharpe ?? null, trades: c.last?.trades ?? null, max_drawdown: c.last?.max_drawdown ?? null, reason: c.reason, ...c.params })), rounds_left: r.rounds.map((x) => ({ round: x.round, entered: x.entered, left: x.left })) } : null), [r]));
  const [field, sort] = useSort(r?.candidates ?? NO_CANDIDATES, { name: (c) => c.name, round: (c) => c.round, skill: (c) => c.last?.skill, sharpe: (c) => c.last?.sharpe, trades: (c) => c.last?.trades });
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
            <Needs name={x.name} value={text(x.needs)} known={lists.data?.statistics ?? []} onChange={(needs) => change(i, { needs })} />
            <Pop label="Tests" end text={x.tests.length ? `${x.tests.length} ${x.tests.length === 1 ? "test" : "tests"}` : "Tests"} on={x.tests.length > 0}>{defs.map((t) => <button key={t.key} type="button" role="menuitemcheckbox" aria-checked={x.tests.includes(t.key)} onClick={() => change(i, { tests: x.tests.includes(t.key) ? x.tests.filter((k) => k !== t.key) : [...x.tests, t.key] })}>{x.tests.includes(t.key) ? <Check size={13} /> : <span style={{ width: 13 }} />}{t.name}</button>)}</Pop>
            <button type="button" className="icon-btn" aria-label={`Remove ${x.name}`} title="Remove" disabled={rounds.length < 2} onClick={() => set({ rounds: rounds.filter((_, j) => j !== i) })}><X size={13} /></button></div>
          <span className="tr-past" aria-hidden><i style={{ left: `${x.from}%`, right: `${100 - x.to}%` }} /></span>
          {span !== null && went ? <span className="tr-went"><i style={{ width: `${span * 100}%` }} /><b className="num">{went.left} of {went.entered}</b>{went.fresh < 0.5 ? <em title="An earlier round already chose on these days, so surviving here says less">{pct(went.fresh, 0)} new days</em> : null}</span> : null}</li>); })}</ol>
      <div className="rs-bar"><button type="button" className="btn sm ghost" disabled={rounds.length >= 8} onClick={() => set({ rounds: [...rounds, { name: `Round ${rounds.length + 1}`, from: 0, to: 100, needs: "sharpe > 0", tests: [] }] })}><Plus size={13} />Round</button>
        <label className="rs-field">Settings<input className="input sm num" type="number" min={0} max={300} value={o.settings} onChange={(e) => set({ settings: Math.min(300, Math.max(0, Math.round(Number(e.target.value)) || 0)) })} /></label><PickStrategies list={others} on={known} most={60} onChange={(strategies) => set({ strategies })} />
        {work.busy ? <button type="button" className="btn sm" onClick={work.stop}>Stop, {Math.round(work.progress)}%</button> : <button type="button" className="btn sm primary" onClick={() => work.start("/validation/rounds", { payload: payloadOf(result), rounds: rounds.map((x) => ({ ...x, needs: text(x.needs) })), settings: o.settings, strategies: known })}><Play size={12} />Run the rounds</button>}</div>
      {work.busy && work.note ? <span className="bd-meta" role="status">{work.note}</span> : work.error ? <p className="bd-find error" role="alert">{work.error}</p> : null}
      {chart ?? (r ? <><p className="ch-say" data-tone={r.survived ? "up" : undefined}>{r.survived ? `${r.survived} of ${r.tries} came through` : `None of ${r.tries} came through`}{r.by_luck !== null && r.by_luck >= 0.05 ? `, where luck alone would leave about ${r.by_luck < 10 ? r.by_luck.toFixed(1) : Math.round(r.by_luck)}` : ""}</p>
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><Th s={sort} k="name">Candidate</Th><Th s={sort} k="round" className="ch-set">Out in</Th><Th s={sort} k="skill">Skill</Th><Th s={sort} k="sharpe">Sharpe</Th><Th s={sort} k="trades">Trades</Th><th scope="col" className="ch-set">Why</th><th /></tr></thead>
          <tbody>{(all ? field : field.slice(0, 12)).map((c, i) => <tr key={c.name + i} data-on={!c.fell_in || undefined}><th scope="row">{c.name}</th><td className="ch-set" data-tone={c.fell_in ? undefined : "up"}>{c.fell_in ?? "Came through"}</td><td>{f2(c.last?.skill)}</td><td>{f2(c.last?.sharpe)}</td><td>{c.last?.trades ?? "–"}</td><td className="ch-set va-why">{c.reason}</td><td>{!c.fell_in && c.strategy && Object.keys(c.params).length ? <button type="button" className="icon-btn" aria-label={`Save ${c.name} to the strategy`} title="Save to strategy" onClick={() => void save(c)}><Save size={13} /></button> : null}</td></tr>)}</tbody></table></div>
        {!all && r.candidates.length > 12 ? <button type="button" className="btn sm ghost" style={{ justifySelf: "start" }} onClick={() => setAll(true)}>All {r.candidates.length}</button> : null}</> : null)}
    </div>
  );
}

type SetAnswer = { grade: VMeta["grade"]; tiles: Test[]; members: { strategy: string; name: string; weight: number; sharpe: number; skill: number; without: number }[]; together: { when: string; correlation: number }[]; sharpe: number; skill: number; max_drawdown: number; return: number; line: Row[]; risk_cut: [number, number] };
const MIX: [string, string][] = [["equal", "Equal parts"], ["fixed", "My weights"], ["inverse_vol", "Calmer gets more"], ["risk_parity", "Equal risk"], ["hrp", "By family tree"], ["min_variance_shrunk", "Calmest mix"], ["max_diversification", "Most spread"], ["max_sharpe", "Best past Sharpe"]];
/** This strategy and others held as one, put through the same verdict. */
export function StrategySet({ result, chart }: ViewProps) {
  const m = vmeta(result), sid = m.strategy?.id, others = useOthers(result), work = useWork<SetAnswer>(`set:${m.run?.id}`), r = work.result;
  const [o, set] = useKept<{ off: string[]; method: string; weights: Record<string, number>; max_weight: number; leverage: number; every: number; lookback: number }>("set", { off: [], method: "equal", weights: {}, max_weight: 1, leverage: 1, every: 63, lookback: 252 }), on = others.filter((s) => !o.off.includes(s.id)).slice(0, 11), limited = o.max_weight < 1 || o.leverage !== 1 || o.every !== 63 || o.lookback !== 252;
  usePublish(result, useMemo(() => (r ? { set: r.line, set_members: r.members, set_together: r.together, set_tests: r.tiles as unknown as Row[] } : null), [r]));
  if (!sid || !others.length) return <Skipped reason={sid ? "no other saved strategy" : "save the strategy to hold it with others"} />;
  const members = [{ id: sid, name: m.strategy!.name }, ...on];
  return (
    <div className="rs">
      <div className="rs-bar"><PickStrategies list={others} on={on.map((s) => s.id)} most={11} onChange={(ids) => set({ off: others.filter((s) => !ids.includes(s.id)).map((s) => s.id) })} />
        <Pop label="Weights" icon={<SlidersHorizontal size={14} />} text={MIX.find(([k]) => k === o.method)?.[1] ?? o.method}>{MIX.map(([k, name]) => <button key={k} type="button" role="menuitemradio" aria-checked={o.method === k} onClick={() => set({ method: k })}>{name}</button>)}</Pop>
        <Pop panel label="Limits" icon={<SlidersHorizontal size={14} />} bare on={limited}><div className="vs-set"><Dial label="Most in one member" value={Math.max(o.max_weight, 1 / members.length)} min={Math.ceil(100 / members.length)} max={100} step={1} times={100} unit="%" onChange={(max_weight) => set({ max_weight })} /><Dial label="Leverage" value={o.leverage} min={0.1} max={5} step={0.1} unit="×" onChange={(leverage) => set({ leverage })} /><Dial label="New weights every" value={o.every} min={5} max={504} step={1} unit="days" onChange={(v) => set({ every: Math.round(v) })} /><Dial label="Chosen from the last" value={o.lookback} min={60} max={1260} step={10} unit="days" onChange={(v) => set({ lookback: Math.round(v) })} /><div className="vs-foot"><span /><button type="button" className="btn sm ghost" onClick={() => set({ max_weight: 1, leverage: 1, every: 63, lookback: 252 })}>Reset</button></div></div></Pop>
        {work.busy ? <button type="button" className="btn sm" onClick={work.stop}>Stop, {Math.round(work.progress)}%</button> : <button type="button" className="btn sm primary" disabled={members.length < 2} onClick={() => work.start("/validation/set", { payload: payloadOf(result), strategies: members.map((s) => s.id), method: o.method, weights: o.weights, limits: { max_weight: Math.max(o.max_weight, 1 / members.length), leverage: o.leverage, every: o.every, lookback: o.lookback } })}><Play size={12} />Grade the set</button>}</div>
      {o.method === "fixed" ? <div className="ch-tick">{members.map((s) => <label key={s.id} className="rs-field">{s.name}<input className="input sm num" type="number" min={0} step={0.1} value={o.weights[s.id] ?? 1} onChange={(e) => set({ weights: { ...o.weights, [s.id]: Math.max(0, Number(e.target.value) || 0) } })} /></label>)}</div> : null}
      {work.busy && work.note ? <span className="bd-meta" role="status">{work.note}</span> : work.error ? <p className="bd-find error" role="alert">{work.error}</p> : null}
      {chart ?? (r ? <><div className="va-head"><b className="va-grade" data-g={r.grade.grade}>{r.grade.grade}</b><p>{r.grade.reason.replace(/^./, (c) => c.toUpperCase())}</p></div><Reasons grade={r.grade} />
        <div className="ch-split"><TimeSeries data={r.line} height={240} refLines={[{ y: 1, dash: false, color: "var(--line-3)" }]} format={(v) => `${v.toFixed(2)}×`} series={[{ key: "skill", label: "Skill", color: "var(--accent)", width: 2.2 }, { key: "set", label: "Together", color: "var(--text)", width: 1.6 }, { key: "market", label: "Market, same size", color: "var(--text-4)", width: 1.4 }]} />
          <div className="rs"><table className="ch-rows"><thead><tr><th scope="col">Member</th><th scope="col">Weight</th><th scope="col">Skill</th><th scope="col">Set without it</th></tr></thead><tbody>{r.members.map((x) => <tr key={x.strategy}><th scope="row">{x.name}</th><td>{pct(x.weight, 0)}</td><td>{f2(x.skill)}</td><td data-tone={x.without > Math.max(r.skill, 0) + 0.005 ? "up" : undefined}>{f2(x.without)}</td></tr>)}</tbody><tfoot><tr><th scope="row">Together</th><td /><td>{f2(r.skill)}</td><td /></tr></tfoot></table>
            {r.risk_cut ? <p className="va-say">Holding them at once cuts risk by {pct(r.risk_cut[0], 0)}, and by {pct(r.risk_cut[1], 0)} on the worst days</p> : null}<table className="ch-rows"><thead><tr><th scope="col">Members move together</th><th scope="col">Correlation</th></tr></thead><tbody>{r.together.map((x) => <tr key={x.when}><th scope="row">{x.when}</th><td data-tone={x.correlation > 0.7 ? "down" : undefined}>{isNum(x.correlation) ? f2(x.correlation) : "–"}</td></tr>)}</tbody></table></div></div>
        <Questions grade={r.grade} tiles={r.tiles} /></> : null)}
    </div>
  );
}
