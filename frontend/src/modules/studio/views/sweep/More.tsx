"use client";

import { useMemo } from "react";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "../BacktestViews";
import { Use } from "./Choice";
import { cellsOf, metaOf, paramText, paramsOf, type Cell } from "./shared";
import "../run/run.css";
import "./choice.css";

type Extra = {
  together?: { a: string; b: string; share: number; lift_a: number; lift_b: number }[]; starts?: { runs: { start: number; score: number; setting: Record<string, number> }[]; agree: number } | null;
  time?: { each?: number | null; rules?: number; trading?: number; tip?: string | null };
  choice?: { status: string; states?: { fixed: number | null; kinds: { name: string; better: boolean; t: number; sharpe: number | null; now: Record<string, Record<string, number>> }[] } | null };
};
const extra = (r: ViewProps["result"]) => metaOf(r) as unknown as Extra;
const f2 = (v: number | null | undefined) => (isNum(v) ? v.toFixed(2) : "–");
const push = (v: number) => (Math.abs(v) < 0.1 ? "no clear direction" : v > 0 ? "higher is better" : "lower is better");

/** Pairs of parameters that only make sense together, and which way each one pulls. */
export function Together({ result }: ViewProps) {
  const rows = extra(result).together ?? [];
  if (!rows.length) return <Skipped reason="needs two parameters and settings that share values" />;
  const hi = Math.max(0.05, ...rows.map((r) => r.share)), singles = new Map(rows.flatMap((r) => [[r.a, r.lift_a], [r.b, r.lift_b]] as [string, number][]));
  return (
    <div className="rs">
      <table className="ch-rows ch-worth"><thead><tr><th scope="col">Together</th><th scope="col" aria-label="Share" /><th scope="col">Of the score</th></tr></thead>
        <tbody>{rows.slice(0, 8).map((r) => <tr key={r.a + r.b}><th scope="row">{r.a} and {r.b}</th><td className="ch-share"><i style={{ width: `${(r.share / hi) * 100}%` }} /></td><td>{pct(r.share, 0)}</td></tr>)}</tbody></table>
      <table className="ch-rows"><tbody>{[...singles].map(([n, v]) => <tr key={n}><th scope="row">{n}</th><td>{push(v)}</td></tr>)}</tbody></table>
    </div>
  );
}

/** The best setting of every style: how long it holds against how often it trades. */
export function Styles({ result }: ViewProps) {
  const cells = cellsOf(result);
  const grid = useMemo(() => {
    const ok = cells.filter((c) => isNum(c.score) && isNum(c.holding) && isNum(c.trades_a_year));
    const cuts = (k: string) => { const v = ok.map((c) => c[k] as number).sort((a, b) => a - b), at = (q: number) => v[Math.min(v.length - 1, Math.floor(q * v.length))]; return [...new Set([at(0), at(0.25), at(0.5), at(0.75), v[v.length - 1]])]; };
    if (ok.length < 12) return null;
    const xs = cuts("trades_a_year"), ys = cuts("holding"), bin = (v: number, c: number[]) => Math.max(0, Math.min(c.length - 2, c.findIndex((x, i) => i > 0 && v <= x) - 1));
    if (xs.length < 3 || ys.length < 3) return null;
    const best: (Cell | null)[][] = ys.slice(1).map(() => xs.slice(1).map(() => null));
    for (const c of ok) { const i = bin(c.holding as number, ys), j = bin(c.trades_a_year as number, xs), old = best[i][j]; if (!old || (c.score as number) > (old.score as number)) best[i][j] = c; }
    const v = best.flat().filter((c): c is Cell => !!c).map((c) => c.score as number);
    return { xs, ys, best, lo: Math.min(...v), hi: Math.max(...v) };
  }, [cells]);
  if (!grid) return <Skipped reason="every setting holds and trades alike" />;
  const q = (v: number) => Math.min(9, Math.max(1, Math.ceil(((v - grid.lo) / (grid.hi - grid.lo || 1)) * 9))), round = (v: number) => (v < 10 ? Number(v.toFixed(1)) : Math.round(v)), span = (c: number[], i: number) => `${round(c[i])} to ${round(c[i + 1])}`;
  return (
    <div className="rs-scroll"><table className="ch-when ch-styles"><thead><tr><th scope="col">Sessions held</th>{grid.best[0].map((_, j) => <th key={j} scope="col">{span(grid.xs, j)} trades a year</th>)}</tr></thead>
      <tbody>{grid.best.map((row, i) => <tr key={i}><th scope="row">{span(grid.ys, i)}</th>{row.map((c, j) => <td key={j}>{c ? <div data-strong={q(c.score as number) >= 6} style={{ background: `var(--q${q(c.score as number)})` }}><b className="num">{f2(c.score as number)}</b><span className="num">{paramText(paramsOf(result, c))}</span><Use result={result} setting={paramsOf(result, c)} /></div> : null}</td>)}</tr>)}</tbody></table></div>
  );
}

