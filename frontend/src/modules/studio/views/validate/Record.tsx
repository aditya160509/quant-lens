"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRef, useState } from "react";
import toast from "react-hot-toast";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { Play, Upload } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { studio } from "../../api";
import { f2, payloadOf, vmeta, type Row, type State, type Status } from "./shared";
import { Mark } from "./Verdict";
import "../run/run.css";
import "../sweep/choice.css";
import "./validate.css";

const day = (t: number) => new Date(t * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export function Holdout({ result }: ViewProps) {
  const h = vmeta(result).holdout, rows = (result.charts.holdout ?? []) as Row[];
  if (!h?.from) return <Skipped reason="no days were held back" />;
  const looks = h.looks.length ? <span className="bd-meta">Opened {h.looks.length === 1 ? "once" : `${h.looks.length} times`}, last on {day(h.looks[h.looks.length - 1].at)}</span> : null;
  if (h.status !== "open") return <div className="rs"><p className="ch-say">Sealed from {h.from}</p>{looks}</div>;
  return (
    <div className="rs"><p className="ch-say" data-tone={h.held ? "up" : "down"}>{h.held ? "Inside the range the test expected" : "Below the range the test expected"}</p>
      {rows.length > 1 ? <TimeSeries data={rows} height={220} refLines={[{ y: 1 }]} band={{ lo: "low", hi: "high", label: "Expected, nine in ten" }} series={[{ key: "actual", label: "Hold-out", color: "var(--accent)", width: 2.2 }, { key: "middle", label: "Middle", color: "var(--text-4)", dash: true }]} format={(v) => `${v.toFixed(2)}×`} /> : null}
      <dl className="rs-tiles"><div><dt>Return</dt><dd className="num">{pct(h.return, 1)}</dd></div><div><dt>Sharpe</dt><dd className="num">{f2(h.sharpe)}</dd></div><div><dt>In the test</dt><dd className="num">{f2(h.dev_sharpe)}</dd></div><div><dt>Skill Sharpe</dt><dd className="num">{f2(h.skill)}</dd></div></dl>{looks}</div>
  );
}

type Kept = { job_id: string; at: number; version: number; profile: string; grade: string; reason: string; skill: number; questions: Record<string, State>; changed: { test: string; from: Status; to: Status }[]; old: boolean };
type Signed = { version: number; name: string; note: string; grade: string; at: number };
/** Every validation of this strategy, what changed between them, and who signed. */
export function History({ result }: ViewProps) {
  const m = vmeta(result), sid = m.strategy?.id, q = useQuery({ queryKey: ["studio", "validations", sid], enabled: !!sid, staleTime: 15_000, queryFn: () => studio<{ validations: Kept[]; signed: Signed[]; version: number }>("GET", `/strategies/${sid}/validations`) });
  const [name, setName] = useState(""), [note, setNote] = useState("");
  if (!sid) return <Skipped reason="save the strategy to keep its validations" />;
  if (!q.data) return <span className="bd-meta">{q.error ? (q.error as Error).message : "Loading"}</span>;
  const v = m.strategy?.version, done = q.data.signed.filter((s) => s.version === v);
  const sign = () => void studio("POST", `/strategies/${sid}/sign`, { version: v, name, note }).then(() => { setName(""); setNote(""); void q.refetch(); toast.success("Signed"); }, (e: Error) => toast.error(e.message));
  return (
    <div className="rs">
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">When</th><th scope="col">Version</th><th scope="col">Grade</th><th scope="col">Skill</th><th scope="col" className="ch-set">Changed</th></tr></thead><tbody>{q.data.validations.map((r) => <tr key={r.job_id} data-on={r.job_id === m.run?.id || undefined}><th scope="row"><Link href={`/studio/validate?run=${r.job_id}`}>{day(r.at)}</Link></th><td>{r.version}</td><td title={r.reason}>{r.grade}</td><td>{f2(r.skill)}</td>
        <td className="ch-set va-moves">{r.changed.slice(0, 4).map((c) => <span key={c.test}><Mark status={c.to} />{c.test}</span>)}{r.changed.length > 4 ? <span title={r.changed.slice(4).map((c) => c.test).join(", ")}>and {r.changed.length - 4} more</span> : null}</td></tr>)}</tbody></table></div>
      {done.map((s) => <p key={s.at} className="bd-find"><b>Signed by {s.name}</b>{day(s.at)}, grade {s.grade}{s.note ? `. ${s.note}` : ""}</p>)}
      {v && !done.length ? <form className="va-sign" onSubmit={(e) => { e.preventDefault(); sign(); }}><input className="input" aria-label="Name" placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} /><input className="input" aria-label="Note" placeholder="Note" value={note} onChange={(e) => setNote(e.target.value)} /><button className="btn sm" disabled={!name.trim()}>Sign version {v}</button></form> : null}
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
export function Many({ result }: ViewProps) {
  const m = vmeta(result), [runs, setRuns] = useState<Run[]>([]), [off, setOff] = useState<Set<string>>(new Set()), ids = runs.map((r) => r.job_id).filter(Boolean).join(",");
  const all = useQuery({ queryKey: ["studio", "strategies"], queryFn: () => studio<{ id: string; name: string }[] | { strategies: { id: string; name: string }[] }>("GET", "/strategies") }), list = (Array.isArray(all.data) ? all.data : all.data?.strategies ?? []).filter((s) => s.id !== m.strategy?.id);
  const got = useQuery({ queryKey: ["studio", "validate-many", ids], enabled: !!ids, queryFn: () => studio<Done[]>("GET", `/validation/many?ids=${ids}`), refetchInterval: (q) => (q.state.data?.every((r) => !["queued", "running"].includes(r.status)) ? false : 1500) });
  const go = () => void studio<{ runs: Run[] }>("POST", "/validation/many", { strategies: list.filter((s) => !off.has(s.id)).map((s) => s.id), payload: payloadOf(result) }).then((r) => setRuns(r.runs), (e: Error) => toast.error(e.message));
  const rows = runs.map((r) => ({ ...r, ...(got.data?.find((d) => d.job_id === r.job_id) ?? {}) }) as Run & Partial<Done>).sort((a, b) => (a.grade ?? "Z").localeCompare(b.grade ?? "Z") || (b.skill ?? -9) - (a.skill ?? -9));
  if (!list.length) return <Skipped reason="no other saved strategy" />;
  return (
    <div className="rs">{!runs.length ? <><div className="ch-tick">{list.map((s) => <label key={s.id}><input type="checkbox" checked={!off.has(s.id)} onChange={() => setOff((o) => { const n = new Set(o); if (!n.delete(s.id)) n.add(s.id); return n; })} />{s.name}</label>)}</div><button type="button" className="btn sm" style={{ justifySelf: "start" }} disabled={off.size >= list.length} onClick={go}><Play size={12} />Validate them the same way</button></>
      : <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Strategy</th><th scope="col">Grade</th><th scope="col">Skill</th><th scope="col" className="ch-set">Why</th></tr></thead><tbody>{rows.map((r) => <tr key={r.name + r.job_id}><th scope="row">{r.grade ? <Link href={`/studio/validate?run=${r.job_id}`}>{r.name}</Link> : r.name}</th><td>{r.grade ?? ""}</td><td>{isNum(r.skill) ? f2(r.skill) : ""}</td><td className="ch-set va-why">{r.why ?? (r.status === "running" ? `Running, ${Math.round(r.progress ?? 0)}%` : r.status === "queued" ? "Waiting" : r.reason ?? r.status)}</td></tr>)}</tbody></table></div>}</div>
  );
}

