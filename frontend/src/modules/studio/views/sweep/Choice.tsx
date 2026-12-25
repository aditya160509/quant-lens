"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { Bars } from "@/charts/Bars";
import { TimeSeries } from "@/charts/TimeSeries";
import { Check, Lock, Play, Save, X } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { backtest, metaOf, paramText, save, SWEEP_SPACE, type Space } from "./shared";
import "../run/run.css";
import "./choice.css";

type Set1 = Record<string, number>;
type Stat = { sharpe: number | null; cagr: number | null; max_drawdown: number | null; t?: number | null };
type Pick = Stat & { key: string; way: string; setting: Set1 | null; settings: Set1[] | null; note: number | null; unseen_sharpe: number | null; unseen_cagr: number | null; unseen_max_drawdown: number | null };
type Slot = Stat & { key: string; every: number; past: number; changes: number };
type Step = { key: string; from: string; to: string; searched_sharpe: number | null; unseen_sharpe: number | null } & Record<string, number | string | null>;
type Study = {
  status: string; reason?: string; rule: string; rule_label: string; from: string; verdict: { state: "paid" | "same" | "lost"; t: number; text: string };
  ways: (Stat & { way: string; key: string; kind: string })[]; lines: Record<string, number | string>[]; picks: Pick[];
  expect: { searched: number; drop: number | null; sharpe: number | null; low: number | null; high: number | null };
  spread: { stat: string; p5: number; p25: number; p50: number; p75: number; p95: number; chosen: number; above: number }[];
  profile: { key: string; check: string; value: number; bar: number; over: boolean; unit: "pct" | "num" }[];
  groups: { setting: Set1; size: number; alike: number; sharpe: number; unseen_sharpe: number | null }[]; worth: { parameter: string; at: number; gain: number; searched: number; frozen: number }[];
  schedule: Slot[]; schedule_dates: string[]; schedule_curves: Record<string, number[]>; steps: Step[]; advice: { every: number; past: number; key: string; sharpe: number; clear: boolean }; every: Record<string, string>; past: Record<string, string>;
  fade: { months: string; gain: number; share: number; tries: number }[]; today: { setting: Set1; count: number; due: string | null; as_of: string }; years: number[];
};
const studyOf = (r: FeatureResult) => (metaOf(r) as unknown as { choice?: Study }).choice;
/** Older runs were made before these figures existed. */
const missing = (s: Study | undefined) => <Skipped reason={s?.reason ?? "run the sweep again to get this"} />;

const f2 = (v: number | null | undefined) => (isNum(v) ? v.toFixed(2) : "–"), p1 = (v: number | null | undefined) => (isNum(v) ? pct(v, 1) : "–");
const text = (p: Set1) => paramText(p);
const STAT: Record<string, [string, (v: number | null | undefined) => string]> = { sharpe: ["Sharpe", f2], cagr: ["CAGR", p1], max_drawdown: ["Max drawdown", p1], profit_factor: ["Profit factor", f2], trades: ["Trades", (v) => (isNum(v) ? Math.round(v).toLocaleString() : "–")], t: ["t", f2] };

/** Backtest a setting, or keep it as a new version. */
export function Use({ result, setting }: { result: FeatureResult; setting: Set1 }) {
  const router = useRouter(), [busy, setBusy] = useState(false);
  return <span className="ch-use">
    <button type="button" className="icon-btn" disabled={busy} aria-label={`Backtest ${text(setting)}`} title="Backtest" onClick={() => { setBusy(true); void backtest(result, setting).then((h) => router.push(h), (e: Error) => { setBusy(false); toast.error(e.message); }); }}><Play size={13} /></button>
    {metaOf(result).strategy?.id ? <button type="button" className="icon-btn" aria-label={`Save ${text(setting)} to the strategy`} title="Save to strategy" onClick={() => void save(result, setting)}><Save size={13} /></button> : null}
  </span>;
}

