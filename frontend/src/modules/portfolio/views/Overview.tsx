"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ChevronRight, Pencil } from "@/kit/icons";
import { Spark } from "@/charts/RankList";
import { TimeSeries } from "@/charts/TimeSeries";
import { featureHref } from "@/modules/research/catalog";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { usePanel } from "../api";
import { metaOf, useOptions } from "../card";
import { Card, day, dollars, found, gained, Grid, Leads, Pairs, pct, Pick, pts, Say, signed, tone, type Row } from "./parts";

type Value = { own: boolean; gain: number; apart: number; benchmark: string; return: number; yearly: number | null; own_rate: number | null; from: string };
const SPANS: [string, string][] = [["1m", "1M"], ["6m", "6M"], ["ytd", "YTD"], ["1y", "1Y"], ["3y", "3Y"], ["5y", "5Y"], ["all", "All"]];

export function ValueLine({ rows, result }: ViewProps) {
  const [o, set] = useOptions("value", result), d = found<Value>(result, "value");
  return <Card result={result} card="value">{() => d ? <>
    <div className="pf-top"><Leads items={[[gained(d.gain), d.own ? "Gain" : "Change in value", tone(d.gain)], [signed(d.return, 1), "Return"], [gained(d.apart), `Against ${d.benchmark}`, tone(d.apart)]]} />
      <Pick label="Period" value={String(o.period)} options={SPANS} onChange={(period) => set({ period })} /></div>
    <TimeSeries data={rows} height={332} format={dollars} directLabels series={[{ key: "value", label: "Portfolio", color: "var(--s1)", width: 2 }, { key: "benchmark", label: d.benchmark, color: "var(--text-3)" }]} />
  </> : null}</Card>;
}

const GO: Record<string, string> = { rebalance: "pfrebalance", risk: "pfrisk", construct: "pfconstruct" };
/** What to do, the most pressing first. Each line opens the place where it is done. */
export function Actions({ rows, result }: ViewProps) {
  const router = useRouter(), open = usePanel((s) => s.open), id = metaOf(result).portfolio.id;
  const go = (to: string) => (to === "edit" ? open({ kind: "edit", id }) : to === "import" ? open({ kind: "import", into: id }) : router.push(featureHref(GO[to] ?? "pfrisk")));
  return <Card result={result} card="actions">{() => rows.length ? (
    <ul className="pf-acts">{rows.map((r) => (
      <li key={String(r.what)}><button type="button" onClick={() => go(String(r.go))}>
        <span><b>{String(r.what)}</b><span>{String(r.why)}</span></span>
        {r.worth ? <span className="num">{dollars(r.worth)}</span> : null}<ChevronRight size={14} aria-hidden /></button></li>))}</ul>
  ) : <Say>Nothing needs doing. Every holding is inside its band and every limit holds.</Say>}</Card>;
}

const H = ["name", "value", "weight", "target", "drift", "day", "gain", "gain_share", "risk", "year"];
export function Holdings({ rows, result, spec }: ViewProps) {
  const d = found<{ spark: Record<string, number[]>; targets: boolean; costs: boolean; groups: string[] }>(result, "holdings"), open = usePanel((s) => s.open), id = metaOf(result).portfolio.id;
  const [group, setGroup] = useState("");
  const cols = H.filter((k) => (d?.targets || !["target", "drift"].includes(k)) && (d?.costs || !["gain", "gain_share"].includes(k)));
  const shown = group ? rows.filter((r) => r.group === group) : rows;
  return <Card result={result} card="holdings">{() => <>
    <div className="pf-top">{(d?.groups.length ?? 0) > 1 ? <Pick label="Group" value={group} options={[["", "All"], ...d!.groups.map((g) => [g, g] as [string, string])]} onChange={setGroup} /> : <span />}
      <button type="button" className="btn sm" onClick={() => open({ kind: "edit", id })}><Pencil size={13} />Edit holdings</button></div>
    <Grid label="Holdings" rows={shown} fields={spec?.fields} cols={cols.map((k) => k === "drift" ? { key: k, write: (v) => pts(v) } : k === "day" || k === "gain_share" || k === "year" ? { key: k, tone: true, write: (v, r) => (k === "year" && d?.spark[String(r.ref)] ? <span className="pf-spark"><Spark values={d.spark[String(r.ref)]} width={64} height={20} />{signed(v)}</span> : signed(v, 1)) } : k === "gain" ? { key: k, tone: true, write: (v) => gained(v) } : k)} />
  </>}</Card>;
}

