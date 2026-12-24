"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { Check, CircleAlert, Minus, SlidersHorizontal, X } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { STUDIO_BASE } from "../../base";
import { Pop } from "../../chart/Pop";
import { f2, payloadOf, shown, vmeta, type Reason, type State, type Status, type Test, type VMeta, type Work } from "./shared";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

export function Mark({ status }: { status: Status | State }) {
  const s = status === "yes" ? "pass" : status === "no" ? "fail" : status === "maybe" ? "warn" : status === "none" ? "skipped" : status;
  const [Icon, label] = { pass: [Check, "Pass"], warn: [CircleAlert, "Close"], fail: [X, "Fail"], skipped: [Minus, "Not run"] }[s] as [typeof Check, string];
  return <span className="va-mark" data-s={s} role="img" aria-label={label} title={label}><Icon size={13} /></span>;
}

/** Where a number stands between the bar for a warning and the bar for a pass. */
function Gauge({ t }: { t: Test }) {
  if (t.value === null || t.good === t.warn || t.unit === "bool") return null;
  const span = Math.abs(t.good - t.warn), a = t.up ? t.warn - span : t.good - span, b = t.up ? t.good + span : t.warn + span, lo = t.unit === "p" ? 0 : a, at = (v: number) => `${Math.max(0, Math.min(1, (v - lo) / (b - lo || 1))) * 100}%`;
  return <span className="va-gauge" title={`Pass ${t.threshold}`}><i style={t.up ? { left: at(t.good), right: 0 } : { left: 0, width: at(t.good) }} /><b data-s={t.status} style={{ left: at(t.value) }} /></span>;
}

const ORDER = { fail: 0, warn: 1, pass: 2, skipped: 3 };
const upper = (t: string) => t.replace(/^./, (c) => c.toUpperCase());
/** The four questions a grade was built from; each opens to its tests. */
export function Questions({ grade: g, tiles }: { grade: VMeta["grade"]; tiles: Test[] }) {
  const worst = Object.entries(g.questions).find(([, q]) => q.state === "no")?.[0] ?? Object.entries(g.questions).find(([, q]) => q.state === "maybe")?.[0];
  return (
    <div className="va-qs">{Object.entries(g.questions).map(([key, q]) => { const mine = tiles.filter((t) => t.question === key).sort((a, b) => ORDER[a.status] - ORDER[b.status] || Number(b.decides) - Number(a.decides)); return (
      <details key={key} open={key === worst}>
        <summary><Mark status={q.state} /><b>{q.question}</b><span className="num">{q.passed} of {q.of}</span></summary>
        <table className="ch-rows va-tests"><tbody>{mine.map((t) => <tr key={t.test}><th scope="row"><Mark status={t.status} />{t.name}</th><td className="num">{shown(t, t.value)}</td><td className="va-bar"><Gauge t={t} /></td><td className="va-find">{t.status === "skipped" ? t.reason : t.finding}</td></tr>)}</tbody></table>
      </details>); })}</div>
  );
}

/** The strongest reasons on each side. The one the grade already gives is not said twice. */
export function Reasons({ grade: g }: { grade: VMeta["grade"] }) {
  const sides = ([["For", g.for], ["Against", g.against]] as [string, Reason[] | undefined][]).map(([label, all]) => [label, (all ?? []).filter((r) => r.finding !== g.reason)] as const).filter(([, all]) => all.length);
  return sides.length ? <div className="va-sides">{sides.map(([label, all]) => <section key={label}><h4>{label}</h4><ul>{all.map((r) => <li key={r.test}><Mark status={r.status} />{upper(r.finding)}</li>)}</ul></section>)}</div> : null;
}

/** The grade, its reason, and what it was built from. */
export function Verdict({ result }: ViewProps) {
  const m = vmeta(result), g = m.grade, [bars, setBars] = useState(false);
  const newer = useQuery({ queryKey: ["studio", "validations", m.strategy?.id], enabled: !!m.strategy?.id, staleTime: 15_000, queryFn: () => studio<{ version: number }>("GET", `/strategies/${m.strategy!.id}/validations`) }).data?.version;
  return (
    <div className="rs">
      <div className="va-head"><b className="va-grade" data-g={g.grade}>{g.grade}</b><p>{upper(g.reason)}</p>
        {isNum(newer) && isNum(m.strategy?.version) && newer !== m.strategy!.version ? <span className="chip warn">Version {newer} is not validated</span> : null}
        <Pop label="More" text="More" end><button type="button" role="menuitem" onClick={() => setBars(true)}><SlidersHorizontal size={13} />Change the bars</button>
          {m.run?.id ? <><hr />{(["xlsx", "json"] as const).map((f) => <a key={f} role="menuitem" href={`${STUDIO_BASE}/validation/${m.run!.id}/export?format=${f}`} download>{f === "xlsx" ? "Excel" : "JSON"}</a>)}</> : null}</Pop></div>
      <Reasons grade={g} />
      <Questions grade={g} tiles={m.tiles} />
      {m.what_would_change.length ? <p className="bd-find"><b>It still needs</b>{m.what_would_change.join("; ")}</p> : null}
      {bars ? <Bars onClose={() => setBars(false)} /> : null}
    </div>
  );
}