const TONE = { paid: "up", same: undefined, lost: "down" } as const;
const LINE: Record<string, [string, string, number]> = { tuned: ["Re-chosen every year", "var(--accent)", 2.25], present: ["Left alone", "var(--text)", 1.75], typical: ["A setting at random", "var(--text-4)", 1.25], hold: ["Buy and hold", "var(--c3)", 1.25] };
/** Whether choosing a setting was worth it: each rule re-chosen every year on the past, against leaving the strategy alone. */
export function TuningWorth({ result }: ViewProps) {
  const s = studyOf(result);
  if (s?.status !== "ok") return missing(s);
  const best = Math.max(...s.ways.map((w) => w.sharpe ?? -Infinity));
  return (
    <div className="rs">
      <p className="ch-say" data-tone={TONE[s.verdict.state]} title={`t ${s.verdict.t.toFixed(2)} at equal risk. It takes 1.65 to count. The setting left alone may itself have been picked with hindsight.`}>{s.verdict.text}</p>
      <div className="ch-split">
        <TimeSeries data={s.lines} height={230} refLines={[{ y: 1 }]} format={(v) => `${v.toFixed(2)}×`} series={Object.entries(LINE).filter(([k]) => k in s.lines[0]).map(([key, [label, color, width]]) => ({ key, label: key === "tuned" ? `${s.rule_label}, every year` : label, color, width }))} />
        <table className="ch-rows"><thead><tr><th scope="col">Way</th><th scope="col">Sharpe</th><th scope="col">CAGR</th><th scope="col">Worst fall</th></tr></thead>
          <tbody>{s.ways.map((w) => <tr key={w.key} data-on={w.key === s.rule || undefined}><th scope="row">{w.way}</th><td data-best={w.sharpe === best || undefined}>{f2(w.sharpe)}</td><td>{p1(w.cagr)}</td><td>{p1(w.max_drawdown)}</td></tr>)}</tbody></table>
      </div>
    </div>
  );
}

/** Several settings held in equal parts, saved as a strategy of its own with a book over it. */
function SaveGroup({ result, settings }: { result: ViewProps["result"]; settings: Set1[] }) {
  const [busy, setBusy] = useState(false), id = metaOf(result).strategy?.id, router = useRouter();
  if (!id) return null;
  const go = () => { setBusy(true); void studio<{ strategy_id: string; book: { id: string; name: string } }>("POST", "/optimise/group", { strategy_id: id, settings }).then((g) => toast.success((t) => <span>Saved as {g.book.name} <button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); router.push(`/portfolio?p=b${g.book.id}`); }}>Open in Portfolio</button></span>), (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  return <span className="ch-use"><button type="button" className="icon-btn" disabled={busy} title="Save as one strategy" aria-label="Save the group as one strategy" onClick={go}><Save size={13} /></button></span>;
}

/** One setting per rule for picking, scored where the search looked and where it did not. */
export function WaysToPick({ result }: ViewProps) {
  const s = studyOf(result);
  if (s?.status !== "ok") return missing(s);
  const grades = Object.fromEntries((metaOf(result) as unknown as { grades?: { key: string; grade: string; reason: string }[] }).grades?.map((g) => [g.key, g]) ?? []), graded = Object.keys(grades).length > 0;
  const chain = (metaOf(result) as unknown as { chain?: { step: string; ok: boolean; note: string }[] }).chain;
  const unseen = s.picks.some((p) => isNum(p.unseen_sharpe)), hi = Math.max(0.01, ...s.picks.flatMap((p) => [p.sharpe ?? 0, p.unseen_sharpe ?? 0]));
  return (
    <div className="rs-scroll"><table className="ch-rows ch-picks">
      <thead><tr><th scope="col">Pick</th><th scope="col" className="ch-set">Setting</th><th scope="col">Sharpe</th>{unseen ? <th scope="col">Unseen</th> : null}<th scope="col" aria-label="Searched and unseen Sharpe" /><th scope="col">{unseen ? "Unseen CAGR" : "CAGR"}</th><th scope="col">{unseen ? "Unseen worst fall" : "Worst fall"}</th>{graded ? <th scope="col">Grade</th> : null}<th scope="col" aria-label="Use it" /></tr></thead>
      <tbody>{s.picks.map((p) => <tr key={p.key}>
        <th scope="row">{p.way}</th><td className="ch-set" title={p.settings?.map(text).join("\n")}>{p.setting ? text(p.setting) : `${p.note} settings`}</td><td>{f2(p.sharpe)}</td>
        {unseen ? <td data-tone={isNum(p.unseen_sharpe) && p.unseen_sharpe < 0 ? "down" : undefined}>{f2(p.unseen_sharpe)}</td> : null}
        <td className="ch-pair"><i style={{ width: `${(Math.max(0, p.sharpe ?? 0) / hi) * 100}%` }} />{unseen ? <i style={{ width: `${(Math.max(0, p.unseen_sharpe ?? 0) / hi) * 100}%` }} /> : null}</td>
        <td>{p1(unseen ? p.unseen_cagr : p.cagr)}</td><td>{p1(unseen ? p.unseen_max_drawdown : p.max_drawdown)}</td>{graded ? <td title={grades[p.key]?.reason}>{grades[p.key]?.grade ?? ""}</td> : null}<td>{p.setting ? <Use result={result} setting={p.setting} /> : p.settings?.length ? <SaveGroup result={result} settings={p.settings} /> : null}</td>
      </tr>)}</tbody>
    </table>
      {chain?.length ? <ol className="ch-chain">{chain.map((c) => <li key={c.step} data-tone={c.ok ? "up" : "down"}>{c.ok ? <Check size={14} aria-label="Passed" /> : <X size={14} aria-label="Stopped here" />}<b>{c.step}</b><span>{c.note}</span></li>)}</ol> : null}</div>
  );
}