export function Allocation({ rows, result }: ViewProps) {
  const sum = (list: Row[], k: string) => list.reduce((s, r) => s + Number(r[k] ?? 0), 0), aims = rows.some((r) => isNum(r.target));
  const groups = [...new Set(rows.map((r) => String(r.group)))].map((g) => ({ g, list: rows.filter((r) => r.group === g) })).sort((a, b) => sum(b.list, "weight") - sum(a.list, "weight"));
  const line = (label: string, list: Row[], level?: number) => ({ label, level, a: aims ? sum(list, "target") : undefined, b: sum(list, "weight"), note: dollars(sum(list, "value")) });
  const flat = groups.length < 2 || groups.every((x) => x.list.length < 2);
  return <Card result={result} card="allocation">{() => <Pairs a={aims ? "Target" : undefined} b="Now" format={(v) => pct(v)} rows={flat ? rows.map((r) => line(String(r.name), [r])) : groups.flatMap(({ g, list }) => [line(g, list, 0), ...(rows.length < 24 && list.length > 1 ? list.map((r) => line(String(r.name), [r], 1)) : [])])} />}</Card>;
}

type Changes = { money: number; move: number; benchmark: number; benchmark_name: string; days: number; edits: string[]; from: string; visit: string | null };
export function ChangesView({ rows, result }: ViewProps) {
  const [o, set] = useOptions("changes", result), d = found<Changes>(result, "changes"), most = Math.max(...rows.map((r) => Math.abs(Number(r.money))), 1e-9);
  return <Card result={result} card="changes">{() => d ? <>
    <Pick label="Since" value={String(o.since)} options={[["day", "Day"], ["week", "Week"], ["month", "Month"], ["visit", "Last visit"]]} onChange={(since) => set({ since })} />
    {d.days ? <Leads items={[[gained(d.money), `Since ${day(d.from)}`, tone(d.money)], [signed(d.move, 1), `${d.benchmark_name} ${signed(d.benchmark, 1)}`]]} />
      : <Say>{d.visit ? `No trading day since your last visit on ${day(d.visit)}.` : "This is your first visit, so there is nothing to compare with yet."}</Say>}
    {d.edits.length ? <Say>{`You changed ${d.edits.join(", ")}.`}</Say> : null}
    {d.days ? <ul className="pf-moves">{rows.slice(0, 8).map((r) => <li key={String(r.name)}><span>{String(r.name)}</span><i aria-hidden="true" data-tone={tone(r.money)} style={{ width: `${(Math.abs(Number(r.money)) / most) * 100}%` }} /><span className="num" data-tone={tone(r.money)}>{gained(r.money)}</span></li>)}</ul> : null}
  </> : null}</Card>;
}

export function GuardView({ rows, result }: ViewProps) {
  const open = usePanel((s) => s.open), id = metaOf(result).portfolio.id, text = (r: Row, v: unknown) => (r.unit === "ratio" ? Number(v).toFixed(2) : pct(v, 1));
  return <Card result={result} card="guard">{() => rows.length ? (
    <ul className="pf-guard">{rows.map((r) => <li key={String(r.name)} data-over={r.ok === false || undefined}>
      <span>{String(r.name)}{r.who ? <em>{String(r.who)}</em> : null}</span><span className="num">{text(r, r.now)} of {text(r, r.set)}</span>
      <i aria-hidden="true"><b style={{ width: `${Math.min(100, Number(r.used) * 100)}%` }} /></i></li>)}</ul>
  ) : <div className="pf-none"><Say>No limits set.</Say><button type="button" className="btn sm" onClick={() => open({ kind: "edit", id })}>Set limits</button></div>}</Card>;
}
