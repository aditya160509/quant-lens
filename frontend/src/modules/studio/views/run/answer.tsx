"use client";

import type { ReactNode } from "react";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { money } from "../../leads";
import { Skipped } from "../BacktestViews";
import type { Asked } from "../validate/card";
import "../sweep/choice.css";
import "../validate/validate.css";
import "./run.css";
import "./asks.css";

export type Rows = ViewProps["rows"];
export type Measured = { sharpe: number; cagr: number; max_drawdown: number; trades: number };
export const table = (r: FeatureResult, key: string) => (r.tables[key] ?? r.charts[key] ?? []) as Rows;
/** What the question found besides its rows. */
export const found = <T,>(r: FeatureResult, key: string) => (r.meta as Record<string, unknown>)[key] as T | undefined;
export const n = (v: unknown) => (isNum(v) ? v : NaN);
export const f2 = (v: unknown) => (isNum(v) ? v.toFixed(2) : "–");
export const share = (v: unknown, d?: number) => (isNum(v) ? pct(v, d ?? (Math.abs(v) < 0.1 ? 1 : 0)) : "–");
export const signed = (v: unknown, d?: number) => (isNum(v) ? `${v > 0 ? "+" : ""}${share(v, d)}` : "–");
export const cash = (v: unknown) => (isNum(v) ? money(v) : "–");
export const tone = (v: unknown) => (isNum(v) && v !== 0 ? (v > 0 ? "up" : "down") : undefined);
export const whole = (v: unknown) => (isNum(v) ? Math.round(v).toLocaleString("en-US") : "–");
/** Three significant figures without an exponent. */
export const fig = (v: unknown) => (isNum(v) ? (Math.abs(v) >= 1e6 ? money(v).replace("$", "") : Number(v.toPrecision(3)).toLocaleString("en-US", { maximumFractionDigits: 6 })) : "–");

/** Holds a card's place while its question is worked out, and says why when it cannot be. */
export function Answer({ result, height = 220, children }: { result: FeatureResult; height?: number; children: () => ReactNode }) {
  const a = found<Asked>(result, "asked");
  if (a?.error) return <Skipped reason={a.error.replace(/\.? Likely causes:.*$/, "").replace(/^./, (c) => c.toLowerCase())} />;
  if (!a?.ready) return <div className="as-wait" style={{ height }} role="status" aria-label="Working it out"><i /><i /><i /></div>;
  return <>{children()}</>;
}

export type Lead = [value: string, label: string, tone?: string];
/** The few numbers an answer comes down to. */
export const Leads = ({ items }: { items: (Lead | null)[] }) => <div className="tr-lead">{items.filter((x): x is Lead => x !== null).map(([v, l, t]) => <div key={l}><b className="num" data-tone={t}>{v}</b><span>{l}</span></div>)}</div>;

/** A bar either side of a centre line, for a column of a table. */
export const Way = ({ v, most }: { v: number; most: number }) => <span className="as-way" aria-hidden="true"><i style={{ width: `${Math.min(50, (Math.abs(v) / (most || 1)) * 50)}%`, [v < 0 ? "right" : "left"]: "50%", background: v < 0 ? "var(--down)" : "var(--up)" }} /></span>;

/** Accounts measured the same way, one row each, the run's own marked. */
export function Accounts({ rows, name, head, extra = [] }: { rows: Rows; name: string; head: string; extra?: [key: string, label: string, write: (v: unknown) => string][] }) {
  const counted = rows.some((r) => isNum(r.trades));
  return (
    <div className="rs-scroll"><table className="ch-rows"><thead><tr><th scope="col">{head}</th><th scope="col">Sharpe</th><th scope="col">Return a year</th><th scope="col">Worst fall</th>{counted ? <th scope="col">Trades</th> : null}{extra.map(([k, l]) => <th key={k} scope="col">{l}</th>)}</tr></thead>
      <tbody>{rows.map((r) => <tr key={String(r[name])} data-on={r.used === true || undefined}><th scope="row">{String(r[name])}</th><td>{f2(r.sharpe)}</td><td>{share(r.cagr, 1)}</td><td>{share(r.max_drawdown, 0)}</td>{counted ? <td>{whole(r.trades)}</td> : null}{extra.map(([k, , write]) => <td key={k}>{write(r[k])}</td>)}</tr>)}</tbody></table></div>
  );
}

/** One account beside another. */
export function Beside({ was, now, wasLabel = "As tested", nowLabel = "Changed" }: { was: Measured; now: Measured; wasLabel?: string; nowLabel?: string }) {
  const row = (label: string, k: keyof Measured, write: (v: unknown) => string) => <tr key={k}><th scope="row">{label}</th><td>{write(was[k])}</td><td data-tone={k === "trades" || Math.abs(now[k] - was[k]) < 1e-9 ? undefined : now[k] > was[k] ? "up" : "down"}>{write(now[k])}</td></tr>;
  return <table className="ch-rows"><thead><tr><th scope="col" /><th scope="col">{wasLabel}</th><th scope="col">{nowLabel}</th></tr></thead><tbody>{row("Return a year", "cagr", (v) => share(v, 1))}{row("Sharpe", "sharpe", f2)}{row("Worst fall", "max_drawdown", (v) => share(v, 0))}</tbody></table>;
}
