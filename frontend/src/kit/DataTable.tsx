"use client";

import toast from "react-hot-toast";
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type CSSProperties, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { getCoreRowModel, getSortedRowModel, useReactTable, type ColumnDef } from "@tanstack/react-table";
import { useVirtualizer } from "@tanstack/react-virtual";
import * as Popover from "@radix-ui/react-popover";
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, ChevronRight, CircleDashed, Columns3, GitCompareArrows, Pin, RotateCcw, Search, X } from "@/kit/icons";
import { Spark } from "@/charts/RankList";
import { MenuRow } from "@/workspace/ui";
import { downloadCsv, downloadXlsx } from "@/charts/export";
import { MAX_COMPARE, openCompare, openQuickLook } from "./QuickLook";
import { Snowflake } from "./Snowflake";
import { EMPTY_VIEW, reduce, useSavedViews, useTableView, withPercentiles, type Fmt, type NumFmt, type TableView } from "./tableView";
import { columns, fmtKey, isNum, isPKey, isTKey, label, pTone, toneVar } from "@/modules/research/format";
import type { Row } from "@/modules/research/types";
import "@/modules/research/outputs/tables.css";

export function Empty({ text = "Nothing to show for this configuration." }: { text?: string }) {
  return <div className="empty-state" role="status"><CircleDashed size={18} aria-hidden />{text}</div>;
}

export const FLAG_KEYS = ["fragile", "disagreement", "material_disagreement", "imbalanced", "near_duplicate", "discontinuity", "still_significant", "significant", "flag", "concentrated", "manipulation_detected", "winner", "forbidden_comparison"];
const POSITIVE_FLAGS = new Set(["still_significant", "winner"]);

export function FlagChip({ k, v }: { k: string; v: unknown }) {
  if (typeof v === "string" && ["red", "amber", "green"].includes(v)) {
    const tone = v === "red" ? "down" : v === "amber" ? "warn" : "up";
    return <span className={`chip ${tone}`}>{v === "red" ? "Flag" : v === "amber" ? "Watch" : "OK"}</span>;
  }
  if (typeof v !== "boolean") return <>{fmtKey(k, v)}</>;
  if (!v) return <span style={{ color: "var(--text-4)" }}>No</span>;
  return <span className={`chip ${POSITIVE_FLAGS.has(k) ? "up" : "warn"}`}>Yes</span>;
}

/** t-statistic with a small diverging bar and the ±1.96 critical marks. */
export function TBar({ t, width = 92 }: { t: number; width?: number }) {
  const lim = Math.max(4, Math.abs(t));
  const x = (v: number) => width / 2 + (v / lim) * (width / 2);
  const sig = Math.abs(t) >= 1.96;
  return (
    <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
      <svg width={width} height={12} aria-hidden style={{ flex: "none" }}>
        <rect x={0} y={5} width={width} height={2} rx={1} fill="var(--grid)" />
        <line x1={x(-1.96)} x2={x(-1.96)} y1={2} y2={10} stroke="var(--line-3)" />
        <line x1={x(1.96)} x2={x(1.96)} y1={2} y2={10} stroke="var(--line-3)" />
        <rect x={Math.min(x(0), x(t))} y={3} width={Math.max(1.5, Math.abs(x(t) - x(0)))} height={6} rx={2} fill={sig ? (t > 0 ? "var(--up)" : "var(--down)") : "var(--text-3)"} fillOpacity={sig ? 0.9 : 0.6} />
      </svg>
      <span className="num" style={{ minWidth: 38, textAlign: "right", color: sig ? "var(--text)" : "var(--text-2)" }}>{t.toFixed(2)}</span>
    </span>
  );
}

// ---------------------------------------------------------------- data table

/** Column groups from a shared prefix on ADJACENT columns ("entry_date", "entry_price" -> "Entry"); a lone prefix forms no group. */
export function groupCols(cols: string[]): { head: string | null; span: number; cols: string[] }[] {
  const pre = (c: string) => (c.includes("_") ? c.split("_")[0] : null);
  const runs: { pre: string | null; cols: string[] }[] = [];
  cols.forEach((c) => {
    const p = pre(c), last = runs[runs.length - 1];
    if (p && last?.pre === p) last.cols.push(c); else runs.push({ pre: p, cols: [c] });
  });
  return runs.map((r) => ({ head: r.pre && r.cols.length > 1 ? r.pre : null, span: r.cols.length, cols: r.cols }));
}

const ACR: Record<string, string> = { pnl: "P&L", mae: "MAE", mfe: "MFE", var: "VaR", cvar: "CVaR" };
const nameOf = (c: string) => label(c).replace(/\b(pnl|mae|mfe|cvar|var)\b/gi, (m) => ACR[m.toLowerCase()]);

const MONEY_COL = /(^|_)(pnl|p&l|costs?|fees?|avg_win|avg_loss|equity|price|entry|exit)$/i;
const PCT_COL = /(^|_)(returns?|ret|drawdown|mae|mfe|win_rate)$/i;
const COUNT_COL = /^(trades|bars|n|count)$|_(trades|bars|count|n)$/i;
const SHARES_COL = /^(shares|qty|quantity)$/i;
const NO_MEDIAN = /(^|_)(entry|exit|price|shares|qty|quantity|index|idx)$/i;

/** One fixed-decimal writer per column kind, so every cell in a column has the same decimals; null leaves the column to fmtKey. */
export function fixedFmt(c: string, vals: unknown[]): ((v: number) => string) | null {
  if (isPKey(c) || isTKey(c) || !vals.some(isNum)) return null;
  const n = (dp: number) => (v: number) => v.toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp });
  if (PCT_COL.test(c)) return (v) => `${n(1)(v * 100)}%`;
  if (COUNT_COL.test(c)) return n(0);
  if (SHARES_COL.test(c)) return n(vals.filter(isNum).every(Number.isInteger) ? 0 : 3);
  if (MONEY_COL.test(c)) return n(2);
  return null;
}