type Def = { key: string; name: string; question: string; decides: boolean; good: number; warn: number; up: boolean; unit: string };
type Policy = { bars: Record<string, [number, number]>; decides: Record<string, boolean>; off: string[]; gate: string | null; holdout: number };
/** The reader's own bars. They hold for every validation from here on. */
function Bars({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null), q = useQuery({ queryKey: ["studio", "policy"], staleTime: 0, queryFn: () => studio<{ policy: Policy; questions: Record<string, string>; tests: Def[] }>("GET", "/validation/policy") });
  const [mine, setMine] = useState<Policy | null>(null), p = mine ?? q.data?.policy, [busy, setBusy] = useState(false);
  useEffect(() => { ref.current?.showModal(); }, []);
  const save = () => { if (!p) return; setBusy(true); void studio<Policy>("PUT", "/validation/policy", p).then(() => { toast.success("Used from the next validation"); ref.current?.close(); }, (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  const k = (d: Def) => (d.unit === "pct" ? 100 : 1);
  return (
    <dialog ref={ref} className="sh-compare va-bars" aria-label="Bars" onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <div className="sh-compare-head"><b>Bars</b><button type="button" className="btn sm ghost" onClick={() => setMine({ bars: {}, decides: {}, off: [], gate: null, holdout: 0 })}>Reset</button><button type="button" className="btn sm" disabled={busy || !p} onClick={save}>Save</button>
        <button type="button" className="btn sm ghost icon" aria-label="Close" onClick={() => ref.current?.close()}><X size={13} /></button></div>
      <div className="sh-compare-body">{q.error ? <p className="bd-find error" role="alert">{(q.error as Error).message}</p> : !p || !q.data ? <p className="dv-empty">Loading</p> : <>
        <div className="va-gate"><label>Grade needed for paper<select className="input" value={p.gate ?? ""} onChange={(e) => setMine({ ...p, gate: e.target.value || null })}><option value="">Any</option>{["A", "B", "C"].map((g) => <option key={g} value={g}>{g === "A" ? "A" : `${g} or better`}</option>)}</select></label>
          <label>Hold-out at least<span><input className="input num" type="number" min={0} max={50} step={5} value={Math.round(p.holdout * 100)} onChange={(e) => setMine({ ...p, holdout: Math.min(50, Math.max(0, Number(e.target.value) || 0)) / 100 })} />%</span></label></div>
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Test</th><th scope="col">Pass</th><th scope="col">Close</th><th scope="col">Decides</th></tr></thead>
          {Object.entries(q.data.questions).map(([key, label]) => <tbody key={key}><tr className="va-group"><th scope="rowgroup" colSpan={4}>{label}</th></tr>
            {q.data!.tests.filter((t) => t.question === key).map((t) => { const [good, warn] = p.bars[t.key] ?? [t.good, t.warn], off = p.off.includes(t.key), set = (v: [number, number]) => setMine({ ...p, bars: { ...p.bars, [t.key]: v } }), fixed = t.good === t.warn || t.unit === "bool"; return (
              <tr key={t.key} data-off={off || undefined}><th scope="row"><label><input type="checkbox" checked={!off} onChange={() => setMine({ ...p, off: off ? p.off.filter((x) => x !== t.key) : [...p.off, t.key] })} />{t.name}</label></th>
                {([good, warn] as const).map((v, i) => <td key={i}>{fixed ? null : <><input className="input sm num" type="number" step="any" disabled={off} aria-label={`${t.name}, ${i ? "close" : "pass"}`} value={Number((v * k(t)).toFixed(3))} onChange={(e) => { const n = Number(e.target.value) / k(t); set(i ? [good, n] : [n, warn]); }} /><span>{t.unit === "pct" ? "%" : t.unit === "x" ? "×" : ""}</span></>}</td>)}
                <td><input type="checkbox" disabled={off} aria-label={`${t.name} decides its question`} checked={p.decides[t.key] ?? t.decides} onChange={(e) => setMine({ ...p, decides: { ...p.decides, [t.key]: e.target.checked } })} /></td></tr>); })}</tbody>)}
        </table></div></>}</div>
    </dialog>
  );
}

/** The strategy's return split in two: what holding the names would have given, and what is its own. */
export function EdgeSplit({ rows, result }: ViewProps) {
  const e = vmeta(result).edge;
  if (rows.length < 2 || !e) return <Skipped reason="too few days" />;
  return (
    <div className="rs">
      <TimeSeries data={rows} height={240} refLines={[{ y: 1 }]} format={(v) => `${v.toFixed(2)}×`} series={[{ key: "strategy", label: "Strategy", color: "var(--text)", width: 1.6 }, { key: "market", label: "Market, same size", color: "var(--text-4)", width: 1.4 }, { key: "skill", label: "Skill", color: "var(--accent)", width: 2.2 }]} />
      <dl className="rs-tiles"><div><dt>Return a year</dt><dd className="num">{pct(e.total_year, 1)}</dd></div><div><dt>From the market</dt><dd className="num">{pct(e.market_year, 1)}</dd></div><div><dt>Skill</dt><dd className="num" data-tone={e.p <= 0.05 ? "up" : undefined}>{pct(e.skill_year, 1)}</dd></div>
        <div><dt>Skill Sharpe</dt><dd className="num">{f2(e.skill_sharpe)}</dd></div><div><dt>Chance it is zero</dt><dd className="num">{pct(e.p, 0)}</dd></div><div><dt>Market held</dt><dd className="num">{pct(e.beta, 0)}</dd></div></dl>
    </div>
  );
}

export function Breaking({ rows }: ViewProps) {
  if (!rows.length) return <Skipped reason="there is no return to halve" />;
  return <table className="ch-rows"><thead><tr><th scope="col">Halved by</th><th scope="col">At</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.what)}><th scope="row">{String(r.what)}</th><td data-tone={r.at ? "down" : undefined} className={r.at ? undefined : "va-none"}>{r.at ? String(r.at) : `Not by ${r.tested_to}`}</td></tr>)}</tbody></table>;
}

