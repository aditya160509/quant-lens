"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Play, SlidersHorizontal, X } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { STUDIO_BASE } from "../../base";
import { Pop } from "../../chart/Pop";
import { Setups, useKept, useKeptLists, useWork } from "./ask";
import { usePolicy, usePublish, type Def, type Policy, type Rate } from "./card";
import { Mark } from "./Mark";
import { f2, payloadOf, shown, vmeta, type Reason, type Row, type Test, type VMeta } from "./shared";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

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
        <table className="ch-rows va-tests"><tbody>{mine.map((t) => <tr key={t.test}><th scope="row"><Mark status={t.status} />{t.name}</th><td className="num">{shown(t, t.value)}</td><td className="va-bar"><Gauge t={t} /></td><td className="va-find">{t.status === "skipped" ? t.reason : t.finding === g.reason ? "Decided the grade" : t.finding}</td></tr>)}</tbody></table>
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
  const m = vmeta(result), g = m.grade;
  const newer = useQuery({ queryKey: ["studio", "validations", m.strategy?.id], enabled: !!m.strategy?.id, staleTime: 15_000, queryFn: () => studio<{ version: number }>("GET", `/strategies/${m.strategy!.id}/validations`) }).data?.version;
  return (
    <div className="rs">
      <div className="va-head"><b className="va-grade" data-g={g.grade}>{g.grade}</b><p>{upper(g.reason)}</p>
        {isNum(newer) && isNum(m.strategy?.version) && newer !== m.strategy!.version ? <span className="chip warn">Version {newer} is not validated</span> : null}</div>
      <Reasons grade={g} />
      <Questions grade={g} tiles={m.tiles} />
      {m.what_would_change.length ? <p className="bd-find"><b>It still needs</b>{m.what_would_change.join("; ")}</p> : null}
    </div>
  );
}