/** Stable hue per name, so a ticker or sector keeps its colour everywhere. */
const hue = (s: string) => Array.from({ length: s.length }, (_, i) => s.charCodeAt(i)).reduce((h, c) => (h * 31 + c) % 360, 7);

/** GitHub-style table text; pipes are escaped so a cell cannot add a column. */
export function toMarkdown(cols: string[], rows: Row[]): string {
  const cell = (v: unknown) => String(v ?? "").replace(/\|/g, "\\|").replace(/\s*\n\s*/g, " ");
  return [`| ${cols.map((c) => cell(label(c))).join(" | ")} |`, `|${cols.map(() => " --- ").join("|")}|`, ...rows.map((r) => `| ${cols.map((c) => cell(r[c])).join(" | ")} |`)].join("\n");
}

const FORMATS: { value: Fmt["mode"] | ""; label: string }[] = [{ value: "", label: "Plain" }, { value: "bar", label: "Bars" }, { value: "heat", label: "Heat" }, { value: "sign", label: "Signed" }, { value: "rule", label: "Rule" }, { value: "rank", label: "Top / bottom N" }];
const NUMS: { value: NumFmt["style"] | ""; label: string }[] = [{ value: "", label: "Auto" }, { value: "compact", label: "1.2B" }, { value: "percent", label: "%" }, { value: "fixed", label: "0.00" }, { value: "usd", label: "$" }];
const writeNum = (f: NumFmt, v: number) => f.style === "percent" ? `${(v * 100).toFixed(f.dp)}%`
  : new Intl.NumberFormat("en-US", f.style === "compact" ? { notation: "compact", maximumFractionDigits: f.dp } : f.style === "usd" ? { style: "currency", currency: "USD", notation: Math.abs(v) >= 1e6 ? "compact" : "standard", maximumFractionDigits: f.dp } : { minimumFractionDigits: f.dp, maximumFractionDigits: f.dp }).format(v);

/** Table of rows. With `opts.viewKey` the arrangement (columns, sort, formats, grouping) is shared with the URL and can be saved; `opts.detail` fills the row drawer. */
/** Status words a trader uses, as pale-tinted pills: the column's raw value maps to the word and its tone. */
const STATUS_COLS = new Set(["status", "event", "type", "change", "state"]);
const STATUS: Record<string, [string, "green" | "red" | "amber" | "grey"]> = {
  entered: ["New", "green"], new: ["New", "green"], added: ["New", "green"], passed: ["Passed", "green"], pass: ["Passed", "green"],
  exited: ["Dropped", "red"], left: ["Dropped", "red"], dropped: ["Dropped", "red"], removed: ["Dropped", "red"], failed: ["Failed", "red"],
  near_miss: ["Near miss", "amber"], "near miss": ["Near miss", "amber"], delisted: ["Delisted", "amber"], stale: ["Stale", "amber"],
  rank_shift: ["Moved", "grey"], moved: ["Moved", "grey"], open: ["Held", "grey"], held: ["Held", "grey"], closed: ["Closed", "grey"],
};

