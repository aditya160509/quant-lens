"use client";

import { Dumbbell } from "@/charts/Dumbbell";
import { XYPlot } from "@/charts/XYPlot";
import { useOptions } from "@/modules/portfolio/card";
import { Card, f2, found, Grid, odds, pct, Pick, signed } from "@/modules/portfolio/views/parts";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOpenFactor } from "../FactorPick";

const p1 = (v: unknown) => (v === null ? "" : signed(v, 1));

export function AllView({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("fl_all", result), go = useOpenFactor();
  return <Card result={result} card="fl_all">{() => <><Pick label="Country" value={String(o.where)} options={[["usa", "United States"], ["india", "India"]]} onChange={(where) => set({ where })} />
    <Grid rows={rows} fields={spec?.fields} label="Factors" onRow={(r) => go(String(r.key))} cols={["name", "theme", "paper", { key: "then", tone: true, write: p1 }, { key: "after", tone: true, write: p1 }, { key: "ten", tone: true, write: p1 }, { key: "sharpe", heat: true, write: f2 }, { key: "luck", write: odds }, { key: "volatility", write: (v) => pct(v, 0) }, { key: "fall", write: (v) => pct(v, 0) }, "ours"]} /></>}</Card>;
}

/** Below the line a factor earned less after its paper than in it. */
export function MapView({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_all">{() => <XYPlot height={560} diagonal robust xLabel="In its paper's years, a year" yLabel="Since it was published" formatX={(v) => pct(v, 0)} formatY={(v) => pct(v, 0)} refY={[{ y: 0, color: "var(--line-3)" }]} points={rows.map((r) => ({ x: Number(r.then), y: Number(r.after), label: String(r.name), detail: [["Theme", String(r.theme)]] }))} />}</Card>;
}

export function ByThemeView({ rows, result }: ViewProps) {
  return <Card result={result} card="fl_all">{() => <Dumbbell shared aLabel="In the papers' years" bLabel="Since" rows={rows.filter((r) => r.then !== null).map((r) => ({ label: `${r.theme}, ${r.count}`, a: Number(r.then), b: Number(r.after), format: (v) => pct(v, 1) }))} />}</Card>;
}