/** The reader's own bars. They hold for every validation from here on. */
function Bars({ onClose }: { onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null), q = usePolicy(), client = useQueryClient(), lists = useKeptLists(), named = (lists.data?.tests ?? []) as { name: string; policy: Policy }[];
  const [mine, setMine] = useState<Policy | null>(null), p = mine ?? q.data?.policy, [busy, setBusy] = useState(false);
  useEffect(() => { ref.current?.showModal(); }, []);
  const save = () => { if (!p) return; setBusy(true); void studio<Policy>("PUT", "/validation/policy", p).then(() => { void client.invalidateQueries({ queryKey: ["studio", "policy"] }); toast.success("Used from the next validation"); ref.current?.close(); }, (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  const k = (d: Def) => (d.unit === "pct" ? 100 : 1);
  return (
    <dialog ref={ref} className="sh-compare va-bars" aria-label="Pass marks" onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <div className="sh-compare-head"><b>Pass marks</b><button type="button" className="btn sm ghost" onClick={() => setMine({ bars: {}, decides: {}, off: [], gate: null, holdout: 0, options: {} })}>Reset</button><button type="button" className="btn sm" disabled={busy || !p} onClick={save}>Save</button>
        <button type="button" className="btn sm ghost icon" aria-label="Close" onClick={() => ref.current?.close()}><X size={13} /></button></div>
      <div className="sh-compare-body">{q.error ? <p className="bd-find error" role="alert">{(q.error as Error).message}</p> : !p || !q.data ? <p className="dv-empty">Loading</p> : <>
        <Setups ready={[]} mine={named.map((n) => n.name)} on={named.find((n) => JSON.stringify(n.policy.bars) === JSON.stringify(p.bars) && JSON.stringify(n.policy.options) === JSON.stringify(p.options) && n.policy.off.join() === p.off.join())?.name} onPick={(n) => { const at = named.find((x) => x.name === n); if (at) setMine(at.policy); }} onReset={null} keepLabel="Keep as a set" onKeep={(name) => void lists.keep("tests", { name, policy: p })} onForget={(name) => void lists.forget("tests", name)} />
        <div className="va-gate"><label>Grade needed for paper<select className="input" value={p.gate ?? ""} onChange={(e) => setMine({ ...p, gate: e.target.value || null })}><option value="">Any</option>{["A", "B", "C"].map((g) => <option key={g} value={g}>{g === "A" ? "A" : `${g} or better`}</option>)}</select></label>
          <label>Hold-out at least<span><input className="input num" type="number" min={0} max={50} step={5} value={Math.round(p.holdout * 100)} onChange={(e) => setMine({ ...p, holdout: Math.min(50, Math.max(0, Number(e.target.value) || 0)) / 100 })} />%</span></label></div>
        <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Test</th><th scope="col">Pass</th><th scope="col">Close call</th><th scope="col">Decides</th></tr></thead>
          {Object.entries(q.data.questions).map(([key, label]) => <tbody key={key}><tr className="va-group"><th scope="rowgroup" colSpan={4}>{label}</th></tr>
            {q.data!.tests.filter((t) => t.question === key).map((t) => { const [good, warn] = p.bars[t.key] ?? [t.good, t.warn], off = p.off.includes(t.key), set = (v: [number, number]) => setMine({ ...p, bars: { ...p.bars, [t.key]: v } }), fixed = t.good === t.warn || t.unit === "bool"; return (
              <tr key={t.key} data-off={off || undefined}><th scope="row"><label><input type="checkbox" checked={!off} onChange={() => setMine({ ...p, off: off ? p.off.filter((x) => x !== t.key) : [...p.off, t.key] })} />{t.name}</label></th>
                {([good, warn] as const).map((v, i) => <td key={i}>{fixed ? null : <><input className="input sm num" type="number" step="any" disabled={off} aria-label={`${t.name}, ${i ? "close" : "pass"}`} value={Number((v * k(t)).toFixed(3))} onChange={(e) => { const n = Number(e.target.value) / k(t); set(i ? [good, n] : [n, warn]); }} /><span>{t.unit === "pct" ? "%" : t.unit === "x" ? "×" : ""}</span></>}</td>)}
                <td><input type="checkbox" disabled={off} aria-label={`${t.name} decides its question`} checked={p.decides[t.key] ?? t.decides} onChange={(e) => setMine({ ...p, decides: { ...p.decides, [t.key]: e.target.checked } })} /></td></tr>); })}</tbody>)}
        </table></div></>}</div>
    </dialog>
  );
}

/** The verdict's own settings: the pass marks, and the whole result as a file. */
export function VerdictTools({ run }: { run?: string }) {
  const [open, setOpen] = useState(false);
  return <><Pop label="Settings of the verdict" icon={<SlidersHorizontal size={14} />} bare end><button type="button" role="menuitem" onClick={() => setOpen(true)}>Pass marks</button>
    {run ? <><hr />{(["xlsx", "json"] as const).map((f) => <a key={f} role="menuitem" href={`${STUDIO_BASE}/validation/${run}/export?format=${f}`} download>Export {f === "xlsx" ? "Excel" : "JSON"}</a>)}</> : null}</Pop>{open ? <Bars onClose={() => setOpen(false)} /> : null}</>;
}

/** The strategy's return split in two: what holding the names would have given, and what is its own. */
export function EdgeSplit({ rows, result }: ViewProps) {
  const e = vmeta(result).edge;
  if (rows.length < 2 || !e) return <Skipped reason="too few days" />;
  return (
    <div className="rs">
      <TimeSeries data={rows} height={240} refLines={[{ y: 1 }]} format={(v) => `${v.toFixed(2)}×`} series={[{ key: "skill", label: "Skill", color: "var(--accent)", width: 2.2 }, { key: "strategy", label: "Strategy", color: "var(--text)", width: 1.6 }, { key: "market", label: "Market, same size", color: "var(--text-4)", width: 1.4 }]} />
      <dl className="rs-tiles va-six"><div><dt>Return a year</dt><dd className="num">{pct(e.total_year, 1)}</dd></div><div><dt>From the market</dt><dd className="num">{pct(e.market_year, 1)}</dd></div><div><dt>Skill</dt><dd className="num" data-tone={e.p <= 0.05 ? "up" : undefined}>{pct(e.skill_year, 1)}</dd></div>
        <div><dt>Skill Sharpe</dt><dd className="num">{f2(e.skill_sharpe)}</dd></div><div><dt>Chance it is zero</dt><dd className="num">{pct(e.p, 0)}</dd></div><div><dt>Market held</dt><dd className="num">{pct(e.beta, 0)}</dd></div></dl>
    </div>
  );
}

export function Breaking({ rows, result }: ViewProps) {
  if (!rows.length) return <Skipped reason="the result is too small to break" />;
  const share = Number((vmeta(result).options?.breaking as { share?: number } | undefined)?.share ?? 0.5);
  return <div className="rs"><p className="va-say">What takes {pct(share, 0)} of the result away</p><table className="ch-rows"><tbody>{rows.map((r) => <tr key={String(r.what)}><th scope="row"><Mark status={r.at ? "warn" : "pass"} /> {String(r.what).replace(/^./, (c) => c.toUpperCase())}</th><td className={r.at ? undefined : "va-none"}>{r.at ? String(r.at) : `Holds to ${String(r.tested_to)}`}</td></tr>)}</tbody></table></div>;
}

/** What the live strategy should make, and the return below which it is not the one that was tested. */
export function Expect({ rows, result }: ViewProps) {
  const m = vmeta(result), e = m.expect, line = (result.charts.expected ?? []) as Row[], span: Record<number, string> = { 21: "1 month", 63: "3 months", 126: "6 months", 252: "1 year" }, back = (v: number) => pct(v, Math.abs(v) < 0.1 ? 1 : 0);
  return (
    <div className="rs">
      <dl className="rs-tiles"><div title="Sharpe of the whole test"><dt>Sharpe tested</dt><dd className="num">{f2(e.tested)}</dd></div><div title="Sharpe of what is left after holding the same names in the same size"><dt>Of that, skill</dt><dd className="num">{f2(e.skill)}</dd></div>
        <div title="Skill left after taking off what luck gives the best of this many tries"><dt>Less luck of the tries</dt><dd className="num">{f2(e.after_tries)}</dd></div>
        <div title={`Live strategies kept ${pct(1 - e.typical_loss, 0)} of the tested Sharpe. The usual loss is the median of 215 strategies sold by banks (Suhonen, Lennkh and Perez, 2017)`}><dt>Likely live</dt><dd className="num">{f2(e.tested * (1 - e.typical_loss))}</dd></div></dl>
      {line.length > 1 ? <XYPlot points={[]} height={180} band={line.map((r) => ({ x: r.day as number, lo: r.low as number, hi: r.high as number }))} lines={[{ label: "Middle", color: "var(--accent)", points: line.map((r) => ({ x: r.day as number, y: r.middle as number })) }, { label: "Stop below", color: "var(--down)", dash: true, points: line.map((r) => ({ x: r.day as number, y: r.low as number })) }]} refY={[{ y: 0, color: "var(--line-3)" }]} xLabel="Days live" yLabel="Return" formatX={(v) => String(Math.round(v))} formatY={back} /> : null}
      {rows.length ? <table className="ch-rows"><thead><tr><th scope="col">Live for</th><th scope="col">Stop below</th><th scope="col">Middle</th><th scope="col">Near best</th></tr></thead><tbody>{rows.map((a) => <tr key={a.day as number}><th scope="row">{span[a.day as number] ?? `${Math.round((a.day as number) / 21)} months`}</th><td data-tone="down">{back(a.low as number)}</td><td>{back(a.middle as number)}</td><td>{back(a.high as number)}</td></tr>)}</tbody></table> : null}
    </div>
  );
}

const EDGES = { none: "No edge", small: "Small edge", clear: "Clear edge" } as const;
/** How often the grade is right, measured on markets made so that the answer is known; and the same for this strategy. */
export function GradeCheck({ result, chart }: ViewProps) {
  const m = vmeta(result), rates = usePolicy(m.profile).data?.measured, [o, set] = useKept<{ worlds: number; edge: Rate["edge"] }>("accuracy", { worlds: 20, edge: "none" }), work = useWork<{ worlds: number; edge: Rate["edge"]; grades: Record<string, number> }>(`accuracy:${m.run?.id}`), mine = work.result;
  const all = useMemo<Rate[]>(() => [...(mine ? [{ kind: "This strategy", edge: mine.edge, markets: mine.worlds, good: (mine.grades.A ?? 0) + (mine.grades.B ?? 0), grades: mine.grades }] : []), ...(rates ?? [])], [mine, rates]), rows = useMemo(() => (all.length ? all.map((r) => ({ kind: r.kind, edge: EDGES[r.edge], markets: r.markets, good: r.good, rate: r.good / Math.max(1, r.markets) })) : null), [all]);
  usePublish(result, useMemo(() => (rows ? { accuracy: rows } : null), [rows]));
  const none = (rates ?? []).filter((r) => r.edge === "none"), wrong = none.reduce((a, r) => a + r.good, 0), of = none.reduce((a, r) => a + r.markets, 0), kinds = [...new Set(all.map((r) => r.kind))], at = (k: string, e: Rate["edge"]) => all.find((r) => r.kind === k && r.edge === e);
  if (chart) return <>{chart}</>;
  return (
    <div className="rs">{of ? <div className="tr-lead"><div><b className="num">{pct(wrong / of, 0)}</b><span>of {of} markets without an edge got an A or a B</span></div></div> : null}
      <table className="ch-rows"><thead><tr><th scope="col">Got an A or a B</th>{Object.values(EDGES).map((e) => <th key={e} scope="col">{e}</th>)}</tr></thead><tbody>{kinds.map((k) => <tr key={k} data-on={k === "This strategy" || undefined}><th scope="row">{k}</th>{(Object.keys(EDGES) as Rate["edge"][]).map((e) => { const r = at(k, e); return <td key={e} title={r ? Object.entries(r.grades).map(([g, n]) => `${g}: ${n}`).join(", ") : undefined} data-tone={r && e === "none" && r.good / r.markets > 0.1 ? "down" : undefined}>{r ? `${r.good} of ${r.markets}` : ""}</td>; })}</tr>)}</tbody></table>
      <div className="rs-bar"><select className="input sm" aria-label="Planted edge" value={o.edge} onChange={(e) => set({ edge: e.target.value as Rate["edge"] })}>{Object.entries(EDGES).map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select><label className="rs-field">Markets<input className="input sm num" type="number" min={5} max={200} value={o.worlds} onChange={(e) => set({ worlds: Math.min(200, Math.max(5, Math.round(Number(e.target.value)) || 5)) })} /></label>
        {work.busy ? <button type="button" className="btn sm" onClick={work.stop}>Stop, {Math.round(work.progress)}%</button> : <button type="button" className="btn sm" disabled={!m.run?.payload} onClick={() => work.start("/validation/test-grade", { payload: payloadOf(result), worlds: o.worlds, edge: o.edge })}><Play size={12} />Test this strategy</button>}</div>
      {work.error ? <p className="bd-find error" role="alert">{work.error}</p> : null}</div>
  );
}