/** The Sharpe to expect once selection is paid for, and where the chosen setting sits among everything tried. */
export function HonestExpectation({ result }: ViewProps) {
  const s = studyOf(result);
  if (s?.status !== "ok") return missing(s);
  const e = s.expect, lo = Math.min(0, e.low ?? 0) - 0.1, hi = Math.max(e.high ?? 0, e.searched, 0.5) + 0.1, at = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <div className="rs">
      {isNum(e.sharpe) && isNum(e.low) && isNum(e.high) ? <div className="ch-expect">
        <div><b className="num" data-tone={e.low > 0 ? "up" : undefined}>{e.sharpe.toFixed(2)}</b><span className="num" title="90% range from the length and shape of the record">{e.low.toFixed(2)} to {e.high.toFixed(2)}</span></div>
        <div className="ch-range" role="img" aria-label={`Expected Sharpe ${e.sharpe.toFixed(2)}, range ${e.low.toFixed(2)} to ${e.high.toFixed(2)}, ${e.searched.toFixed(2)} in the search`}>
          <i style={{ left: at(e.low), width: `calc(${at(e.high)} - ${at(e.low)})` }} /><b style={{ left: at(e.sharpe) }} /><u style={{ left: at(0) }}><span>0</span></u><u data-searched style={{ left: at(e.searched) }}><span>Searched {e.searched.toFixed(2)}</span></u>
        </div>
      </div> : null}
      <table className="ch-rows ch-spread"><thead><tr><th scope="col">All settings</th><th scope="col">Middle</th><th scope="col" aria-label="Spread" /><th scope="col">Chosen</th><th scope="col">Higher than</th></tr></thead>
        <tbody>{s.spread.map((r) => { const [label, f] = STAT[r.stat], a = Math.min(r.p5, r.chosen), b = Math.max(r.p95, r.chosen), x = (v: number) => (b > a ? ((v - a) / (b - a)) * 100 : 50); return (
          <tr key={r.stat}><th scope="row">{label}</th><td>{f(r.p50)}</td><td className="ch-strip"><i style={{ left: `${x(r.p5)}%`, right: `${100 - x(r.p95)}%` }} /><i data-half style={{ left: `${x(r.p25)}%`, right: `${100 - x(r.p75)}%` }} /><u style={{ left: `${x(r.p50)}%` }} /><b style={{ left: `${x(r.chosen)}%` }} /></td><td>{f(r.chosen)}</td><td>{pct(r.above, 0)}</td></tr>); })}</tbody></table>
    </div>
  );
}

const BARS = "studio:sweep-bars";
/** The search as a whole: checks with bars the user can move. */
export function SearchProfile({ result }: ViewProps) {
  const s = studyOf(result);
  const [bars, setBars] = useState<Record<string, number>>(() => { try { return JSON.parse(localStorage.getItem(BARS) ?? "{}"); } catch { return {}; } });
  if (s?.status !== "ok") return missing(s);
  const keep = (key: string, v: number | null) => { const next = { ...bars }; if (v === null || !Number.isFinite(v)) delete next[key]; else next[key] = v; setBars(next); try { localStorage.setItem(BARS, JSON.stringify(next)); } catch { /* storage blocked */ } };
  return (
    <table className="ch-rows ch-checks"><thead><tr><th scope="col">Check</th><th scope="col">Value</th><th scope="col">Bar</th><th scope="col" aria-label="Result" /></tr></thead>
      <tbody>{s.profile.map((r) => { const bar = bars[r.key] ?? r.bar, k = r.unit === "pct" ? 100 : 1, ok = r.over ? r.value >= bar : r.value <= bar; return (
        <tr key={r.key}><th scope="row">{r.check}</th><td>{r.unit === "pct" ? pct(r.value, 0) : r.value.toFixed(2)}</td>
          <td><label>{r.over ? "at least" : "at most"}<input className="input sm num" type="number" step={r.unit === "pct" ? 5 : 0.1} aria-label={`Bar for ${r.check.toLowerCase()}`} value={Number((bar * k).toFixed(2))} onChange={(e) => keep(r.key, e.target.value === "" ? null : Number(e.target.value) / k)} /><span>{r.unit === "pct" ? "%" : ""}</span></label></td>
          <td data-tone={ok ? "up" : "down"}>{ok ? <Check size={14} aria-label="Pass" /> : <X size={14} aria-label="Fail" />}</td></tr>); })}</tbody></table>
  );
}

