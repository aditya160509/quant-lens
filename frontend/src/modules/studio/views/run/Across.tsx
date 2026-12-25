"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { useChartScope } from "@/charts/ChartScope";
import { Diverging } from "@/charts/Diverging";
import { useWidth } from "@/charts/core";
import { DataTable } from "@/kit/DataTable";
import { RefreshCcw, Upload } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { Fields } from "@/modules/research/outputs/columns";
import { written } from "@/modules/research/outputs/tables";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { metaOf } from "../../types";
import { Skipped } from "../BacktestViews";
import { cash, f2, Leads, n, share, signed, tone, whole, type Rows } from "./answer";

const jobOf = (r: FeatureResult) => (r.meta as { run?: { id?: string } }).run?.id;
const Wait = () => <div className="as-wait" style={{ height: 160 }} role="status" aria-label="Working it out"><i /><i /><i /></div>;

type Idea = { part: string; idea: string; times: number; helped: number; adds: number; best: number; worst: number; strategies: number; each: { strategy: string; rule: string; adds: number }[] };
/** What each kind of rule added every time it went in or came out, over all strategies. */
export function RuleMemory(_: ViewProps) {
  const q = useQuery({ queryKey: ["studio", "rule-memory"], staleTime: 60_000, queryFn: () => studio<{ rows: Idea[]; runs: number }>("GET", "/rules/memory") });
  if (q.error) return <Skipped reason={(q.error as Error).message} />;
  if (!q.data) return <Wait />;
  if (!q.data.rows.length) return <p className="chart-empty">No two of the {q.data.runs} runs differ in one rule alone.</p>;
  return (
    <div className="rs-scroll" style={{ maxHeight: 420, overflowY: "auto" }}><table className="ch-rows"><thead><tr><th scope="col">Kind of rule</th><th scope="col">Times</th><th scope="col">Helped</th><th scope="col">Sharpe added</th><th scope="col">Worst</th><th scope="col">Best</th></tr></thead>
      <tbody>{q.data.rows.map((r) => <tr key={`${r.part}${r.idea}`} title={r.each.map((e) => `${e.strategy}: ${e.rule}, ${e.adds.toFixed(2)}`).join("\n")}><th scope="row" className="as-name"><code className="as-rule">{r.idea}</code><span>{r.part}</span></th><td>{r.times}</td><td>{r.helped}</td><td data-tone={tone(r.adds)}>{r.adds > 0 ? "+" : ""}{f2(r.adds)}</td><td>{f2(r.worst)}</td><td>{f2(r.best)}</td></tr>)}</tbody></table></div>
  );
}

type Since = { version: number; from: string; days: number; return: number; sharpe: number | null; before: number };
/** Every saved version on the days since it was saved. */
export function Followed({ result }: ViewProps) {
  const job = jobOf(result), q = useQuery({ queryKey: ["studio", "followed", job], enabled: !!job, retry: false, staleTime: 60_000, queryFn: () => studio<{ rows: Since[]; kept: number; beats: number | null }>("GET", `/jobs/${job}/followed`) });
  if (q.error) return <Skipped reason={(q.error as Error).message.replace(/\.? Likely causes:/, ":").replace(/^./, (c) => c.toLowerCase())} />;
  if (!q.data) return job ? <Wait /> : <Skipped reason="this run is not saved" />;
  return (
    <div className="rs">{isNum(q.data.beats) ? <Leads items={[[pct(q.data.beats, 0), "of dropped versions beaten by the one kept"]]} /> : null}
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">Version</th><th scope="col">Followed from</th><th scope="col">Days</th><th scope="col">Since</th><th scope="col">Sharpe since</th><th scope="col">A year before</th></tr></thead><tbody>{q.data.rows.map((r) => <tr key={r.version} data-on={r.version === q.data.kept || undefined}><th scope="row">{r.version}{r.version === q.data.kept ? ", kept" : ""}</th><td>{r.from}</td><td>{whole(r.days)}</td><td data-tone={tone(r.return)}>{signed(r.return, 1)}</td><td>{f2(r.sharpe)}</td><td>{share(r.before, 1)}</td></tr>)}</tbody></table></div></div>
  );
}

