"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Play, Upload } from "@/kit/icons";
import { Th, useSort } from "@/kit/useSort";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { AskHoldout } from "../../Honest";
import { f2, payloadOf, shown, vmeta, type Row, type State, type Status, type VMeta } from "./shared";
import { usePublish } from "./card";
import { Mark } from "./Mark";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

const day = (t: number) => new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const minute = (t: number) => new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });

function Sealed({ result, from }: { result: ViewProps["result"]; from: string }) {
  const sid = vmeta(result).strategy?.id, [busy, setBusy] = useState(false), [seen, setSeen] = useState<{ holdout: VMeta["holdout"]; line: Row[] } | null>(null);
  const open = () => { setBusy(true); void studio<NonNullable<typeof seen>>("POST", `/strategies/${sid}/holdout/open`, { payload: payloadOf(result) }).then(setSeen, (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  if (seen) return <Opened h={seen.holdout} rows={seen.line} />;
  return <div className="rs"><p className="ch-say">Sealed from {from}</p>{sid ? <AskHoldout sid={sid} payload={payloadOf(result)} onOpen={open} opening={busy} /> : null}</div>;
}

export function Holdout({ result }: ViewProps) {
  const h = vmeta(result).holdout;
  if (!h?.from) return <Skipped reason="no days were held back" />;
  return h.status === "open" ? <Opened h={h} rows={(result.charts.holdout ?? []) as Row[]} /> : <Sealed result={result} from={h.from} />;
}

function Opened({ h, rows }: { h: VMeta["holdout"]; rows: Row[] }) {
  const seen = h.looks.filter((l) => !l.asked), looks = <span className="bd-meta">Seen {seen.length === 1 ? "once" : `${seen.length} times`}, last on {day(seen[seen.length - 1]!.at)}</span>;
  return (
    <div className="rs"><p className="ch-say" data-tone={h.held ? "up" : "down"}>{h.held ? "Inside the range the test expected" : "Below the range the test expected"}</p>
      {rows.length > 1 ? <TimeSeries data={rows} height={220} refLines={[{ y: 1, dash: false, color: "var(--line-3)" }]} band={{ lo: "low", hi: "high", label: "Expected, nine in ten" }} series={[{ key: "actual", label: "Hold-out", color: "var(--accent)", width: 2.2 }, { key: "middle", label: "Middle", color: "var(--text-4)", dash: true }]} format={(v) => `${v.toFixed(2)}×`} /> : null}
      <dl className="rs-tiles"><div><dt>Return</dt><dd className="num">{pct(h.return, 1)}</dd></div><div><dt>Sharpe</dt><dd className="num">{f2(h.sharpe)}</dd></div><div><dt>In the test</dt><dd className="num">{f2(h.dev_sharpe)}</dd></div><div><dt>Skill Sharpe</dt><dd className="num">{f2(h.skill)}</dd></div></dl>{looks}</div>
  );
}

type Repro = { match: boolean; reproduced_hash: string; at: number };
/** The server runs this validation again from its stored settings and compares the two. */
export function Certificate({ result }: ViewProps) {
  const m = result.meta as unknown as { run?: { id: string }; run_hash: string; result_hash: string; strategy?: { name: string; version: number | null; hypothesis?: string; regime_claim?: string; notes?: string } };
  const said = ([["Reason", m.strategy?.hypothesis], ["Regime", m.strategy?.regime_claim], ["Notes", m.strategy?.notes]] as const).filter(([, v]) => v?.trim()), [r, setR] = useState<Repro | null>(null), [busy, setBusy] = useState(false);
  const go = () => { if (!m.run?.id) return; setBusy(true); void studio<Repro>("POST", `/jobs/${m.run.id}/reproduce`).then(setR, (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  return (
    <div className="rs">
      {r ? <p className="va-say"><Mark status={r.match ? "pass" : "fail"} />{r.match ? `The same result again on ${day(r.at)}` : `A different result: ${r.reproduced_hash}`}</p> : null}
      <dl className="rs-kv"><div><dt>Strategy</dt><dd>{m.strategy?.name}{m.strategy?.version ? `, version ${m.strategy.version}` : ""}</dd></div><div><dt>Setup</dt><dd className="num">{m.run_hash}</dd></div><div><dt>Result</dt><dd className="num">{m.result_hash}</dd></div></dl>
      {said.map(([k, v]) => <dl key={k} className="rs-kv"><div><dt>{k}</dt><dd style={{ whiteSpace: "pre-wrap" }}>{v}</dd></div></dl>)}
      <button type="button" className="btn sm" style={{ justifySelf: "start" }} disabled={busy || !m.run?.id} onClick={go}><Play size={12} />{busy ? "Running again…" : "Run it again and compare"}</button></div>
  );
}

type Kept = { job_id: string; at: number; version: number; profile: string; period: [string, string]; grade: string; reason: string; skill: number; sharpe: number; questions: Record<string, State>; changed: { test: string; from: Status; to: Status }[]; old: boolean };
const NO_KEPT: Kept[] = [];
type Signed = { version: number; name: string; note: string; grade: string; at: number };
type Between = { a: Kept; b: Kept; rows: { test: string; unit: string; from: [Status | null, number | null]; to: [Status | null, number | null] }[] };
/** Every validation of this strategy, how skill and grade moved, what changed between any two, and who signed. */
export function History({ result, chart }: ViewProps) {
  const m = vmeta(result), sid = m.strategy?.id, q = useQuery({ queryKey: ["studio", "validations", sid], enabled: !!sid, staleTime: 15_000, queryFn: () => studio<{ validations: Kept[]; signed: Signed[]; version: number }>("GET", `/strategies/${sid}/validations`) });
  const [name, setName] = useState(""), [note, setNote] = useState(""), [two, setTwo] = useState<string[]>([]), all = q.data?.validations, old = useMemo(() => [...(all ?? [])].reverse(), [all]);
  const pair = [...two].sort((x, y) => old.findIndex((v) => v.job_id === x) - old.findIndex((v) => v.job_id === y)), diff = useQuery({ queryKey: ["studio", "between", sid, ...pair], enabled: pair.length === 2, staleTime: Infinity, queryFn: () => studio<Between>("GET", `/strategies/${sid}/validations/between?first=${pair[0]}&second=${pair[1]}`) }).data;
  const [listed, sort] = useSort(all ?? NO_KEPT, { at: (v) => v.at, version: (v) => v.version, grade: (v) => v.grade, skill: (v) => v.skill });
  usePublish(result, useMemo(() => (old.length ? { validations: old.map((v) => ({ at: new Date(v.at * 1000).toISOString(), version: v.version, profile: v.profile, grade: v.grade, skill: v.skill, sharpe: v.sharpe })) } : null), [old]));
  if (!sid) return <Skipped reason="save the strategy to keep its validations" />;
  if (!q.data) return <span className="bd-meta">{q.error ? (q.error as Error).message : "Loading"}</span>;
  if (chart) return <>{chart}</>;
  const v = m.strategy?.version, done = q.data.signed.filter((s) => s.version === v), many = new Set(old.map((x) => x.period.join())).size > 1;
  const sign = () => void studio("POST", `/strategies/${sid}/sign`, { version: v, name, note }).then(() => { setName(""); setNote(""); void q.refetch(); toast.success("Signed"); }, (e: Error) => toast.error(e.message));
  return (
    <div className="rs">
      {old.length > 1 ? <XYPlot points={old.map((r, i) => ({ x: i + 1, y: r.skill, label: `Grade ${r.grade}, version ${r.version}`, group: r.grade, size: 5, detail: [["When", minute(r.at)]] }))} lines={[{ label: "Skill", color: "var(--text-4)", width: 1.4, points: old.map((r, i) => ({ x: i + 1, y: r.skill })) }]} groupColors={{ A: "var(--up)", B: "var(--up)", C: "var(--warn)", D: "var(--down)", F: "var(--down)" }} refY={[{ y: 0, color: "var(--line-3)" }]} xLabel="Validation" yLabel="Skill Sharpe" height={190} formatX={(x) => String(Math.round(x))} formatY={f2} /> : null}
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><Th s={sort} k="at">When</Th><Th s={sort} k="version">Version</Th><th scope="col">Profile</th>{many ? <th scope="col">Period</th> : null}<Th s={sort} k="grade">Grade</Th><Th s={sort} k="skill">Skill</Th><th scope="col" className="ch-set">Changed</th><th scope="col">Compare</th></tr></thead><tbody>{listed.map((r) => <tr key={r.job_id} data-on={r.job_id === m.run?.id || undefined}><th scope="row"><Link href={`/studio/validate?run=${r.job_id}`}>{minute(r.at)}</Link></th><td>{r.version}</td><td>{r.profile.replace(/^./, (c) => c.toUpperCase())}</td>{many ? <td>{r.period.map((d) => d.slice(0, 4)).join(" to ")}</td> : null}<td title={r.reason}>{r.grade}</td><td>{f2(r.skill)}</td>
        <td className="ch-set va-moves">{r.changed.slice(0, 3).map((c) => <span key={c.test}><Mark status={c.to} />{c.test}</span>)}{r.changed.length > 3 ? <span title={r.changed.slice(3).map((c) => c.test).join(", ")}>and {r.changed.length - 3} more</span> : null}</td><td><input type="checkbox" aria-label={`Compare the validation of ${minute(r.at)}`} checked={two.includes(r.job_id)} onChange={() => setTwo((t) => (t.includes(r.job_id) ? t.filter((x) => x !== r.job_id) : [...t, r.job_id].slice(-2)))} /></td></tr>)}</tbody></table></div>
      {diff ? <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Test</th>{[diff.a, diff.b].map((x) => <th key={x.job_id} scope="col">{minute(x.at)}, {x.grade}</th>)}</tr></thead><tbody>{diff.rows.filter((r) => r.from[0] !== r.to[0] || Math.abs((r.from[1] ?? 0) - (r.to[1] ?? 0)) > 1e-9).sort((a, b) => Number(b.from[0] !== b.to[0]) - Number(a.from[0] !== a.to[0])).map((r) => <tr key={r.test}><th scope="row">{r.test}</th>{[r.from, r.to].map(([s, x], i) => <td key={i}>{s ? <>{shown({ unit: r.unit }, x)} <Mark status={s} /></> : "Not run"}</td>)}</tr>)}</tbody></table></div> : null}
      {done.map((s) => <p key={s.at} className="bd-find"><b>Signed by {s.name}</b>{day(s.at)}, grade {s.grade}{s.note ? `. ${s.note}` : ""}</p>)}
      {v && !done.length ? <form className="va-sign" onSubmit={(e) => { e.preventDefault(); sign(); }}><input className="input sm" aria-label="Name" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} /><input className="input sm" aria-label="Note" placeholder="Note" value={note} onChange={(e) => setNote(e.target.value)} /><button className="btn sm" disabled={!name.trim()}>Sign version {v}</button></form> : null}
    </div>
  );
}
export function Peers({ rows, result }: ViewProps) {
  if (!vmeta(result).strategy?.id || !rows.length) return <Skipped reason="no other saved strategy traded these names" />;
  return <table className="ch-rows"><thead><tr><th scope="col">Saved strategy</th><th scope="col">Moves together</th><th scope="col">Skill together</th></tr></thead><tbody>{rows.map((r) => <tr key={String(r.id)}><th scope="row"><Link href={`/studio/build/${r.id}`}>{String(r.name)}</Link></th><td>{f2(r.together as number)}</td><td data-tone={(r.skill_together as number) > 0.7 ? "down" : undefined}>{f2(r.skill_together as number)}</td></tr>)}</tbody></table>;
}

type Run = { name: string; job_id?: string; status: string; reason?: string };
type Done = { job_id: string; status: string; progress?: number | null; reason?: string | null; grade?: string; skill?: number; why?: string; questions?: Record<string, State> };
/** The same validation for the other saved strategies, best first. */
export function Many({ result, chart }: ViewProps) {
  const m = vmeta(result), [runs, setRuns] = useState<Run[]>([]), [off, setOff] = useState<Set<string>>(new Set()), ids = runs.map((r) => r.job_id).filter(Boolean).join(",");
  const all = useQuery({ queryKey: ["studio", "strategies"], queryFn: () => studio<{ id: string; name: string }[] | { strategies: { id: string; name: string }[] }>("GET", "/strategies") }), list = (Array.isArray(all.data) ? all.data : all.data?.strategies ?? []).filter((s) => s.id !== m.strategy?.id);
  const got = useQuery({ queryKey: ["studio", "validate-many", ids], enabled: !!ids, queryFn: () => studio<Done[]>("GET", `/validation/many?ids=${ids}`), refetchInterval: (q) => (q.state.data?.every((r) => !["queued", "running"].includes(r.status)) ? false : 1500) });
  const go = () => void studio<{ runs: Run[] }>("POST", "/validation/many", { strategies: list.filter((s) => !off.has(s.id)).map((s) => s.id), payload: payloadOf(result) }).then((r) => setRuns(r.runs), (e: Error) => toast.error(e.message));
  const rows = runs.map((r) => ({ ...r, ...(got.data?.find((d) => d.job_id === r.job_id) ?? {}) }) as Run & Partial<Done>).sort((a, b) => (a.grade ?? "Z").localeCompare(b.grade ?? "Z") || (b.skill ?? -9) - (a.skill ?? -9));
  const graded = JSON.stringify(rows.filter((r) => r.grade).map((r) => ({ name: r.name, grade: r.grade, skill: r.skill, reason: r.why })));
  usePublish(result, useMemo(() => { const v = JSON.parse(graded) as Row[]; return v.length ? { many: v } : null; }, [graded]));
  if (!list.length) return <Skipped reason="no other saved strategy" />;
  if (chart) return <>{chart}</>;
  return (
    <div className="rs">{!runs.length ? <><div className="ch-tick">{list.map((s) => <label key={s.id}><input type="checkbox" checked={!off.has(s.id)} onChange={() => setOff((o) => { const n = new Set(o); if (!n.delete(s.id)) n.add(s.id); return n; })} />{s.name}</label>)}</div><button type="button" className="btn sm" style={{ justifySelf: "start" }} disabled={off.size >= list.length} onClick={go}><Play size={12} />Validate them the same way</button></>
      : <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Strategy</th><th scope="col">Grade</th><th scope="col">Skill</th><th scope="col" className="ch-set">Why</th></tr></thead><tbody>{rows.map((r) => <tr key={r.name + r.job_id}><th scope="row">{r.grade ? <Link href={`/studio/validate?run=${r.job_id}`}>{r.name}</Link> : r.name}</th><td>{r.grade ?? ""}</td><td>{isNum(r.skill) ? f2(r.skill) : ""}</td><td className="ch-set va-why">{r.why ?? (r.status === "running" ? `Running, ${Math.round(r.progress ?? 0)}%` : r.status === "queued" ? "Waiting" : r.reason ?? r.status)}</td></tr>)}</tbody></table></div>}</div>
  );
}

type Outside = { grade: string; reason: string; column: string; trades: number; years: number | null; tests: { name: string; status: Status; finding: string }[]; equity: { trade: number; equity: number }[]; stats: { total: number; win_rate: number; average: number; sharpe: number | null; max_drawdown: number; drawdown_95: number } };
/** Trades made anywhere else, put through the tests that need only trades. */
export function TradeList({ result, chart }: ViewProps) {
  const file = useRef<HTMLInputElement>(null), [text, setText] = useState(""), [capital, setCapital] = useState(100_000), [tries, setTries] = useState(1), [r, setR] = useState<Outside | null>(null), [busy, setBusy] = useState(false);
  usePublish(result, useMemo(() => (r ? { trade_list: r.equity, trade_list_tests: r.tests } : null), [r]));
  const go = (t: string) => { setBusy(true); void studio<Outside>("POST", "/validation/trades", { text: t, capital, tries }).then(setR, (e: Error) => { setR(null); toast.error(e.message); }).finally(() => setBusy(false)); };
  return (
    <div className="rs">
      <textarea className="input va-paste" rows={r ? 2 : 5} aria-label="Trades" spellCheck={false} placeholder={"Date, profit\n2024-03-01, 120.50"} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="rs-bar"><button type="button" className="btn sm" disabled={busy || !text.trim()} onClick={() => go(text)}>Check</button><button type="button" className="btn sm ghost" onClick={() => file.current?.click()}><Upload size={12} />Bring in a file</button>
        <label className="rs-field">Capital<input className="input sm num va-cap" type="number" min={1} value={capital} onChange={(e) => setCapital(Math.max(1, Number(e.target.value) || 1))} /></label><label className="rs-field">Versions tried<input className="input sm num" type="number" min={1} value={tries} onChange={(e) => setTries(Math.max(1, Math.round(Number(e.target.value)) || 1))} /></label>
        <input ref={file} type="file" hidden accept=".csv,.txt,.tsv" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void f.text().then((t) => { setText(t); go(t); }); }} /></div>
      {chart ?? (r ? <><div className="va-head"><b className="va-grade" data-g={r.grade}>{r.grade}</b><p>{r.reason.replace(/^./, (c) => c.toUpperCase())}</p></div>
        <div className="ch-split"><XYPlot points={[]} lines={[{ points: r.equity.map((e) => ({ x: e.trade, y: e.equity })), label: "Account", color: "var(--accent)" }]} xLabel="Trade" yLabel="Account" height={220} formatX={(v) => String(Math.round(v))} formatY={(v) => Math.round(v).toLocaleString("en-US")} />
          <table className="ch-rows va-tests"><tbody>{r.tests.map((t) => <tr key={t.name}><th scope="row"><Mark status={t.status} />{t.name}</th><td className="va-find">{t.finding}</td></tr>)}</tbody></table></div>
        <dl className="rs-tiles"><div><dt>Trades</dt><dd className="num">{r.trades.toLocaleString()}</dd></div><div><dt>Won</dt><dd className="num">{pct(r.stats.win_rate, 0)}</dd></div><div><dt>Sharpe</dt><dd className="num">{f2(r.stats.sharpe)}</dd></div><div><dt>Worst fall</dt><dd className="num">{pct(r.stats.max_drawdown, 0)}</dd></div><div><dt>Near worst fall</dt><dd className="num">{pct(r.stats.drawdown_95, 0)}</dd></div></dl></> : null)}
    </div>
  );
}