/** Settings that trade alike, one from each group. */
export function DifferentSettings({ result }: ViewProps) {
  const s = studyOf(result);
  if (s?.status !== "ok") return missing(s);
  if (!s.groups.length) return <Skipped reason="no three settings made money" />;
  if (s.groups.length === 1) return <p className="ch-say">Every good setting trades alike</p>;
  return (
    <div className="rs-scroll"><table className="ch-rows ch-picks"><thead><tr><th scope="col">Setting</th><th scope="col">Alike</th><th scope="col">Match with the first</th><th scope="col">Sharpe</th>{isNum(s.groups[0].unseen_sharpe) ? <th scope="col">Unseen</th> : null}<th scope="col" aria-label="Use it" /></tr></thead>
      <tbody>{s.groups.map((g) => <tr key={text(g.setting)}><th scope="row" className="ch-set">{text(g.setting)}</th><td>{g.size}</td><td>{pct(g.alike, 0)}</td><td>{f2(g.sharpe)}</td>{isNum(g.unseen_sharpe) ? <td>{f2(g.unseen_sharpe)}</td> : null}<td><Use result={result} setting={g.setting} /></td></tr>)}</tbody></table></div>
  );
}

/** What each parameter adds when it is chosen every year instead of kept still. */
export function ParameterWorth({ result }: ViewProps) {
  const s = studyOf(result);
  if (s?.status !== "ok") return missing(s);
  if (!s.worth.length) return <Skipped reason="needs settings that share a value, as a grid has" />;
  const hi = Math.max(0.05, ...s.worth.map((w) => Math.abs(w.gain)));
  const freeze = (n: string) => { window.dispatchEvent(new CustomEvent<Space>(SWEEP_SPACE, { detail: { [n]: { on: false } } })); toast.success(`${n} is held still in the next sweep`); };
  return (
    <table className="ch-rows ch-worth"><thead><tr><th scope="col">Parameter</th><th scope="col">Held at</th><th scope="col" aria-label="Gain" /><th scope="col">Sharpe gained</th><th scope="col" aria-label="Hold still" /></tr></thead>
      <tbody>{s.worth.map((w) => <tr key={w.parameter}><th scope="row">{w.parameter}</th><td>{Number(w.at.toFixed(4))}</td><td className="ch-gain"><i data-down={w.gain < 0 || undefined} style={{ width: `${(Math.abs(w.gain) / hi) * 50}%` }} /></td><td data-tone={w.gain < 0 ? "down" : undefined}>{w.gain > 0 ? "+" : ""}{f2(w.gain)}</td>
        <td><button type="button" className="icon-btn" title="Hold still in the next sweep" aria-label={`Hold ${w.parameter} still in the next sweep`} onClick={() => freeze(w.parameter)}><Lock size={13} /></button></td></tr>)}</tbody></table>
  );
}

