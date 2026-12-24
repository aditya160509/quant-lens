"use client";

import { Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { studio } from "../api";
import { minMax } from "./devStats";
import { useStyleFilter } from "./StyleFilter";

type TplStats = { status: string; stats: Record<string, { spark?: number[]; total_return?: number; sharpe?: number | null; max_drawdown?: number; trades?: number; symbols?: number; start?: string; end?: string; error?: string }> };
let tplStats: Promise<TplStats> | null = null;
// Polls while the server computes the starters' backtests, backing off and giving up after about two minutes.
const loadTplStats = (tries = 0): Promise<TplStats> => {
  tplStats ??= studio<TplStats>("GET", "/templates/stats").then((r) => { if (r.status !== "ready") { tplStats = null; if (tries >= 12) throw new Error("Starter stats not ready"); return new Promise<TplStats>((ok) => setTimeout(() => ok(loadTplStats(tries + 1)), Math.min(2000 * 1.5 ** tries, 15000))); } return r; }, (e) => { tplStats = null; throw e; });
  return tplStats;
};

export type Starter = { name: string; rule: string; spec: Record<string, unknown>; style?: string };
const signed = (v: number, d = 0) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(d)}%`;

/** What an empty strategy shows in place of the chart: every starter with its own backtest, and the templates the user saved. */
export function Starters({ list, mine, onPick, onDelete }: { list: Starter[]; mine: Starter[]; onPick: (t: Starter) => void; onDelete: (t: Starter) => void }) {
  const { chips, shown } = useStyleFilter(list);
  const [stats, setStats] = useState<TplStats["stats"]>({});
  useEffect(() => { void loadTplStats().then((s) => setStats(s.stats), () => undefined); }, []);
  const card = (t: Starter, own: boolean) => {
    const r = own ? undefined : stats[t.name], line = r?.spark ?? [], [lo, hi] = minMax(line), up = (r?.total_return ?? 0) >= 0;
    return (
      <li key={t.name}>
        <button type="button" title={r?.start ? `${r.symbols} names, ${r.start} to ${r.end}` : undefined} onClick={() => onPick(t)}>
          <b>{t.name}</b><span>{t.rule}</span>
          {line.length > 1 ? <svg viewBox="0 0 100 32" preserveAspectRatio="none" aria-hidden data-up={up || undefined}><path d={`M0 32 ${line.map((v, i) => `L${((i / (line.length - 1)) * 100).toFixed(2)} ${(30 - ((v - lo) / (hi - lo || 1)) * 28).toFixed(2)}`).join(" ")} L100 32Z`} /><polyline points={line.map((v, i) => `${((i / (line.length - 1)) * 100).toFixed(2)},${(30 - ((v - lo) / (hi - lo || 1)) * 28).toFixed(2)}`).join(" ")} /></svg> : <i />}
          {r?.total_return != null ? <dl><div><dt>Return</dt><dd data-up={up || undefined}>{signed(r.total_return)}</dd></div><div><dt>Sharpe</dt><dd>{r.sharpe?.toFixed(2).replace("-", "−") ?? "–"}</dd></div><div><dt>Worst fall</dt><dd>{signed(-Math.abs(r.max_drawdown ?? 0))}</dd></div><div><dt>Trades</dt><dd>{r.trades}</dd></div></dl> : null}
        </button>
        {own ? <button type="button" className="icon-btn" aria-label={`Delete template ${t.name}`} title="Delete" onClick={() => onDelete(t)}><Trash2 size={13} /></button> : null}
      </li>
    );
  };
  return (
    <section className="tp" aria-label="Start from">
      <header><h2>Start from</h2>{chips}</header>
      <ul>{mine.map((t) => card(t, true))}{shown.map((t) => card(t, false))}</ul>
    </section>
  );
}
