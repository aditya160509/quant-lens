"use client";

import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { useQuery } from "@tanstack/react-query";
import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import toast from "react-hot-toast";
import { ChevronLeft, ChevronRight, MoreHorizontal, Pause, Play, X } from "@/kit/icons";
import { DatePick } from "@/kit/DatePick";
import { kept, seal } from "@/modules/charts/api";
import type { Place } from "@/modules/charts/boot";
import { parse } from "@/modules/charts/bricks";
import { Chart } from "@/modules/charts/Chart";
import { type InCode, useDesk } from "@/modules/charts/desk";
import { cv } from "@/modules/charts/ink";
import { addMarks } from "@/modules/charts/marks";
import { Head } from "@/modules/charts/Panels";
import { usePref } from "@/modules/charts/prefs";
import { studio } from "../api";
import { Pop } from "../chart/Pop";
import { useShots } from "../chart/shots";
import "../chart/chart.css";
import type { DevPreview } from "./devTypes";
import { ALWAYS, EXTRA, feed, groupType, type Look, over, type Pts, push, registerStrategy } from "./onChart";
import { byName, RunPanel } from "./RunPanel";

type Cell = ReturnType<VelaWorkspace["cells"]>[number];
type Held = { h: { setVisible: (v: boolean) => void; remove: () => void; id: string }; sig: string };
type View = { eq: boolean; regime: boolean; rank: boolean; blind: boolean };
export const SPEEDS = [1, 2, 5, 10, 20, 50];
const RANGES = [["1M", "1 month"], ["3M", "3 months"], ["6M", "6 months"], ["1Y", "1 year"], ["5Y", "5 years"], ["ALL", "All"]] as const;
const NO_NOTES: string[] = [], day = (t: number) => new Date(t).toISOString().slice(0, 10), nameOf = (c: Cell) => parse(c.symbol).name.toUpperCase();

/** Each strategy keeps its own arrangement of charts, in this browser and on the server; a new one starts from the last one used. */
const local = (k: string) => { try { return localStorage.getItem(k); } catch { return null; } }, keepLocal = (k: string, v: string) => { try { localStorage.setItem(k, v); } catch { /* blocked or full */ } };
let later: ReturnType<typeof setTimeout> | undefined;
const storage: NonNullable<Place["storage"]> = { get: (k) => local(k) ?? local("atlas-build"), set: (k, v) => { keepLocal(k, v); keepLocal("atlas-build", v); clearTimeout(later); later = setTimeout(() => void kept.save("template", k, k, { state: v }).catch(() => undefined), 3000); } };
const load = async (k: string) => { if (!local(k)) await kept.one<{ state: string }>(k).then((r) => keepLocal(k, r.doc.state), () => undefined); };

