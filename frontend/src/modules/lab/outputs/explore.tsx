"use client";

import { useMemo, type ReactNode } from "react";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { Bars } from "@/charts/Bars";
import { CalendarHeatmap } from "@/charts/CalendarHeatmap";
import { SERIES, fmtDate, parseDate } from "@/charts/core";
import { Distribution } from "@/charts/Distribution";
import { Diverging } from "@/charts/Diverging";
import { Dumbbell } from "@/charts/Dumbbell";
import { Forest } from "@/charts/Forest";
import { Heatmap } from "@/charts/Heatmap";
import { Radar } from "@/charts/Radar";
import { RankList } from "@/charts/RankList";
import { Spread } from "@/charts/Spread";
import { StackedArea } from "@/charts/StackedArea";
import { TimeSeries } from "@/charts/TimeSeries";
import { Treemap } from "@/charts/Treemap";
import { Waterfall } from "@/charts/Waterfall";
import { XYPlot } from "@/charts/XYPlot";
import { DataTable } from "@/kit/DataTable";
import { reduce, type Fn } from "@/kit/tableView";
import { isNum } from "../format";
import { FROM, aggregate, calculate, columnsOf, join, keep, nameOf, profile, text, transformed, wide, writer, type Fields, type Formula, type Row, type Transform, type Unit, type Where } from "./columns";

/**
 * Any output drawn as any chart its columns allow, with the data, columns, shape and style chosen by the reader. One engine serves every lab.
 * A chart is a plain object (`ExploreConfig`), so it can be kept per card, saved as a template, shared as a link, or written by an agent.
 */

export type ViewKind = "line" | "area" | "step" | "stacked" | "calendar" | "bars" | "hbars" | "rank" | "dumbbell" | "ranges" | "waterfall" | "radar" | "histogram" | "box" | "violin" | "dots" | "scatter" | "heatmap" | "treemap" | "pivot" | "table";
export type Style = { title?: string; x?: string; y?: string; min?: number; max?: number; log?: boolean; as?: Unit; digits?: number; colors?: Record<string, string>; labels?: boolean; height?: number; notes?: { at: string; text: string }[] };
export type RunRef = { id: string; name: string; /** Its output, when not the same as this card's. */ key?: string };
export type ExploreConfig = {
  kind: ViewKind;
  /** Name of an output the reader built. */
  name?: string;
  /** A script on the run's tables whose last line gives the rows; `source` is then "python". */
  python?: string;
  /** Which output the rows come from, when it is not the card's first. */
  source?: string;
  /** Other outputs of the run added as columns, matched on date or name. */
  also?: string[];
  /** Other finished runs of any strategy drawn with this one. */
  runs?: RunRef[];
  /** Columns worked out from others. */
  formulas?: Formula[];
  where?: Where[];
  x?: string;
  ys?: string[];
  /** Series read on their own scale at the left. */
  left?: string[];
  /** Splits lines, colours points, names rows. */
  group?: string;
  sort?: "none" | "asc" | "desc";
  limit?: number;
  transform?: Transform;
  /** Rows in the moving average. */
  window?: number;
  zeroFill?: boolean;
  /** One small chart per value of this column. */
  facet?: string;
  /** Group rows by a column and reduce numbers before drawing. */
  agg?: { by: string; fn: Fn };
  /** Scatter: the column that sizes each point. */
  size?: string;
  /** Treemap: the column that colours each rectangle. */
  color?: string;
  /** Pivot: how cells reduce. */
  fn?: Fn;
  /** Chart and table side by side. */
  split?: boolean;
  /** Time charts: only the last N days. */
  range?: number;
  /** A marked level drawn across the chart, with its note. */
  ref?: { y: number; note?: string };
  /** One accent colour for every series instead of the palette. */
  mono?: boolean;
  /** Hide the shaded low to high range. */
  bare?: boolean;
  style?: Style;
};