/** What the live strategy should make, and the return below which it is not the one that was tested. */
export function Expect({ result }: ViewProps) {
  const m = vmeta(result), e = m.expect, span: Record<number, string> = { 21: "1 month", 63: "3 months", 126: "6 months", 252: "1 year" };
  return (
    <div className="rs">
      <dl className="rs-tiles"><div><dt>Sharpe tested</dt><dd className="num">{f2(e.tested)}</dd></div><div><dt>Without the market</dt><dd className="num">{f2(e.skill)}</dd></div><div><dt>After every try</dt><dd className="num">{f2(e.after_tries)}</dd></div>
        <div title="215 strategies sold by banks lost a median 73% of their Sharpe from test to live (Suhonen, Lennkh and Perez, 2017)"><dt>With the usual loss</dt><dd className="num">{f2(e.tested * (1 - e.typical_loss))}</dd></div></dl>
      {m.alarm?.length ? <table className="ch-rows"><thead><tr><th scope="col">Live for</th><th scope="col">Stop below</th><th scope="col">Middle</th><th scope="col">Near best</th></tr></thead><tbody>{m.alarm.map((a) => <tr key={a.day}><th scope="row">{span[a.day] ?? `${a.day} days`}</th><td data-tone="down">{pct(a.low, 1)}</td><td>{pct(a.middle, 1)}</td><td>{pct(a.high, 1)}</td></tr>)}</tbody></table> : null}
    </div>
  );
}

type Tested = { worlds: number; grades: Record<string, number>; wrong: number | null };
/** The same grade given to the same rule where no rule can work. */
export function GradeCheck({ result }: ViewProps) {
  const m = vmeta(result), key = `studio:grade-check:${m.run?.id}`, [job, setJob] = useState<string | null>(() => { try { return sessionStorage.getItem(key); } catch { return null; } });
  const q = useQuery({ queryKey: ["studio", "grade-check", job], enabled: !!job, queryFn: () => studio<Work<Tested>>("GET", `/validation/work/${job}`), refetchInterval: (s) => (["queued", "running"].includes(s.state.data?.status ?? "queued") && !s.state.error ? 1200 : false) });
  const go = () => void studio<{ job_id: string }>("POST", "/validation/test-grade", { payload: payloadOf(result), worlds: 20 }).then((r) => { setJob(r.job_id); try { sessionStorage.setItem(key, r.job_id); } catch { /* storage blocked */ } }, (e: Error) => toast.error(e.message));
  const r = q.data?.result, busy = !!job && !r && !q.error && !["failed", "cancelled"].includes(q.data?.status ?? "");
  if (!r) return <div className="rs"><button type="button" className="btn sm" style={{ justifySelf: "start" }} disabled={busy || !m.run?.payload} onClick={go}>{busy ? `Testing, ${Math.round(q.data?.progress ?? 0)}%` : "Grade this rule on 20 shuffled markets"}</button>{q.data?.error || q.error ? <span className="bd-find error" role="alert">{q.data?.error ?? (q.error as Error).message}</span> : null}</div>;
  const good = (r.grades.A ?? 0) + (r.grades.B ?? 0);
  return (
    <div className="rs"><p className="ch-say" data-tone={good / r.worlds > 0.1 ? "down" : "up"}>{good ? `${good} of ${r.worlds} shuffled markets got an A or a B by mistake` : `No A or B in ${r.worlds} shuffled markets`}</p>
      <div className="va-grades">{["A", "B", "C", "D", "F"].map((g) => <div key={g} data-g={g}><i style={{ height: `${((r.grades[g] ?? 0) / r.worlds) * 100}%` }} /><b className="num">{r.grades[g] ?? 0}</b><span>{g}</span></div>)}</div></div>
  );
}
