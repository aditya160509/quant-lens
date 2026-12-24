"use client";

import { useMemo, useState } from "react";
import { Bars } from "@/charts/Bars";
import { Distribution } from "@/charts/Distribution";
import { Heatmap } from "@/charts/Heatmap";
import { TimeSeries } from "@/charts/TimeSeries";
import { XYPlot } from "@/charts/XYPlot";
import { SERIES } from "@/charts/core";
import { DataTable } from "@/kit/DataTable";
import { HtmlPage } from "./HtmlPage";
import { StatStrip, type Stat } from "./RunSummary";

type Fmt = "number" | "integer" | "percent" | "money" | "ratio";
type Block = { title: string; tab: string } & (
  | { kind: "metric"; value: number | string | null; fmt: Fmt; good: "high" | "low" | null; note: string }
  | { kind: "text"; body: string }
  | { kind: "table"; rows: Record<string, unknown>[]; total: number }
  | { kind: "plot"; x: string[]; series: { name: string; values: (number | null)[] }[]; area: boolean; percent: boolean; dated: boolean }
  | { kind: "bar"; bars: { label: string; value: number | null }[]; percent: boolean }
  | { kind: "histogram"; values: number[]; percent: boolean }
  | { kind: "scatter"; points: { x: number; y: number; label: string }[]; x_label: string; y_label: string }
  | { kind: "heatmap"; rows: string[]; cols: string[]; values: (number | null)[][]; percent: boolean; centered: boolean }
  | { kind: "html"; html: string; height: number | null; libs: string[] });
export type Report = { items: Block[]; symbols?: string[]; error: { message: string; line: number | null; file: string } | null };

const pct = (v: number) => `${(v * 100).toFixed(Math.abs(v) < 0.1 ? 1 : 0)}%`;
const plain = (v: number) => (Math.abs(v) >= 100 ? v.toLocaleString("en-US", { maximumFractionDigits: 0 }) : Number(v.toFixed(3)).toString());
const FORMAT: Record<Fmt, (v: number) => string> = {
  number: plain, integer: (v) => Math.round(v).toLocaleString("en-US"), percent: (v) => `${(v * 100).toFixed(1)}%`, ratio: (v) => v.toFixed(2),
  money: (v) => `${v < 0 ? "−" : ""}$${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 0 })}`,
};

function stat(b: Extract<Block, { kind: "metric" }>): Stat {
  const v = b.value, up = b.good && typeof v === "number" && v !== 0 ? (v > 0) === (b.good === "high") : null;
  return { label: b.title, value: v === null ? "–" : typeof v === "string" ? v : FORMAT[b.fmt](v), title: b.note || undefined, tone: up === null ? null : up ? "up" : "down" };
}

function Drawn({ b, symbols, onOpen }: { b: Block; symbols: ReadonlySet<string>; onOpen?: (symbol: string, date: string) => void }) {
  if (b.kind === "text") return <p className="dv-note">{b.body}</p>;
  if (b.kind === "table") return <DataTable rows={b.rows} opts={{ viewKey: `studio:page:${b.title}` }} />;
  if (b.kind === "bar") return <Bars height={220} format={b.percent ? pct : plain} hideLabels={b.bars.length > 30} bars={b.bars.flatMap((x) => (x.value === null ? [] : [{ label: x.label, value: x.value }]))} />;
  if (b.kind === "histogram") return <Distribution values={b.values} height={200} xLabel={b.title} format={b.percent ? pct : plain} />;
  if (b.kind === "scatter") return <XYPlot points={b.points} xLabel={b.x_label} yLabel={b.y_label} height={280} formatX={plain} formatY={plain} />;
  if (b.kind === "heatmap") return <Heatmap rows={b.rows} cols={b.cols} values={b.values} centered={b.centered} format={b.percent ? pct : plain} />;
  if (b.kind === "html") return <HtmlPage title={b.title} html={b.html} height={b.height} wants={b.libs} symbols={symbols} onOpen={onOpen} />;
  if (b.kind !== "plot") return null;
  const f = b.percent ? pct : plain;
  if (b.dated) return <TimeSeries height={260} format={f} data={b.x.map((date, i) => ({ date, ...Object.fromEntries(b.series.map((s, k) => [`v${k}`, s.values[i]])) }))}
    series={b.series.map((s, k) => ({ key: `v${k}`, label: s.name, color: SERIES[k % SERIES.length], kind: b.area && b.series.length === 1 ? "area" as const : "line" as const }))} />;
  return <XYPlot points={[]} xLabel="" yLabel="" height={260} formatX={plain} formatY={f} lines={b.series.map((s, k) => ({ label: s.name, color: SERIES[k % SERIES.length], points: s.values.flatMap((y, i) => (y === null ? [] : [{ x: Number.isFinite(Number(b.x[i])) ? Number(b.x[i]) : i, y }])) }))} />;
}

/** What the strategy's own results.py and report.html drew for one run. */
export function ReportView({ report, onOpen }: { report: Report; onOpen?: (symbol: string, date: string) => void }) {
  const tabs = useMemo(() => [...new Set(report.items.map((b) => b.tab))], [report]);
  const [picked, setTab] = useState<string | null>(null);
  const tab = picked && tabs.includes(picked) ? picked : tabs[0];
  const symbols = useMemo(() => new Set(report.symbols ?? []), [report]);
  // Neighbouring figures share one strip.
  const groups = useMemo(() => report.items.filter((b) => b.tab === tab).reduce<Block[][]>((all, b) => { const last = all.at(-1); if (b.kind === "metric" && last?.[0].kind === "metric") last.push(b); else all.push([b]); return all; }, []), [report, tab]);
  return (
    <div className="dv-page">
      {report.error ? <p className="bd-find error"><b>{report.error.file}{report.error.line ? ` line ${report.error.line}` : ""}</b>{report.error.message}</p> : null}
      {tabs.length > 1 ? <div className="rp-tabs" role="tablist">{tabs.map((t) => <button key={t} role="tab" aria-selected={t === tab} onClick={() => setTab(t)}>{t}</button>)}</div> : null}
      {groups.map((g, i) => (g[0].kind === "metric" ? <StatStrip key={i} stats={g.map((b) => stat(b as Extract<Block, { kind: "metric" }>))} />
        : <div key={`${g[0].title}${i}`} className="dv-plot">{g[0].kind === "html" ? null : <b>{g[0].title}{g[0].kind === "table" && g[0].total > g[0].rows.length ? <span className="dv-count"> first {g[0].rows.length.toLocaleString()} of {g[0].total.toLocaleString()}</span> : null}</b>}<Drawn b={g[0]} symbols={symbols} onOpen={onOpen} /></div>))}
    </div>
  );
}