export const VIEW_LABEL: Record<ViewKind, string> = {
  line: "Line", area: "Area", step: "Step", stacked: "Stacked area", calendar: "Calendar", bars: "Columns", hbars: "Bars", rank: "Ranked list", dumbbell: "Dumbbell", ranges: "Ranges", waterfall: "Waterfall", radar: "Radar",
  histogram: "Histogram", box: "Box", violin: "Violin", dots: "Dots", scatter: "Scatter", heatmap: "Heatmap", treemap: "Treemap", pivot: "Pivot", table: "Table",
};
export const KIND_GROUPS: [string, ViewKind[]][] = [["Over time", ["line", "area", "step", "stacked", "calendar"]], ["Compare", ["bars", "hbars", "rank", "dumbbell", "ranges", "waterfall", "radar"]], ["Spread", ["histogram", "box", "violin", "dots", "scatter"]], ["Grid", ["heatmap", "treemap", "pivot", "table"]]];
const LINES = new Set<ViewKind>(["line", "area", "step", "stacked"]), SPREADS = new Set<ViewKind>(["box", "violin", "dots"]);
export const isLine = (k: ViewKind) => LINES.has(k);
export const isSpread = (k: ViewKind) => SPREADS.has(k);

/** Column roles by name, for outputs that do not say what their columns mean. */
const BOUND = /(^|_)(lo|hi|low|high|lower|upper|ci|se|std_err|stderr|p|p_value|pval|n|count|obs|run|seed|id)(_|$|\d)/i;
const PRIMARY = /(beta|coef|estimate|effect|return|ret|spread|alpha|lambda|premium|value|sharpe|skill|t_stat|tstat|ic|mean)/i;
/** The columns worth drawing first: what the output calls its value, else the estimate and not its error or bounds. */
const byRole = (cols: string[], fields?: Fields) => [...cols].sort((a, b) => Number(fields?.[b]?.part === "value") - Number(fields?.[a]?.part === "value") || Number(BOUND.test(a)) - Number(BOUND.test(b)) || Number(PRIMARY.test(b)) - Number(PRIMARY.test(a)));
/** The low and high columns that belong to a value ("beta_lo"/"beta_hi", "ci_low"/"ci_high"), when the output has them. */
export function bandFor(cols: string[], y: string, fields?: Fields): { lo: string; hi: string } | undefined {
  const said = { lo: cols.find((c) => fields?.[c]?.part === "low"), hi: cols.find((c) => fields?.[c]?.part === "high") };
  if (said.lo && said.hi && y !== said.lo && y !== said.hi && fields?.[said.lo]?.unit === fields?.[y]?.unit) return said as { lo: string; hi: string };
  const lo = cols.find((c) => new RegExp(`^(${y.replace(/\W/g, ".")}_)?(lo|low|lower|ci_lo|ci_low)(_?\\d+)?$`, "i").test(c)), hi = cols.find((c) => new RegExp(`^(${y.replace(/\W/g, ".")}_)?(hi|high|upper|ci_hi|ci_high)(_?\\d+)?$`, "i").test(c));
  return lo && hi ? { lo, hi } : undefined;
}

