"use client";

import { useState } from "react";
import { TimeSeries } from "@/charts/TimeSeries";
import { Heatmap } from "@/charts/Heatmap";
import { Distribution } from "@/charts/Distribution";
import { XYPlot } from "@/charts/XYPlot";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Skipped } from "./BacktestViews";

type Tile = { test: string; name: string; status: "pass" | "fail" | "skipped"; value: number | null; threshold: string; finding: string; reason: string; weight: number };
type VMeta = { grade: { grade: string; score: number | null; reason: string; cap: string | null }; tiles: Tile[]; next_test: string | null; what_would_change: string[];
  holdout: { status: string; from: string | null; looks: { actor: string; at: number; version: number | null }[]; sharpe?: number; dev_sharpe?: number; return?: number };
  luck: { sharpe: number; lottery_p95: number; effective_trials: number; raw_trials: number };
  power?: { rows: { true_sharpe: number; detected: number }[]; years: number; trades: number; false_positive: number | null; years_for_80pct: Record<string, number> };
  cpcv?: { splits: number; paths: number; median: number; share_positive: number } | null };
const vm = (r: ViewProps["result"]) => r.meta as unknown as VMeta;
const TONE = { pass: "var(--up)", fail: "var(--down)", skipped: "var(--text-4)" };

export function Tiles({ result }: ViewProps) {
  const tiles = vm(result).tiles ?? [];
  return (
    <div className="vt">
      {tiles.map((t) => (
        <div key={t.test} className="vt-tile" style={{ ["--tone" as string]: TONE[t.status] }}>
          <b>{t.name}</b>
          <span className="vt-status">{t.status}</span>
          <p>{t.status === "skipped" ? t.reason : t.finding}</p>
          {t.threshold ? <i>{t.threshold}</i> : null}
        </div>
      ))}
    </div>
  );
}

type Repro = { match: boolean; result_hash: string; reproduced_hash: string; data_version: string; at: number; grade: string | null };

