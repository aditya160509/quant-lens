"use client";

import { useState, type ReactNode } from "react";
import { BarList } from "@/charts/BarList";
import { Bars } from "@/charts/Bars";
import { SERIES } from "@/charts/core";
import { Distribution } from "@/charts/Distribution";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { StackedArea } from "@/charts/StackedArea";
import { TimeSeries } from "@/charts/TimeSeries";
import { Treemap } from "@/charts/Treemap";
import { XYPlot } from "@/charts/XYPlot";
import { PlotlyChart } from "@/components/ui/plotly-chart";
import { DatePick } from "@/kit/DatePick";
import { SETTINGS, useOptions } from "@/modules/portfolio/card";
import { Card, day, found, Grid, Leads, Pairs, Pick, Ranges, Say, tone, type Row } from "@/modules/portfolio/views/parts";
import { isNum } from "@/modules/research/format";
import type { Fields } from "@/modules/research/outputs/columns";
import type { ViewProps } from "@/modules/research/outputs/types";
import { useOpenName } from "./api";
import { INSIDE } from "./inside";

/** How a card is drawn, as the server says it. The same few shapes serve every page. */
type Line = { key: string; label: string; dash?: boolean; kind?: "line" | "area" | "step" | "bars"; muted?: boolean; left?: boolean; plain?: boolean; fmt?: string; lo?: string; hi?: string; dots?: boolean };
type Col = { key: string; label?: string; fmt?: string; tone?: boolean; heat?: boolean; place?: boolean; wide?: boolean };
type Mark = { y: number; label?: string };
export type Drawn = {
  kind: string; fmt: string; x?: string; y?: string; series?: Line[]; band?: [string, string, string]; refs?: Mark[] | null; regions?: { from: string; to?: string; label?: string }[]; markers?: { date: string; label: string }[]; log?: boolean; log_x?: boolean; limits?: [number | null, number | null]; height?: number; robust?: boolean;
  ribbon?: string; fx?: string; fy?: string; x_said?: string; y_said?: string; label?: string; value?: string; lo?: string; hi?: string; at?: string; mark?: string; band_said?: string; note?: string; zero?: boolean; signed?: boolean; flat?: boolean; a?: string; b?: string; a_said?: string; b_said?: string; top?: number;
  row?: string; col?: string; centered?: boolean; diagonal?: boolean; size?: string; group?: string; said?: string; normal?: boolean; observed?: number; cols?: Col[]; link?: string; rows?: [string, string][]; quadrants?: [string, string, string, string]; name_points?: boolean; outline?: string; dots?: string; dots_y?: string; dots_said?: string; z?: string; sums?: string[]; points?: boolean; even?: boolean;
};
type Lead = [string, string, ("up" | "down")?];
type Detail = { draw?: Record<string, Drawn>; lead?: Record<string, { leads: Lead[]; say?: string }>; choices?: [string, string][]; chosen?: string[] };

const nil = "–", near0 = (s: string) => s.replace(/^-(?=[0.]+(%|×)?$)/, "");
/** How a number is written, by its short name. */
export function writer(fmt = "pct1"): (v: number) => string {
  const m = /^(s?)([a-z]+)(\d?)$/.exec(fmt), plus = m?.[1] === "s", kind = m?.[2] ?? "pct", d = m?.[3] ? Number(m[3]) : 1;
  const base = (v: number): string => {
    if (kind === "pct") return near0(`${(v * 100).toFixed(d)}%`);
    if (kind === "f") return near0(v.toFixed(d));
    if (kind === "int") return Math.round(v).toLocaleString("en-US");
    if (kind === "x") return `${v.toFixed(v < 9.95 ? 1 : 0)}×`;
    if (kind === "money") return v.toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: Math.abs(v) < 100 ? 2 : 0 });
    if (kind === "clock") return `${Math.floor(v / 60)}:${String(Math.round(v % 60)).padStart(2, "0")}`;
    return String(v);
  };
  return (v) => (!isNum(v) ? nil : plus && v > 0 && /[1-9]/.test(base(v)) ? `+${base(v)}` : base(v));
}
/** For axes: no zeros that say nothing. */
const short = (fmt?: string) => { const f = writer(fmt); return (v: number) => f(v).replace(/\.0+(?=%|×|$)/, ""); };
const num = (v: unknown) => (isNum(v) ? v : null);
const refs = (d: Drawn) => (d.refs ?? []).map((r) => ({ y: r.y, label: r.label, dash: true }));

