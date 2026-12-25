"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { ChevronRight } from "@/kit/icons";
import { Spark } from "@/charts/RankList";
import { TimeSeries } from "@/charts/TimeSeries";
import { featureHref } from "@/modules/research/catalog";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { usePanel } from "../api";
import { metaOf, useOptions } from "../card";
import { said } from "../edit/Measures";
import { Card, day, dollars, found, gained, Grid, Leads, Pairs, pct, Pick, pts, Say, signed, tone, Unrecorded, type Row } from "./parts";

type Value = { own: boolean; gain: number; apart: number; benchmark: string; return: number; yearly: number | null; own_rate: number | null; from: string; unrecorded?: number; marks?: { date: string; label: string }[] };
const SPANS: [string, string][] = [["1m", "1M"], ["6m", "6M"], ["ytd", "YTD"], ["1y", "1Y"], ["3y", "3Y"], ["5y", "5Y"], ["all", "All"]];

/** Each mark on the drawn day nearest to its own. */
function marked(rows: Row[], marks: { date: string; label: string }[]): Row[] {
  if (!marks.length) return rows;
  const by = new Map<number, string[]>(), days = rows.map((r) => String(r.date));
  for (const m of marks) { const i = days.findIndex((d) => d >= m.date); if (i >= 0) by.set(i, [...(by.get(i) ?? []), m.label]); }
  return rows.map((r, i) => (by.has(i) ? { ...r, mark: true, said: by.get(i)!.join(", ") } : r));
}