/** The chart kinds this output's columns can support, best first. */
export function viewsFor(rows: Row[], fields?: Fields): ViewKind[] {
  const p = profile(rows), of = (k: string) => Object.keys(p).filter((c) => p[c] === k), nums = of("number"), dates = of("date"), cats = of("text"), n = rows.length;
  if (!nums.length) return ["table"];
  const runs = nums.some((c) => fields?.[c]?.part === "x" && ["run", "path", "split"].includes(c)), can = new Set<ViewKind>(["table"]);
  if (dates.length || nums.length >= 2) for (const k of ["line", "area", "step"] as const) can.add(k);
  if (dates.length && (nums.length >= 2 || cats.length)) can.add("stacked");
  if (dates.length && n >= 20) can.add("calendar");
  if (cats.length || dates.length || n <= 60) { can.add("bars"); can.add("hbars"); }
  if (cats.length) { can.add("rank"); can.add("treemap"); }
  if (cats.length && nums.length >= 2 && n <= 60) can.add("dumbbell");
  if (n <= 60 && nums.some((y) => bandFor(nums, y, fields))) can.add("ranges");
  if (cats.length && n <= 60) can.add("waterfall");
  if (cats.length && nums.length >= 3 && n <= 8) can.add("radar");
  if (n >= 8) for (const k of ["histogram", "box", "violin", "dots"] as const) can.add(k);
  if (nums.length >= 2) can.add("scatter");
  if (cats.length >= 2 || (cats.length && nums.length >= 2) || nums.length >= 3) can.add("heatmap");
  if (cats.length >= 2) can.add("pivot");
  const first: ViewKind[] = runs ? ["histogram"] : dates.length ? ["line"] : cats.length && can.has("ranges") ? ["ranges"] : cats.length ? ["bars"] : ["line"];
  return [...new Set([...first.filter((k) => can.has(k)), ...KIND_GROUPS.flatMap(([, ks]) => ks).filter((k) => can.has(k))])];
}

/** Sensible starting columns for a kind, so switching views never shows an empty chart. */
export function defaults(rows: Row[], kind: ViewKind, fields?: Fields): ExploreConfig {
  const p = profile(rows), of = (k: string) => Object.keys(p).filter((c) => p[c] === k), dates = of("date"), cats = of("text"), xs = of("number").filter((c) => fields?.[c]?.part === "x");
  const nums = byRole(of("number"), fields).filter((c) => !xs.includes(c)), all = nums.length ? nums : byRole(of("number"), fields), main = all[0];
  const values = all.filter((c) => fields?.[c] ? fields[c].part === "value" || fields[c].part === "was" : !BOUND.test(c)), alike = values.filter((c) => fields?.[c]?.unit === fields?.[main]?.unit);
  const along = dates[0] ?? xs[0] ?? of("number").find((c) => c !== main) ?? main, name = cats[0] ?? dates[0] ?? xs[0] ?? of("number")[0];
  const repeats = new Set(rows.slice(0, 400).map((r) => r[along])).size < Math.min(rows.length, 400);  // several rows on one date: one line for each group
  switch (kind) {
    case "line": case "area": case "step": return { kind, x: along, ys: repeats && cats.length ? [main] : (alike.length ? alike : all).filter((c) => c !== along).slice(0, fields ? 4 : 2), ...(repeats && cats.length ? { group: cats[0] } : {}) };
    case "stacked": return { kind, x: along, ys: cats.length && repeats ? [main] : alike.slice(0, 6), ...(repeats && cats.length ? { group: cats[0] } : {}) };
    case "calendar": return { kind, x: dates[0], ys: [main] };
    case "bars": case "hbars": return { kind, x: name, ys: [main === name ? all[1] ?? main : main], sort: kind === "hbars" ? "desc" : "none", limit: 40 };
    case "scatter": return { kind, x: xs.find((c) => c !== main) ?? all[1] ?? all[0], ys: [main], group: cats[0] };
    case "histogram": return { kind, ys: [main] };
    case "box": case "violin": case "dots": return { kind, ys: cats.length ? [main] : alike.slice(0, 6), group: cats[0] };
    case "rank": return { kind, x: name, ys: [main], sort: "desc", limit: 20 };
    case "dumbbell": return { kind, x: name, ys: [alike[1] ?? all[1] ?? main, main] };
    case "ranges": { const y = all.find((c) => bandFor(of("number"), c, fields)) ?? main; return { kind, x: name, ys: [y] }; }
    case "waterfall": return { kind, x: name, ys: [main] };
    case "radar": return { kind, x: name, ys: values.slice(0, 6) };
    case "treemap": return { kind, x: name, group: cats[1] ?? name, ys: [main], color: all[1] };
    case "pivot": return { kind, group: cats[0], x: cats[1], ys: [main], fn: "median" };
    case "heatmap": return cats.length >= 2 ? { kind, x: cats[1], group: cats[0], ys: [main] } : cats.length ? { kind, group: cats[0], ys: all.slice(0, 8) } : { kind, x: xs[0] ?? all[1], group: xs[1] ?? all[2], ys: [main] };
    default: return { kind: "table" };
  }
}

