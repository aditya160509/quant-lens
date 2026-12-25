"use client";

import { useState } from "react";
import { Distribution } from "@/charts/Distribution";
import { Heatmap } from "@/charts/Heatmap";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useDo } from "../api";
import { metaOf, useOptions } from "../card";
import { Card, f2, found, Grid, Leads, pct, Pick, Ranges, rowsOf, Say } from "./parts";

export function ResultRisks({ rows, result, spec }: ViewProps) {
  const d = found<{ days: number; benchmark: string }>(result, "result_risks");
  return <Card result={result} card="result_risks">{() => d ? <Grid rows={rows} fields={spec?.fields} on={(r) => r.aimed === true} cols={["risk", ...["now", "then", "equal"].map((key) => ({ key, write: (v: unknown) => pct(v, 1) })), { key: "limit", write: (v) => (isNum(v) ? pct(v, 1) : "") }]} /> : null}</Card>;
}

type Mix = { mix: string; volatility: number; return: number; sharpe: number | null; apart: number; count: number };
type Near = { slack: number; mixes: Mix[]; widest: string; low: number; high: number; sure: number };
/** How far each holding may move with the mix no worse, and a few whole mixes to choose from. */
export function NearView({ rows, result }: ViewProps) {
  const d = found<Near>(result, "near"), act = useDo(), id = metaOf(result).portfolio.id, all = rowsOf(result, "near_mixes"), [at, setAt] = useState("Mix 1"), names = rows.map((r) => String(r.name)), of = (mix: string) => all.filter((r) => r.mix === mix);
  const mix = d?.mixes.some((m) => m.mix === at) ? at : d?.mixes[1]?.mix;
  return <Card result={result} card="near">{() => d ? <>
    <Ranges mark="Chosen" band="As good as it" format={(v) => pct(v, 0)} rows={rows.map((r) => ({ label: String(r.name), lo: Number(r.low), hi: Number(r.high), at: Number(r.then) }))} />
    {d.mixes.length > 1 ? <>
      <Heatmap rows={d.mixes.map((m) => m.mix)} cols={names} values={d.mixes.map((m) => names.map((x) => (of(m.mix).find((r) => r.name === x)?.weight as number) ?? 0))} centered={false} format={(v) => (Math.abs(v) < 0.005 ? "" : (v * 100).toFixed(0))} rowTitle="Percent" onCell={(i) => setAt(d.mixes[i].mix)} />
      <Grid rows={d.mixes} fields={{}} on={(r) => r.mix === mix} onRow={(r) => setAt(String(r.mix))} cols={[{ key: "mix", label: "Mix" }, { key: "volatility", label: "Volatility", write: (v) => pct(v, 1) }, { key: "return", label: "Expected return", write: (v) => pct(v, 1) }, { key: "sharpe", label: "Sharpe", write: f2 }, { key: "count", label: "Holdings" }, { key: "apart", label: "Different by", write: (v) => pct(v, 0) }]} />
      <div className="pf-foot"><button type="button" className="btn sm" onClick={() => void act.targets(id, Object.fromEntries(of(mix!).map((r) => [String(r.ref), Number(r.weight)])), undefined, () => {})}>{`Use ${mix === "Chosen" ? "the chosen mix" : mix} as targets`}</button></div>
    </> : null}
  </> : null}</Card>;
}

const OF = { sharpe: ["Sharpe", f2], yearly: ["Return a year", (v: unknown) => pct(v, 0)], fall: ["Worst fall", (v: unknown) => pct(v, 0)] } as const;
type Random = { drawn: "names" | "weights" | "both"; from: number; size: number; of: keyof typeof OF; own: Record<string, number>; beats: Record<string, number>; middle: Record<string, number>; runs: number; survivors: boolean };
export function RandomView({ rows, result }: ViewProps) {
  const d = found<Random>(result, "random"), [, set] = useOptions("random", result);
  return <Card result={result} card="random">{() => d ? <>
    <div className="pf-top"><Leads items={[[pct(d.beats[d.of], 0), `Of random portfolios did worse by ${d.of === "sharpe" ? "Sharpe ratio" : OF[d.of][0].toLowerCase()}`, d.beats[d.of] > 0.95 ? "up" : d.beats[d.of] < 0.5 ? "down" : undefined], [OF[d.of][1](d.own[d.of]), `Yours, the middle one ${OF[d.of][1](d.middle[d.of])}`]]} />
      <Pick label="Judged by" value={d.of} options={Object.entries(OF).map(([k, v]) => [k as keyof typeof OF, v[0]])} onChange={(of) => set({ of })} /></div>
    <Distribution values={rows.map((r) => Number(r[d.of]))} observed={d.own[d.of]} observedLabel="Yours" xLabel={OF[d.of][0]} format={OF[d.of][1]} height={230} />
    {d.survivors ? <Say>{`Drawn from ${d.from} names that still trade today, so the random ones look better than they could have been.`}</Say> : null}
  </> : null}</Card>;
}