export function DataTable({ rows: source, opts }: { rows: Row[]; opts?: Record<string, unknown> }) {
  const viewKey = opts?.viewKey as string | undefined;
  // Lead columns (ticker, company) start frozen.
  // `opts.view` is the arrangement a table opens with and Reset returns to; `opts.labels` names columns whose key says too little, and `opts.formats` writes their numbers.
  const initial = opts?.view as Partial<TableView> | undefined, labels = opts?.labels as Record<string, string> | undefined;
  const [view, update] = useTableView(viewKey, { tint: opts?.tint === true, pinned: (opts?.freeze as string[] | undefined) ?? (opts?.lead as string[] | undefined) ?? [], ...initial });
  const colLabel = (c: string) => labels?.[c] ?? nameOf(c);
  const { order: colOrder, hidden, pinned, widths, sort, density, tint } = view;
  const patch = (p: Partial<TableView>) => update((v) => ({ ...v, ...p }));
  const [query, setQuery] = useState("");
  const [colQ, setColQ] = useState(""), [openCol, setOpenCol] = useState<string | null>(null);
  const rows = useMemo(() => {
    const all = withPercentiles(source, view.pct);
    const q = query.trim().toLowerCase();
    return q ? all.filter((r) => Object.values(r).some((v) => typeof v === "string" && v.toLowerCase().includes(q))) : all;
  }, [source, view.pct, query]);
  const sets = opts?.sets as Record<string, string[]> | undefined;
  const lead = (opts?.lead as string[] | undefined) ?? [];
  const activeSet = sets && view.set && sets[view.set] ? sets[view.set] : null;
  const saved = useSavedViews();
  const [viewName, setViewName] = useState("");
  const [everywhere, setEverywhere] = useState(false);
  const hideOpt = opts?.hide as string[] | undefined;
  const order = opts?.columns as string[] | undefined;
  const groupKey = view.groupBy ?? (opts?.groupKey as string | undefined);
  const bars = opts?.bars as string[] | undefined;
  const rowActions = opts?.rowActions as ((row: Row) => ReactNode) | undefined;
  const hatch = opts?.hatch === true;
  const bulk = opts?.bulk as ((rows: Row[], clear: () => void) => ReactNode) | undefined;
  // Any table of names can be ticked and compared, with or without its own bulk actions.
  const selectable = Boolean(bulk || opts?.pick) || rows.some((r) => typeof r.ticker === "string");
  const [ticked, setPicked] = useState<Set<number>>(new Set());
  // `opts.pick` hands the ticks to the caller: rows are named by a column, so a selection made elsewhere shows here and the reverse; the caller also shows what can be done with it.
  const pick = opts?.pick as { key: string; value: unknown[]; onChange: (keys: unknown[]) => void } | undefined;
  const pickValue = pick?.value, pickKey = pick?.key;
  const picked = useMemo(() => { if (!pickValue || !pickKey) return ticked; const on = new Set(pickValue); return new Set(on.size ? rows.flatMap((r, i) => (on.has(r[pickKey]) ? [i] : [])) : []); }, [pickValue, pickKey, rows, ticked]);
  const tick = (next: Set<number>) => (pick ? pick.onChange([...next].map((i) => rows[i][pick.key])) : setPicked(next));
  const pickedTickers = [...new Set([...picked].map((i) => rows[i]?.ticker).filter((t): t is string => typeof t === "string"))];
  const canCompare = pickedTickers.length >= 2 && pickedTickers.length <= MAX_COMPARE;
  const [pickedFor, setPickedFor] = useState<Row[]>(rows);
  if (pickedFor !== rows) { setPickedFor(rows); setPicked(new Set()); }
  const base = useMemo(() => {
    const all = columns(source).filter((c) => !(hideOpt ?? []).includes(c) && source.some((r) => r[c] !== null && r[c] !== undefined && r[c] !== ""))
      .filter((c) => !activeSet || lead.includes(c) || activeSet.includes(c));
    return order ? [...order.filter((c) => all.includes(c)), ...all.filter((c) => !order.includes(c))] : all;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [source, hideOpt, order, activeSet]);
  const [lefts, setLefts] = useState<Record<string, number>>({});
  const [forced, setForced] = useState<string[]>([]);
  // A column with one value on every row (side "long") is a chip, not a column; ticking it in the chooser shows it.
  const constants = useMemo(() => source.length > 3 ? base.filter((c) => new Set(source.map((r) => JSON.stringify(r[c] ?? null))).size === 1) : [], [source, base]);
  const autoHid = constants.filter((c) => !forced.includes(c));
  const cols = useMemo(() => {
    const o = colOrder ? [...colOrder.filter((c) => base.includes(c)), ...base.filter((c) => !colOrder.includes(c))] : base;
    const shown = o.filter((c) => !hidden.includes(c) && !autoHid.includes(c));
    return [...shown.filter((c) => pinned.includes(c)), ...shown.filter((c) => !pinned.includes(c))];
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [base, colOrder, hidden, pinned, constants, forced]);
  const [collapsed, setCollapsed] = useState<string[]>([]);
  const [sel, setSel] = useState<number | null>(null);
  const [prev, setPrev] = useState<Row[]>(rows);
  const [flash, setFlash] = useState<Record<string, number>>({});
  if (prev !== rows) {
    const f: Record<string, number> = {};
    rows.forEach((r, i) => base.forEach((c) => { const a = prev[i]?.[c], b = r[c]; if (prev[i] && a !== b && isNum(b)) f[`${i}:${c}`] = isNum(a) ? b - a : 0; }));
    setPrev(rows);
    setFlash(f);
  }
  useEffect(() => {
    if (!Object.keys(flash).length) return;
    const id = setTimeout(() => setFlash({}), 600);
    return () => clearTimeout(id);
  }, [flash]);
  const definitions = useMemo<ColumnDef<Row>[]>(() => base.map((key) => ({
    id: key, accessorFn: (row) => row[key],
    sortingFn: (a, b) => {
      const x = a.original[key], y = b.original[key];
      return isNum(x) && isNum(y) ? x - y : String(x ?? "").localeCompare(String(y ?? ""));
    },
  })), [base]);
  const sort2 = view.sort2;
  const sorting = useMemo(() => [sort, sort2].filter((x): x is { key: string; dir: 1 | -1 } => !!x).map((x) => ({ id: x.key, desc: x.dir === -1 })), [sort, sort2]);
  const table = useReactTable({ data: rows, columns: definitions, autoResetPageIndex: false,
    state: { sorting },
    getCoreRowModel: getCoreRowModel(), getSortedRowModel: getSortedRowModel(), enableMultiSort: true, isMultiSortEvent: () => true,
  });
  const order2 = table.getRowModel().rows.map((row) => row.index);
  const shownRows = () => order2.map((i) => Object.fromEntries(cols.map((c) => [c, rows[i][c]])));
  const max = Math.max(1, Math.floor(Number(opts?.max) || 400));
  const [page, setPage] = useState(0);
  const currentPage = Math.min(page, Math.max(0, Math.ceil(rows.length / max) - 1));
  const shown = order2.slice(currentPage * max, (currentPage + 1) * max);
  const scrollRef = useRef<HTMLDivElement>(null);
  const numeric = useMemo(() => new Set(cols.filter((c) => rows.some((r) => isNum(r[c])))), [rows, cols]);
  // The footer's medians: computed once per data change, not on every scroll frame.
  const medians = useMemo(() => Object.fromEntries([...numeric].filter((c) => !isPKey(c) && !NO_MEDIAN.test(c) && !/(^|_)(version|year|id)$/i.test(c) && rows.every((r) => r[c] == null || isNum(r[c])))  /* a mixed text/number column has no median */.map((c) => [c, reduce(rows.map((r) => r[c]).filter(isNum), "median")])), [rows, numeric]);
  const bound = useMemo(() => {
    const m: Record<string, number> = {};
    cols.forEach((c) => { if (numeric.has(c) && !isPKey(c)) m[c] = Math.max(1e-12, ...rows.map((r) => (isNum(r[c]) ? Math.abs(r[c]) : 0))); });
    return m;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, cols]);
  const headRow = useRef<HTMLTableRowElement>(null);
  // A pinned column sticks at the summed width of the pinned columns before it.
  useLayoutEffect(() => {
    const next: Record<string, number> = {};
    let x = 0;
    headRow.current?.querySelectorAll<HTMLElement>("th[data-col]").forEach((th) => {
      const c = th.dataset.col as string;
      if (!pinned.includes(c)) return;
      next[c] = x;
      x += th.getBoundingClientRect().width;
    });
    setLefts((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next));
  }, [pinned, widths, cols, rows]);
  const colStyle = (c: string, head = false): CSSProperties | undefined => {
    const style: CSSProperties = {};
    if (widths[c]) { style.width = widths[c]; style.minWidth = widths[c]; style.maxWidth = widths[c]; }
    if (pinned.includes(c)) { style.position = "sticky"; style.left = lefts[c] ?? 0; style.zIndex = head ? 4 : 2; style.background = "var(--panel)"; }
    return Object.keys(style).length ? style : undefined;
  };
  const startResize = (c: string, e: PointerEvent<HTMLSpanElement>) => {
    e.preventDefault();
    const th = e.currentTarget.parentElement as HTMLElement;
    const x0 = e.clientX, w0 = th.getBoundingClientRect().width;
    const move = (m: globalThis.PointerEvent) => update((v) => ({ ...v, widths: { ...v.widths, [c]: Math.max(48, Math.round(w0 + m.clientX - x0)) } }));
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };
  const groups = groupCols(cols);
  const twoLevel = !labels && groups.some((g) => g.head);
  const move = (c: string, d: number) => {
    const o = [...cols]; const i = o.indexOf(c); const j = i + d;
    if (j < 0 || j >= o.length) return;
    [o[i], o[j]] = [o[j], o[i]];
    patch({ order: [...o, ...hidden] });
  };
  const range = useMemo(() => {
    const m: Record<string, [number, number]> = {};
    Object.keys(view.fmt).forEach((c) => { const v = rows.map((r) => r[c]).filter(isNum); if (v.length) m[c] = [Math.min(...v), Math.max(...v)]; });
    return m;
  }, [rows, view.fmt]);
  // Top / bottom N: the Nth best (or worst) value is the cut.
  const cut = useMemo(() => {
    const m: Record<string, number> = {};
    Object.entries(view.fmt).forEach(([c, f]) => {
      if (f.mode !== "rank") return;
      const v = rows.map((r) => r[c]).filter(isNum).sort((a, b) => (f.op === "<" ? a - b : b - a));
      const n = Math.max(1, Math.round(f.value ?? 10));
      if (v.length) m[c] = v[Math.min(n, v.length) - 1];
    });
    return m;
  }, [rows, view.fmt]);
  const fixed = useMemo(() => Object.fromEntries(cols.map((c) => [c, fixedFmt(c, rows.map((r) => r[c]))])), [rows, cols]);
  const formats = opts?.formats as Record<string, (v: number) => string> | undefined;
  const numText = (c: string, v: unknown) => (!view.num?.[c] && formats?.[c] && isNum(v) ? formats[c](v) : view.num?.[c] && isNum(v) ? writeNum(view.num[c], v) : fixed[c] && isNum(v) ? fixed[c]!(v) : fmtKey(c, v));
  const [hoverCol, setHoverCol] = useState<string | null>(null);
  const toggleCol = (c: string) => {
    const on = cols.includes(c);
    setForced((f) => on ? f.filter((x) => x !== c) : [...f, c]);
    patch({ hidden: on ? [...hidden, c] : hidden.filter((x) => x !== c) });
  };
  const [dragCol, setDragCol] = useState<string | null>(null);
  const cellStyle = (c: string, v: unknown) => {
    const f = view.fmt[c];
    if (f && isNum(v) && range[c]) {
      if (f.mode === "heat") return { background: `color-mix(in oklch, var(--accent) ${(range[c][1] > range[c][0] ? ((v - range[c][0]) / (range[c][1] - range[c][0])) * 40 : 20).toFixed(0)}%, transparent)` };
      if (f.mode === "sign") return { color: v > 0 ? "var(--up)" : v < 0 ? "var(--down)" : undefined };
      if (f.mode === "rule" && f.value !== undefined && (f.op === "<" ? v < f.value : v > f.value)) return { background: "color-mix(in oklch, var(--warn) 24%, transparent)" };
      if (f.mode === "rank" && cut[c] !== undefined && (f.op === "<" ? v <= cut[c] : v >= cut[c])) return { background: `color-mix(in oklch, ${f.op === "<" ? "var(--down)" : "var(--up)"} 22%, transparent)` };
    }
    if (isPKey(c)) return { color: toneVar(pTone(v)) };
    if (tint && isNum(v) && bound[c]) {
      const a = Math.min(1, Math.abs(v) / bound[c]) * 0.28;
      return { background: `color-mix(in oklch, ${v >= 0 ? "var(--up)" : "var(--down)"} ${(a * 100).toFixed(0)}%, transparent)` };
    }
    return undefined;
  };
  const items: ({ kind: "group"; g: string; n: number; ix: number[] } | { kind: "row"; i: number; sub: boolean })[] = [];
  if (groupKey) {
    const seen = new Map<string, number[]>();
    // A numeric column groups into quintiles of the shown rows.
    const qs = numeric.has(groupKey) ? rows.map((r) => r[groupKey]).filter(isNum).sort((a, b) => a - b) : null;
    const bucket = (v: unknown) => !qs ? String(v ?? "Other") : !isNum(v) ? "No value" : `Q${Math.min(5, 1 + Math.floor((qs.findIndex((x) => x >= v) / qs.length) * 5))} ${label(groupKey)}`;
    shown.forEach((i) => { const g = bucket(rows[i][groupKey]); seen.set(g, [...(seen.get(g) ?? []), i]); });
    seen.forEach((ix, g) => { items.push({ kind: "group", g, n: ix.length, ix }); if (!collapsed.includes(g)) ix.forEach((i) => items.push({ kind: "row", i, sub: true })); });
  } else shown.forEach((i) => items.push({ kind: "row", i, sub: false }));
  const virtual = items.length > 200;
  const virtualizer = useVirtualizer({ count: virtual ? items.length : 0,
    getScrollElement: () => scrollRef.current, estimateSize: () => density === "compact" ? 24 : 32,
    overscan: 8, initialRect: { width: 800, height: 440 },
  });
  const windowRows = virtual ? virtualizer.getVirtualItems() : [];
  const visibleItems = virtual ? windowRows.map((row) => ({ item: items[row.index], index: row.index })) : items.map((item, index) => ({ item, index }));
  const changePage = (next: number) => { setPage(next); setSel(null); if (scrollRef.current) scrollRef.current.scrollTop = 0; };
  // Rendered rows, reused while scrolling: only rows entering the window are built. Any input a row reads resets it.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const rowCache = useMemo(() => new Map<string, ReactNode>(), [rows, cols, view, range, cut, flash, sel, picked, lefts, numeric, hatch, rowActions, selectable, bars, fixed]);
  // With nothing to show the caller's controls stay where they were, so a filter that matches no row can still be edited.
  if (!source.length) return opts?.bar ? <div className="dt"><div className="dt-bar">{null}{opts.bar as ReactNode}</div><Empty text="No rows match." /></div> : <Empty />;
  const render = (r: Row, i: number, c: string) => {
    const v = r[c];
    const d = flash[`${i}:${c}`];
    const f = view.fmt[c];
    const width = f?.mode === "bar" && isNum(v) && range[c] ? (range[c][1] > range[c][0] ? ((v - range[c][0]) / (range[c][1] - range[c][0])) * 100 : 50) : (view.pct[c] || bars?.includes(c)) && isNum(v) ? v : null;
    const content = c === "shape" && Array.isArray(v) ? <Snowflake values={v as (number | null)[]} /> : width !== null && isNum(v) ? <span className="pbar"><i style={{ width: `${Math.max(0, Math.min(100, width))}%` }} />{view.pct[c] ? Math.round(v) : numText(c, v)}</span> : Array.isArray(v) && v.length > 1 && v.every(isNum) ? <Spark values={v} /> : FLAG_KEYS.includes(c) ? <FlagChip k={c} v={v} /> : isTKey(c) && isNum(v) ? <TBar t={v} /> : v === null || v === undefined || v === "" ? <span className="miss">—</span> : numText(c, v);
    const st = STATUS_COLS.has(c) && typeof v === "string" ? STATUS[v.toLowerCase()] : undefined;
    if (st) return <span className={`st-pill ${st[1]}`}>{st[0]}</span>;
    if (c === "sector" && typeof v === "string" && v) return <span className="sec-pill" style={{ "--h": hue(v) } as CSSProperties}>{v}</span>;
    if (c === "company_name" && typeof v === "string") return <span className="co-name" title={v}>{v}</span>;
    return <>{c === "ticker" && typeof v === "string" ? <button type="button" className="tk-link" onClick={(e) => { e.stopPropagation(); openQuickLook(v); }}><span className="mono-tile" aria-hidden style={{ "--h": hue(v) } as CSSProperties}>{v.replace(/[^A-Z0-9]/gi, "").slice(0, 2)}</span>{content}</button> : content}{d ? <span className={`dl ${d > 0 ? "up" : "down"}`} aria-label={d > 0 ? "up" : "down"}>{d > 0 ? "▲" : "▼"}</span> : null}</>;
  };
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const t = e.target as HTMLElement;
    const typing = t.isContentEditable || /^(TEXTAREA|SELECT)$/.test(t.tagName) || (t instanceof HTMLInputElement && t.type !== "checkbox");
    if (e.key.toLowerCase() === "c" && !e.metaKey && !e.ctrlKey && !e.altKey && canCompare && !typing) { e.preventDefault(); openCompare(pickedTickers); return; }
    if (sel === null) return;
    if (e.key === "Escape") { setSel(null); return; }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const p = shown.indexOf(sel);
      const n = shown[Math.max(0, Math.min(shown.length - 1, p + (e.key === "ArrowDown" ? 1 : -1)))];
      if (n !== undefined) setSel(n);
    }
  };
  const sortTh = (c: string, text: string) => (
    <th key={c} data-col={c} style={colStyle(c, true)} onMouseEnter={() => setHoverCol(c)} onMouseLeave={() => setHoverCol(null)} className={`sortable${numeric.has(c) ? " r" : ""}${dragCol && dragCol !== c ? " drop" : ""}`} aria-sort={sort?.key === c ? (sort.dir === 1 ? "ascending" : "descending") : "none"}
      draggable onDragStart={(e) => { setDragCol(c); e.dataTransfer.effectAllowed = "move"; }} onDragEnd={() => setDragCol(null)}
      onDragOver={(e) => { if (dragCol && dragCol !== c) e.preventDefault(); }}
      onDrop={(e) => { e.preventDefault(); if (!dragCol || dragCol === c) return; const o = cols.filter((x) => x !== dragCol); o.splice(o.indexOf(c), 0, dragCol); patch({ order: [...o, ...hidden] }); setDragCol(null); }}
      >
      <button className="dt-sort" title="Shift-click to sort by a second column" onClick={(e) => {
        setPage(0);
        const next = (cur: { key: string; dir: 1 | -1 } | null | undefined) => (cur?.key === c ? (cur.dir === 1 ? { key: c, dir: -1 as const } : null) : { key: c, dir: 1 as const });
        if (e.shiftKey && sort && sort.key !== c) patch({ sort2: next(sort2) });
        else patch({ sort: next(sort), sort2: sort?.key === c ? sort2 : null });
      }}>
      {text}{view.pct[c] ? (view.pct[c] === "sector" ? " %ile of sector" : " %ile of shown") : ""}
      {sort?.key === c ? (sort.dir === 1 ? <ArrowUp size={10} style={{ marginLeft: 4, verticalAlign: -1 }} /> : <ArrowDown size={10} style={{ marginLeft: 4, verticalAlign: -1 }} />) : hoverCol === c ? <ArrowUp size={10} style={{ marginLeft: 4, verticalAlign: -1, opacity: 0.35 }} aria-hidden /> : null}
      {sort2?.key === c ? <span className="sort2">{sort2.dir === 1 ? "↑" : "↓"}2</span> : null}
      </button>
      <span className="dt-grip" role="separator" aria-label={`Resize ${text}`} title="Drag to resize, double-click to fit" onPointerDown={(e) => startResize(c, e)} onDoubleClick={() => { const { [c]: _, ...rest } = widths; void _; patch({ widths: rest }); }} />
    </th>
  );
  return (
    <div className="dt" data-virtual={virtual} data-density={density} data-bulk={selectable} onKeyDown={onKey}>
      {/* Short tables need no search or count; their options open from the card menu or F. */}
      <div className="dt-bar" data-mini={!sets && !opts?.bar && source.length <= 12 ? "" : undefined}>
        {sets ? (
          <div className="dt-sets" role="tablist" aria-label="Column sets">
            {[null, ...Object.keys(sets)].map((k) => <button key={k ?? "all"} role="tab" aria-selected={(view.set ?? null) === k} onClick={() => patch({ set: k })}>{k ?? "All"}</button>)}
          </div>
        ) : null}
        {/* A table of numbers has nothing to search for: `opts.bar` puts the caller's own controls in the search's place. */}
        {opts?.bar ? opts.bar as ReactNode : <label className="dt-q"><Search size={12} aria-hidden /><input type="search" placeholder="Search" aria-label="Search rows" value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} /></label>}
        {autoHid.map((c) => <span key={c} className="chip" title="Same on every row">{colLabel(c)}: {fmtKey(c, source[0][c])}</span>)}
        <span className="dt-n num">{rows.length === source.length ? rows.length : `${rows.length} of ${source.length}`}</span>
        <Popover.Root>
          <Popover.Trigger asChild><button className="btn sm ghost" aria-label="Table options" data-hotkey="col" aria-keyshortcuts="F"><Columns3 size={13} />Columns</button></Popover.Trigger>
          <Popover.Portal container={typeof document === "undefined" ? undefined : document.querySelector<HTMLElement>(".ws")}>
            <Popover.Content className="tbl-pop" align="end" sideOffset={6} collisionPadding={12}>
              <label className="tp-line"><span>Group by</span>
                <select value={view.groupBy ?? ""} onChange={(e) => patch({ groupBy: e.target.value || null })}>
                  <option value="">None</option>
                  {base.map((c) => <option key={c} value={c}>{label(c)}{numeric.has(c) ? " (fifths)" : ""}</option>)}
                </select></label>
              {view.groupBy ? <label className="tp-line"><span>Summary</span>
                <select value={view.summary} onChange={(e) => patch({ summary: e.target.value as TableView["summary"] })}>{["median", "mean", "sum"].map((f) => <option key={f} value={f}>{label(f)}</option>)}</select></label> : null}
              <label className="tp-line"><span>Close rows</span><input type="checkbox" className="switch" checked={density === "compact"} onChange={(e) => patch({ density: e.target.checked ? "compact" : "comfortable" })} /></label>
              <label className="tp-line"><span>Heat tint</span><input type="checkbox" className="switch" checked={tint} onChange={(e) => patch({ tint: e.target.checked })} /></label>
              <hr />
              <label className="dt-q"><Search size={12} aria-hidden /><input type="search" placeholder="Find a column" aria-label="Find column" value={colQ} onChange={(e) => setColQ(e.target.value)} /></label>
              <div className="tp-list">
                {[...new Set([...cols, ...hidden, ...autoHid])].filter((c) => !colQ || `${c} ${colLabel(c)}`.toLowerCase().includes(colQ.toLowerCase())).map((c) => (
                  <div key={c} className="tp-c">
                    <div className="tp-term">
                      <input type="checkbox" checked={cols.includes(c)} aria-label={`Show ${c}`} onChange={() => toggleCol(c)} />
                      <button type="button" className="tp-name" aria-expanded={openCol === c} onClick={() => setOpenCol(openCol === c ? null : c)}><span>{colLabel(c)}</span>{view.pct[c] || view.num?.[c] || view.fmt[c] ? <i aria-label="Changed" /> : null}<ChevronRight size={11} aria-hidden /></button>
                      <button type="button" className="icon-btn" aria-pressed={pinned.includes(c)} aria-label={`Pin ${label(c)}`} title="Keep at the left" onClick={() => patch({ pinned: pinned.includes(c) ? pinned.filter((x) => x !== c) : [...pinned, c] })}><Pin size={12} weight={pinned.includes(c) ? "fill" : "regular"} /></button>
                    </div>
                    {openCol === c ? <div className="tp-set">
                      {numeric.has(c) ? <>
                        <label className="tp-line"><span>Shows</span><select aria-label={`${label(c)} scale`} value={view.pct[c] ?? ""} onChange={(e) => { const { [c]: _, ...rest } = view.pct; void _; patch({ pct: e.target.value ? { ...rest, [c]: e.target.value as "all" | "sector" } : rest }); }}>
                          <option value="">Value</option><option value="all">%ile of shown</option>{base.includes("sector") ? <option value="sector">%ile of sector</option> : null}
                        </select></label>
                        <label className="tp-line"><span>Written as</span><select aria-label={`${label(c)} number format`} value={view.num?.[c]?.style ?? ""} onChange={(e) => { const { [c]: _, ...rest } = view.num ?? {}; void _; patch({ num: e.target.value ? { ...rest, [c]: { style: e.target.value as NumFmt["style"], dp: e.target.value === "compact" ? 1 : 2 } } : rest }); }}>
                          {NUMS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
                        </select></label>
                        {view.num?.[c] ? <label className="tp-line"><span>Decimals</span><input className="input num" type="number" min={0} max={6} aria-label={`${label(c)} decimals`} value={view.num[c].dp} onChange={(e) => patch({ num: { ...view.num, [c]: { ...view.num![c], dp: Math.max(0, Math.min(6, Number(e.target.value))) } } })} /></label> : null}
                        <label className="tp-line"><span>Drawn as</span><select aria-label={`${label(c)} format`} value={view.fmt[c]?.mode ?? ""} onChange={(e) => { const { [c]: _, ...rest } = view.fmt; void _; patch({ fmt: e.target.value ? { ...rest, [c]: { mode: e.target.value as Fmt["mode"], op: ">", value: view.fmt[c]?.value ?? 0 } } : rest }); }}>
                          {FORMATS.map((f) => <option key={f.value} value={f.value}>{f.label}</option>)}
                        </select></label>
                        {view.fmt[c]?.mode === "rank" ? (
                          <div className="tp-line">
                            <select aria-label="Top or bottom" value={view.fmt[c].op} onChange={(e) => patch({ fmt: { ...view.fmt, [c]: { ...view.fmt[c], op: e.target.value as ">" | "<" } } })}><option value=">">Top</option><option value="<">Bottom</option></select>
                            <input className="input num" type="number" min={1} aria-label="N" value={view.fmt[c].value || 10} onChange={(e) => patch({ fmt: { ...view.fmt, [c]: { ...view.fmt[c], value: Number(e.target.value) } } })} />
                          </div>
                        ) : view.fmt[c]?.mode === "rule" ? (
                          <div className="tp-line">
                            <select aria-label="Rule" value={view.fmt[c].op} onChange={(e) => patch({ fmt: { ...view.fmt, [c]: { ...view.fmt[c], op: e.target.value as ">" | "<" } } })}><option value=">">&gt;</option><option value="<">&lt;</option></select>
                            <input className="input num" type="number" aria-label="Rule value" value={view.fmt[c].value ?? 0} onChange={(e) => patch({ fmt: { ...view.fmt, [c]: { ...view.fmt[c], value: Number(e.target.value) } } })} />
                          </div>
                        ) : null}
                      </> : null}
                      <div className="tp-line"><span>Place</span><span className="tp-two"><button type="button" className="icon-btn" aria-label="Move left" title="Move left" onClick={() => move(c, -1)}><ArrowLeft size={13} /></button><button type="button" className="icon-btn" aria-label="Move right" title="Move right" onClick={() => move(c, 1)}><ArrowRight size={13} /></button></span></div>
                    </div> : null}
                  </div>
                ))}
              </div>
              <hr />
              <MenuRow label="Copy" items={[["Markdown", () => void navigator.clipboard?.writeText(toMarkdown(cols, order2.map((i) => rows[i]))).then(() => toast.success("Copied"))], ["Link", () => void navigator.clipboard?.writeText(window.location.href).then(() => toast.success("Link copied"))]]} />
              <MenuRow label="Export" items={[["CSV", () => downloadCsv(shownRows(), "table")], opts?.xlsx ? ["Excel", () => void downloadXlsx(shownRows(), "table", opts.xlsx as string)] : null]} />
              <button type="button" className="btn sm ghost tp-reset" onClick={() => update(() => ({ ...EMPTY_VIEW, tint: opts?.tint === true, ...initial }))}><RotateCcw size={12} />Reset</button>
              {viewKey ? (
                <div style={{ display: "grid", gap: 4 }}>
                  <div style={{ display: "flex", gap: 4 }}>
                    <input className="input sm" style={{ flex: 1 }} placeholder="Name this view" aria-label="View name" value={viewName} onChange={(e) => setViewName(e.target.value)} />
                    <button type="button" className="pill" aria-pressed={everywhere} onClick={() => setEverywhere(!everywhere)}>All tables</button>
                    <button type="button" className="btn sm" disabled={!viewName.trim()} onClick={() => { saved.save({ name: viewName.trim(), scope: everywhere ? "all" : "here", key: viewKey, view }); toast.success(`View "${viewName.trim()}" saved`); setViewName(""); }}>Save</button>
                  </div>
                  {saved.views.filter((v) => v.scope === "all" || v.key === viewKey).map((v) => (
                    <div key={v.id} style={{ display: "flex", gap: 4, alignItems: "center" }}>
                      <button type="button" className="btn sm ghost" style={{ flex: 1, justifyContent: "flex-start" }} onClick={() => update(() => ({ ...EMPTY_VIEW, ...v.view }))}>{v.name}{v.scope === "all" ? ", all tables" : ""}</button>
                      <button type="button" className="btn sm ghost" aria-label={`Delete ${v.name}`} onClick={() => saved.remove(v.id)}><X size={11} /></button>
                    </div>
                  ))}
                </div>
              ) : null}
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
      </div>
      {selectable && picked.size && !pick ? (
        <div className="dt-bulk" role="toolbar" aria-label="Selected rows">
          <strong className="num">{picked.size}</strong> selected
          {rows.some((r) => typeof r.ticker === "string") ? <button className="btn sm" disabled={!canCompare} title={canCompare ? "Compare these names (C)" : `Tick 2 to ${MAX_COMPARE} names to compare`} onClick={() => openCompare(pickedTickers)}><GitCompareArrows size={11} />Compare<span className="kbd">C</span></button> : null}
          {bulk?.([...picked].map((i) => rows[i]).filter(Boolean), () => setPicked(new Set()))}
          <button className="btn sm ghost" onClick={() => setPicked(new Set())}><X size={11} />Clear</button>
        </div>
      ) : null}
      <div ref={scrollRef} className="tbl-wrap" style={{ maxHeight: (opts?.maxHeight as number | undefined) ?? 440, maxWidth: opts?.maxWidth as number | undefined }}>
        <table className="tbl">
          <thead>
            {twoLevel ? <tr>{groups.map((g, k) => (g.head ? <th key={k} colSpan={g.span} className="grp">{colLabel(g.head)}</th> : <th key={k} />))}</tr> : null}
            <tr ref={headRow}>{selectable ? <th className="dt-chk"><input type="checkbox" aria-label="Select all shown" checked={shown.length > 0 && shown.every((i) => picked.has(i))} onChange={(e) => tick(e.target.checked ? new Set(shown) : new Set())} /></th> : null}{groups.flatMap((g) => g.cols.map((c) => sortTh(c, labels?.[c] ?? nameOf(g.head && c.startsWith(`${g.head}_`) ? c.slice(g.head.length + 1) : c))))}{rowActions ? <th aria-label="Actions" /> : null}</tr>
          </thead>
          <tbody>
            {virtual && windowRows[0]?.start > 0 ? <tr aria-hidden="true"><td colSpan={cols.length + (rowActions ? 1 : 0) + (selectable ? 1 : 0)} style={{ height: windowRows[0].start, padding: 0, border: 0 }} /></tr> : null}
            {visibleItems.map(({ item: it, index: k }) => {
              if (it.kind === "group") {
                const closed = collapsed.includes(it.g);
                return (
                  <tr key={`g${k}`} className="gr">
                    {selectable ? <td /> : null}
                    {cols.map((c, j) => j === 0 ? (
                      <td key={c}><button className="dt-sort" aria-expanded={!closed} onClick={() => setCollapsed(closed ? collapsed.filter((x) => x !== it.g) : [...collapsed, it.g])}><ChevronRight size={12} style={{ marginRight: 6, verticalAlign: -2, transform: closed ? "none" : "rotate(90deg)", transition: "transform .15s" }} />{it.g}<span className="stat-s" style={{ marginLeft: 8 }}>{it.n}</span></button></td>
                    ) : <td key={c} className={numeric.has(c) ? "r num" : undefined}>{numeric.has(c) ? fmtKey(c, reduce(it.ix.map((i) => rows[i][c]).filter(isNum), view.summary)) : ""}</td>)}
                    {rowActions ? <td /> : null}
                  </tr>
                );
              }
              const ck = `${it.i}:${it.sub ? 1 : 0}`;
              const cached = rowCache.get(ck);
              if (cached) return cached;
              const r = rows[it.i];
              const el = (
                <tr key={`r${it.i}`} className={`clickable${it.sub ? " sub" : ""}`} data-sel={sel === it.i} data-key={pick ? String(r[pick.key]) : undefined} tabIndex={0} onClick={() => setSel(it.i)} onKeyDown={(e) => { if (e.key === "Enter") setSel(it.i); }}>
                  {selectable ? <td className="dt-chk" onClick={(e) => e.stopPropagation()}><input type="checkbox" aria-label={`Select ${String(r.ticker ?? it.i + 1)}`} checked={picked.has(it.i)} onChange={() => { const n = new Set(picked); if (n.has(it.i)) n.delete(it.i); else n.add(it.i); tick(n); }} /></td> : null}
                  {cols.map((c, j) => (
                    <td key={c} className={`${numeric.has(c) ? "r num" : ""}${j === 0 ? " strong" : ""}${flash[`${it.i}:${c}`] !== undefined ? " flash" : ""}${hatch && (r[c] === null || r[c] === undefined || r[c] === "Unknown") ? " unk" : ""}`} style={{ ...cellStyle(c, r[c]), ...colStyle(c) }}>{render(r, it.i, c)}</td>
                  ))}
                  {rowActions ? <td className="ra" onClick={(e) => e.stopPropagation()}>{rowActions(r)}</td> : null}
                </tr>
              );
              rowCache.set(ck, el);
              return el;
            })}
            {virtual && windowRows.length ? <tr aria-hidden="true"><td colSpan={cols.length + (rowActions ? 1 : 0) + (selectable ? 1 : 0)} style={{ height: Math.max(0, virtualizer.getTotalSize() - windowRows[windowRows.length - 1].end), padding: 0, border: 0 }} /></tr> : null}
          </tbody>
          {rows.length > 3 && Object.keys(medians).length ? (
            <tfoot>
              <tr className="dt-foot">
                {selectable ? <td /> : null}
                {cols.map((c, j) => <td key={c} className={numeric.has(c) ? "r num" : undefined} style={colStyle(c)}>{j === 0 ? "Median" : c in medians ? numText(c, medians[c]) : ""}</td>)}
                {rowActions ? <td /> : null}
              </tr>
            </tfoot>
          ) : null}
        </table>
      </div>
      {rows.length > max ? <nav className="dt-pages" aria-label="Table pages"><span role="status">Rows {currentPage * max + 1}–{Math.min((currentPage + 1) * max, rows.length)} of {rows.length}</span><button className="btn sm ghost" disabled={currentPage === 0} onClick={() => changePage(currentPage - 1)}>Previous</button><button className="btn sm ghost" disabled={(currentPage + 1) * max >= rows.length} onClick={() => changePage(currentPage + 1)}>Next</button></nav> : null}
      <div className="dt-cards">
        {!virtual && shown.map((i) => (
          <div key={i} className="dt-card" onClick={() => setSel(i)}>
            {cols.map((c) => <div key={c}><span>{colLabel(c)}</span><span>{render(rows[i], i, c)}</span></div>)}
          </div>
        ))}
      </div>
      {sel !== null && rows[sel] ? (
        <aside className="dt-drawer" aria-label="Row details">
          <h4><span>Row {sel + 1}</span><button className="btn sm ghost" aria-label="Close" onClick={() => setSel(null)}><X size={13} /></button></h4>
          {typeof opts?.detail === "function" ? (opts.detail as (row: Row) => ReactNode)(rows[sel]) : null}
          <dl className="kv">{base.map((c) => <div key={c}><dt>{colLabel(c)}</dt><dd className={isNum(rows[sel][c]) ? "num" : undefined}>{numText(c, rows[sel][c])}</dd></div>)}</dl>
        </aside>
      ) : null}
    </div>
  );
}