/** A setting of its own for each market state, kept only when it beats one setting for every day. */
export function MarketStates({ result }: ViewProps) {
  const s = extra(result).choice?.states;
  if (!s) return <Skipped reason="needs a benchmark" />;
  const won = s.kinds.filter((k) => k.better);
  return (
    <div className="rs">
      <p className="ch-say" data-tone={won.length ? "up" : undefined}>{won.length ? "Switch settings with the market" : "Stay with one setting for every day"}</p>
      <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">State known the day before</th><th scope="col">Sharpe</th><th scope="col">t against one setting</th><th scope="col" className="ch-set">Settings now</th></tr></thead><tbody>
        <tr><th scope="row">One setting</th><td>{f2(s.fixed)}</td><td /><td /></tr>
        {s.kinds.map((k) => <tr key={k.name}><th scope="row">{k.name}</th><td>{f2(k.sharpe)}</td><td data-tone={k.better ? "up" : undefined}>{k.t.toFixed(2)}</td><td className="ch-set">{Object.entries(k.now).map(([w, p]) => `${w}: ${paramText(p)}`).join("; ")}</td></tr>)}
      </tbody></table></div>
    </div>
  );
}

/** How the search itself went: whether separate starts agree, and where the time was spent. */
export function SearchRun({ result }: ViewProps) {
  const m = metaOf(result);
  if (m.source) return <Skipped reason="these results came from another program" />;
  const e = extra(result), t = e.time, total = (t?.rules ?? 0) + (t?.trading ?? 0);
  return (
    <div className="rs">
      {e.starts ? <><p className="ch-say" data-tone={e.starts.agree >= Math.ceil(e.starts.runs.length * 0.6) ? "up" : "down"}>{e.starts.agree} of {e.starts.runs.length} starts ended on the same hill</p>
        <table className="ch-rows"><tbody>{e.starts.runs.map((r) => <tr key={r.start}><th scope="row">Start {r.start}</th><td className="ch-set">{paramText(r.setting)}</td><td>{f2(r.score)}</td></tr>)}</tbody></table></> : null}
      <dl className="rs-tiles">
        <div><dt>Settings a second</dt><dd className="num">{Math.round((m.cells - m.cached) / Math.max((m as unknown as { searched?: number }).searched ?? m.seconds, 0.001)).toLocaleString()}</dd></div>
        <div><dt>From memory</dt><dd className="num">{m.cached.toLocaleString()}</dd></div>
        <div><dt>Cores</dt><dd className="num">{m.cores}</dd></div>
        {total ? <div title={t?.tip ?? undefined}><dt>Time in rules</dt><dd className="num">{pct((t?.rules ?? 0) / total, 0)}</dd></div> : null}
      </dl>
      {m.seconds > 20 && t?.tip ? <p className="bd-meta">{t.tip}</p> : null}
    </div>
  );
}
