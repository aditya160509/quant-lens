"use client";

import { Settings2, X } from "@/kit/icons";
import { useMemo, useState } from "react";
import { SERIES } from "@/charts/core";
import { Distribution } from "@/charts/Distribution";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { useShots } from "../chart/shots";
import { Empty } from "./DevParts";
import { StatStrip } from "./RunSummary";
import type { QuickRun } from "./devTypes";
import { drawdown, monthly, returns, rollingSharpe, stats, topDrawdowns } from "./devStats";

const SECTIONS = ["Statistics", "Monthly returns", "Drawdown", "Rolling Sharpe", "Distribution", "Charts"] as const;
const KEY = "studio:dev:tearsheet";
const pc = (v: number | null | undefined) => (v == null ? "–" : `${(v * 100).toFixed(1).replace("-", "−")}%`);
const fx = (v: number | null | undefined) => (v == null ? "–" : v.toFixed(2).replace("-", "−"));
const ANNUAL = "Annualised over 252 periods a year with a zero risk-free rate";
const TIPS: Record<string, string> = { CAGR: "Compound annual growth from first to last equity, by calendar days", Sharpe: ANNUAL, Sortino: `${ANNUAL}; downside deviation only`, Calmar: "CAGR over max drawdown", Volatility: ANNUAL };
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** One scrollable page over a finished run: statistics, monthly returns, drawdowns, rolling Sharpe, return distribution. */
export function DevTearsheet({ quick, strategy }: { quick: QuickRun | null; strategy: string }) {
  const all = useShots((s) => s.shots), drop = useShots((s) => s.drop), shots = all.filter((s) => s.strategy === strategy);
  const [off, setOff] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem(KEY) ?? "[]"); } catch { return []; } });
  const toggle = (s: string) => setOff((o) => { const n = o.includes(s) ? o.filter((x) => x !== s) : [...o, s]; try { localStorage.setItem(KEY, JSON.stringify(n)); } catch { /* blocked */ } return n; });
  const eq = useMemo(() => (quick?.result?.charts?.equity_curve ?? []).map((p) => ({ date: p.date, value: p.strategy })), [quick]);
  const s = useMemo(() => (eq.length > 1 ? stats(eq) : null), [eq]);
  const mo = useMemo(() => monthly(eq), [eq]);
  const dd = useMemo(() => drawdown(eq), [eq]);
  const worst = useMemo(() => topDrawdowns(eq), [eq]);
  const roll = useMemo(() => rollingSharpe(eq), [eq]);
  // Win rate and profit factor come from the run itself, so they match Overview (closed trades only).
  const x = quick?.result?.meta?.metrics ?? {};
  const on = (n: string) => !off.includes(n);
  const pictures = on("Charts") ? shots.map((p) => <figure key={p.id} className="dv-plot dv-shot"><figcaption><b>{p.title}</b><button type="button" className="icon-btn" aria-label={`Remove ${p.title}`} title="Remove" onClick={() => drop(p.id)}><X size={14} /></button></figcaption><img src={p.src} alt={`Chart of ${p.title}`} /></figure>) : null;
  if (!s) return shots.length ? <div className="dv-tear">{pictures}</div> : <Empty text="The tearsheet comes from a finished run" />;
  const cards: [string, string][] = [["CAGR", pc(s.cagr)], ["Sharpe", fx(s.sharpe)], ["Sortino", fx(s.sortino)], ["Max drawdown", pc(s.maxdd)], ["Calmar", fx(s.calmar)], ["Volatility", pc(s.vol)], ["Best day", pc(s.best)], ["Worst day", pc(s.worst)],
    ["Win rate", pc(x.win_rate)], ["Profit factor", fx(x.profit_factor)]];
  return (
    <div className="dv-tear">
      <details className="dv-view dv-gear" onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) e.currentTarget.open = false; }}>
        <summary className="icon-btn" aria-label="Sections" title="Sections"><Settings2 size={14} /></summary>
        <div className="dv-menu" role="menu">{SECTIONS.map((n) => <button key={n} role="menuitemcheckbox" aria-checked={on(n)} onClick={() => toggle(n)}>{n}</button>)}</div>
      </details>
      {on("Statistics") ? <StatStrip stats={cards.map(([label, value]) => ({ label, value, title: TIPS[label] }))} /> : null}
      {on("Monthly returns") && mo.years.length ? <div className="dv-plot"><b>Monthly returns</b><Heatmap rows={mo.years} cols={MONTHS} values={mo.values} format={pc} /></div> : null}
      {on("Drawdown") ? <div className="dv-plot"><b>Underwater</b>
        <TimeSeries data={dd} height={160} format={pc} legend={false} series={[{ key: "dd", label: "Drawdown", kind: "area", color: "var(--down)" }]} />
        <DataTable rows={worst.map((d, i) => ({ rank: i + 1, drawdown: d.depth, start: d.start, trough: d.trough, recovered: d.end ?? "open", days: Math.round(d.days) }))} /></div> : null}
      {on("Rolling Sharpe") && roll.length ? <div className="dv-plot"><b>Rolling Sharpe, 63 days</b><TimeSeries data={roll} height={160} series={[{ key: "sharpe", label: "Sharpe", color: SERIES[0] }]} refLines={[{ y: 0 }]} /></div> : null}
      {pictures}
      {on("Distribution") ? <div className="dv-plot"><b>Daily returns</b><Distribution values={returns(eq)} xLabel="Daily return" height={180} /></div> : null}
    </div>
  );
}