/** Build's chart: the chart of the Chart page with the strategy on its first chart, and one bar that replays the run and steps through its trades. */
export const DevChart = memo(function DevChart({ symbol, prev, pausedAt, playing, speed, onPlay, onSpeed, onGo, onExit, onMark, onNote, notes = NO_NOTES, drawKey, max, onMax, onAddIndicator, onSymbol, highlight, orders }: {
  symbol: string; prev: DevPreview | null; drawKey: string; pausedAt: string | null; playing: boolean; speed: number;
  onPlay: (on: boolean) => void; onSpeed: (s: number) => void; onGo: (date: string | null, step?: 1 | -1) => void; onExit?: () => void; onMark?: (date: string) => void; onNote?: (date: string) => void; notes?: string[]; max?: boolean; onMax?: () => void; onAddIndicator?: (x: InCode) => void;
  /** Asked for a name the preview does not hold; the page previews it. */ onSymbol?: (s: string) => void; /** Dates to shade: where a rule was true. */ highlight?: string[];
  /** What the code ordered on the paused bar. */ orders?: Record<string, unknown>[];
}) {
  const root = useRef<HTMLDivElement>(null), want = symbol.trim().toUpperCase(), [ws, setWs] = useState<VelaWorkspace | null>(null), [home, setHome] = useState<Cell | null>(null), [sym, setSym] = useState(want), [turn, setTurn] = useState(0);
  const [view, setView] = usePref<View>("strategy", { eq: false, regime: false, rank: false, blind: false }), flip = (k: keyof View) => setView((v) => ({ ...v, [k]: !v[k] })), [hidden, setHidden] = useState<string[]>([]), [filter, setFilter] = useState<"all" | "win" | "loss">("all"), [baseline, setBaseline] = useState<{ sym: string; dates: string[] } | null>(null);

  // Nothing on this chart is newer than the preview's last bar, or than the day the hold-out starts while there is no preview.
  const end = prev?.bars?.at(-1)?.date ?? null, sealed = useQuery({ queryKey: ["studio", "seal", want], enabled: !end && !!want, staleTime: Infinity, retry: false, queryFn: () => studio<{ last: string | null }>("GET", `/bars/seal?symbol=${encodeURIComponent(want)}`).then((r) => r.last) }), until = end ?? sealed.data ?? null; if (until) seal.until = until;
  useEffect(() => () => { seal.until = null; }, []);
  const at = useMemo((): Place => ({ place: "build", keep: `atlas-build-${drawKey}`, symbol: want, storage, before: registerStrategy, load: () => load(`atlas-build-${drawKey}`) }), [drawKey]); // eslint-disable-line react-hooks/exhaustive-deps

  const perSym = useMemo(() => byName(prev, symbol), [prev, symbol]), first = useRef(want); first.current = want;
  // The strategy stands on the first chart of the arrangement.
  useEffect(() => { if (!ws) return setHome(null); const find = () => { const c = ws.cells()[0] ?? null; setHome(c); setTurn((n) => n + 1); }; find(); const offs = [ws.on("cell:created", find), ws.on("cell:destroyed", find), ws.on("layout:changed", find)]; return () => offs.forEach((f) => f()); }, [ws]);
  // The page's name goes on that chart; one picked on the chart is previewed when Studio holds it.
  const asked = useRef(""); useEffect(() => { if (home && nameOf(home) !== want) { asked.current = want; home.setSymbol(`atlas:${want}`); } }, [home, want]);
  const say = useRef(onSymbol); say.current = onSymbol; const names = useRef(perSym); names.current = perSym;
  useEffect(() => { if (!home) return; const tell = () => { const s = nameOf(home); setSym(s); setTurn((n) => n + 1); if (s === asked.current) { asked.current = ""; return; } if (s === first.current || names.current.some(([k]) => k === s) || !/^[A-Z0-9.:^_=-]+$/.test(s)) return; void studio<{ last: string | null }>("GET", `/bars/seal?symbol=${encodeURIComponent(s)}`).then((r) => { if (r.last && nameOf(home) === s) say.current?.(s); }, () => undefined); }; setSym(nameOf(home)); return home.chart.on("market:changed", tell); }, [home]);
  const show = useCallback((s: string) => home?.setSymbol(`atlas:${s}`), [home]);

  const rows = useMemo(() => (prev?.trades ?? []).filter((t) => (t.symbol ? String(t.symbol).toUpperCase() : want) === sym), [prev?.trades, sym, want]), shown = useMemo(() => rows.filter((r) => filter === "all" || (filter === "win") === Number(r.pnl) > 0), [rows, filter]);
  const currentTrade = pausedAt ? shown.findLastIndex((r) => String(r.entry_date) <= pausedAt) : -1, hop = useCallback((d: 1 | -1) => { const t = shown[pausedAt ? (d > 0 ? shown.findIndex((r) => String(r.entry_date) > pausedAt) : shown.findLastIndex((r) => String(r.entry_date) < pausedAt)) : d > 0 ? 0 : shown.length - 1]; if (t) onGo(String(t.entry_date)); }, [shown, pausedAt, onGo]);
  const rank = useQuery({ queryKey: ["studio", "rank", sym], enabled: view.rank && !!sym, staleTime: Infinity, retry: false, queryFn: () => studio<{ points: Pts }>("GET", `/bars/rank?symbol=${encodeURIComponent(sym)}&sealed=true`).then((r) => ({ sym, points: r.points })) });

  // The studies every strategy has are put back whenever an opened layout or a new arrangement took them off.
  const plotted = useRef(new Map<string, Held>());
  useEffect(() => { if (!home) return; const there = new Set(home.chart.indicators().map((h) => h.id)); plotted.current.forEach((e, g) => { if (!there.has(e.h.id)) plotted.current.delete(g); }); feed.el = root.current; for (const t of ALWAYS) home.chart.addNativeIndicator(t); }, [home, turn]);
  useEffect(() => { plotted.current.clear(); }, [home]);

  const lookKey = `studio:chart:looks:${drawKey}`; useEffect(() => { let had: Record<string, Look> = {}; try { const old = JSON.parse(localStorage.getItem(`studio:chart:colors:${drawKey}`) ?? "{}") as Record<string, string>; had = { ...Object.fromEntries(Object.entries(old).map(([k, color]) => [k, { color }])), ...JSON.parse(localStorage.getItem(lookKey) ?? "{}") }; } catch { /* none kept */ } feed.looks = had; feed.onLook = (n, l) => { feed.looks = { ...feed.looks, [n]: { ...feed.looks[n], ...l } }; try { localStorage.setItem(lookKey, JSON.stringify(feed.looks)); } catch { /* blocked */ } }; push(); }, [drawKey, lookKey]);
  const plots = prev?.plots;
  useEffect(() => {
    if (!home) return; const extra: Record<string, Pts> = {}; if (view.eq && rows.length) for (const n of EXTRA) if (n !== "Names held" || perSym.length > 1) extra[n] = []; if (view.rank && rank.data?.sym === sym) extra["Momentum rank"] = rank.data.points;
    // A run on other symbols has nothing to draw here, so its plots stay off this chart.
    const src = { ...Object.fromEntries(Object.entries(plots ?? {}).filter(([, p]) => !p.length || p.some((x) => !x.symbol || x.symbol === sym))), ...extra } as Record<string, Pts>, groups: Record<string, string[]> = {}, own: Record<string, boolean> = {};
    // `Name(args).key` plots share one pane or overlay; plain plots on the price chart share one group so fills between them work.
    for (const n of Object.keys(src)) { own[n] = n in extra || prev?.plot_charts?.[n] !== "main"; (groups[`${/^(.+\))\.[^.]+$/.exec(n)?.[1] ?? (own[n] ? n : "main")}|${own[n] ? "own" : "main"}`] ??= []).push(n); }
    Object.assign(feed, { sym, plots: src, own, groups, hidden: new Set(hidden), draw: prev?.draw ?? null, all: rows, held: prev?.trades ?? [], from: prev?.bars?.[0]?.date ?? null, regimes: view.regime ? prev?.regimes ?? [] : [] });
    const on = plotted.current; on.forEach((e, g) => { if (!(g in groups) || e.sig !== groups[g]!.join()) { e.h.remove(); on.delete(g); } });
    for (const [g, list] of Object.entries(groups)) { let e = on.get(g); if (!e) { const p = g.split("|")[0]!; e = { h: home.chart.addNativeIndicator(groupType(g, p === "main" ? "Plots" : p, own[list[0]!] ? "new" : "price")), sig: list.join() }; on.set(g, e); } e.h.setVisible(list.some((n) => !hidden.includes(n))); }
    push();
  }, [home, turn, plots, sym, prev, rows, perSym.length, view.eq, view.regime, view.rank, rank.data, hidden]);
  useEffect(() => {
    if (!home) return; const cut = view.blind && pausedAt ? pausedAt : null, trades = cut ? shown.filter((t) => String(t.entry_date) <= cut) : shown, levels: typeof feed.levels = [];
    const cur = pausedAt ? trades.find((t) => String(t.entry_date) <= pausedAt && pausedAt <= String(t.exit_date)) : undefined;
    if (cur) { const dir = String(cur.side).toLowerCase() === "short" ? -1 : 1, en = Number(cur.entry), span = { from: String(cur.entry_date), to: String(cur.exit_date) }; if (cur.stop != null) levels.push({ price: Number(cur.stop), tone: "down", title: "Stop", ...span }); if (cur.target != null) levels.push({ price: Number(cur.target), tone: "up", title: "Target", ...span }); if (!cut) { if (Number.isFinite(Number(cur.mae))) levels.push({ price: en * (1 + dir * Number(cur.mae)), tone: "down", title: "Worst", ...span }); if (Number.isFinite(Number(cur.mfe))) levels.push({ price: en * (1 + dir * Number(cur.mfe)), tone: "up", title: "Best", ...span }); } }
    // Orders the code placed on the paused bar, drawn ahead of it at their limit and stop.
    if (pausedAt) for (const o of orders ?? []) for (const k of ["limit", "stop"] as const) { const price = o[k], n = Number(o.quantity_or_direction); if (typeof price === "number" && o.symbol === sym) levels.push({ price, tone: n < 0 ? "down" : "up", title: `${n < 0 ? "Sell" : "Buy"} ${k}${Math.abs(n) > 2 ? ` ${Math.abs(n).toLocaleString("en-US", { maximumFractionDigits: 0 })}` : ""}`, from: pausedAt, to: null }); }
    Object.assign(feed, { trades, cut, paused: pausedAt, levels, lit: highlight ?? [] }); push();
    const c = home.chart, el = root.current ?? undefined, now = new Set(shown.map((t) => String(t.entry_date))), base = baseline?.sym === sym ? baseline.dates : [], mark = (id: string, d: string, group: string, title: string, letter: string, color: string) => ({ id, time: Date.parse(d), group, title, tooltip: `${title}, ${d}`, glyph: { shape: "circle" as const, color, letter } });
    for (const [id, label] of [["marks", "Marks"], ["notes", "Comments"], ["baseline", "Pinned entries"]] as const) c.marks.defineGroup({ id, label });
    addMarks(c, [...(prev?.marks ?? []).filter((m) => m.symbol === sym && (!cut || m.date <= cut)).slice(-2000).map((m, i) => mark(`m${i}`, m.date, "marks", m.label, m.label.slice(0, 1).toUpperCase(), cv("--s1", el))), ...base.map((d) => mark(`base${d}`, d, "baseline", now.has(d) ? "Pinned entry, still there" : "Pinned entry, gone now", "P", cv(now.has(d) ? "--text-3" : "--down", el))), ...notes.map((d) => mark(`note${d}`, d, "notes", "Comment", "C", cv("--accent", el)))]);
  }, [home, turn, shown, prev?.marks, sym, pausedAt, orders, notes, baseline, view.blind, highlight]);
  // The view follows the paused bar, and a rule that is true on no bar in sight goes to its last one.
  const centre = useCallback((d: string, always = false) => { const r = home?.chart.getVisibleRange(), t = Date.parse(d); if (r && (always || t < r.from || t > r.to)) { const w = (r.to - r.from) / 2; home!.chart.setVisibleRange({ from: t - w, to: t + w }); } }, [home]);
  useEffect(() => { if (pausedAt) centre(pausedAt); }, [pausedAt, centre]);
  useEffect(() => { const r = home?.chart.getVisibleRange(), last = highlight?.at(-1); if (r && last && !highlight!.some((d) => { const t = Date.parse(d); return t >= r.from && t <= r.to; })) centre(last); }, [home, highlight, centre]);
  // Blind replay: bars after the paused one stay hidden.
  useEffect(() => { if (!home) return; if (view.blind && pausedAt) void home.chart.replay.start({ from: Date.parse(pausedAt) }); else if (home.chart.replay.state.active) { home.chart.replay.stop(); if (pausedAt) { const t = setTimeout(() => centre(pausedAt, true), 150); return () => clearTimeout(t); } } }, [home, view.blind, pausedAt, centre]);
  useEffect(() => { if (!playing) return; const t = setInterval(() => onGo(null, 1), 600 / speed); return () => clearInterval(t); }, [playing, speed, onGo]);

  // The crosshair's date is broadcast; the editor lights the lines that placed orders that day.
  useEffect(() => { if (!home) return; let last = ""; return home.chart.renderer.onCrosshairMove((e) => { const d = e.time == null ? "" : day(e.time); if (d !== last) { last = d; window.dispatchEvent(new CustomEvent("studio:cursor-date", { detail: d })); } }); }, [home]);
  // Click a trade: the debugger pauses on its entry. Alt+click a bar opens the line that placed its order; Shift+click comments on it.
  useEffect(() => { if (!home) return; const el = home.host, held = { alt: false, shift: false }, down = (e: PointerEvent) => { held.alt = e.altKey; held.shift = e.shiftKey; }; el.addEventListener("pointerdown", down, true); const off = home.chart.renderer.onClick((e) => { if (held.alt) { if (e.time != null) onMark?.(day(e.time)); } else if (held.shift) { if (e.time != null) onNote?.(day(e.time)); } else if (over.trade) onGo(over.trade.date); }); return () => { el.removeEventListener("pointerdown", down, true); off(); }; }, [home, onMark, onNote, onGo]);
  useEffect(() => { useDesk.setState({ build: { add: onAddIndicator, max: onMax } }); return () => useDesk.setState({ build: null }); }, [onAddIndicator, onMax]);
  useEffect(() => {
    const on = (e: KeyboardEvent) => { const t = e.target instanceof Element ? e.target : null, el = root.current; if (!el?.offsetParent || e.metaKey || e.ctrlKey || e.altKey || t?.closest("input, textarea, select, .monaco-editor, [role=dialog], dialog")) return;
      if (e.key === "]" || e.key === "[") { e.preventDefault(); hop(e.key === "]" ? 1 : -1); } else if ((e.key === "," || e.key === ".") && perSym.length > 1) { e.preventDefault(); const i = perSym.findIndex(([k]) => k === sym); show(perSym[(i + (e.key === "." ? 1 : -1) + perSym.length) % perSym.length]![0]); } else if (e.key === "/" && (el.contains(t) || (t === document.body && el.matches(":hover")))) { e.preventDefault(); useDesk.getState().show("indicators"); } };
    window.addEventListener("keydown", on, true); return () => window.removeEventListener("keydown", on, true);
  }, [hop, perSym, sym, show]);

  const toTearsheet = () => { const p = home?.chart.renderer.screenshotCanvas(); if (!p) return; try { useShots.getState().add({ strategy: drawKey, title: `${sym}, ${home!.timeframe}`, src: p.toDataURL("image/webp", 0.85) }); toast.success("Added to the tearsheet"); } catch { toast.error("This browser has no room for the picture"); } };
  const days = useMemo(() => (prev?.bars ?? []).map((b) => b.date), [prev?.bars]), i = pausedAt ? Math.max(0, days.findLastIndex((d) => d <= pausedAt)) : 0, replaying = !!pausedAt || playing, body = useDesk((s) => s.bodies.run), lines = Object.keys(plots ?? {});
  const pinned = baseline?.sym === sym ? (() => { const now = new Set(rows.map((t) => String(t.entry_date))), was = new Set(baseline.dates); return `${[...now].filter((d) => !was.has(d)).length} new, ${[...was].filter((d) => !now.has(d)).length} gone`; })() : "";
  const check = (label: string, on: boolean, run: () => void) => <button key={label} type="button" role="menuitemcheckbox" aria-checked={on} onClick={run}>{label}</button>;
  return (
    <div className="ch" ref={root} data-max={max || undefined}>
      {until ? <Chart key={`${drawKey}|${until}`} at={at} onReady={setWs} /> : <div className="cht">{sealed.isFetched ? <p className="cht-none">{sealed.error ? (sealed.error as Error).message : `No bars for ${want}`}</p> : null}</div>}
      <div className="ch-foot">
        {!replaying ? <button type="button" className="ch-btn" title="Replay the strategy bar by bar" disabled={!days.length} onClick={() => onGo(days[0]!)}><Play size={14} />Replay</button> : <>
          <button type="button" className="ch-btn" aria-label="Back one bar" title="Back one bar" onClick={() => onGo(null, -1)}><ChevronLeft size={15} /></button>
          <button type="button" className="ch-btn" aria-label={playing ? "Pause" : "Play"} title={playing ? "Pause" : "Play"} onClick={() => onPlay(!playing)}>{playing ? <Pause size={15} /> : <Play size={15} />}</button>
          <button type="button" className="ch-btn" aria-label="Forward one bar" title="Forward one bar (F10)" onClick={() => onGo(null, 1)}><ChevronRight size={15} /></button>
          <input type="range" className="range" style={{ ["--fill" as string]: `${(i / Math.max(1, days.length - 1)) * 100}%` }} min={0} max={Math.max(0, days.length - 1)} value={i} aria-label="Replay position" onChange={(e) => { onPlay(false); const d = days[Number(e.target.value)]; if (d) onGo(d); }} />
          <select className="ch-select" aria-label="Replay speed" title="Speed" value={speed} onChange={(e) => onSpeed(Number(e.target.value))}>{SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}</select>
          <button type="button" className="ch-btn" aria-pressed={view.blind} title="Hide the bars and trades that have not happened yet" onClick={() => flip("blind")}>Blind</button>
          {onExit ? <button type="button" className="ch-btn" aria-label="Stop replay" title="Stop replay" onClick={onExit}><X size={15} /></button> : null}
        </>}
        <DatePick sm label="Go to date" title="Go to date" empty={null} placeholder="Go to" min={days[0]} max={until ?? undefined} value={pausedAt ?? ""} onChange={(d) => { if (d) { if (replaying) onGo(d); else centre(d, true); } }} />
        <span className="ch-gap" />
        {rows.length ? <span className="ch-trades">
          <select className="ch-select" aria-label="Trades shown" value={filter} onChange={(e) => setFilter(e.target.value as typeof filter)}><option value="all">All trades</option><option value="win">Winners</option><option value="loss">Losers</option></select>
          <output>{currentTrade >= 0 ? `${currentTrade + 1} / ` : ""}{shown.length}</output>
          <button type="button" className="ch-btn" aria-label="Previous trade" title="Previous trade ([)" onClick={() => hop(-1)}><ChevronLeft size={15} /></button>
          <button type="button" className="ch-btn" aria-label="Next trade" title="Next trade (])" onClick={() => hop(1)}><ChevronRight size={15} /></button>
        </span> : null}
        <Pop label="Strategy on the chart" icon={<MoreHorizontal size={16} />} end up bare>
          {check("Equity, drawdown and exposure", view.eq, () => flip("eq"))}{check("Market regime", view.regime, () => flip("regime"))}{check("Momentum rank in the market", view.rank, () => flip("rank"))}
          {lines.length ? <><div className="hd">Lines of the code</div>{lines.map((n) => check(n, !hidden.includes(n), () => setHidden((h) => (h.includes(n) ? h.filter((x) => x !== n) : [...h, n]))))}</> : null}<hr />
          <button type="button" disabled={!rows.length && !baseline} onClick={() => setBaseline(baseline ? null : { sym, dates: rows.map((t) => String(t.entry_date)) })}>{baseline ? "Unpin entries" : "Pin these entries"}{pinned ? <kbd>{pinned}</kbd> : null}</button>
          <button type="button" onClick={toTearsheet}>Add to tearsheet</button>
          <div className="hd">Show</div><span className="ch-row" role="group" aria-label="Range">{RANGES.map(([r, l]) => <button key={r} type="button" title={l} onClick={() => home?.chart.setVisibleRangePreset(r)}>{r === "ALL" ? "All" : r}</button>)}</span>
        </Pop>
      </div>
      {body ? createPortal(<div className="cht-panel"><Head id="run" title="Strategy" /><RunPanel perSym={perSym} prev={prev} symbol={symbol} current={sym} onPick={show} onGo={onGo} /></div>, body) : null}
    </div>
  );
});