export function ValueLine({ rows, result }: ViewProps) {
  const [o, set] = useOptions("value", result), d = found<Value>(result, "value");
  return <Card result={result} card="value">{() => d ? <>
    <div className="pf-top"><Leads items={[[gained(d.gain), d.own ? "Gain" : "Change in value", tone(d.gain)], [signed(d.return, 1), "Return"], [gained(d.apart), `Against ${d.benchmark}`, tone(d.apart)]]} />
      <Pick label="Period" value={String(o.period)} options={SPANS} onChange={(period) => set({ period })} /></div>
    <TimeSeries data={marked(rows, d.marks ?? [])} highlight="mark" said="said" height={332} format={dollars} directLabels series={[{ key: "value", label: "Portfolio", color: "var(--s1)", width: 2 }, { key: "benchmark", label: d.benchmark, color: "var(--text-3)" }]} />
    <Unrecorded cash={d.unrecorded} />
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
type Held = { spark: Record<string, number[]>; targets: boolean; costs: boolean; groups: string[]; accounts?: boolean; tags?: boolean; own?: { key: string; label: string; unit: string }[] };
/** Holdings added up by one or two things. A day's move is weighted by what each was worth the day before. */
export function addUp(rows: Row[], by: string[]): Row[] {
  const out = new Map<string, Row[]>(), sum = (rs: Row[], k: string) => (rs.some((r) => isNum(r[k])) ? rs.reduce((s, r) => s + (isNum(r[k]) ? (r[k] as number) : 0), 0) : null);
  for (const r of rows) { const key = by.map((k) => String(r[k] || (r.ref ? "None" : "Cash"))).filter((v, i, a) => a.indexOf(v) === i).join(", "); out.set(key, [...(out.get(key) ?? []), r]); }
  return [...out.entries()].map(([name, rs]) => { const value = sum(rs, "value") ?? 0, was = rs.reduce((s, r) => s + Number(r.value) / (1 + (Number(r.day) || 0)), 0), gain = sum(rs, "gain"), paid = rs.reduce((s, r) => s + (isNum(r.gain) ? Number(r.value) - r.gain : 0), 0); return { name, value, weight: sum(rs, "weight"), target: sum(rs, "target"), drift: sum(rs, "drift"), day: was ? value / was - 1 : 0, gain, gain_share: gain !== null && paid > 0 ? gain / paid : null, risk: sum(rs, "risk") }; }).sort((a, b) => b.value - a.value);
}
export function Holdings({ rows, result, spec }: ViewProps) {
  const [o, set] = useOptions("holdings", result), d = found<Held>(result, "holdings"), by = String(o.by ?? ""), then = String(o.then ?? ""), [open, setOpen] = useState<string | null>(null);
  const ways: [string, string][] = [["", "Each holding"], ...((d?.groups.length ?? 0) > 1 ? [["group", "Group"] as [string, string]] : []), ...(d?.accounts ? [["account", "Account"] as [string, string]] : []), ...(d?.tags ? [["tags", "Tags"] as [string, string]] : [])], known = (k: string) => (ways.some(([w]) => w === k) ? k : "");
  const keys = [known(by), known(then)].filter((k, i, a) => k && a.indexOf(k) === i), groups = keys.length ? addUp(rows, keys) : [], inside = open !== null ? rows.filter((r) => addUp([r], keys)[0].name === open) : [];
  const cols = (each: boolean) => H.filter((k) => (d?.targets || !["target", "drift"].includes(k)) && (d?.costs || !["gain", "gain_share"].includes(k)) && (each || k !== "year")).map((k) => k === "drift" ? { key: k, write: (v: unknown) => pts(v) } : k === "day" || k === "gain_share" || k === "year" ? { key: k, tone: true, write: (v: unknown, r: Row) => (k === "year" && d?.spark[String(r.ref)] ? <span className="pf-spark"><Spark values={d.spark[String(r.ref)]} width={64} height={20} />{signed(v)}</span> : signed(v, 1)) } : k === "gain" ? { key: k, tone: true, write: (v: unknown) => gained(v) } : k === "weight" || k === "risk" ? { key: k, heat: true } : k);
  const own = (d?.own ?? []).map((m) => ({ key: m.key, label: m.label, write: (v: unknown) => (isNum(v) ? said(m.unit, v) : "") }));
  return <Card result={result} card="holdings">{() => <>
    {ways.length > 2 ? <div className="pf-foot"><Pick label="Add up by" value={known(by)} options={ways} onChange={(v) => { set({ by: v, then: "" }); setOpen(null); }} />
      {keys.length && ways.length > 3 ? <select className="input sm pf-self" aria-label="Then by" value={known(then)} onChange={(e) => { set({ then: e.target.value }); setOpen(null); }}><option value="">and nothing else</option>{ways.filter(([k]) => k && k !== by).map(([k, l]) => <option key={k} value={k}>and {l.toLowerCase()}</option>)}</select> : null}</div> : null}
    {keys.length ? <Grid label="Holdings added up" rows={groups} fields={spec?.fields} cols={cols(false)} on={(r) => r.name === open} onRow={(r) => setOpen(r.name === open ? null : String(r.name))} /> : null}
    {!keys.length || open !== null ? <Grid label="Holdings" sums={["value", "weight", "target", "gain", "risk"]} rows={keys.length ? inside : rows} fields={spec?.fields} cols={[...cols(true), ...own]} /> : null}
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
  const [o, set] = useOptions("changes", result), d = found<Changes>(result, "changes");
  return <Card result={result} card="changes">{() => d ? <>
    <Pick label="Since" value={String(o.since)} options={[["day", "Day"], ["week", "Week"], ["month", "Month"], ["visit", "Last visit"]]} onChange={(since) => set({ since })} />
    {d.days ? <Leads items={[[gained(d.money), `Since ${day(d.from)}`, tone(d.money)], [signed(d.move, 1), `${d.benchmark_name} ${signed(d.benchmark, 1)}`]]} />
      : <Say>{d.visit ? `No trading day since your last visit on ${day(d.visit)}.` : "This is your first visit, so there is nothing to compare with yet."}</Say>}
    {d.edits.length ? <Say>{`You changed ${d.edits.join(", ")}.`}</Say> : null}
    {d.days ? <Pairs tones b="Money" format={gained} rows={rows.slice(0, 8).map((r) => ({ label: String(r.name), b: r.money as number }))} /> : null}
  </> : null}</Card>;
}

export function GuardView({ rows, result }: ViewProps) {
  const open = usePanel((s) => s.open), id = metaOf(result).portfolio.id, text = (r: Row, v: unknown) => said(String(r.unit), v);
  return <Card result={result} card="guard">{() => rows.length ? (
    <ul className="pf-guard">{rows.map((r) => <li key={String(r.name)} data-over={r.ok === false || undefined}>
      <span>{String(r.name)}{r.who ? <em>{String(r.who)}</em> : null}</span><span className="num">{text(r, r.now)} of {text(r, r.set)}</span>
      <i aria-hidden="true"><b style={{ width: `${Math.min(100, Number(r.used) * 100)}%` }} /></i></li>)}</ul>
  ) : <div className="pf-none"><Say>No limits set.</Say><button type="button" className="btn sm" onClick={() => open({ kind: "edit", id })}>Set limits</button></div>}</Card>;
}
