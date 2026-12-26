"use client";

import { Blocks, CandlestickChart, ChartArea, ChartBarBig, ChartCandlestick, ChartColumn, ChartColumnIncreasing, ChartColumnStacked, ChartLine, ChartNoAxesColumn, ChartScatter, ChevronLeft, ChevronRight, Camera, Columns3, Download, FileText, Grid2x2, Grid3x3, Layers, Link2, ListTree, Maximize2, Minimize2, MoreHorizontal, Pause, Pencil, Play, Redo2, Search, Settings2, SquareFunction, Table2, TrendingUpDown, Undo2, Waves, X, type LucideIcon } from "@/kit/icons";
import { useQuery } from "@tanstack/react-query";
import { Fragment, memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import type { Vela as VelaChart } from "@luxalgo/vela";
import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { studio } from "../api";
import { DERIVED, type Ohlcv, transformBars } from "../chart/bars";
import { ObjectsPanel, type PlotRow, StatsPanel, type SymRow, Watchlist } from "../chart/ChartPanels";
import { ChartSettings, type SettingsPage } from "../chart/ChartSettings";
import { toCsv } from "@/charts/export";
import { paint, type TradeMark } from "../chart/layers";
import { Legend } from "../chart/Legend";
import { Pop } from "../chart/Pop";
import { DatePick } from "@/kit/DatePick";
import { SymbolSearch } from "../chart/SymbolSearch";
import { boot, cv, feed, groupType, push, tint } from "../chart/vela";
import { decodeLink, encodeLink, load, pullChart, readView, saveView, type Spread, store, TFS, TOOL_GROUPS, TOOL_KEYS, type View, VIEW0 } from "../chart/view";
import { autoShapes } from "../chart/auto";
import { useShots } from "../chart/shots";
import { closeShare, firstAt, relativeVolume } from "../chart/volume";
import "../chart/chart.css";
import { ChartGrid, GridControls } from "./ChartGrid";
import type { DevPreview } from "./devTypes";
import { type IndicatorInfo, IndicatorPicker, type OnlyChart } from "./IndicatorPicker";

type Bar = { time: string; open: number; high: number; low: number; close: number; volume: number };
type Pts = { date: string; symbol?: string | null; value: number | null }[];
const ms = (d: string) => Date.parse(d);
/** Typical time between bars, for the empty space kept after the last one. */
const gap = (d: Ohlcv[]) => (d.length > 1 ? (d.at(-1)!.time - d[Math.max(0, d.length - 21)]!.time) / Math.min(20, d.length - 1) : 864e5);
const day = (t: number) => new Date(t).toISOString().slice(0, 10);

export const SPEEDS = [1, 2, 5, 10, 20, 50];
const RANGES = ["1M", "3M", "6M", "1Y", "5Y", "ALL"] as const;
const STYLES: Record<string, [string, LucideIcon]> = { candles: ["Candles", ChartCandlestick], hollow: ["Hollow candles", CandlestickChart], bars: ["OHLC bars", ChartNoAxesColumn], heikinashi: ["Heikin-Ashi", ChartColumnStacked], line: ["Line", ChartLine], linemarkers: ["Line with markers", ChartScatter], stepline: ["Step line", ChartColumnIncreasing], area: ["Area", ChartArea], baseline: ["Baseline", Waves], columns: ["Columns", ChartColumn], renko: ["Renko", Blocks], linebreak: ["Line break", Columns3], kagi: ["Kagi", TrendingUpDown], pnf: ["Point and figure", Grid3x3], range: ["Range bars", ChartBarBig] };
const STYLE_GROUPS = [["Bars", ["candles", "hollow", "bars", "heikinashi"]], ["Lines and areas", ["line", "linemarkers", "stepline", "area", "baseline", "columns"]], ["Price only", ["renko", "linebreak", "kagi", "pnf", "range"]]] as const;
const SCALES = [["price", "Linear"], ["log", "Log"], ["percent", "Percent"], ["indexed", "Indexed to 100"]] as const;
const TPL_KEY = "studio:chart:templates", WATCH_KEY = "studio:chart:watch", PREFS = "studio:drawings:prefs";
const NO_NOTES: string[] = [], NO_BARS: Record<string, Bar[]> = {}, NONE: Ohlcv[] = [];
const download = (name: string, href: string) => { const a = document.createElement("a"); a.href = href; a.download = name; a.click(); if (href.startsWith("blob:")) setTimeout(() => URL.revokeObjectURL(href)); };
/** The view a shared link asked for (`?chart=`), read once per page load. */
const linked = typeof window === "undefined" ? null : decodeLink(new URLSearchParams(window.location.search).get("chart"));

type Snap = { view: View; compare: string[]; spread: Spread | null };
type Panel = "stats" | "objects" | null;
const big = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 });
/** Vela writes every value to two decimals; from a million up the size is what matters. */
const short = (v: string) => { const n = Number(v); return v.trim() && Math.abs(n) >= 1e6 ? big.format(n) : v; };
const ONLY = "studio:chart:only";
const HEIGHTS = "studio:chart:heights";
/** A pane by what it holds: its id changes on every load. */
const paneKey = (p: { kind: string; indicators: { title: string }[] }) => (p.kind === "price" ? "price" : p.indicators.map((i) => i.title.replace(/\(.*/, "")).join("+"));

/** Build's chart: price with the strategy's trades, plots and drawings, volume at price, and replay controls that drive the debugger. */
export const DevChart = memo(function DevChart({ symbol, prev, pausedAt, playing, speed, onPlay, onSpeed, onGo, onExit, onMark, onNote, notes = NO_NOTES, drawKey, max, onMax, onAddIndicator, onSymbol, highlight, orders }: {
  symbol: string; prev: DevPreview | null; drawKey: string; pausedAt: string | null; playing: boolean; speed: number;
  onPlay: (on: boolean) => void; onSpeed: (s: number) => void; onGo: (date: string | null, step?: 1 | -1) => void; onExit?: () => void; onMark?: (date: string) => void; onNote?: (date: string) => void; notes?: string[]; max?: boolean; onMax?: () => void; onAddIndicator?: (ind: IndicatorInfo) => void;
  /** Asked for a name the preview does not hold; the page previews it. */ onSymbol?: (s: string) => void; /** Dates to shade: where a rule was true. */ highlight?: string[];
  /** What the code ordered on the paused bar. */ orders?: Record<string, unknown>[];
}) {
  const root = useRef<HTMLDivElement>(null), box = useRef<HTMLDivElement>(null);
  const [ws, setWs] = useState<VelaWorkspace | null>(null);
  const [chart, setChart] = useState<VelaChart | null>(null);
  const [snap, setSnap] = useState<Snap>(() => (linked ? { view: linked.view, compare: linked.compare, spread: linked.spread } : { view: readView(), compare: [], spread: null }));
  const { view, compare, spread } = snap;
  // One history for view changes and drawings, newest last: a view step holds both sides, a drawing step points at Vela's own history.
  const past = useRef<("draw" | { from: Snap; to: Snap })[]>([]), next = useRef<typeof past.current>([]), [, histTick] = useState(0);
  const note = (step: (typeof past.current)[number]) => { past.current = [...past.current, step].slice(-100); next.current = []; histTick((n) => n + 1); };
  const snapRef = useRef(snap); snapRef.current = snap;
  const change = useCallback((p: Partial<Snap>) => { const from = snapRef.current, to = { ...from, ...p }; snapRef.current = to; note({ from, to }); setSnap(to); saveView(to.view); }, []);
  const setV = useCallback((p: Partial<View>) => change({ view: { ...snapRef.current.view, ...p } }), [change]);
  const setCompare = (c: string[]) => { if (c.join() !== compare.join()) change({ compare: c.slice(0, 6), ...(c.length && view.scale === "price" ? { view: { ...view, scale: "percent" } } : {}) }); };
  const travel = useCallback((back: boolean) => {
    const [a, b] = back ? [past, next] : [next, past], step = a.current.at(-1); if (!step) return;
    a.current = a.current.slice(0, -1); b.current = [...b.current, step];
    if (step === "draw") chart?.drawings[back ? "undo" : "redo"](); else { const s = back ? step.from : step.to; setSnap(s); saveView(s.view); }
    histTick((n) => n + 1);
  }, [chart]);

  // Symbol: the search or the run's symbols (`,` and `.` step through them); the debugger's paused symbol wins when it changes.
  const [pick, setPick] = useState<string | null>(linked?.sym ?? null), first = useRef(true);
  useEffect(() => { if (first.current) { first.current = false; return; } setPick(null); }, [symbol]);
  const sym = (pick ?? symbol).trim().toUpperCase();
  const [seed, setSeed] = useState<string | null>(null);
  const perSym = useMemo(() => {
    const m = new Map<string, SymRow>();
    for (const t of [...(prev?.trades ?? [])].sort((a, b) => String(a.exit_date).localeCompare(String(b.exit_date)))) {
      const k = String(t.symbol ?? symbol).toUpperCase(), r = m.get(k) ?? { n: 0, pnl: 0, wins: 0, dd: 0, peak: 0, curve: [0] };
      r.n++; r.pnl += Number(t.pnl) || 0; if (Number(t.pnl) > 0) r.wins++;
      r.peak = Math.max(r.peak, r.pnl); r.dd = Math.min(r.dd, r.pnl - r.peak); r.curve.push(r.pnl); m.set(k, r);
    }
    // Counts come from the server when it sends them (exact for 4,000-name runs); the sparkline curve comes from the trades.
    for (const r of prev?.symbol_stats ?? []) { const x = m.get(r.symbol) ?? { n: 0, pnl: 0, wins: 0, dd: 0, peak: 0, curve: [0] }; m.set(r.symbol, { ...x, n: r.trades, pnl: r.pnl, wins: r.wins, dd: r.max_dd }); }
    return [...m].sort((a, b) => b[1].n - a[1].n);
  }, [prev?.trades, prev?.symbol_stats, symbol]);
  const show = (s: string) => { if (!onSymbol || perSym.some(([k]) => k === s)) return setPick(s); setPick(null); onSymbol(s); };

  const [grid, setGrid] = useState(false), [panel, setPanel] = useState<Panel>(null), [settings, setSettings] = useState<SettingsPage | null>(null), [picker, setPicker] = useState(false);
  // A run's trades pinned as a baseline layer: the next preview's entries diff against it.
  const [baseline, setBaseline] = useState<{ sym: string; dates: string[] } | null>(null);
  const [templates, setTemplates] = useState<Record<string, View & { compare: string[] }>>(() => load(TPL_KEY, {}));
  const saveTemplates = (t: typeof templates) => { setTemplates(t); store(TPL_KEY, t); };
  const [watch, setWatch] = useState<string[]>(() => load(WATCH_KEY, []));
  const saveWatch = (w: string[]) => { setWatch(w); store(WATCH_KEY, w); };
  // The server copy lands in storage first; then view, templates and watchlist re-read it and the chart loads drawings.
  const [synced, setSynced] = useState(false);
  useEffect(() => { void pullChart().then(() => { setSynced(true); if (!linked) setSnap((s) => ({ ...s, view: readView() })); setTemplates(load(TPL_KEY, {})); setWatch(load(WATCH_KEY, [])); }); }, []);
  const [quotes, setQuotes] = useState<Record<string, { last: number; chg: number }>>({});
  useEffect(() => {
    const want = watch.filter((w) => !quotes[w]).slice(0, 8); if (!max || !want.length) return;
    void studio<{ bars: Record<string, Bar[]> }>("GET", `/bars?symbols=${encodeURIComponent(want.join(","))}&tf=1d`).then((d) => setQuotes((q) => {
      const out = { ...q }; for (const [k, b] of Object.entries(d.bars)) { const a = b.at(-1), z = b.at(-2); if (a) out[k] = { last: a.close, chg: z ? a.close / z.close - 1 : 0 }; } return out;
    }), () => undefined);
  }, [max, watch, quotes]);
  // Per-output colours, kept per strategy.
  const colorKey = `studio:chart:colors:${drawKey}`;
  const [colors, setColors] = useState<Record<string, string>>({});
  useEffect(() => setColors(load(colorKey, {})), [colorKey]);
  const setColor = (n: string, c: string) => setColors((x) => { const out = { ...x, [n]: c }; store(colorKey, out); return out; });
  const [hidden, setHidden] = useState<string[]>([]), [own, setOwn] = useState<Record<string, boolean>>({}), [filter, setFilter] = useState<"all" | "win" | "loss">("all");

  // Bars for one symbol and timeframe. History before the preview stays; bars after its last date are the hold-out and are never shown.
  const [got, setGot] = useState<{ key: string; bars: Bar[]; error?: string } | null>(null);
  const want = `${sym}|${view.tf}`;
  useEffect(() => {
    if (!sym) return;
    const request = new AbortController();
    void studio<{ bars: Record<string, Bar[]> }>("GET", `/bars?symbols=${encodeURIComponent(sym)}&tf=${view.tf}&sealed=true`, undefined, request.signal).then(
      (d) => { if (!request.signal.aborted) setGot(d.bars[sym]?.length ? { key: want, bars: d.bars[sym] } : { key: want, bars: [], error: `No bars for ${sym}` }); },
      (e: Error) => { if (!request.signal.aborted) setGot({ key: want, bars: [], error: e.message }); });
    return () => request.abort();
  }, [sym, view.tf, want]);
  const from = prev?.bars?.[0]?.date, to = prev?.bars?.at(-1)?.date;
  const bars = useMemo(() => (got?.bars ?? []).filter((b) => !to || b.time <= to), [got, to]);
  const derived = DERIVED.has(view.style) ? view.style : "";
  // factors, portfolios and readings of Volatility have a close and nothing else, which candles cannot show
  const plain = useMemo(() => bars.length > 1 && bars.slice(-20).every((b) => b.open === b.close && b.high === b.low), [bars]), bodies = ["candles", "hollow", "bars", "heikinashi"].includes(view.style);
  const data = useMemo(() => transformBars(bars.map((b) => ({ time: ms(b.time), open: b.open, high: b.high, low: b.low, close: b.close, volume: b.volume })), derived), [bars, derived]);
  /** The bar a date belongs to: weekly and monthly bars are dated at their end. */
  const snapTo = useCallback((d: string) => data[Math.min(data.length - 1, firstAt(data, ms(d)))]?.time ?? ms(d), [data]);
  // Compare and spread bars, keyed symbol|timeframe.
  const [cmpBars, setCmpBars] = useState<Record<string, Bar[]>>(NO_BARS);
  const ck = useCallback((s: string) => `${s}|${view.tf}`, [view.tf]);
  useEffect(() => {
    const need = [...compare, ...(spread ? [spread.sym] : [])].filter((c) => !cmpBars[ck(c)]); if (!need.length) return;
    const request = new AbortController();
    void studio<{ bars: Record<string, Bar[]> }>("GET", `/bars?symbols=${encodeURIComponent(need.join(","))}&tf=${view.tf}`, undefined, request.signal).then((d) => {
      if (!request.signal.aborted) setCmpBars((x) => ({ ...x, ...Object.fromEntries(need.map((k) => [ck(k), d.bars[k] ?? []])) }));
    }, () => undefined);
    return () => request.abort();
  }, [compare, spread, ck, view.tf]); // eslint-disable-line react-hooks/exhaustive-deps

  const [light, setLight] = useState<boolean | null>(null);
  useEffect(() => {
    const ws = root.current?.closest(".ws"), sync = () => setLight(!!ws?.classList.contains("is-light")); sync();
    if (!ws) return;
    const obs = new MutationObserver(sync); obs.observe(ws, { attributes: true, attributeFilter: ["class"] });
    return () => obs.disconnect();
  }, []);
  const rows = useMemo(() => (prev?.trades ?? []).filter((t) => !t.symbol || String(t.symbol).toUpperCase() === sym), [prev?.trades, sym]);
  const shown = useMemo(() => rows.filter((r) => filter === "all" || (filter === "win" ? Number(r.pnl) > 0 : Number(r.pnl) <= 0)), [rows, filter]);
  const currentTrade = pausedAt ? shown.findLastIndex((r) => String(r.entry_date) <= pausedAt) : -1;
  const hop = useCallback((d: 1 | -1) => {
    const t = shown[pausedAt ? (d > 0 ? shown.findIndex((r) => String(r.entry_date) > pausedAt) : shown.findLastIndex((r) => String(r.entry_date) < pausedAt)) : d > 0 ? 0 : shown.length - 1];
    if (t) onGo(String(t.entry_date));
  }, [shown, pausedAt, onGo]);

  const rank = useQuery({ queryKey: ["studio", "rank", sym], enabled: !!view.rank && !!sym, staleTime: Infinity, retry: false, queryFn: () => studio<{ points: Pts }>("GET", `/bars/rank?symbol=${encodeURIComponent(sym)}&sealed=true`).then((r) => ({ sym, points: r.points })) });
  // Panes worked out here: this symbol's P&L marked to the close, names held across the run, accumulation and distribution.
  const extra = useMemo(() => {
    const out: Record<string, Pts> = {};
    if (view.eq && rows.length) {
      const eq: Pts = [], dd: Pts = [], ex: Pts = [];
      let peak = 0;
      for (const b of bars) {
        if (from && b.time < from) continue;
        let v = 0, pos = 0;
        for (const t of rows) {
          const dir = String(t.side).toLowerCase() === "short" ? -1 : 1;
          if (String(t.exit_date) <= b.time) v += Number(t.pnl) || 0;
          else if (String(t.entry_date) <= b.time) { v += (b.close - Number(t.entry)) * Number(t.shares) * dir; pos += dir * Number(t.shares) * b.close; }
        }
        peak = Math.max(peak, v); eq.push({ date: b.time, value: v }); dd.push({ date: b.time, value: v - peak }); ex.push({ date: b.time, value: pos });
      }
      Object.assign(out, { Equity: eq, Drawdown: dd, Exposure: ex });
      if (perSym.length > 1) out["Names held"] = ex.map((p) => ({ date: p.date, value: new Set((prev?.trades ?? []).filter((t) => String(t.entry_date) <= p.date && String(t.exit_date) > p.date).map((t) => t.symbol)).size }));
    }
    if (view.rank && rank.data?.sym === sym) out["Momentum rank"] = rank.data.points;
    if (view.ad) { let sum = 0; out["Accumulation and distribution"] = bars.map((b) => ({ date: b.time, value: (sum += (2 * closeShare({ ...b, time: 0 }) - 1) * b.volume) })); }
    return out;
  }, [view.eq, view.ad, view.rank, rank.data, sym, rows, bars, from, perSym.length, prev?.trades]);

  // The chart is made once per theme; symbol, timeframe and bar type then swap its data in place, so zoom, panes and drawings stay.
  const drawn = useRef<Ohlcv[]>(NONE), handles = useRef(new Map<string, { h: { setVisible: (v: boolean) => void; remove: () => void }; own: boolean; sig: string }>()), looks = `studio:chart:looks:${light ? "light" : "dark"}`, looking = useRef(false);
  const ready = data.length > 0 && light !== null && synced;
  const shownBars = useRef(90), dataRef = useRef(data), tfRef = useRef(view.tf); dataRef.current = data; tfRef.current = view.tf;
  useEffect(() => {
    const el = box.current; if (!el || !ready) return;
    let dead = false, c: VelaChart | null = null;
    const host = Object.assign(document.createElement("div"), { className: "ch-dialogs" }); (el.closest(".ws") ?? document.body).append(host);
    void boot().then(({ Vela, createTheme }) => {
      if (dead) return;
      const d = dataRef.current, up = cv("--up", el), down = cv("--down", el), n = Math.max(40, Math.round(el.clientWidth / 7)), range = linked?.range ?? { from: d[Math.max(0, d.length - n)]!.time, to: d.at(-1)!.time + 5 * gap(d) };
      drawn.current = d; shownBars.current = n;
      c = new Vela(el, { data: d, timeframe: tfRef.current, theme: createTheme({ colors: { background: cv("--island", el), accent: cv("--accent", el) } }), upColor: up, downColor: down, height: el.clientHeight, visibleRange: range, volume: false, animations: { intro: false }, drawings: { groups: TOOL_GROUPS },
        // The last-price tag covers the axis label under it, so that label steps aside.
        priceAxis: { ticks: ({ pane, defaults, priceToY }) => { const last = dataRef.current.at(-1)?.close; return pane.kind !== "price" || last == null ? null : defaults.map((t) => (Math.abs(priceToY(t.price) - priceToY(last)) < 15 ? { ...t, label: "" } : t)); } } });
      void c.ready().then(() => {
        if (dead) return;
        // Vela mounts its dialogs in the chart; a narrow pane would clip them, so they get the window, with the chart's theme.
        host.dataset.velaTheme = el.querySelector<HTMLElement>("[data-vela-theme]")?.dataset.velaTheme ?? "";
        // The mark on the canvas is replaced by the Vela link in the chart's footer (NOTICE asks for one of them).
        c!.renderer.set({ attribution: false, historyChords: false, countdown: false, dialogHost: host });
        const saved = load<unknown>(looks, null); if (saved) c!.renderer.applyConfig(saved as Parameters<VelaChart["renderer"]["applyConfig"]>[0]);
        c!.renderer.onConfigChanged(() => { if (looking.current) store(looks, c!.renderer.getConfig()); });
        c!.drawings.setToolShortcuts(Object.fromEntries(Object.entries(TOOL_KEYS).map(([k, t]) => [t, `Alt+${k.slice(3)}`])));
        handles.current.clear(); c!.addNativeIndicator("atlas.spans"); c!.addNativeIndicator("atlas.trades"); setChart(c);
      });
    });
    let frame = 0, width = 0, height = 0;
    const ro = new ResizeObserver(() => {
      if (frame) return;
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (!c || !el.clientWidth || !el.clientHeight || (width === el.clientWidth && height === el.clientHeight)) return;
        width = el.clientWidth; height = el.clientHeight; c.resize();
      });
    });
    ro.observe(el);
    return () => { dead = true; ro.disconnect(); cancelAnimationFrame(frame); setChart(null); c?.destroy(); host.remove(); };
  }, [ready, light]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!chart || !data.length || drawn.current === data) return;
    drawn.current = data;
    // Keep the dates on screen, at least 40 bars of them; past the end of the new bars, keep the zoom.
    const r = chart.getVisibleRange(), n = data.length - 1, end = Math.min(n, firstAt(data, r?.to ?? data[n]!.time)), wide = r ? Math.max(40, r.to > data[n]!.time ? shownBars.current : end - firstAt(data, r.from)) : shownBars.current;
    shownBars.current = wide;
    void chart.setMarket({ data, timeframe: view.tf, visibleRange: { from: data[Math.max(0, end - wide)]!.time, to: data[end]!.time + (end === n ? 5 * gap(data) : 0) } });
  }, [chart, data, view.tf]);

  const plots = prev?.plots;
  useEffect(() => {
    if (!chart || !data.length) return;
    const closes = (b: Bar[]) => b.map((x) => ({ date: x.time, value: x.close }));
    const cmp = Object.fromEntries(compare.filter((c) => cmpBars[ck(c)]?.length).map((c) => [c, closes(cmpBars[ck(c)]!)])) as Record<string, Pts>, sp: Record<string, Pts> = {};
    if (spread && cmpBars[ck(spread.sym)]) {
      const b = new Map(cmpBars[ck(spread.sym)]!.map((x) => [x.time, x.close])), pts = bars.filter((x) => b.has(x.time));
      sp[`${sym}${spread.mode === "ratio" ? "/" : "−"}${spread.sym}`] = pts.map((x) => ({ date: x.time, value: spread.mode === "ratio" ? x.close / b.get(x.time)! : x.close - b.get(x.time)! }));
      const ra = pts.map((x, i) => (i ? x.close / pts[i - 1]!.close - 1 : 0)), rb = pts.map((x, i) => (i ? b.get(x.time)! / b.get(pts[i - 1]!.time)! - 1 : 0));
      sp[`Corr 60 ${spread.sym}`] = pts.map((x, i) => {
        if (i < 60) return { date: x.time, value: null };
        const a = ra.slice(i - 59, i + 1), c = rb.slice(i - 59, i + 1), ma = a.reduce((p, v) => p + v, 0) / 60, mc = c.reduce((p, v) => p + v, 0) / 60;
        let cov = 0, va = 0, vc = 0; for (let k = 0; k < 60; k++) { cov += (a[k]! - ma) * (c[k]! - mc); va += (a[k]! - ma) ** 2; vc += (c[k]! - mc) ** 2; }
        return { date: x.time, value: va && vc ? cov / Math.sqrt(va * vc) : null };
      });
    }
    // A run on other symbols has nothing to draw here, so its plots stay off this chart.
    const mine = Object.fromEntries(Object.entries(plots ?? {}).filter(([, p]) => !p.length || p.some((x) => !x.symbol || x.symbol === sym)));
    const src: Record<string, Pts> = { ...mine, ...cmp, ...extra, ...sp };
    // Each bar shows the last value dated inside it, so daily plots also sit right on weekly, monthly and price-only bars.
    const align = (pts: Pts) => { const p = pts.filter((x) => !x.symbol || x.symbol === sym); let k = 0; return data.map((b) => { let v: number | null = null; while (k < p.length && ms(p[k]!.date) <= b.time) v = p[k++]!.value; return { time: b.time, value: v }; }); };
    // `Name(args).key` plots share one pane or overlay; plain plots on the price chart share one group so fills between them work.
    const groups: Record<string, string[]> = {};
    Object.keys(src).forEach((n, i) => {
      feed.plots[n] = align(src[n] ?? []);
      feed.colors[n] = n === "Drawdown" ? cv("--down", box.current ?? undefined) : cv(`--s${(i % 6) + 1}`, box.current ?? undefined);
      const wantOwn = n in sp || n in extra ? own[n] ?? true : n in cmp ? false : own[n] ?? prev?.plot_charts?.[n] !== "main";
      feed.own[n] = wantOwn;
      (groups[`${/^(.+\))\.[^.]+$/.exec(n)?.[1] ?? (wantOwn ? n : "main")}|${wantOwn ? "own" : "main"}`] ??= []).push(n);
    });
    Object.assign(feed, { groups, hidden: new Set(hidden), over: colors, draw: prev?.draw ?? null });
    Object.entries(groups).forEach(([g, list]) => {
      const wantOwn = feed.own[list[0]!]!, prefix = g.split("|")[0]!, sig = list.map((n) => colors[n] ?? "").join();
      let e = handles.current.get(g);
      if (e && e.sig !== sig) { e.h.remove(); handles.current.delete(g); e = undefined; } // Vela keeps a running instance's styles, so a new colour gets a new instance
      if (!e) { e = { h: chart.addNativeIndicator(groupType!(g, prefix === "main" ? "Plots" : prefix, wantOwn ? "new" : "price"), { inputs: { name: g } }), own: wantOwn, sig }; handles.current.set(g, e); }
      e.h.setVisible(list.some((n) => !hidden.includes(n)));
    });
    handles.current.forEach((e, g) => { if (!(g in groups)) { e.h.remove(); handles.current.delete(g); } });
    // Each indicator pane comes back at the height it was dragged to.
    const tall = load<Record<string, number>>(HEIGHTS, {});
    chart.panes.list().forEach((p) => { const w = tall[paneKey(p)]; if (w) chart.panes.setHeightWeight(p.id, w); });
    const el = box.current ?? undefined, bar = (d: string) => { const i = Math.min(data.length - 1, firstAt(data, ms(d))); return { from: data[i]!.time, to: data[i + 1]?.time ?? data[i]!.time + 864e5 }; };
    feed.bg = (prev?.draw?.bg ?? []).map((b) => ({ ...bar(b.date), color: b.color }));
    // Green above SPY's 200-day mean, red below; stronger in high volatility.
    if (view.regime) for (const r of prev?.regimes ?? []) if (r.regime !== "warm-up") feed.bg.push({ from: ms(r.from), to: ms(r.to), color: tint(cv(r.regime.startsWith("trend up") ? "--up" : "--down", el), r.regime.endsWith("high vol") ? "22" : "0e") });
    feed.shapes = (prev?.draw?.shapes ?? []).filter((s) => !s.symbol || s.symbol === sym).map((s) => ({ ...s, x1: snapTo(s.x1), x2: snapTo(s.x2), color: s.color ?? cv("--s1", el) }));
    if (view.auto) { const seen = pausedAt ? data.filter((b) => b.time <= ms(pausedAt)) : data; feed.shapes.push(...autoShapes(seen, cv("--up", el), cv("--down", el)).map((s) => ({ ...s, x1: snapTo(s.x1), x2: snapTo(s.x2), color: s.color! }))); }
    push();
  }, [chart, data, plots, hidden, own, sym, prev?.plot_charts, prev?.draw, compare, cmpBars, extra, spread, view.regime, view.auto, view.auto ? pausedAt : null, prev?.regimes, colors, light]); // eslint-disable-line react-hooks/exhaustive-deps

  // Studies that are only looked at: kept in this browser, put back whenever the chart is made again, and gone when closed on the chart.
  const [natives, setNatives] = useState<{ type: string; title: string }[]>([]), only = useRef(new Map<string, OnlyChart>()), shownSym = useRef(sym); shownSym.current = sym;
  const putOnly = useCallback((c: VelaChart, x: OnlyChart) => { const h = "native" in x ? c.addNativeIndicator(x.native) : c.addIndicator(x.source, { language: "pine", title: x.name }); only.current.set(h.id, x); }, []), addOnly = (x: OnlyChart) => { if (!chart) return; putOnly(chart, x); store(ONLY, [...only.current.values()]); };
  useEffect(() => { if (!chart) return; let live = true; const map = only.current; map.clear(); void chart.availableNativeIndicators().then((l) => { if (live) setNatives(l.filter((n) => n.supported && !n.type.startsWith("atlas.") && n.type !== "compare").map((n) => ({ type: n.type, title: n.title }))); }); const off = chart.on("indicator:removed", ({ id }) => { if (live && map.delete(id)) store(ONLY, [...map.values()]); }); void import("@/modules/charts/engine").then(({ ScriptEngine }) => { if (!live) return; chart.registerEngine("pine", new ScriptEngine("pine", () => shownSym.current)); for (const x of load<OnlyChart[]>(ONLY, [])) putOnly(chart, x); }); return () => { live = false; off(); map.clear(); }; }, [chart, putOnly]);

  // Canvas layers: volume at price, bubbles, profile, bar colours and the higher timeframe behind price.
  useEffect(() => {
    if (!chart) return;
    const el = box.current ?? undefined, up = cv("--up", el), down = cv("--down", el);
    Object.assign(paint, { volume: !!view.vol, heat: !!view.heat, bubbles: !!view.bubbles, profile: !!view.profile, htf: view.htf ?? "", half: view.half ?? 40, light: !!light, up, down, text: cv("--text", el), muted: cv("--text-3", el), panel: cv("--panel", el), font: getComputedStyle(el ?? document.body).fontFamily });
    paint.lit = new Set(highlight?.map(snapTo));
    paint.bars = new Map((prev?.draw?.bars ?? []).filter((b) => !b.symbol || b.symbol === sym).map((b) => [snapTo(b.date), b.color]));
    if (view.tint) { const rel = relativeVolume(data); data.forEach((b, i) => { if (!paint.bars.has(b.time)) paint.bars.set(b.time, `color-mix(in oklab, ${b.close >= b.open ? up : down} ${Math.round(Math.min(100, 18 + 40 * rel[i]!))}%, ${cv("--island", el)})`); }); }
    push();
  }, [chart, view.vol, view.heat, view.bubbles, view.profile, view.htf, view.half, view.tint, light, data, prev?.draw, sym, snapTo, highlight]);
  // Trades on price, held spans and the paused bar as shading; the view follows the paused bar.
  useEffect(() => {
    if (!chart || !data.length) return;
    const el = box.current ?? undefined, up = cv("--up", el), down = cv("--down", el), pct = (v: unknown) => `${Number(v) >= 0 ? "+" : "−"}${Math.abs(Number(v) * 100).toFixed(1)}%`;
    // Blind replay also hides trades that have not happened yet and the exit of the one still open.
    const cut = view.blind && pausedAt ? pausedAt : null, trades = cut ? shown.filter((t) => String(t.entry_date) <= cut) : shown;
    paint.trades = trades.map((t): TradeMark => {
      const long = String(t.side).toLowerCase() !== "short", open = !!cut && String(t.exit_date) > cut, a = String(t.entry_date), z = String(t.exit_date), end = open ? cut : z;
      return { from: snapTo(a), to: snapTo(end), entry: Number(t.entry), exit: open ? data[Math.min(data.length - 1, firstAt(data, ms(end)))]!.close : Number(t.exit), long, open, win: open || Number(t.pnl) >= 0, label: pct(t.return), date: a,
        lines: open ? [long ? "Long, open" : "Short, open", `${a} at ${Number(t.entry).toFixed(2)}`] : [`${long ? "Long" : "Short"} ${pct(t.return)}`, `${a} at ${Number(t.entry).toFixed(2)}${Number(t.shares) ? `, ${Number(t.shares).toLocaleString("en-US", { maximumFractionDigits: 0 })} shares` : ""}`, `${z} at ${Number(t.exit).toFixed(2)}`, ...(t.exit_reason ? [`${t.tag ? `${String(t.tag)}, ` : ""}${String(t.exit_reason)}, ${Number(t.bars) || 0} bars`] : []), `Worst ${pct(t.mae)}, best ${pct(t.mfe)}`] };
    });
    chart.marks.defineGroup({ id: "marks", label: "Marks" }); chart.marks.defineGroup({ id: "notes", label: "Comments" }); chart.marks.defineGroup({ id: "baseline", label: "Baseline entries" });
    const now = new Set(shown.map((t) => String(t.entry_date))), base = baseline?.sym === sym ? baseline.dates : [];
    chart.marks.set([
      ...(prev?.marks ?? []).filter((m) => m.symbol === sym && (!cut || m.date <= cut)).slice(-2000).map((m, i) => ({ id: `m${i}`, time: snapTo(m.date), group: "marks", title: m.label, tooltip: `${m.label}, ${m.date}`, glyph: { shape: "circle" as const, color: cv("--s1", el), letter: m.label.slice(0, 1).toUpperCase() } })),
      ...base.map((d) => ({ id: `base${d}`, time: snapTo(d), group: "baseline", title: now.has(d) ? "Baseline entry (kept)" : "Baseline entry (gone now)", tooltip: `Baseline entry ${d}${now.has(d) ? "" : ", not in this run"}`, glyph: { shape: "circle" as const, color: now.has(d) ? cv("--text-3", el) : down, letter: "b" } })),
      ...notes.map((d) => ({ id: `note${d}`, time: snapTo(d), group: "notes", title: "Comment", tooltip: `Comment on ${d}`, glyph: { shape: "circle" as const, color: cv("--accent", el), letter: "C" } })),
    ]);
    const at = pausedAt ? snapTo(pausedAt) : 0, after = pausedAt ? data[firstAt(data, at) + 1]?.time ?? at + 864e5 : 0;
    feed.spans = [...(trades.length <= 400 && !view.heat ? paint.trades.map((t) => ({ from: t.from, to: t.to, color: tint(t.win ? up : down, "09") })) : []), ...(pausedAt ? [{ from: at, to: after, color: tint(cv("--s1", el), "55") }] : [])];
    const cur = pausedAt ? trades.find((t) => String(t.entry_date) <= pausedAt && pausedAt <= String(t.exit_date)) : undefined;
    if (cur) {
      const dir = String(cur.side).toLowerCase() === "short" ? -1 : 1, en = Number(cur.entry), span = { from: snapTo(String(cur.entry_date)), to: snapTo(String(cur.exit_date)) };
      feed.tradeLines = [
        ...(cur.stop != null ? [{ price: Number(cur.stop), color: down, title: "Stop", ...span }] : []), ...(cur.target != null ? [{ price: Number(cur.target), color: up, title: "Target", ...span }] : []),
        ...(cut ? [] : [...(Number.isFinite(Number(cur.mae)) ? [{ price: en * (1 + dir * Number(cur.mae)), color: down, title: "Worst", ...span }] : []), ...(Number.isFinite(Number(cur.mfe)) ? [{ price: en * (1 + dir * Number(cur.mfe)), color: up, title: "Best", ...span }] : [])]),
      ];
    } else feed.tradeLines = [];
    // Orders the code placed on the paused bar, drawn ahead of it at their limit and stop.
    if (pausedAt) for (const o of orders ?? []) for (const k of ["limit", "stop"] as const) {
      const price = o[k], n = Number(o.quantity_or_direction); if (typeof price !== "number" || o.symbol !== sym) continue;
      feed.tradeLines.push({ price, color: n < 0 ? down : up, title: `${n < 0 ? "Sell" : "Buy"} ${k}${Math.abs(n) > 2 ? ` ${Math.abs(n).toLocaleString("en-US", { maximumFractionDigits: 0 })}` : ""}`, from: at, to: at + 864e5 * 20 });
    }
    push();
    if (pausedAt) { const r = chart.getVisibleRange(); if (r && (at < r.from || at > r.to)) { const w = r.to - r.from; chart.setVisibleRange({ from: at - w / 2, to: at + w / 2 }); } }
  }, [chart, data, shown, prev?.marks, sym, pausedAt, orders, notes, baseline, view.blind, view.heat, light]); // eslint-disable-line react-hooks/exhaustive-deps
  // Shading a rule that is true on no visible bar goes to the last one.
  useEffect(() => {
    const r = chart?.getVisibleRange(), last = highlight?.at(-1); if (!chart || !r || !last) return;
    if (!highlight!.some((d) => { const t = ms(d); return t >= r.from && t <= r.to; })) { const w = (r.to - r.from) / 2, t = ms(last); chart.setVisibleRange({ from: t - w, to: t + w }); }
  }, [chart, highlight]);
  useEffect(() => {
    const el = box.current; if (!chart || !el) return;
    // Vela does not announce a drag of the line between panes, so the heights are read when the pointer lifts.
    const up = () => { const p = chart.panes.list(); if (p.length > 1) store(HEIGHTS, { ...load<Record<string, number>>(HEIGHTS, {}), ...Object.fromEntries(p.flatMap((x) => (x.heightWeight ? [[paneKey(x), x.heightWeight]] : []))) }); };
    el.addEventListener("pointerup", up); return () => el.removeEventListener("pointerup", up);
  }, [chart]);
  // The crosshair's date is broadcast; the editor lights the lines that placed orders that day.
  useEffect(() => {
    if (!chart) return;
    let last = "";
    return chart.renderer.onCrosshairMove((e) => { const d = e.time == null ? "" : day(e.time); if (d !== last) { last = d; window.dispatchEvent(new CustomEvent("studio:cursor-date", { detail: d })); } });
  }, [chart]);
  // Click a trade: the debugger pauses on its entry. Alt+click a bar opens the line that placed its order; Shift+click comments on it.
  const keys = useRef({ alt: false, shift: false });
  useEffect(() => {
    const el = box.current; if (!chart || !el) return;
    const down = (e: PointerEvent) => { keys.current = { alt: e.altKey, shift: e.shiftKey }; };
    el.addEventListener("pointerdown", down, true);
    const off = chart.renderer.onClick((e) => {
      if (keys.current.alt) { if (e.time != null) onMark?.(day(e.time)); } else if (keys.current.shift) { if (e.time != null) onNote?.(day(e.time)); } else if (paint.hover) onGo(paint.hover.date);
    });
    return () => { el.removeEventListener("pointerdown", down, true); off(); };
  }, [chart, onMark, onNote, onGo]);

  // Drawings belong to the strategy and symbol; tool defaults, saved styles and favourites follow the user everywhere.
  useEffect(() => {
    if (!chart || !synced) return;
    const key = `studio:drawings:${drawKey}:${sym}`, d = chart.drawings, prefs = load<{ defaults?: Parameters<typeof d.setToolDefaults>[0]; favorites?: Parameters<typeof d.setFavorites>[0]; templates?: Parameters<typeof d.setToolTemplates>[0] } | null>(PREFS, null);
    d.fromJSON(load(key, {}) as Parameters<typeof d.fromJSON>[0]);
    if (prefs?.defaults) d.setToolDefaults(prefs.defaults);
    if (prefs?.templates) d.setToolTemplates(prefs.templates);
    if (prefs?.favorites) d.setFavorites(prefs.favorites);
    past.current = past.current.filter((x) => x !== "draw"); next.current = next.current.filter((x) => x !== "draw");
    const offs = [
      ...(["drawing:created", "drawing:edited", "drawing:removed"] as const).map((e) => chart.on(e, () => { store(key, d.toJSON()); note("draw"); })),
      chart.on("drawing:history", () => store(key, d.toJSON())),
      ...(["drawing:defaults", "drawing:favorites", "drawing:templates"] as const).map((e) => chart.on(e, () => store(PREFS, { defaults: d.toolDefaults(), favorites: d.favorites(), templates: d.toolTemplates() }))),
    ];
    return () => offs.forEach((off) => off());
  }, [chart, drawKey, sym, synced]);

  useEffect(() => {
    if (!chart) return;
    const hollow = view.style === "hollow", el = box.current ?? undefined;
    chart.renderer.set({ priceStyle: plain && bodies ? "line" : hollow || derived ? "candles" : view.style, logScale: view.scale === "log", scaleMode: view.scale === "log" ? "price" : view.scale });
    if (hollow || !load(looks, null)) chart.renderer.applyConfig({ candles: { bodyVisible: !hollow, borderVisible: hollow }, line: { color: cv("--text", el), width: 1.5 } } as Parameters<VelaChart["renderer"]["applyConfig"]>[0]);
    chart.drawings.showToolbar(view.rail);
  }, [chart, view.style, view.scale, view.rail, derived, looks, plain, bodies]);
  const [readout, setReadout] = useState<import("@luxalgo/vela").DataWindowReadout | null>(null);
  useEffect(() => {
    if (!chart || !view.dw) return setReadout(null);
    setReadout(chart.renderer.dataWindowReadout());
    return chart.renderer.onCrosshairMove(() => setReadout(chart.renderer.dataWindowReadout()));
  }, [chart, view.dw]);
  // Blind replay: bars after the paused one stay hidden.
  useEffect(() => {
    if (!chart) return;
    if (view.blind && pausedAt) void chart.replay.start({ from: snapTo(pausedAt) });
    else if (chart.replay.state.active) chart.replay.stop();
  }, [chart, view.blind, pausedAt, snapTo]);
  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => onGo(null, 1), 600 / speed);
    return () => clearInterval(t);
  }, [playing, speed, onGo]);

  // Keys while the chart has the pointer or focus: letters open the symbol search, Alt+letter arms a tool, ⌘Z undoes.
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      const t = e.target instanceof Element ? e.target : null, el = root.current;
      if (!el || !el.offsetParent || t?.closest("input, textarea, select, .monaco-editor, [role=dialog], dialog")) return;
      const mine = el.contains(t) || (t === document.body && el.matches(":hover")), mod = e.metaKey || e.ctrlKey;
      if (mod && mine && e.key.toLowerCase() === "z") { e.preventDefault(); e.stopPropagation(); travel(!e.shiftKey); return; }
      if (mod) return;
      if (e.altKey) { const tool = TOOL_KEYS[e.code]; if (mine && tool) { e.preventDefault(); chart?.drawings.setTool(tool); } return; }
      if (e.key === "]" || e.key === "[") { e.preventDefault(); hop(e.key === "]" ? 1 : -1); }
      else if ((e.key === "," || e.key === ".") && perSym.length > 1) { e.preventDefault(); const i = perSym.findIndex(([k]) => k === sym); setPick(perSym[(i + (e.key === "." ? 1 : -1) + perSym.length) % perSym.length]![0]); }
      else if (mine && e.key === "/") { e.preventDefault(); setPicker(true); }
      else if (mine && /^[a-z]$/i.test(e.key)) { e.preventDefault(); e.stopPropagation(); setSeed(e.key.toUpperCase()); }
    };
    window.addEventListener("keydown", on, true); return () => window.removeEventListener("keydown", on, true);
  }, [hop, perSym, sym, chart, travel, onAddIndicator]);

  const exportCsv = () => {
    const names = Object.keys(plots ?? {}), by = names.map((n) => new Map((plots?.[n] ?? []).filter((p) => !p.symbol || p.symbol === sym).map((p) => [p.date, p.value])));
    download(`${sym}.csv`, URL.createObjectURL(new Blob([toCsv([["date", "open", "high", "low", "close", "volume", ...names], ...bars.map((b) => [b.time, b.open, b.high, b.low, b.close, b.volume, ...by.map((m) => m.get(b.time))])])], { type: "text/csv" })));
  };
  const picture = () => {
    // Every canvas of the chart in the order it is stacked, so the volume layers and drawings are in the picture too.
    const el = box.current; if (!el) return null;
    const r = el.getBoundingClientRect(), k = devicePixelRatio, out = document.createElement("canvas"); out.width = r.width * k; out.height = r.height * k;
    const g = out.getContext("2d")!; g.fillStyle = cv("--island", el); g.fillRect(0, 0, out.width, out.height);
    chart?.renderer.screenshot();
    el.querySelectorAll("canvas").forEach((c) => { const b = c.getBoundingClientRect(); if (b.width && getComputedStyle(c).visibility !== "hidden") g.drawImage(c, (b.left - r.left) * k, (b.top - r.top) * k, b.width * k, b.height * k); });
    return out;
  };
  const exportPng = () => { const p = picture(); if (p) download(`${sym}.png`, p.toDataURL()); };
  const toTearsheet = () => {
    const p = picture(); if (!p) return;
    try { useShots.getState().add({ strategy: drawKey, title: `${sym}, ${TFS.find(([v]) => v === view.tf)![2].toLowerCase()}`, src: p.toDataURL("image/webp", 0.85) }); toast.success("Added to the tearsheet"); } catch { toast.error("This browser has no room for the picture"); }
  };
  const copyLink = () => { const u = new URL(window.location.href); u.searchParams.set("chart", encodeLink({ sym, view, compare, spread, range: chart?.getVisibleRange() ?? null })); void navigator.clipboard.writeText(u.toString()).then(() => toast.success("Link copied"), () => toast.error("The browser blocked the clipboard")); };

  const plotRows = useMemo((): PlotRow[] => Object.keys({ ...plots, ...extra }).map((n) => {
    const pts = plots?.[n]?.filter((p) => !p.symbol || p.symbol === sym) ?? extra[n] ?? [], hit = pausedAt ? pts.findLast((p) => p.date <= pausedAt) : pts.at(-1);
    return { name: n, value: hit?.value == null ? "" : hit.value.toLocaleString("en-US", { maximumSignificantDigits: 6, notation: Math.abs(hit.value) >= 1e6 ? "compact" : "standard" }), color: colors[n] ?? (/^#[0-9a-f]{6}$/i.test(prev?.draw?.styles[n]?.color ?? "") ? prev!.draw!.styles[n]!.color! : feed.colors[n]) ?? "#888888", hidden: hidden.includes(n), own: n in extra ? own[n] ?? true : own[n] ?? prev?.plot_charts?.[n] !== "main" };
  }), [plots, extra, sym, pausedAt, colors, hidden, own, prev, chart]); // eslint-disable-line react-hooks/exhaustive-deps
  const gridSyms = useMemo(() => [...new Set([sym, ...compare, ...perSym.map(([k]) => k), ...watch])].slice(0, 16), [sym, compare, perSym, watch]);
  const at = pausedAt ? bars.findIndex((b) => b.time >= pausedAt) : -1, replaying = !!pausedAt || playing;
  const [styleName, StyleIcon] = STYLES[view.style] ?? STYLES.candles!;
  const flow = !!(view.heat || view.bubbles || view.profile), error = got?.key === want ? got.error : null;
  const same = baseline?.sym === sym ? (() => { const now = new Set(rows.map((t) => String(t.entry_date))), was = new Set(baseline.dates); return { added: [...now].filter((d) => !was.has(d)).length, gone: [...was].filter((d) => !now.has(d)).length, kept: [...now].filter((d) => was.has(d)).length }; })() : null;
  const check = (label: string, on: boolean, run: () => void) => <button type="button" role="menuitemcheckbox" aria-checked={on} onClick={run}>{label}</button>;
  return (
    <div className="ch" ref={root} data-max={max || undefined}>
      {max ? <Watchlist watch={watch} quotes={quotes} perSym={perSym} current={sym} onPick={show} onChange={saveWatch} /> : null}
      <div className="ch-bar" role="toolbar" aria-label="Chart" onDoubleClick={(e) => { if (e.target === e.currentTarget) onMax?.(); }}>
{grid ? null : <>
        <button type="button" className="ch-btn ch-sym" title="Change symbol (type anywhere on the chart)" onClick={() => setSeed("")}><Search size={13} aria-hidden /><b>{sym}</b></button>
        <Pop label={`Bars: ${TFS.find(([v]) => v === view.tf)![2]}, ${styleName}`} icon={<StyleIcon size={16} />} text={TFS.find(([v]) => v === view.tf)![1]}>
          <span className="ch-row" role="group" aria-label="Timeframe">{TFS.map(([v, , t]) => <button key={v} type="button" aria-pressed={view.tf === v} onClick={() => setV({ tf: v })}>{t.replace(" bars", "")}</button>)}</span>
          {STYLE_GROUPS.map(([g, list]) => <Fragment key={g}><div className="hd">{g}</div>{list.map((v) => { const [n, I] = STYLES[v]!; return <button key={v} type="button" role="menuitemradio" aria-checked={view.style === v} onClick={() => setV({ style: v })}><I size={16} />{n}</button>; })}</Fragment>)}
          <div className="hd">Scale</div>{SCALES.map(([v, l]) => <button key={v} type="button" role="menuitemradio" aria-checked={view.scale === v} onClick={() => setV({ scale: v })}>{l}</button>)}
        </Pop>
        </>}
        {grid ? ws ? <GridControls ws={ws} /> : null : <Pop label="Overlays" icon={<Layers size={16} />} text={<span className="ch-wide">Overlays</span>} on={flow || !!view.auto || !!view.rank}>
          <div className="hd">Volume at price</div>
          {check("Heatmap", !!view.heat, () => setV({ heat: !view.heat }))}
          {check("Bubbles", !!view.bubbles, () => setV({ bubbles: !view.bubbles }))}
          {check("Profile", !!view.profile, () => setV({ profile: !view.profile }))}
          <button type="button" onClick={() => setV(flow ? { heat: false, bubbles: false, profile: false, style: view.style === "line" ? "candles" : view.style } : { heat: true, bubbles: true, profile: true, style: "line" })}>{flow ? "Turn all three off" : "All three on a price line"}</button>
          <div className="hd">On price</div>
          {check("Trendlines and patterns", !!view.auto, () => setV({ auto: !view.auto }))}
          {check("Market regime", !!view.regime, () => setV({ regime: !view.regime }))}
          <div className="hd">Panes</div>
          {check("Volume", !!view.vol, () => setV({ vol: !view.vol }))}
          {check("Momentum rank in the market", !!view.rank, () => setV({ rank: !view.rank }))}
          {check("Equity, drawdown and exposure", !!view.eq, () => setV({ eq: !view.eq }))}
        </Pop>}
{grid ? null : <>
        <button type="button" className="ch-btn" aria-pressed={picker} title="Indicators (/)" aria-label="Indicators" onClick={() => setPicker((x) => !x)}><SquareFunction size={16} /><span className="ch-wide">Indicators</span></button>
        <button type="button" className="ch-btn" aria-pressed={view.rail} title="Drawing tools" aria-label="Drawing tools" onClick={() => setV({ rail: !view.rail })}><Pencil size={15} /></button>
        </>}
        <span className="ch-gap" />
        {data.length && "invalid" in data && data.invalid ? <span className="ch-warn" role="status">{data.invalid}</span> : null}
        <Pop label="Chart menu" icon={<MoreHorizontal size={16} />} end bare>
          {grid ? null : <>
            <button type="button" disabled={!past.current.length} onClick={() => travel(true)}><Undo2 size={15} />Undo<kbd>⌘Z</kbd></button>
            <button type="button" disabled={!next.current.length} onClick={() => travel(false)}><Redo2 size={15} />Redo<kbd>⇧⌘Z</kbd></button><hr /></>}
          <button type="button" role="menuitemradio" aria-checked={grid} onClick={() => setGrid((g) => !g)}><Grid2x2 size={15} />Several charts</button>
          <button type="button" role="menuitemradio" aria-checked={panel === "stats"} onClick={() => setPanel((p) => (p === "stats" ? null : "stats"))}><Table2 size={15} />Statistics</button>
          <button type="button" role="menuitemradio" aria-checked={panel === "objects"} disabled={grid} onClick={() => setPanel((p) => (p === "objects" ? null : "objects"))}><ListTree size={15} />Objects</button><hr />
          <button type="button" onClick={copyLink}><Link2 size={15} />Copy link</button>
          <button type="button" disabled={grid} onClick={toTearsheet}><FileText size={15} />Add to tearsheet</button>
          <button type="button" disabled={grid} onClick={exportPng}><Camera size={15} />Download image</button>
          <button type="button" onClick={exportCsv}><Download size={15} />Download data</button><hr />
          <button type="button" onClick={() => setSettings("Display")}><Settings2 size={15} />Settings</button>
        </Pop>
        {onMax ? <button type="button" className="ch-btn" aria-label={max ? "Restore chart" : "Maximise chart"} title={max ? "Restore (Esc)" : "Maximise (⇧⌘E)"} onClick={onMax}>{max ? <Minimize2 size={15} /> : <Maximize2 size={15} />}</button> : null}
      </div>
      <div className="ch-main">
        {grid ? <ChartGrid symbols={gridSyms} tf={view.tf} until={to ?? bars.at(-1)?.time} saveKey={drawKey} light={!!light} onReady={setWs} /> : null}
        <div className="ch-plot" hidden={grid}>
          <div className="ch-canvas" ref={box} data-rail={view.rail || undefined} />
          {chart && data.length ? <Legend chart={chart} bars={data} heat={!!view.heat} light={!!light} /> : null}
          {error ? <div className="ch-msg" role="alert"><p>{error}</p><button type="button" className="btn sm" onClick={() => setSeed("")}>Change symbol</button></div> : null}
          {readout?.date ? <div className="ch-dw" aria-label="Data window"><b>{readout.date}</b>{readout.groups.map((g) => <dl key={g.name}>{g.rows.map((r) => <Fragment key={r.label}><dt style={{ color: r.color }}>{r.label}</dt><dd>{short(r.value)}</dd></Fragment>)}</dl>)}</div> : null}
        </div>
        {panel === "stats" ? <StatsPanel perSym={perSym} prev={prev} symbol={symbol} current={sym} bars={data} onPick={setPick} onGo={onGo} onClose={() => setPanel(null)} /> : null}
        {panel === "objects" && chart && !grid ? <ObjectsPanel chart={chart} nameKey={`studio:chart:names:${drawKey}:${sym}`} plots={plotRows} onColor={setColor} onHide={(n) => setHidden((h) => (h.includes(n) ? h.filter((x) => x !== n) : [...h, n]))} onOwn={(n) => setOwn((o) => ({ ...o, [n]: !feed.own[n] }))} onClose={() => setPanel(null)} /> : null}
      </div>
      <div className="ch-foot" hidden={grid}>
        <Pop label="Range" text="Range" up>{RANGES.map((r) => <button key={r} type="button" onClick={() => chart?.setVisibleRangePreset(r)}>{{ "1M": "1 month", "3M": "3 months", "6M": "6 months", "1Y": "1 year", "5Y": "5 years", ALL: "All" }[r]}</button>)}</Pop>
        {!replaying ? <button type="button" className="ch-btn" title="Replay the strategy bar by bar" disabled={!prev || !bars.length} onClick={() => onGo(from ?? bars[0]!.time)}><Play size={14} />Replay</button> : <>
          <button type="button" className="ch-btn" aria-label="Back one bar" title="Back one bar" onClick={() => onGo(null, -1)}><ChevronLeft size={15} /></button>
          <button type="button" className="ch-btn" aria-label={playing ? "Pause" : "Play"} title={playing ? "Pause" : "Play"} onClick={() => onPlay(!playing)}>{playing ? <Pause size={15} /> : <Play size={15} />}</button>
          <button type="button" className="ch-btn" aria-label="Forward one bar" title="Forward one bar (F10)" onClick={() => onGo(null, 1)}><ChevronRight size={15} /></button>
          <input type="range" className="range" style={{ ["--fill" as string]: `${(() => { const lo = Math.max(0, bars.findIndex((b) => !from || b.time >= from)); return ((Math.max(at, lo) - lo) / Math.max(1, bars.length - 1 - lo)) * 100; })()}%` }} min={Math.max(0, bars.findIndex((b) => !from || b.time >= from))} max={bars.length - 1} value={Math.max(at, 0)} aria-label="Replay position" onChange={(e) => { onPlay(false); onGo(bars[Number(e.target.value)]!.time); }} />
          <select className="ch-select" aria-label="Replay speed" title="Speed" value={speed} onChange={(e) => onSpeed(Number(e.target.value))}>{SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}</select>
          <button type="button" className="ch-btn" aria-pressed={view.blind} title="Hide the bars and trades that have not happened yet" onClick={() => setV({ blind: !view.blind })}>Blind</button>
          {onExit ? <button type="button" className="ch-btn" aria-label="Stop replay" title="Stop replay" onClick={onExit}><X size={15} /></button> : null}
        </>}
        <DatePick sm label="Go to date" title="Go to date" empty={null} placeholder="Go to" min={bars[0]?.time} max={bars.at(-1)?.time} value={pausedAt ?? ""} onChange={(d) => {
          if (!d) return; if (replaying) { onGo(d); return; }
          const r = chart?.getVisibleRange(), t = ms(d); if (r) { const w = (r.to - r.from) / 2; chart!.setVisibleRange({ from: t - w, to: t + w }); }
        }} />
        <span className="ch-gap" />
        {rows.length ? <span className="ch-trades">
          <select className="ch-select" aria-label="Trades shown" value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)}><option value="all">All trades</option><option value="win">Winners</option><option value="loss">Losers</option></select>
          <output>{currentTrade >= 0 ? `${currentTrade + 1} / ` : ""}{shown.length}</output>
          <button type="button" className="ch-btn" aria-label="Previous trade" title="Previous trade ([)" onClick={() => hop(-1)}><ChevronLeft size={15} /></button>
          <button type="button" className="ch-btn" aria-label="Next trade" title="Next trade (])" onClick={() => hop(1)}><ChevronRight size={15} /></button>
        </span> : null}
        <a className="ch-vela" href="https://velacharts.dev" target="_blank" rel="noreferrer" title="Chart by Vela">Vela</a>
      </div>
      {seed !== null ? <SymbolSearch seed={seed} current={sym} held={perSym.map(([k]) => k)} watch={watch} compare={compare} onPick={show} onCompare={(s) => setCompare(compare.includes(s) ? compare.filter((c) => c !== s) : [...compare, s])} onWatch={(s) => saveWatch(watch.includes(s) ? watch.filter((w) => w !== s) : [...watch, s])} onClose={() => { setSeed(null); chart?.renderer.focus(); }} /> : null}
      {settings ? <ChartSettings page={settings} onPage={setSettings} onClose={() => setSettings(null)} sym={sym} view={view} setV={setV} onLooks={() => { looking.current = true; chart?.renderer.openSettings(); }}
        compare={compare} onCompare={setCompare} spread={spread} onSpread={(s) => { if (JSON.stringify(s) !== JSON.stringify(spread)) change({ spread: s }); }}
        baseline={{ pinned: !!baseline, text: !baseline ? "Pin this run's entries and mark what the next run changes" : same ? `Against the pinned run: ${same.added} new, ${same.gone} gone, ${same.kept} same` : `Pinned ${baseline.dates.length} entries on ${baseline.sym}`, toggle: () => setBaseline(baseline ? null : { sym, dates: rows.map((t) => String(t.entry_date)) }) }}
        templates={Object.keys(templates)} onApply={(n) => { const { compare: c, ...v } = templates[n]!; change({ view: { ...VIEW0, ...v }, compare: c }); }} onSaveTemplate={(n) => saveTemplates({ ...templates, [n]: { ...view, compare } })} onDeleteTemplate={(n) => { const { [n]: _gone, ...rest } = templates; saveTemplates(rest); }}
        /> : null}
      {picker ? <IndicatorPicker natives={natives} onChart={addOnly} onClose={() => setPicker(false)} onPick={onAddIndicator ? (ind) => { onAddIndicator(ind); setPicker(false); } : undefined} /> : null}
    </div>
  );
});