type Store = { configs: Record<string, ExploreConfig>; templates: Record<string, ExploreConfig>; set: (id: string, c: ExploreConfig | null) => void; keepAs: (name: string, c: ExploreConfig | null) => void };
const without = <T,>(all: Record<string, T>, id: string) => Object.fromEntries(Object.entries(all).filter(([k]) => k !== id));
export const useExplore = create<Store>()(persist((set) => ({
  configs: {}, templates: {},
  set: (id, c) => set((s) => ({ configs: c ? { ...s.configs, [id]: c } : without(s.configs, id) })),
  keepAs: (name, c) => set((s) => ({ templates: c ? { ...s.templates, [name]: { ...c, source: undefined, runs: undefined } } : without(s.templates, name) })),
}), { name: "research-explore", storage: createJSONStorage(() => localStorage) }));

/** A chart as text for a link, and back. */
export const packed = (c: ExploreConfig) => btoa(String.fromCharCode(...new TextEncoder().encode(JSON.stringify(c)))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
export function unpacked(s: string): ExploreConfig | null {
  try {
    const c = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/")), (x) => x.charCodeAt(0)))) as ExploreConfig;
    return c && typeof c === "object" && c.kind in VIEW_LABEL ? c : null;
  } catch { return null; }
}

/** The rows a chart draws from: other outputs joined on, columns worked out, rows filtered, groups reduced. A formula that does not work is told, and the rest still draws. */
export function prepare(rows: Row[], c: ExploreConfig, others: { name: string; rows: Row[] }[] = []): { rows: Row[]; errors: Record<string, string> } {
  let out = others.length ? join(rows, others) : rows;
  const errors: Record<string, string> = {};
  for (const f of c.formulas ?? []) {
    if (!f.name.trim() || !f.expr.trim()) continue;
    try { const v = calculate(f.expr, out); out = out.map((r, i) => ({ ...r, [f.name]: v[i] })); } catch (e) { errors[f.name] = (e as Error).message; }
  }
  return { rows: keep(out, c.where), errors };
}

type Draw = { rows: Row[]; config: ExploreConfig; fields?: Fields; runs?: { name: string; rows: Row[] }[] };
/** Draws rows the way the config says. */
export function Explore({ rows, config, fields, runs }: Draw) {
  const lined = isLine(config.kind) && !config.group;
  const { data, cfg } = useMemo(() => {
    if (!runs?.length || config.kind === "table") return { data: rows, cfg: config };
    if (lined) {
      const ys = config.ys ?? [], has = (r: { rows: Row[] }, y: string) => profile(r.rows)[y] === "number";
      // A run of another page has other columns; its main one is drawn instead.
      const own = ys.flatMap((y) => [y, ...runs.filter((r) => has(r, y)).map((r) => `${y}${FROM}${r.name}`)]), rest = runs.filter((r) => !ys.some((y) => has(r, y))).flatMap((r) => (defaults(r.rows, "line").ys ?? []).slice(0, 1).map((y) => `${y}${FROM}${r.name}`));
      return { data: join(rows, runs, config.x), cfg: { ...config, ys: [...own, ...rest] } };
    }
    // Any other chart takes the runs as one more column to split by.
    const all = [...rows.map((r) => ({ ...r, Run: "This run" })), ...runs.flatMap((o) => o.rows.map((r) => ({ ...r, Run: o.name })))];
    return { data: all, cfg: isSpread(config.kind) || config.kind === "scatter" ? { ...config, group: "Run" } : isLine(config.kind) || config.facet ? config : { ...config, facet: "Run" } };
  }, [rows, runs, config, lined]);
  const base = useMemo(() => (cfg.agg ? aggregate(data, cfg.agg.by, cfg.agg.fn, cfg.ys ?? []) : data), [data, cfg.agg, cfg.ys]);
  if (!base.length) return <p className="chart-empty">No rows match.</p>;
  const title = cfg.style?.title ? <p className="x-title">{cfg.style.title}</p> : null, inner = { ...cfg, agg: undefined, split: false, style: { ...cfg.style, title: undefined } };
  let body: ReactNode;
  if (cfg.split && cfg.kind !== "table") body = <div className="x-split"><div style={{ minWidth: 0 }}><Explore rows={base} config={inner} fields={fields} /></div><div style={{ minWidth: 0, maxHeight: 360, overflow: "auto" }}><Table rows={base} fields={fields} style={cfg.style} /></div></div>;
  else if (cfg.facet && cfg.kind !== "table") {
    const facet = cfg.facet, groups = [...new Set(base.map((r) => text(r[facet])))].slice(0, 24);
    body = <div className="x-facets">{groups.map((g) => <div key={g} className="x-facet"><b>{g}</b><Explore rows={base.filter((r) => text(r[facet]) === g)} config={{ ...inner, facet: undefined, style: { ...inner.style, height: cfg.style?.height ?? 180 } }} fields={fields} /></div>)}</div>;
  } else body = <One rows={base} config={cfg} fields={fields} />;
  return <>{title}{body}</>;
}

const Table = ({ rows, fields, style }: { rows: Row[]; fields?: Fields; style?: Style }) => {
  const opts = useMemo(() => { const cols = columnsOf(rows); return { labels: Object.fromEntries(cols.map((c) => [c, nameOf(c, fields)])), formats: Object.fromEntries(cols.filter((c) => fields?.[c] || style?.as).map((c) => [c, writer(c, fields, style)])) }; }, [rows, fields, style]);
  return <DataTable rows={rows} opts={fields ? opts : undefined} />;
};

/** Rows by columns of one reduced value, with a total column and a total row. */
function pivot(rows: Row[], rowKey: string, colKey: string, y: string, fn: Fn): Row[] {
  const cols = [...new Set(rows.map((r) => text(r[colKey])))];
  const cell = (hold: (r: Row) => boolean) => reduce(rows.filter(hold).map((r) => r[y]).filter(isNum), fn);
  const line = (name: string, hold: (r: Row) => boolean): Row => ({ [rowKey]: name, ...Object.fromEntries(cols.map((c) => [c, cell((r) => hold(r) && text(r[colKey]) === c)])), Total: cell(hold) });
  return [...[...new Set(rows.map((r) => text(r[rowKey])))].map((a) => line(a, (r) => text(r[rowKey]) === a)), line("Total", () => true)];
}

function One({ rows, config: c, fields }: { rows: Row[]; config: ExploreConfig; fields?: Fields }) {
  const { kind, group, sort = "none", limit, transform, range, style = {} } = c, rawYs = useMemo(() => c.ys ?? [], [c.ys]), xKey = c.x ?? "date";
  const p = profile(rows), dated = p[xKey] === "date";
  // Lines split by a column become one column a group.
  const shaped = useMemo(() => (isLine(kind) && group && rawYs[0] ? wide(rows, xKey, group, rawYs[0]) : null), [rows, kind, group, rawYs, xKey]);
  const ys = shaped?.keys ?? rawYs, y = ys[0], many = Boolean(shaped && ys.length > 8);
  const data = useMemo(() => {
    let out = shaped?.rows ?? rows;
    if (dated && range) { const last = out.reduce((a, r) => Math.max(a, parseDate(r[xKey]) ?? a), -Infinity); out = out.filter((r) => (parseDate(r[xKey]) ?? -Infinity) >= last - range * 86_400_000); }
    return transformed(out, ys, transform, c.window);
  }, [rows, shaped, ys, transform, c.window, range, dated, xKey]);
  const unitOf = shaped ? rawYs[0] : y, plain = !transform || transform === "none" || transform === "cumulative" || transform === "smooth";
  const write = plain ? writer(unitOf, fields, style) : transform === "change" ? writer("", undefined, { as: "pct", digits: style.digits }) : writer("", undefined, { digits: style.digits }), writeX = writer(xKey, fields);
  const called = (col: string) => (shaped ? col : nameOf(col, fields)), color = (col: string, i: number) => style.colors?.[called(col)] ?? (c.mono ? "var(--accent)" : ys.length === 1 ? "var(--accent)" : SERIES[i % SERIES.length]);
  const xName = style.x ?? nameOf(xKey, fields), yName = style.y ?? (ys.length > 3 || shaped ? nameOf(rawYs[0] ?? "", fields) : ys.map(called).join(", ")), height = style.height ?? 280, limits: [number | null, number | null] = [style.min ?? null, style.max ?? null];
  const marks = c.ref ? [{ y: c.ref.y, label: c.ref.note ?? "", dash: true, color: "var(--warn)" }] : [];
  if (kind === "table") return <Table rows={rows} fields={fields} style={style} />;
  if (!y && kind !== "heatmap") return <p className="chart-empty">Choose a column.</p>;

  if (kind === "stacked") return <StackedArea data={data} x={xKey} keys={ys} labels={Object.fromEntries(ys.map((k) => [k, called(k)]))} height={height} normalize={false} format={write} colors={style.colors} title={yName} />;
  if (kind === "calendar") return <CalendarHeatmap title={yName} data={data.flatMap((r) => (isNum(r[y]) ? [{ date: String(r[xKey]), value: r[y] }] : []))} format={write} />;
  if (kind === "line" || kind === "area" || kind === "step") {
    const cols = Object.keys(p), band = !c.bare && !shaped && ys.length === 1 && plain ? bandFor(cols, y, fields) : undefined;
    if (dated) {
      const sig = cols.find((k) => p[k] === "bool" && /signif|reject|pass/i.test(k)), unit = fields?.[unitOf]?.unit;
      return <TimeSeries data={data} x={xKey} height={height} zeroFill={c.zeroFill} log={style.log} limits={limits} pointLabels={style.labels} format={write} yLabel={style.y} band={band ? { ...band, label: "Range" } : undefined} legend={!many} highlight={sig}
        series={ys.map((k, i) => ({ key: k, label: called(k), kind, dash: k.includes(FROM), color: many ? "var(--text-3)" : color(k, i), muted: many, left: c.left?.includes(k), format: c.left?.includes(k) ? writer(k, fields, style) : undefined }))}
        refLines={[...(transform === "rebase" ? [{ y: 100, dash: true }] : unit === "times" ? [{ y: 1, dash: false, color: "var(--line-3)" }] : style.log || transform === "log" ? [] : [{ y: 0, dash: false, color: "var(--line-3)" }]), ...marks]}
        markers={(style.notes ?? []).map((n) => ({ date: n.at, label: n.text }))} />;
    }
    // Numeric x: ordered lines through the points.
    const at = data.filter((r) => isNum(r[xKey])).sort((a, b) => (a[xKey] as number) - (b[xKey] as number));
    return <XYPlot points={[]} xLabel={xName} yLabel={yName} height={height} logY={style.log} limits={limits} formatX={writeX} formatY={write} refY={marks.map((m) => ({ y: m.y, label: m.label }))} refX={(style.notes ?? []).filter((n) => Number.isFinite(Number(n.at))).map((n) => ({ x: Number(n.at), label: n.text }))}
      band={band ? at.filter((r) => isNum(r[band.lo]) && isNum(r[band.hi])).map((r) => ({ x: r[xKey] as number, lo: r[band.lo] as number, hi: r[band.hi] as number })) : undefined}
      lines={ys.map((k, i) => ({ label: called(k), dash: k.includes(FROM), muted: many, color: many ? "var(--text-3)" : color(k, i), points: at.filter((r) => isNum(r[k])).map((r) => ({ x: r[xKey] as number, y: r[k] as number })) }))} />;
  }

  const nameAt = (r: Row) => { const v = r[xKey]; return dated ? fmtDate(parseDate(v) ?? 0, true) : isNum(v) ? writeX(v) : text(v); };
  const items = () => {
    let out = data.filter((r) => isNum(r[y])).map((r) => ({ label: nameAt(r), value: r[y] as number, row: r }));
    if (sort !== "none") out = out.sort((a, b) => (sort === "asc" ? a.value - b.value : b.value - a.value));
    return limit ? out.slice(0, limit) : out;
  };
  if (kind === "bars" || kind === "hbars") {
    const list = items(), pair = c.bare ? undefined : bandFor(Object.keys(p), y, fields);
    if (kind === "hbars") return <Diverging rows={list} format={write} />;
    const signed = list.some((b) => b.value < 0);
    return <Bars height={height} format={write} yLabel={yName} hideLabels={list.length > 30} valueLabels={style.labels} limits={limits} signed={false} rangeLabel="Range" refLines={marks.map((m) => ({ y: m.y, label: m.label }))}
      bars={list.map((b) => ({ label: b.label, value: b.value, color: style.colors?.[b.label] ?? (signed && !c.mono ? (b.value < 0 ? "var(--down)" : "var(--up)") : "var(--accent)"), ...(pair ? { lo: b.row[pair.lo] as number, hi: b.row[pair.hi] as number } : {}) }))} />;
  }
  if (kind === "scatter") {
    const sizes = c.size ? data.map((r) => r[c.size!]).filter(isNum) : [], lo = Math.min(...sizes), hi = Math.max(...sizes), called0 = columnsOf(rows, "text")[0];
    const pts = data.filter((r) => isNum(r[xKey]) && isNum(r[y])).map((r) => ({ x: r[xKey] as number, y: r[y] as number, group: group ? text(r[group]) : undefined, label: called0 ? text(r[called0]) : undefined, size: c.size && isNum(r[c.size]) ? 3 + 9 * Math.sqrt(hi > lo ? ((r[c.size] as number) - lo) / (hi - lo) : 0.5) : undefined }));
    return <XYPlot points={pts} xLabel={xName} yLabel={yName} height={height + 20} robust={!style.log} logY={style.log} limits={limits} formatX={writeX} formatY={write} labelPoints={style.labels} groupColors={style.colors && Object.fromEntries(Object.entries(style.colors))} refY={marks.map((m) => ({ y: m.y, label: m.label }))} />;
  }
  if (kind === "histogram") return <Distribution own values={data.map((r) => r[y]).filter(isNum)} xLabel={yName} observed={c.ref?.y ?? null} observedLabel={c.ref?.note || (c.ref ? write(c.ref.y) : "")} tail="left" format={write} height={height - 60} />;
  if (isSpread(kind)) {
    const groups = group ? [...new Set(data.map((r) => text(r[group])))].map((g) => ({ label: g, values: data.filter((r) => text(r[group]) === g).map((r) => r[y]).filter(isNum) })) : ys.map((k) => ({ label: called(k), values: data.map((r) => r[k]).filter(isNum) }));
    return <Spread groups={sort === "none" ? groups : groups.sort((a, b) => (sort === "asc" ? 1 : -1) * ((reduce(a.values, "median") ?? 0) - (reduce(b.values, "median") ?? 0)))} kind={kind as "box"} xLabel={yName} format={write} colors={style.colors} refX={c.ref ? { x: c.ref.y, label: c.ref.note } : undefined} />;
  }
  if (kind === "rank") return <RankList items={items()} title={yName} top={limit ?? 12} format={write} />;
  if (kind === "waterfall") return <Waterfall base={0} items={items()} maxRows={limit ?? 14} format={write} />;
  if (kind === "dumbbell") { const [a, b] = [ys[0], ys[1] ?? ys[0]]; return <Dumbbell shared aLabel={called(a)} bLabel={called(b)} rows={data.slice(0, limit ?? 40).map((r) => ({ label: nameAt(r), a: isNum(r[a]) ? r[a] : null, b: isNum(r[b]) ? r[b] : null, format: write, neutral: true }))} />; }
  if (kind === "ranges") { const pair = bandFor(Object.keys(p), y, fields); return <Forest format={write} refX={c.ref?.y ?? (fields?.[y]?.unit === "times" ? 1 : 0)} rows={items().map((b) => ({ label: b.label, estimate: b.value, lo: pair && isNum(b.row[pair.lo]) ? (b.row[pair.lo] as number) : null, hi: pair && isNum(b.row[pair.hi]) ? (b.row[pair.hi] as number) : null }))} />; }
  if (kind === "radar") return <Radar axes={ys.map((k) => ({ key: k, label: called(k), format: writer(k, fields, style) }))} series={data.slice(0, 8).map((r, i) => ({ label: nameAt(r), values: Object.fromEntries(ys.map((k) => [k, isNum(r[k]) ? (r[k] as number) : null])), primary: i === 0 }))} />;
  if (kind === "treemap") return <Treemap title={yName} sizeLabel={yName} colorLabel={c.color ? nameOf(c.color, fields) : ""} colorAggregate="mean" format={write} colorFormat={c.color ? writer(c.color, fields) : undefined}
    items={data.filter((r) => isNum(r[y]) && (r[y] as number) !== 0).map((r) => ({ label: nameAt(r), group: text(r[group ?? xKey]), size: Math.abs(r[y] as number), colorValue: c.color && isNum(r[c.color]) ? (r[c.color] as number) : undefined }))} />;
  if (kind === "pivot") return group && c.x ? <Table rows={pivot(data, group, c.x, y, c.fn ?? "median")} fields={{ ...fields, ...Object.fromEntries([...new Set(data.map((r) => text(r[c.x!])).concat("Total"))].map((k) => [k, { label: k, unit: fields?.[y]?.unit ?? "ratio", part: "value" as const }])) }} style={style} /> : <p className="chart-empty">Choose rows and columns.</p>;
  // Heatmap: long form (rows by columns of one value) or wide form (rows by several columns).
  const rowKey = group as string, tell = (k: string, v: unknown) => (isNum(v) ? writer(k, fields)(v) : text(v));
  if (c.x) {
    const rs = [...new Set(data.map((r) => tell(rowKey, r[rowKey])))], cs = [...new Set(data.map((r) => tell(xKey, r[xKey])))], cell = new Map(data.map((r) => [`${tell(rowKey, r[rowKey])}|${tell(xKey, r[xKey])}`, isNum(r[y]) ? (r[y] as number) : null]));
    return <Heatmap rows={rs} cols={cs} values={rs.map((a) => cs.map((b) => cell.get(`${a}|${b}`) ?? null))} rowTitle={nameOf(rowKey, fields)} colTitle={xName} format={write} centered={[...cell.values()].some((v) => v !== null && v < 0)} />;
  }
  const take = data.slice(0, limit ?? 40);
  return <Heatmap rows={take.map((r) => tell(rowKey, r[rowKey]))} cols={ys.map(called)} values={take.map((r) => ys.map((k) => (isNum(r[k]) ? (r[k] as number) : null)))} rowTitle={nameOf(rowKey, fields)} format={write} />;
}