type Outside = { grade: string; reason: string; column: string; trades: number; years: number | null; tests: { name: string; status: Status; finding: string }[]; equity: { trade: number; equity: number }[]; stats: { total: number; win_rate: number; average: number; sharpe: number | null; max_drawdown: number; drawdown_95: number } };
/** Trades made anywhere else, put through the tests that need only trades. */
export function TradeList() {
  const file = useRef<HTMLInputElement>(null), [text, setText] = useState(""), [capital, setCapital] = useState(100_000), [tries, setTries] = useState(1), [r, setR] = useState<Outside | null>(null), [busy, setBusy] = useState(false);
  const go = (t: string) => { setBusy(true); void studio<Outside>("POST", "/validation/trades", { text: t, capital, tries }).then(setR, (e: Error) => { setR(null); toast.error(e.message); }).finally(() => setBusy(false)); };
  return (
    <div className="rs">
      <textarea className="input va-paste" rows={r ? 2 : 5} aria-label="Trades" spellCheck={false} placeholder={"Date, profit\n2024-03-01, 120.50"} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="rs-bar"><button type="button" className="btn sm" disabled={busy || !text.trim()} onClick={() => go(text)}>Check</button><button type="button" className="btn sm ghost" onClick={() => file.current?.click()}><Upload size={12} />Bring in a file</button>
        <label className="rs-field">Capital<input className="input sm num va-cap" type="number" min={1} value={capital} onChange={(e) => setCapital(Math.max(1, Number(e.target.value) || 1))} /></label><label className="rs-field">Versions tried<input className="input sm num" type="number" min={1} value={tries} onChange={(e) => setTries(Math.max(1, Math.round(Number(e.target.value)) || 1))} /></label>
        <input ref={file} type="file" hidden accept=".csv,.txt,.tsv" onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void f.text().then((t) => { setText(t); go(t); }); }} /></div>
      {r ? <><div className="va-head"><b className="va-grade" data-g={r.grade}>{r.grade}</b><p>{r.reason.replace(/^./, (c) => c.toUpperCase())}</p></div>
        <div className="ch-split"><XYPlot points={[]} lines={[{ points: r.equity.map((e) => ({ x: e.trade, y: e.equity })), label: "Account", color: "var(--accent)" }]} xLabel="Trade" yLabel="Account" height={220} formatX={(v) => String(Math.round(v))} formatY={(v) => Math.round(v).toLocaleString("en-US")} />
          <table className="ch-rows va-tests"><tbody>{r.tests.map((t) => <tr key={t.name}><th scope="row"><Mark status={t.status} />{t.name}</th><td className="va-find">{t.finding}</td></tr>)}</tbody></table></div>
        <dl className="rs-tiles"><div><dt>Trades</dt><dd className="num">{r.trades.toLocaleString()}</dd></div><div><dt>Won</dt><dd className="num">{pct(r.stats.win_rate, 0)}</dd></div><div><dt>Sharpe</dt><dd className="num">{f2(r.stats.sharpe)}</dd></div><div><dt>Worst fall</dt><dd className="num">{pct(r.stats.max_drawdown, 0)}</dd></div><div><dt>Near worst fall</dt><dd className="num">{pct(r.stats.drawdown_95, 0)}</dd></div></dl></> : null}
    </div>
  );
}