function Picture({ d, rows, fields, open }: { d: Drawn; rows: Row[]; fields?: Fields; open: (name: string) => void }) {
  const f = writer(d.fmt), g = short(d.fmt), t = (k?: string) => (r: Row) => String(r[k ?? ""] ?? ""), n = (k?: string) => (r: Row) => num(r[k ?? ""]);
  const [solid, setSolid] = useState(false);
  if (d.kind === "facts") return <dl className="vo-facts">{(d.rows ?? []).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
  if (!rows.length) return null;
  if (d.kind === "lines") {
    const colours = (d.series ?? []).map((s, i) => ({ ...s, color: s.muted ? "var(--text-4)" : SERIES[i % SERIES.length] }));
    return <TimeSeries data={rows} x={d.x} height={d.height ?? 300} format={g} log={d.log} limits={d.limits} robust={d.robust ?? false} refLines={refs(d)} regions={d.regions} markers={d.markers} pointLabels={d.points} said={typeof d.said === "string" ? d.said : undefined}
      band={d.band ? { lo: d.band[0], hi: d.band[1], label: d.band[2] } : undefined} ribbon={d.ribbon ? { key: d.ribbon, colors: STATES } : undefined}
      series={colours.map(({ fmt, ...s }) => ({ ...s, muted: undefined, width: s.muted ? 1 : undefined, format: fmt ? writer(fmt) : undefined }))} legend={(d.series?.length ?? 0) > 1 || Boolean(d.band)} />;
  }
  if (d.kind === "curve") {
    const x = n(d.x), first = d.series?.find((s) => s.lo && s.hi), dots = d.dots ? rows.filter((r) => isNum(r[d.dots!])).map((r) => ({ x: x(r) ?? 0, y: Number(r[d.dots!]), label: d.dots_said })) : [];
    return <XYPlot points={dots} height={d.height ?? 300} xLabel={d.x_said ?? ""} yLabel="" formatX={writer(d.fx ?? "int")} formatY={g} logX={d.log_x} logY={d.log} limits={d.limits} refY={refs(d)} refX={d.markers?.map((m) => ({ x: Number(m.date), label: m.label }))}
      band={first ? rows.filter((r) => isNum(r[first.lo!]) && isNum(r[first.hi!])).map((r) => ({ x: x(r) ?? 0, lo: Number(r[first.lo!]), hi: Number(r[first.hi!]) })) : undefined}
      lines={(d.series ?? []).map((s, i) => ({ label: s.label, dash: s.dash, muted: s.muted, color: SERIES[i % SERIES.length], points: rows.filter((r) => isNum(r[s.key])).map((r) => ({ x: x(r) ?? 0, y: Number(r[s.key]) })) }))} />;
  }
  if (d.kind === "bars") {
    const list = rows.filter((r) => isNum(r[d.value!]));
    if (d.flat) return <BarList format={f} bars={list.map((r) => ({ label: t(d.label)(r), value: Number(r[d.value!]), note: d.note ? t(d.note)(r) : undefined, tone: d.signed ? tone(r[d.value!]) ?? "accent" : "accent" }))} />;
    return <Bars height={d.height ?? 260} format={f} signed={d.signed ?? false} refLines={refs(d)} limits={d.limits} hideLabels={list.length > 40} valueLabels={list.length <= 14} bars={list.map((r) => ({ label: t(d.label)(r), value: Number(r[d.value!]), lo: n(d.lo)(r), hi: n(d.hi)(r) }))} />;
  }
  if (d.kind === "forest") return <Forest format={f} formatX={g} refX={d.zero === false ? null : 0} rows={rows.filter((r) => isNum(r[d.value!])).map((r) => ({ label: t(d.label)(r), estimate: Number(r[d.value!]), lo: n(d.lo)(r), hi: n(d.hi)(r), tone: d.zero === false ? "accent" as const : undefined, note: d.note && isNum(r[d.note]) ? `${Number(r[d.note]).toLocaleString("en-US")} ${(fields?.[d.note]?.label ?? "").toLowerCase()}` : undefined }))} />;
  if (d.kind === "ranges") return <Ranges band={d.band_said ?? String(d.band ?? "")} mark={d.mark ?? ""} format={f} rows={rows.filter((r) => isNum(r[d.at!]) && isNum(r[d.lo!])).map((r) => ({ label: t(d.label)(r), lo: Number(r[d.lo!]), hi: Number(r[d.hi!]), at: Number(r[d.at!]) }))} />;
  if (d.kind === "pairs") return <Pairs a={d.a_said} b={d.b_said ?? ""} top={d.top} format={f} rows={rows.map((r) => ({ label: t(d.label)(r), a: n(d.a)(r), b: n(d.b)(r) }))} />;
  if (d.kind === "hist") return <Distribution values={rows.map((r) => Number(r[d.value!]))} xLabel={d.said} format={f} normal={d.normal} observed={d.observed ?? null} own height={d.height ?? 240} />;
  if (d.kind === "stack") return <StackedArea data={rows} keys={(d.series ?? []).map((s) => s.key)} labels={Object.fromEntries((d.series ?? []).map((s) => [s.key, s.label]))} colors={Object.fromEntries((d.series ?? []).map((s, i) => [s.key, SERIES[i % SERIES.length]]))} format={f} title="" height={d.height ?? 260} />;
  if (d.kind === "tiles") return <Treemap bare title="" sizeLabel={fields?.[d.size!]?.label ?? ""} format={(v) => `$${v.toLocaleString("en-US", { notation: "compact", maximumFractionDigits: 1 })}`} colorLabel={fields?.[d.value!]?.label} colorFormat={f} colorAggregate="mean" colorScale={d.even ? "sequential" : "diverging"} items={rows.map((r) => ({ label: t(d.label)(r), group: t(d.group)(r), size: Number(r[d.size!]) || 0, colorValue: num(r[d.value!]) ?? undefined }))} />;
  if (d.kind === "scatter") return <XYPlot height={d.height ?? 340} xLabel={d.x_said ?? ""} yLabel={d.y_said ?? ""} formatX={short(d.fx)} formatY={short(d.fy)} logX={d.log_x} logY={d.log} diagonal={d.diagonal} quadrants={d.quadrants} labelPoints={d.name_points ?? rows.length <= 40} refY={refs(d)}
    points={rows.filter((r) => isNum(r[d.x!]) && isNum(r[d.y!])).map((r) => ({ x: Number(r[d.x!]), y: Number(r[d.y!]), label: t(d.label)(r), group: d.group ? t(d.group)(r) : undefined, size: d.size ? num(r[d.size]) ?? undefined : undefined }))} />;
  if (d.kind === "heat" || d.kind === "surface") {
    const down = [...new Set(rows.map(t(d.row)))], over = [...new Set(rows.map(t(d.col)))], at = new Map(rows.map((r) => [`${t(d.row)(r)}|${t(d.col)(r)}`, r])), z = down.map((a) => over.map((b) => num(at.get(`${a}|${b}`)?.[d.value!])));
    if (d.kind === "surface" && solid) return <><Turn on={solid} set={setSolid} /><div className="vo-solid"><PlotlyChart style={{ height: 420 }} className="" config={{ displayModeBar: false, responsive: true }} data={[{ type: "surface", x: over, y: down, z, colorscale: "Viridis", showscale: false, connectgaps: true, hovertemplate: "%{x}<br>%{y}<br>%{z:.1%}<extra></extra>" }]} layout={{ margin: { l: 0, r: 0, t: 0, b: 0 }, paper_bgcolor: "rgba(0,0,0,0)", font: { color: "#9aa0a6", size: 11 }, scene: { camera: { eye: { x: -1.5, y: -1.6, z: 0.9 } }, xaxis: { title: { text: d.x_said ?? "" } }, yaxis: { title: { text: d.y_said ?? "" } }, zaxis: { title: { text: "" }, tickformat: ".0%" } } }} /></div></>;
    return <>{d.kind === "surface" ? <Turn on={solid} set={setSolid} /> : null}<Heatmap rows={down} cols={over} values={z} format={f} centered={d.centered ?? false} outline={d.outline ? (i, j) => Boolean(at.get(`${down[i]}|${over[j]}`)?.[d.outline!]) : undefined} /></>;
  }
  const cols = (d.cols ?? []).map((c) => { const w = c.fmt ? writer(c.fmt) : null; return { key: c.key, label: c.label, tone: c.tone, heat: c.heat, wide: c.wide, write: c.place ? (v: unknown) => <Place v={v} /> : w ? (v: unknown) => (isNum(v) ? w(v) : v === null || v === undefined ? "" : String(v)) : fields?.[c.key]?.unit === "date" ? (v: unknown) => (v ? day(v) : "") : undefined }; });
  return <Grid rows={rows} fields={fields} cols={cols} sums={d.sums} onRow={d.link ? (r) => open(String(r[d.link!])) : undefined} first={d.note ? (r) => <span title={String(r[d.note!] ?? "")}>{String(r[cols[0].key] ?? "")}</span> : undefined} />;
}
const STATES: Record<string, string> = { Calm: "var(--s2)", Normal: "var(--text-4)", Stressed: "var(--s4)" };
const Turn = ({ on, set }: { on: boolean; set: (v: boolean) => void }) => <Pick label="Show as" value={on ? "solid" : "map"} options={[["map", "Map"], ["solid", "3D"]]} onChange={(v) => set(v === "solid")} />;
const Place = ({ v }: { v: unknown }) => (isNum(v) ? <span className="fa-place vo-place"><span><i style={{ left: `${v * 100}%` }} data-far={v < 0.05 || v > 0.95 || undefined} /></span><b>{Math.round(v * 100)}%</b></span> : null);

/** Settings that sit on the card itself. */
function Controls({ card, result, d }: { card: string; result: ViewProps["result"]; d: Detail }) {
  const [o, set] = useOptions(card, result), own = (SETTINGS[card] ?? []).filter((x) => INSIDE.all[card]?.includes(x.key) && (!x.needs || o[x.needs[0]] === x.needs[1]));
  if (!own.length) return null;
  return <div className="vo-own">{own.map((x): ReactNode => {
    const v = o[x.key];
    if (x.kind === "choice") return x.choices!.length > 9 ? <select key={x.key} className="input sm" aria-label={x.label} value={String(v)} onChange={(e) => set({ [x.key]: e.target.value })}>{x.choices!.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select> : <Pick key={x.key} label={x.label} value={String(v)} options={x.choices as [string, string][]} onChange={(k) => set({ [x.key]: k })} />;
    if (x.kind === "switch") return <label key={x.key} className="pf-inline"><input type="checkbox" checked={Boolean(v)} onChange={(e) => set({ [x.key]: e.target.checked })} />{x.label}</label>;
    if (x.key === "inputs" && d.choices) return <div key={x.key} className="vo-chips" role="group" aria-label={x.label}>{d.choices.map(([k, l]) => { const on = d.chosen?.includes(k); return <button key={k} type="button" aria-pressed={on} onClick={() => { const next = on ? d.chosen!.filter((z) => z !== k) : [...(d.chosen ?? []), k]; if (next.length) set({ inputs: next.join(", ") }); }}>{l}</button>; })}</div>;
    if (x.key === "day" || x.key === "date") return <span key={x.key} className="pf-inline">{x.label}<DatePick sm label={x.label} value={String(v ?? "")} empty={x.key === "day" ? "The last one" : "The next Fed day"} onChange={(n) => set({ [x.key]: n ?? "" })} /></span>;
    return <Typed key={`${x.key}${String(v ?? "")}`} label={x.label} value={v} kind={x.kind} unit={x.unit} long={x.key === "text"} onChange={(n) => set({ [x.key]: n })} />;
  })}</div>;
}

/** Text or a number that is taken when the reader is done with it. */
function Typed({ label, value, kind, unit, long, onChange }: { label: string; value: unknown; kind: string; unit?: string; long?: boolean; onChange: (v: unknown) => void }) {
  const share = kind === "share", figure = share || kind === "number", [t, setT] = useState(String(share && isNum(value) ? Number((value * 100).toFixed(4)) : value ?? ""));
  const take = () => { if (!figure) { onChange(t); return; } const n = Number(t.replace(/[%,\s]/g, "")); if (t.trim() && Number.isFinite(n)) onChange(share ? n / 100 : n); };
  if (long) return <label className="vo-long">{label}<textarea className="input" rows={5} spellCheck={false} placeholder={"2026-01-02, 18.5"} value={t} onChange={(e) => setT(e.target.value)} onBlur={take} /><input type="file" accept=".csv,.tsv,.txt" aria-label="Or a file" onChange={(e) => { const f = e.target.files?.[0]; if (f) void f.text().then(onChange); e.target.value = ""; }} /></label>;
  return <label className="pf-inline">{label}<input className={`input sm${figure ? " num" : " vo-names"}`} inputMode={figure ? "decimal" : undefined} spellCheck={false} value={t} onChange={(e) => setT(e.target.value)} onBlur={take} onKeyDown={(e) => { if (e.key === "Enter") take(); }} />{share ? "%" : unit}</label>;
}

/** Any card of the lab. */
export function DrawView({ rows, result, keys, spec, opts }: ViewProps) {
  const card = String(opts?.card ?? keys[0]), d = found<Detail>(result, card) ?? {}, draw = d.draw?.[keys[0]], lead = d.lead?.[keys[0]], open = useOpenName(), second = Boolean(opts?.second), why = (result.meta as { refused?: Record<string, string> }).refused?.[card];
  const own = second ? null : <Controls card={card} result={result} d={d} />;
  if (why) return second ? <Card result={result} card={card}>{() => null}</Card> : <div className="rs">{own}<Card result={result} card={card}>{() => null}</Card></div>;
  return <Card result={result} card={card}>{() => <>
    {lead?.leads?.length ? <Leads items={lead.leads} /> : null}{own}
    {draw ? <Picture d={draw} rows={rows as Row[]} fields={spec?.fields as Fields | undefined} open={open} /> : null}
    {lead?.say ? <Say>{lead.say}</Say> : null}
  </>}</Card>;
}
