"use client";

import { useMemo } from "react";
import { isNum } from "@/modules/research/format";
import type { FeatureResult, Row } from "@/modules/research/types";
import { RunWarnings } from "../run/RunStats";
import { AnswerText, AnswerTiles } from "./Answer";
import { gridOf } from "./calc";
import { Fan } from "./Fan";
import { SmallMap } from "./Map";
import { cellsOf, chosenOf, fmt, labelOf, metaOf, paramText, presentOf, signOf, valueText } from "./shared";
import "../run/run.css";
import "./sweep.css";

/** A sweep on one page: the choice and why, the map, how it traded, the doubts, and what was asked. Nothing on it needs a click, so it prints and shares as it reads. */
export function SweepReport({ result }: { result: FeatureResult }) {
  const m = metaOf(result), use = m.plateau.status === "plateau" ? m.plateau.centre : m.plateau.best, chosen = chosenOf(result), present = presentOf(result);
  const map = useMemo(() => {
    const { parameters: [x, y = x], ranges } = metaOf(result), v = gridOf(cellsOf(result), ranges, x, y, "score", "best", {}, signOf("score", result)).top.map((r) => r.map((c) => (c ? (c.score as number) : null))), all = v.flat().filter(isNum);
    return { x, y, v, span: [Math.min(...all), Math.max(...all)] as [number, number], any: all.length > 0 };
  }, [result]);
  const settings = (result.meta as { settings?: { costs?: { profile?: string; commission_bps?: number; slippage_bps?: number } } }).settings, costs = settings?.costs, rest = m.parameters.filter((n) => n !== map.x && n !== map.y);
  const asked: [string, string | null | undefined][] = [["Searched", Object.entries(m.ranges).map(([n, [a, b, s]]) => `${n} ${valueText(n, a)} to ${valueText(n, b)}${s ? ` by ${s}` : ""}`).join(", ")], ["Goal", m.objective_label], ["Method", (m as { method_label?: string }).method_label ?? m.method], ["Settings tried", m.cells.toLocaleString()], ["Period", (m as { period?: string[] }).period?.join(" to ")], ["Kept unseen", m.unseen_from ? `from ${m.unseen_from}` : null],
    ["Sealed", m.holdout_from ? `from ${m.holdout_from}` : null], ["Costs", costs ? (costs.profile && costs.profile !== "Custom" ? costs.profile : `${costs.commission_bps ?? 0} bp commission, ${costs.slippage_bps ?? 0} bp slippage`) : null], ["File", m.source ? `${m.source.program}, ${m.source.file}` : null], ["Run", m.run_hash]];
  return (
    <article className="rs sw-report">
      <h2 className="num">{use ? paramText(use) : "No setting stands out"}</h2>
      <AnswerText result={result} />
      <AnswerTiles result={result} />
      <div className="sw-report-two">
        {map.any ? <section><h4>{m.objective_label}{rest.length ? `, with ${rest.join(" and ")} at their best` : ""}</h4><SmallMap x={map.x} y={map.y} ranges={m.ranges} v={map.v} span={map.span} sign={signOf("score", result)} show={fmt("score", result)} scale /></section> : null}
        {((result.charts.curves ?? []) as unknown[]).length > 1 ? <section><h4>Equity of every setting</h4><Fan result={result} height={236} named={[...(present !== chosen ? [{ trial: present, label: "In use now", colour: "var(--text)" }] : []), { trial: chosen, label: "Chosen", colour: "var(--accent)" }]} /></section> : null}
      </div>
      <section><h4>Reasons to doubt it</h4><RunWarnings rows={(result.tables.warnings ?? []) as Row[]} result={result} feature={{ id: "st02", name: labelOf("score", result), description: "", inputs: [], outputs: [] }} keys={["warnings"]} scope="report" /></section>
      <section><h4>What was asked</h4><dl className="rs-kv">{asked.filter(([, v]) => v).map(([k, v]) => <div key={k} data-wide={k === "Searched" || undefined}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl></section>
    </article>
  );
}