const STEP_STATS = ["sharpe", "cagr", "max_drawdown", "t"] as const;
/** How often to choose again and on how much past. Any cell shows its curve, the settings it held and when. */
export function Retune({ result }: ViewProps) {
  const s = studyOf(result), [at, setAt] = useState<string | null>(null), [stat, setStat] = useState<(typeof STEP_STATS)[number]>("sharpe");
  const key = at ?? s?.advice?.key ?? "";
  const curve = useMemo(() => (s?.status === "ok" ? s.schedule_dates.map((date, i) => ({ date, v: s.schedule_curves[key][i], never: s.schedule_curves["0:0"][i] })) : []), [s, key]);
  if (s?.status !== "ok") return missing(s);
  const slot = s.schedule.find((x) => x.key === key)!, steps = s.steps.filter((x) => x.key === key), names = metaOf(result).parameters, show = STAT[stat][1];
  const v = s.schedule.map((x) => x[stat]).filter(isNum), lo = Math.min(...v), hi = Math.max(...v), q = (x: number | null | undefined) => (isNum(x) ? Math.min(9, Math.max(1, Math.ceil(((x - lo) / (hi - lo || 1)) * 9))) : 0);
  const every = [0, 12, 6, 3, 1], past = [252, 504, 756, 1260, 0];
  return (
    <div className="rs">
      <div className="rs-bar">
        <select className="input" aria-label="Statistic" value={stat} onChange={(e) => setStat(e.target.value as typeof stat)}>{STEP_STATS.map((k) => <option key={k} value={k}>{k === "t" ? "t of the joined returns" : STAT[k][0]}</option>)}</select>
        <span className="ch-say">{s.advice.clear ? (s.advice.every ? `Choose again ${s.every[s.advice.every].toLowerCase()} on ${s.advice.past ? s.past[s.advice.past] : "all the past"}` : "Choose once and leave it") : "No schedule is clearly better than another"}</span>
      </div>
      <div className="ch-split">
        <div className="rs-scroll"><table className="ch-when"><thead><tr><th scope="col">Past used</th>{past.map((p) => <th key={p} scope="col">{s.past[p]}</th>)}</tr></thead>
          <tbody>{every.map((e) => <tr key={e}><th scope="row">{s.every[e]}</th>{past.map((p) => { const c = s.schedule.find((x) => x.every === e && x.past === p)!; return <td key={p}><button type="button" className="num" aria-pressed={c.key === key} data-strong={q(c[stat]) >= 6} style={{ background: `var(--q${q(c[stat])})` }} onClick={() => setAt(c.key)} title={`${c.changes} changes of setting`}>{show(c[stat])}</button></td>; })}</tr>)}</tbody></table></div>
        <TimeSeries data={curve} height={196} refLines={[{ y: 1 }]} format={(x) => `${x.toFixed(2)}×`} series={[{ key: "v", label: `${s.every[slot.every]}, ${s.past[slot.past].toLowerCase()}`, color: "var(--accent)", width: 2 }, ...(key !== "0:0" ? [{ key: "never", label: "Chosen once", color: "var(--text-4)", width: 1.25 }] : [])]} />
      </div>
      <Path steps={steps} names={names} />
      <div className="ch-today"><b className="num">{text(s.today.setting)}{s.today.count > 1 ? ` and ${s.today.count - 1} more` : ""}</b><span className="num">chosen on data to {s.today.as_of}{s.today.due ? `, next choice ${s.today.due}` : ""}</span><Use result={result} setting={s.today.setting} /></div>
    </div>
  );
}

/** Each parameter through time as steps, with how the held setting did below. */
function Path({ steps, names }: { steps: Step[]; names: string[] }) {
  if (steps.length < 2) return null;
  const t = (d: string) => new Date(d).getTime(), a = t(steps[0].from), b = t(steps[steps.length - 1].to), x = (d: string) => ((t(d) - a) / (b - a)) * 100, top = Math.max(0.5, ...steps.map((s) => Math.abs(Number(s.unseen_sharpe ?? 0))));
  return (
    <div className="ch-path">{names.map((n) => { const v = steps.map((s) => Number(s[n])), lo = Math.min(...v), hi = Math.max(...v), y = (k: number) => (hi > lo ? 34 - ((k - lo) / (hi - lo)) * 28 : 20); return (
      <div key={n}><span>{n}</span><svg viewBox="0 0 100 40" preserveAspectRatio="none" role="img" aria-label={`${n} from ${lo} to ${hi}`}><path d={steps.map((s, i) => `${i ? "V" : "M"}${i ? y(Number(s[n])) : `${x(s.from)},${y(Number(s[n]))}`}H${x(s.to)}`).join("")} /></svg><span className="num">{lo === hi ? lo : `${lo} to ${hi}`}</span></div>); })}
      <div><span>Sharpe held</span><div className="ch-held">{steps.map((s) => <i key={s.from} data-down={Number(s.unseen_sharpe) < 0 || undefined} title={`${s.from} to ${s.to}: ${names.map((n) => `${n} ${s[n]}`).join(", ")}. Sharpe ${f2(s.unseen_sharpe)}, ${f2(s.searched_sharpe)} when chosen`} style={{ left: `${x(s.from)}%`, width: `calc(${x(s.to) - x(s.from)}% - 1px)`, height: `${(Math.abs(Number(s.unseen_sharpe ?? 0)) / top) * 50}%` }} />)}</div><span className="num">{steps.filter((s) => Number(s.unseen_sharpe) > 0).length} of {steps.length} up</span></div>
    </div>
  );
}

/** How long a chosen setting stays ahead of a typical one. */
export function Fade({ result }: ViewProps) {
  const s = studyOf(result);
  if (s?.status !== "ok") return missing(s);
  if (!s.fade.length) return <Skipped reason="too little time after each choice" />;
  return <Bars bars={s.fade.map((f) => ({ label: f.months, value: f.gain, detail: [["Ahead", pct(f.share, 0)], ["Choices", String(f.tries)]] }))} format={f2} yLabel="Sharpe over a typical setting, by months since choosing" height={210} />;
}