/** Certificate: the server re-runs this validation from its stored settings and compares hashes. */
export function Certificate({ result }: ViewProps) {
  const m = result.meta as unknown as { run?: { id: string }; run_hash: string; result_hash: string; grade: { grade: string; reason: string }; strategy?: { name: string; version: number | null; hypothesis?: string; regime_claim?: string; notes?: string } };
  const notes = ([["Hypothesis", m.strategy?.hypothesis], ["Regime", m.strategy?.regime_claim], ["Notes", m.strategy?.notes]] as const).filter(([, v]) => v?.trim());
  const [r, setR] = useState<Repro | { error: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const go = () => {
    if (!m.run?.id) return;
    setBusy(true);
    void import("../api").then(({ studio }) => studio<Repro>("POST", `/jobs/${m.run!.id}/reproduce`)).then(setR, (e) => setR({ error: e instanceof Error ? e.message : "Failed" })).finally(() => setBusy(false));
  };
  return (
    <div className="rs">
      <dl className="rs-kv"><div><dt>Strategy</dt><dd>{m.strategy?.name}{m.strategy?.version ? ` v${m.strategy.version}` : ""}</dd></div><div><dt>Setup</dt><dd className="num">{m.run_hash}</dd></div><div><dt>Result</dt><dd className="num">{m.result_hash}</dd></div></dl>
      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
        <button className="btn" disabled={busy || !m.run?.id} onClick={go}>{busy ? "Re-running on the server…" : "Reproduce on the server"}</button>
        {r && "error" in r ? <span className="bd-find error"><b>Failed</b>{r.error}</span> : null}
        {r && !("error" in r) ? <span className={`chip ${r.match ? "up" : "down"}`}>{r.match ? `reproduced ${new Date(r.at * 1000).toLocaleDateString()} ✓` : `differs: ${r.reproduced_hash}`}</span> : null}
      </div>
      {notes.map(([k, v]) => <div key={k} className="st-fig"><b>{k}</b><span style={{ whiteSpace: "pre-wrap" }}>{v}</span></div>)}
    </div>
  );
}

/** Walk-forward over window counts × in-sample lengths: efficiency per cell, passing cells outlined. */
export function WfMatrix({ rows, result }: ViewProps) {
  const n = (result.meta as { matrix?: { passed: number; of: number } }).matrix;
  const ws = [...new Set(rows.map((r) => r.windows as number))], xs = [...new Set(rows.map((r) => r.in_sample_x as number))];
  if (!rows.length) return <Skipped reason="needs at least two settings to choose from" />;
  const at = (w: number, x: number) => rows.find((r) => r.windows === w && r.in_sample_x === x);
  return <div className="rs">{n ? <p className="ch-say" data-tone={n.passed < n.of / 2 ? "down" : "up"}>{n.passed} of {n.of} ways to cut the history pass</p> : null}<Heatmap rows={ws.map(String)} cols={xs.map((x) => `${x}×`)} values={ws.map((w) => xs.map((x) => (at(w, x)?.wfe as number | null) ?? null))} format={(v) => pct(v, 0)}
    centered={false} rowTitle="Windows" colTitle="In-sample length vs out-of-sample" outline={(r, c) => at(ws[r], xs[c])?.pass === true} /></div>;
}

/** CPCV: equity of every recombined out-of-sample path. */
export function Cpcv({ rows, result }: ViewProps) {
  const c = vm(result).cpcv;
  if (!c || rows.length < 2) return <Skipped reason="needs at least two settings and six groups of 40 bars" />;
  return (
    <>
      <TimeSeries data={rows} series={Array.from({ length: c.paths }, (_, j) => ({ key: `p${j}`, label: `Path ${j + 1}`, color: "var(--text-3)", width: 1.2 }))} height={240} legend={false} format={(v) => `${((v - 1) * 100).toFixed(0)}%`} />
      <p className="calendar-note">{pct(c.share_positive, 0)} of {c.paths} paths above zero, middle Sharpe {c.median.toFixed(2)}</p>
    </>
  );
}

/** Chance this much history detects a strategy that truly has each Sharpe. */
export function Power({ result }: ViewProps) {
  const p = vm(result).power;
  if (!p) return <Skipped reason="not run" />;
  return (
    <div>
      {p.rows.map((r) => (
        <div key={r.true_sharpe} className="vd-row"><span>True Sharpe {r.true_sharpe.toFixed(2)}</span>
          <span className="vd-bar"><i style={{ width: `${r.detected * 100}%`, background: r.detected >= 0.8 ? "var(--up)" : "var(--text-3)" }} /></span><b>{pct(r.detected, 0)}</b></div>
      ))}
      <p className="calendar-note">{p.years.toFixed(0)} years here; {p.years_for_80pct["0.5"]?.toFixed(0)} are needed to be fairly sure of Sharpe 0.5</p>
    </div>
  );
}

/** PBO detail: logit of the in-sample winner's out-of-sample rank, and the ranks themselves. */
export function PboLogits({ rows }: ViewProps) {
  const v = rows.map((r) => r.logit).filter(isNum);
  if (v.length < 4) return <Skipped reason="needs at least eight settings" />;
  return <Distribution values={v} observed={0} tail="left" xLabel="Logit of the winner's out-of-sample rank; left of 0 = overfit" observedLabel="Median rank" />;
}

export function PboRanks({ rows }: ViewProps) {
  if (rows.length < 4) return <Skipped reason="needs at least eight settings" />;
  return <XYPlot points={rows.map((r) => ({ x: r.is_sharpe as number, y: r.oos_sharpe as number }))} xLabel="Winner's in-sample Sharpe" yLabel="Same setting out of sample" refY={[{ y: 0 }]} diagonal height={240}
    formatX={(v) => v.toFixed(2)} formatY={(v) => v.toFixed(2)} />;
}