type Side = { return: number; sharpe: number | null; max_drawdown: number; trades: number };
type Moved = { same: boolean; was: Side; now: Side; names: [number, number]; delisted: [number, number]; trades: Record<string, unknown>[]; data: [string, string] };
const TRADE: Fields = { symbol: { label: "Name", unit: "text", part: "group" }, in: { label: "In", unit: "text", part: "group" }, entry_date: { label: "Bought", unit: "date", part: "x" }, exit_date: { label: "Sold", unit: "date", part: "x" }, pnl: { label: "Profit now", unit: "money", part: "value" }, other_pnl: { label: "Profit then", unit: "money", part: "value" }, gap: { label: "Difference", unit: "money", part: "value" } };
/** The same run on today's prices. */
export function AfterUpdate({ result }: ViewProps) {
  const job = jobOf(result), [d, setD] = useState<Moved | null>(null), [busy, setBusy] = useState(false);
  const go = () => { setBusy(true); void studio<Moved>("POST", `/jobs/${job}/moved`).then(setD, (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  const row = (label: string, k: keyof Side, write: (v: unknown) => string) => <tr key={k}><th scope="row">{label}</th><td>{write(d!.was[k])}</td><td>{write(d!.now[k])}</td></tr>;
  return (
    <div className="rs"><div><button type="button" className="btn sm" disabled={busy || !job} onClick={go}><RefreshCcw size={12} />{busy ? "Running" : "Run on today's prices"}</button></div>
      {d ? d.same ? <p className="as-sum">Nothing moved. The prices are the same.</p> : <><table className="ch-rows"><thead><tr><th scope="col" /><th scope="col">Then</th><th scope="col">Now</th></tr></thead><tbody>{row("Return", "return", (v) => signed(v, 0))}{row("Sharpe", "sharpe", f2)}{row("Worst fall", "max_drawdown", (v) => share(v, 0))}{row("Trades", "trades", whole)}<tr><th scope="row">Names</th><td>{whole(d.names[0])}</td><td>{whole(d.names[1])}</td></tr><tr><th scope="row">Stopped trading</th><td>{whole(d.delisted[0])}</td><td>{whole(d.delisted[1])}</td></tr></tbody></table>
        <DataTable rows={d.trades} opts={{ max: 200, maxHeight: 300, viewKey: "studio-moved", columns: ["symbol", "in", "entry_date", "exit_date", "pnl", "other_pnl", "gap"], ...written(TRADE) }} /></> : null}</div>
  );
}

type Real = { rows: Record<string, unknown>[]; steps?: { step: string; money: number }[]; counts?: Record<string, number>; late?: number; from?: string; to?: string; open?: number };
const REAL: Fields = { symbol: { label: "Name", unit: "text", part: "group" }, what: { label: "Against the test", unit: "text", part: "group" }, entry_date: { label: "Test bought", unit: "date", part: "x" }, real_entry: { label: "You bought", unit: "date", part: "x" }, days_late: { label: "Days late", unit: "days", part: "value" }, entry_cost: { label: "Buying price", unit: "money", part: "value" }, exit_cost: { label: "Selling price", unit: "money", part: "value" }, size_gap: { label: "Size and costs", unit: "money", part: "value" }, pnl: { label: "Test made", unit: "money", part: "value" }, real_pnl: { label: "You made", unit: "money", part: "value" }, gap: { label: "Difference", unit: "money", part: "value" } };
/** The broker's own fills beside the test of the same days. */
export function RealFills({ result }: ViewProps) {
  const job = jobOf(result), client = useQueryClient(), file = useRef<HTMLInputElement>(null), [error, setError] = useState<string | null>(null), key = ["studio", "fills", job], q = useQuery({ queryKey: key, enabled: !!job, retry: false, queryFn: () => studio<Real>("GET", `/jobs/${job}/fills`) }), d = q.data;
  const put = (text: string) => void studio<Real>("PUT", `/jobs/${job}/fills`, { text }).then((r) => { setError(null); client.setQueryData(key, r); }, (e: Error) => setError(e.message));
  return (
    <div className="rs"><div className="as-pick"><input ref={file} type="file" accept=".csv,.txt,.tsv,text/csv" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void f.text().then(put); }} />
      <button type="button" className="btn sm" disabled={!job} onClick={() => file.current?.click()}><Upload size={12} />{d?.rows.length ? "Another file" : "Bring in your broker's fills"}</button>{d?.rows.length ? <button type="button" className="btn sm ghost" onClick={() => put("")}>Remove</button> : null}{d?.from ? <span className="as-sum">{d.from} to {d.to}</span> : null}</div>
      {error ?? q.error ? <p className="bd-find error" role="alert">{error ?? (q.error as Error).message}</p> : null}
      {d?.rows.length && d.steps ? <><Leads items={[[whole(d.counts?.["Same day"] ?? 0), "on the same day"], [whole(d.late), "late", d.late ? "down" : undefined], [whole(d.counts?.Missed ?? 0), "missed", d.counts?.Missed ? "down" : undefined], [whole(d.counts?.["Not in the test"] ?? 0), "not in the test"], d.open ? [whole(d.open), "still open"] : null]} />
        <Diverging rows={d.steps.map((s) => ({ label: s.step, value: s.money }))} format={cash} labelWidth={170} rowHeight={28} />
        <DataTable rows={d.rows} opts={{ max: 2000, maxHeight: 360, viewKey: "studio-real", columns: Object.keys(REAL), hide: ["side", "exit_date", "real_exit"], ...written(REAL) }} /></> : null}</div>
  );
}

type Ask = { part: string; question: string; answer: string | null; own: string | null };
/** An investor's questions about a backtest, answered from the run. Reads as a page; pressing an answer edits it where it stands. */
export function InvestorQuestions({ result }: ViewProps) {
  const job = jobOf(result), client = useQueryClient(), key = ["studio", "questions", job], q = useQuery({ queryKey: key, enabled: !!job, queryFn: () => studio<{ rows: Ask[] }>("GET", `/jobs/${job}/questions`) });
  const put = (question: string, answer: string) => { client.setQueryData<{ rows: Ask[] }>(key, (d) => d && { rows: d.rows.map((r) => (r.question === question ? { ...r, own: answer || null } : r)) }); void studio("PUT", `/jobs/${job}/questions`, { question, answer }).catch((e: Error) => toast.error(e.message)); };
  if (q.error) return <Skipped reason={(q.error as Error).message} />;
  if (!q.data) return job ? <Wait /> : <Skipped reason="this run is not saved" />;
  const parts = [...new Set(q.data.rows.map((r) => r.part))];
  return <div className="as-qa">{parts.map((part) => <section key={part}><h4>{part}</h4><dl>{q.data.rows.filter((r) => r.part === part).map((r) => <Answer key={r.question} ask={r} put={(v) => put(r.question, v)} />)}</dl></section>)}</div>;
}
/** Enter keeps an answer, Shift+Enter starts a line, Escape leaves it as it was. An answer emptied goes back to the run's own. */
function Answer({ ask, put }: { ask: Ask; put: (v: string) => void }) {
  const said = ask.own ?? ask.answer ?? "", [draft, setDraft] = useState<string | null>(null), read = useRef<HTMLButtonElement>(null), dropped = useRef(false);
  const keep = () => { const v = (draft ?? said).trim(); if (!dropped.current && v !== said) put(v === ask.answer ? "" : v); dropped.current = false; setDraft(null); };
  const leave = (e: React.KeyboardEvent<HTMLTextAreaElement>) => { if (e.nativeEvent.isComposing || (e.key !== "Escape" && (e.key !== "Enter" || e.shiftKey))) return; e.preventDefault(); e.stopPropagation(); dropped.current = e.key === "Escape"; e.currentTarget.blur(); setTimeout(() => read.current?.focus()); };
  return <div data-own={ask.own ? "" : undefined}><dt>{ask.question}</dt>
    <dd>{draft === null ? <button ref={read} type="button" data-none={said ? undefined : ""} aria-label={`${said ? "Edit the answer to" : "Answer"}: ${ask.question}`} onClick={() => setDraft(said)}>{said || "Unanswered"}</button>
      : <textarea autoFocus aria-label={ask.question} rows={1} value={draft} onChange={(e) => setDraft(e.target.value)} onFocus={(e) => e.target.setSelectionRange(said.length, said.length)} onBlur={keep} onKeyDown={leave} />}
      {ask.own && ask.answer && draft === null ? <button type="button" className="as-undo" title={ask.answer} onClick={() => put("")}>Use the run's answer</button> : null}</dd></div>;
}

const day = (s: unknown) => Date.parse(`${String(s).slice(0, 10)}T00:00Z`), ROW = 18, HEAD = 92, FALL = 46, HELD = 30, STATE = 8, LEFT = 64;
/** Account, fall, money invested, whether the benchmark is above its 200-day average, and every trade on one clock. A stretch dragged on it is measured by every chart and statistic on the page. */
export function OneClock({ result }: ViewProps) {
  const scope = useChartScope(), [ref, width] = useWidth<HTMLDivElement>(), [drag, setDrag] = useState<[number, number] | null>(null), [at, setAt] = useState<number | null>(null);
  const curve = useMemo(() => (result.charts.equity_curve ?? []) as Rows, [result]), exposure = (result.charts.exposure ?? []) as Rows, trades = useMemo(() => (result.tables.trades ?? []) as Rows, [result]);
  const names = useMemo(() => { const sum = new Map<string, number>(); trades.forEach((t) => sum.set(String(t.symbol), (sum.get(String(t.symbol)) ?? 0) + Math.abs(n(t.pnl)))); return [...sum].sort((a, b) => b[1] - a[1]).slice(0, 24).map(([s]) => s); }, [trades]);
  const market = useMemo(() => { let sum = 0; const out: { from: number; to: number; up: boolean }[] = []; curve.forEach((r, i) => { sum += n(r.benchmark) - (i >= 200 ? n(curve[i - 200].benchmark) : 0); if (i < 199) return; const up = n(r.benchmark) > sum / 200, t = day(r.date), last = out.at(-1); if (last) last.to = t; if (last?.up !== up) out.push({ from: t, to: t, up }); }); return isNum(curve[0]?.benchmark) ? out : []; }, [curve]);
  if (curve.length < 2) return <Skipped reason="the run has no line to draw" />;
  const [t0, t1] = scope?.range ?? [day(curve[0].date), day(curve.at(-1)!.date)], w = Math.max(120, width - LEFT - 8), x = (t: number) => LEFT + ((t - t0) / (t1 - t0 || 1)) * w, back = (px: number) => t0 + (Math.min(Math.max(px - LEFT, 0), w) / w) * (t1 - t0);
  const seen = curve.filter((r) => day(r.date) >= t0 && day(r.date) <= t1), v = seen.map((r) => Math.log(Math.max(n(r.strategy), 1e-9))), lo = Math.min(...v), hi = Math.max(...v);
  let top = -Infinity; const fall = seen.map((r) => { top = Math.max(top, n(r.strategy)); return n(r.strategy) / top - 1; }), deep = Math.min(...fall, -1e-6), y1 = HEAD + 12, y2 = y1 + FALL + 12, y4 = y2 + HELD + 10, y3 = y4 + STATE + 12, high = y3 + names.length * ROW + 20;
  const path = (ys: number[], rows = seen) => rows.map((r, i) => `${i ? "L" : "M"}${x(day(r.date)).toFixed(1)},${ys[i].toFixed(1)}`).join(""), held = exposure.filter((r) => day(r.date) >= t0 && day(r.date) <= t1), most = Math.max(...held.map((r) => n(r.gross)), 0.01);
  const px = (e: React.PointerEvent) => e.clientX - e.currentTarget.getBoundingClientRect().left, now = at === null ? null : seen.reduce((a, r) => (Math.abs(day(r.date) - at) < Math.abs(day(a.date) - at) ? r : a), seen[0]), i = now ? seen.indexOf(now) : -1;
  const years = [...new Set(seen.map((r) => String(r.date).slice(0, 4)))].filter((_, k, a) => k % Math.ceil(a.length / Math.max(3, w / 70)) === 0 && k > 0);
  return (
    <div ref={ref} className="as-clock"><p className="as-sum" role="status">{now ? `${String(now.date)}: ${cash(now.strategy)}, ${pct(fall[i], 1)} from the high` : scope?.range ? <button type="button" className="btn sm ghost" onClick={() => scope.setRange(null)}>Whole run</button> : `${String(curve[0].date)} to ${String(curve.at(-1)!.date)}`}</p>
      <svg width={width || 600} height={high} role="img" aria-label="Account, fall, money invested, market and trades by name" onPointerDown={(e) => { e.currentTarget.setPointerCapture(e.pointerId); const p = back(px(e)); setDrag([p, p]); }} onPointerMove={(e) => { const p = back(px(e)); setAt(p); if (drag) setDrag([drag[0], p]); }} onPointerLeave={() => setAt(null)}
        onPointerUp={() => { if (drag && Math.abs(x(drag[1]) - x(drag[0])) > 8) scope?.setRange([Math.min(...drag), Math.max(...drag)]); setDrag(null); }}>
        {years.map((y) => <g key={y}><line x1={x(day(`${y}-01-01`))} x2={x(day(`${y}-01-01`))} y1={0} y2={high - 18} stroke="var(--grid)" /><text x={x(day(`${y}-01-01`))} y={high - 4} textAnchor="middle" fontSize={10.5} fill="var(--text-4)">{y}</text></g>)}
        {([["Account", 12], ["Fall", y1 + 12], ["Invested", y2 + 12], ["Market", y4 + STATE]] as const).map(([l, y]) => <text key={l} x={0} y={y} fontSize={11} fill="var(--text-3)">{l}</text>)}
        <path d={path(v.map((q) => HEAD - 4 - ((q - lo) / (hi - lo || 1)) * (HEAD - 10)))} fill="none" stroke="var(--accent)" strokeWidth={1.8} />
        <path d={`${path(fall.map((q) => y1 + (q / deep) * FALL))}L${x(day(seen.at(-1)!.date))},${y1}L${x(day(seen[0].date))},${y1}Z`} fill="var(--down)" fillOpacity={0.22} /><path d={path(fall.map((q) => y1 + (q / deep) * FALL))} fill="none" stroke="var(--down)" strokeWidth={1} />
        {held.length ? <path d={`${path(held.map((r) => y2 + HELD - (n(r.gross) / most) * HELD), held)}L${x(day(held.at(-1)!.date))},${y2 + HELD}L${x(day(held[0].date))},${y2 + HELD}Z`} fill="var(--text-4)" fillOpacity={0.3} /> : null}
        {market.filter((m) => m.to >= t0 && m.from <= t1).map((m) => { const a = Math.max(x(m.from), LEFT); return <rect key={m.from} x={a} width={Math.max(1, Math.min(x(m.to), LEFT + w) - a)} y={y4} height={STATE} fill={m.up ? "var(--up)" : "var(--down)"} fillOpacity={0.45}><title>{m.up ? "Above its 200-day average" : "Below its 200-day average"}</title></rect>; })}
        {names.map((s, k) => <g key={s}><text x={0} y={y3 + k * ROW + 12} fontSize={11} fill="var(--text-2)">{s}</text><line x1={LEFT} x2={LEFT + w} y1={y3 + k * ROW + 8.5} y2={y3 + k * ROW + 8.5} stroke="var(--grid)" />
          {trades.filter((t) => t.symbol === s && day(t.exit_date) >= t0 && day(t.entry_date) <= t1).map((t) => { const a = Math.max(x(day(t.entry_date)), LEFT), b = Math.min(x(day(t.exit_date)), LEFT + w); return <rect key={`${String(t.entry_date)}${String(t.exit_date)}${String(t.pnl)}`} x={a} width={Math.max(2, b - a)} y={y3 + k * ROW + 3} height={11} rx={2} fill={n(t.pnl) > 0 ? "var(--up)" : "var(--down)"} fillOpacity={0.8}><title>{`${s}, ${String(t.entry_date)} to ${String(t.exit_date)}: ${signed(t.return, 1)}, ${cash(t.pnl)}`}</title></rect>; })}</g>)}
        {drag ? <rect x={Math.min(x(drag[0]), x(drag[1]))} width={Math.abs(x(drag[1]) - x(drag[0]))} y={0} height={high - 18} fill="var(--accent)" fillOpacity={0.12} /> : null}{at !== null ? <line x1={x(at)} x2={x(at)} y1={0} y2={high - 18} stroke="var(--line-3)" /> : null}</svg></div>
  );
}

type Next = { tries: number; effective: number; needs: number };
type Change = { baseline: string | null; verdict: string | null; why?: string; changed?: string[] };
/** Whether the change since the baseline is real, and what the next try has to reach. */
export function RunVerdict({ result }: { result: FeatureResult }) {
  const m = metaOf(result), sid = m.strategy.id, job = jobOf(result), c = useQuery({ queryKey: ["studio", "change", job], enabled: !!sid && !!job, staleTime: 30_000, retry: false, queryFn: () => studio<Change>("GET", `/jobs/${job}/change`) }).data;
  const need = useQuery({ queryKey: ["studio", "next-try", sid, job], enabled: !!sid, staleTime: 30_000, retry: false, queryFn: () => studio<Next>("GET", `/strategies/${sid}/next-try?years=${(m as { years?: number }).years ?? 10}`) }).data;
  if (!c?.verdict && !need) return null;
  const at = need?.needs.toFixed(2), tone = c?.verdict === "Holds" ? "up" : c?.verdict === "Worse" ? "down" : "warn";
  return <Pop className="rh-btn rh-first" panel end label="The next try" text={c?.verdict ? <><i className="rh-dot" data-tone={tone} aria-hidden />Change: {c.verdict.toLowerCase()}</> : `Next try: ${at}+`}>
    <div className="st-about">
      {c?.verdict && c.why ? <div className="st-limit"><b>Change</b><span>{c.why}</span></div> : null}
      {c?.changed?.length ? <div className="st-limit"><b>Changed</b><span className="st-lines">{c.changed.join("\n")}</span></div> : null}
      {need ? <><div className="st-limit"><b>Next try</b><span>needs a Sharpe of <b className="num">{at}</b> to count</span></div><div className="st-limit"><b>Tries</b><span className="num">{need.tries.toLocaleString()}, worth {need.effective.toLocaleString()} independent ones</span></div></> : null}
    </div></Pop>;
}
