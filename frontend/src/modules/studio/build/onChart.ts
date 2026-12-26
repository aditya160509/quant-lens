import { type NativeIndicatorContext, registerNativeIndicator, registerRendererLayer, stableSeriesId } from "@luxalgo/vela/plugin";
import { cv, tint } from "@/modules/charts/ink";
import { firstAt, type Ohlcv } from "@/modules/charts/volume";
import { isLight, layer } from "@/modules/charts/volumemaps";
import type { Draw, DrawShape } from "./devTypes";

/** A strategy on a chart: its trades, plots, drawings and shading as studies that place themselves by date, so they sit right on bars of any length. */

export type Pts = { date: string; symbol?: string | null; value: number | null }[];
export type Trade = Record<string, unknown>;
export type Look = { color?: string; width?: number };
type Level = { price: number; tone: "up" | "down"; title: string; from: string; to: string | null };
/** What the strategy studies read. One object for the chart on screen, written by DevChart. */
export const feed = {
  sym: "", trades: [] as Trade[], /** Every trade of the run on this name, whatever the filter shows. */ all: [] as Trade[], held: [] as Trade[], from: null as string | null, cut: null as string | null, paused: null as string | null,
  plots: {} as Record<string, Pts>, groups: {} as Record<string, string[]>, own: {} as Record<string, boolean>, hidden: new Set<string>(), looks: {} as Record<string, Look>, onLook: (() => {}) as (name: string, look: Look) => void, draw: null as Draw | null,
  regimes: [] as { regime: string; from: string; to: string }[], levels: [] as Level[], lit: [] as string[], el: null as Element | null, subs: new Set<() => void>(),
};
export const push = () => feed.subs.forEach((f) => f());
/** The trade under the pointer. */
export const over = { trade: null as Mark | null };
type Mark = { from: number; to: number; entry: number; exit: number; long: boolean; win: boolean; open: boolean; label: string; lines: string[]; date: string };

const DAY = 864e5, ms = (d: string) => Date.parse(d);
export const EXTRA = ["Equity", "Drawdown", "Exposure", "Names held"];
type Bars = readonly { time: number; close: number }[];
/** How dates find their bars. A bar of a day or more holds every date from its start to the next bar; a day of shorter bars begins at its first. */
export function calendar(bars: Bars) {
  const n = bars.length, step = n > 1 ? Math.min(...Array.from({ length: Math.min(20, n - 1) }, (_, i) => bars[n - 1 - i]!.time - bars[n - 2 - i]!.time)) : DAY, short = step < DAY, close = n ? bars[n - 1]!.time + (short ? DAY : step >= 28 * DAY ? 31 * DAY : step) : 0;
  const index = (d: string) => { const t = ms(d); return Math.max(0, Math.min(n - 1, short ? firstAt(bars, t) : firstAt(bars, t + 1) - 1)); };
  return { index, time: (d: string) => bars[index(d)]!.time, /** Whether a stretch of dates touches the bars there are; in a blind replay that is only what has happened. */ known: (from: string, to = from) => ms(to) + (short ? DAY : step) > bars[0]!.time && ms(from) < close,
    /** One value for each bar: the last one dated inside it. A day's value is known at its close, so shorter bars show it from the next day on. */
    align: (pts: Pts) => { let k = 0, held: number | null = null; return bars.map((b, i) => { let v: number | null = null; const end = short ? b.time - DAY + 1 : bars[i + 1]?.time ?? close; while (k < pts.length && ms(pts[k]!.date) < end) held = v = pts[k++]!.value; return short ? held : v; }); } };
}
const iso = (t: number) => new Date(t).toISOString().slice(0, 10);
/** This name's profit marked to each close, its fall from the top, what is held, and how many names the run holds. */
export function account(bars: Bars, trades: Trade[], held: Trade[], from: string | null): Record<string, (number | null)[]> {
  const out: Record<string, (number | null)[]> = Object.fromEntries(EXTRA.map((k) => [k, []])); let peak = 0;
  for (const b of bars) {
    const d = iso(b.time); if (from && d < from) { EXTRA.forEach((k) => out[k]!.push(null)); continue; } let v = 0, pos = 0;
    for (const t of trades) { const dir = String(t.side).toLowerCase() === "short" ? -1 : 1; if (String(t.exit_date) <= d) v += Number(t.pnl) || 0; else if (String(t.entry_date) <= d) { v += (b.close - Number(t.entry)) * Number(t.shares) * dir; pos += dir * Number(t.shares) * b.close; } }
    peak = Math.max(peak, v); out.Equity!.push(v); out.Drawdown!.push(v - peak); out.Exposure!.push(pos); out["Names held"]!.push(new Set(held.filter((t) => String(t.entry_date) <= d && String(t.exit_date) > d).map((t) => t.symbol)).size);
  }
  return out;
}
const pct = (v: unknown) => `${Number(v) >= 0 ? "+" : "-"}${Math.abs(Number(v) * 100).toFixed(1)}%`;
const marks = (bars: Bars): Mark[] => { const at = calendar(bars); return feed.trades.filter((t) => at.known(String(t.entry_date), String(t.exit_date))).map((t) => {
  const long = String(t.side).toLowerCase() !== "short", open = !!feed.cut && String(t.exit_date) > feed.cut, a = String(t.entry_date), z = String(t.exit_date), end = open ? feed.cut! : z, n = Number(t.shares);
  return { from: at.time(a), to: at.time(end), entry: Number(t.entry), exit: open ? bars[at.index(end)]!.close : Number(t.exit), long, open, win: open || Number(t.pnl) >= 0, label: pct(t.return), date: a,
    lines: open ? [long ? "Long, open" : "Short, open", `${a} at ${Number(t.entry).toFixed(2)}`] : [`${long ? "Long" : "Short"} ${pct(t.return)}`, `${a} at ${Number(t.entry).toFixed(2)}${n ? `, ${n.toLocaleString("en-US", { maximumFractionDigits: 0 })} shares` : ""}`, `${z} at ${Number(t.exit).toFixed(2)}`, ...(t.exit_reason ? [`${t.tag ? `${String(t.tag)}, ` : ""}${String(t.exit_reason)}, ${Number(t.bars) || 0} bars`] : []), `Worst ${pct(t.mae)}, best ${pct(t.mfe)}`] };
}); };

const ink = () => { const c = (n: string) => cv(n, feed.el ?? undefined); return { up: c("--up"), down: c("--down"), text: c("--text"), muted: c("--text-3"), panel: c("--panel") }; };
type Ink = ReturnType<typeof ink>;
const study = (run: (ctx: NativeIndicatorContext, inputs: Record<string, unknown>) => void) => () => {
  let ctx: NativeIndicatorContext | null = null, now: Record<string, unknown> = {}; const go = () => { if (ctx?.bars().length) run(ctx, now); };
  return { start: (c: NativeIndicatorContext, i: Record<string, unknown>) => { ctx = c; now = i; feed.subs.add(go); go(); }, onBars: go, onViewport: () => {}, setInputs: (i: Record<string, unknown>) => { now = i; go(); }, suspend: () => {}, resume: go, stop: () => { feed.subs.delete(go); ctx = null; } };
};
const quiet = { paneHint: "price" as const, overlay: true, legend: false, catalog: false, inputsSchema: () => [], defaultInputs: () => ({}) };
export const ALWAYS = ["atlas.spans", "atlas.barcolor", "atlas.rule", "atlas.trades"];

const known = new Set<string>();
/** The type of one group of plots, made on first use, so its legend reads the indicator's own name ("RSI(14)") and its settings hold a colour and a width for each line. */
export function groupType(group: string, title: string, paneHint: "price" | "new") {
  const type = `atlas.g.${group}`; if (known.has(type)) return type; known.add(type); const names = () => feed.groups[group] ?? [], base = (n: string, i: number) => feed.looks[n]?.color ?? feed.draw?.styles[n]?.color ?? (n === "Drawdown" ? cv("--down", feed.el ?? undefined) : cv(`--s${(i % 6) + 1}`, feed.el ?? undefined)), wide = (n: string) => feed.looks[n]?.width ?? feed.draw?.styles[n]?.width ?? 1.5;
  registerNativeIndicator({
    type, title, paneHint, overlay: paneHint === "price", catalog: false, multiInstance: true,
    inputsSchema: () => names().flatMap((n, i) => { const row = { tab: "Style", inline: n }; return [{ key: `c:${n}`, title: n.split(".").at(-1)!, type: "color" as const, defval: base(n, i), ...row }, { key: `w:${n}`, title: "", type: "float" as const, defval: wide(n), min: 0.5, max: 8, step: 0.5, ...row }]; }), defaultInputs: () => ({}),
    // Every output of one indicator (`RSI(14).rsi`, ...) shares its pane, fills and level lines.
    create: study((ctx, now) => {
      const list = names(); if (!list.length) return ctx.emit({}); const bars = ctx.bars(), at = calendar(bars), d = feed.draw, sid = (n: string) => stableSeriesId({ instanceId: "atlas.plot", kind: "line", title: n, ordinal: 0 }), own = feed.own[list[0]!], prefix = group.split("|")[0]!, groups = Object.keys(feed.groups), firstOwn = groups.find((g) => feed.own[feed.groups[g]![0]!]) === group, owned = (h: { name: string }) => groups.some((g) => h.name.startsWith(`${g.split("|")[0]} `));
      const color = (n: string) => { const c = now[`c:${n}`] as string | undefined, was = base(n, list.indexOf(n)); if (c && c !== was) feed.onLook(n, { color: c }); return c ?? was; }, width = (n: string) => { const w = Number(now[`w:${n}`]) || 0, was = wide(n); if (w && w !== was) feed.onLook(n, { width: w }); return w || was; }, sums = list.some((n) => EXTRA.includes(n)) ? account(bars, feed.all, feed.held, feed.from) : {};
      ctx.emit({
        series: list.filter((n) => !feed.hidden.has(n)).map((n) => { const v = sums[n] ?? at.align((feed.plots[n] ?? []).filter((p) => !p.symbol || p.symbol === feed.sym)); return { id: sid(n), title: n, paneId: "", kind: ({ step: "step", histogram: "histogram", area: "area", dots: "circles" } as const)[d?.styles[n]?.style as "step"] ?? "line", points: bars.map((b, i) => ({ time: b.time, value: v[i] ?? null })), style: { color: color(n), width: width(n), lineStyle: "solid" as const } }; }),
        fills: (d?.fills ?? []).filter((f) => f.a !== f.b && [f.a, f.b].every((n) => list.includes(n) && !feed.hidden.has(n))).map((f, i) => ({ id: `fill${i}`, paneId: "", fromSeriesId: sid(f.a), toSeriesId: sid(f.b), color: f.color ?? tint(color(f.a), "1f") })),
        priceLines: own ? (d?.hlines ?? []).filter((h) => h.chart === "own" && (h.name.startsWith(`${prefix} `) || (firstOwn && !owned(h)))).map((h, i) => ({ id: `h${i}`, paneId: "", price: h.value, color: h.color ?? "#787b86", lineStyle: "dashed" as const, width: 1, title: h.name.startsWith(`${prefix} `) ? h.name.slice(prefix.length + 1) : h.name })) : [],
      });
    }),
  }); return type;
}

let done = false;
export function registerStrategy() {
  if (done) return; done = true;
  registerRendererLayer(layer("atlas.barcolor", "above-data", () => barColors)); registerRendererLayer(layer("atlas.rule", "above-data", () => lit)); registerRendererLayer(layer("atlas.trades", "above-data", () => trades, true));
  registerNativeIndicator({ type: "atlas.trades", title: "Trades", ...quiet, create: study((c) => { c.emit({}); c.pushData({ list: marks(c.bars()), ink: ink() }); }) });
  registerNativeIndicator({ type: "atlas.rule", title: "Rule", ...quiet, create: study((c) => { const at = calendar(c.bars()); c.emit({}); c.pushData(feed.lit.length ? { at: new Set(feed.lit.filter((d) => at.known(d)).map(at.time)), color: ink().text } : null); }) });
  registerNativeIndicator({ type: "atlas.barcolor", title: "Bar colours", ...quiet, create: study((c) => { const at = calendar(c.bars()), rows = (feed.draw?.bars ?? []).filter((b) => (!b.symbol || b.symbol === feed.sym) && at.known(b.date)); c.emit({}); c.pushData(rows.length ? new Map(rows.map((b) => [at.time(b.date), b.color])) : null); }) });
  registerNativeIndicator({ type: "atlas.spans", title: "Trades", ...quiet, create: study((c) => {
    const bars = c.bars(), at = calendar(bars), I = ink(), list = marks(bars), next = (t: number) => bars[firstAt(bars, t + 1)]?.time ?? t + DAY, shapes = (feed.draw?.shapes ?? []).filter((s: DrawShape) => (!s.symbol || s.symbol === feed.sym) && at.known(s.x1, s.x2)).map((s) => ({ ...s, x1: at.time(s.x1), x2: at.time(s.x2), color: s.color ?? cv("--s1", feed.el ?? undefined) })), levels = feed.levels.map((l) => { const from = at.time(l.from); return { ...l, color: l.tone === "up" ? I.up : I.down, from, to: l.to ? at.time(l.to) : from + 20 * DAY }; });
    const back = [...(list.length <= 400 ? list.map((t) => ({ from: t.from, to: t.to, color: tint(t.win ? I.up : I.down, "09") })) : []), ...(feed.paused ? [{ from: at.time(feed.paused), to: next(at.time(feed.paused)), color: tint(cv("--s1", feed.el ?? undefined), "55") }] : []), ...(feed.draw?.bg ?? []).filter((b) => at.known(b.date)).map((b) => ({ from: at.time(b.date), to: next(at.time(b.date)), color: b.color })),
      // green above SPY's 200-day mean, red below; stronger in high volatility
      ...feed.regimes.filter((r) => r.regime !== "warm-up" && at.known(r.from, r.to)).map((r) => ({ from: at.time(r.from), to: at.time(r.to), color: tint(r.regime.startsWith("trend up") ? I.up : I.down, r.regime.endsWith("high vol") ? "22" : "0e") }))];
    const line = { paneId: "", xloc: "bar_time" as const, extend: "none" as const, invisible: false, arrowLeft: false, arrowRight: false, overlay: true }, word = { paneId: "", xloc: "bar_time" as const, yloc: "price" as const, size: "small" as const, fontFamily: "default" as const };
    c.emit({
      backgrounds: back.map((x, i) => ({ id: `span${i}`, paneId: "", ...x, overlay: true })), priceLines: (feed.draw?.hlines ?? []).filter((h) => h.chart === "main").map((h, i) => ({ id: `h${i}`, paneId: "", price: h.value, color: h.color ?? "#888888", lineStyle: "dashed" as const, width: 1, title: h.name })),
      boxes: shapes.filter((x) => x.kind === "box").map((x, i) => ({ id: `b${i}`, paneId: "", xloc: "bar_time" as const, left: x.x1, right: x.x2, top: Math.max(x.y1, x.y2), bottom: Math.min(x.y1, x.y2), extend: "none" as const, bgColor: tint(x.color, "26"), borderColor: x.color, borderWidth: 1, borderStyle: "solid" as const, text: x.text, textColor: x.color, textSize: "small" as const, hAlign: "left" as const, vAlign: "top" as const, wrap: false, fontFamily: "default" as const, bold: false, italic: false, overlay: true })),
      lines: [...shapes.filter((x) => x.kind === "line").map((x, i) => ({ id: `s${i}`, ...line, x1: x.x1, y1: x.y1, x2: x.x2, y2: x.y2, color: x.color, width: x.width, style: "solid" as const })), ...levels.map((l, i) => ({ id: `t${i}`, ...line, x1: l.from, y1: l.price, x2: l.to, y2: l.price, color: l.color, width: 1, style: "dashed" as const }))],
      labels: [...shapes.filter((x) => x.kind === "label" && x.text).map((x, i) => ({ id: `sl${i}`, ...word, x: x.x1, y: x.y1, text: x.text, style: "label_down" as const, color: tint(x.color, "33"), textColor: x.color, textAlign: "center" as const, overlay: true })), ...levels.map((l, i) => ({ id: `tl${i}`, ...word, x: l.from, y: l.price, text: l.title, style: "label_lower_left" as const, color: "#00000000", textColor: l.color, textAlign: "left" as const, noFill: true }))],
    });
  }) });
}

type Paint = Parameters<typeof layer>[2] extends () => infer P ? P : never;
/** Bars coloured from code, over the chart's own candles: the same device-pixel sizes it uses, so nothing shows at the edges. */
const barColors: Paint = (ctx, a, from, to) => {
  if (!/^(candles|bars)$/.test(a.priceStyle)) return;
  const of = a.data as Map<number, string>, { coords, scale, bounds } = a, dpr = coords.dpr, gap = coords.bodySpacing(), snap = (v: number) => Math.round(v * dpr) / dpr, wick = Math.max(1, Math.round(Math.max(1, Math.min(1.5, Math.max(0.5, Math.floor(gap * 0.7) / 2))) * dpr)), body = Math.max(wick, Math.round(Math.floor(gap * 0.7) * dpr)), wide = body + ((body - wick) % 2);
  for (let i = from; i <= to; i++) { const b = a.bars[i]!, c = of.get(b.time); if (!c) continue; const left = Math.round(coords.logicalToX(i) * dpr - wick / 2), y = (v: number) => snap(coords.priceToY(v, scale, bounds)), top = y(Math.max(b.open, b.close)), high = y(b.high); ctx.fillStyle = c; ctx.fillRect(left / dpr, high, wick / dpr, y(b.low) - high); if (gap >= 3) ctx.fillRect((left - (wide - wick) / 2) / dpr, top, wide / dpr, Math.max(1 / dpr, y(Math.min(b.open, b.close)) - top)); }
};
/** Where a rule was true: a band for each bar with a solid foot. */
const lit: Paint = (ctx, a, from, to) => { const d = a.data as { at: Set<number>; color: string }, w = Math.max(1, a.coords.pxPerBar()); ctx.fillStyle = d.color; for (let i = from; i <= to; i++) { if (!d.at.has(a.bars[i]!.time)) continue; const x = a.coords.logicalToX(i) - w / 2; ctx.globalAlpha = 0.16; ctx.fillRect(x, a.bounds.top, w, a.bounds.height); ctx.globalAlpha = 1; ctx.fillRect(x, a.bounds.top + a.bounds.height - 4, w, 4); } };
const trades: Paint = (ctx, a, from, to) => {
  const { list, ink: I } = a.data as { list: Mark[]; ink: Ink }; over.trade = null; if (!list.length) return;
  const { coords, scale, bounds, cursor } = a, bars = a.bars as readonly Ohlcv[], font = (a.theme as unknown as { font?: string }).font ?? "system-ui", t0 = bars[from]!.time, t1 = bars[to]!.time, seen = list.filter((t) => t.to >= t0 && t.from <= t1), labels = seen.length <= 30, big = seen.length <= 150, s = big ? 5 : 3, at = (t: number) => Math.min(bars.length - 1, firstAt(bars, t)), y = (v: number) => coords.priceToY(v, scale, bounds);
  /** A triangle that points at the bar from below (buy) or above (sell). */
  const arrow = (x: number, tip: number, buy: boolean, c: string, solid: boolean) => { const d = buy ? 1 : -1; ctx.beginPath(); ctx.moveTo(x, tip); ctx.lineTo(x - s, tip + d * s * 1.6); ctx.lineTo(x + s, tip + d * s * 1.6); ctx.closePath(); ctx.lineWidth = 1.5; ctx.fillStyle = solid ? c : I.panel; ctx.fill(); if (!solid) { ctx.strokeStyle = c; ctx.stroke(); } };
  ctx.font = `500 11px ${font}`; ctx.textAlign = "center"; let best = 12;
  for (const t of seen) {
    const i = at(t.from), j = at(t.to), xi = coords.logicalToX(i), xj = coords.logicalToX(j), c = t.win ? I.up : I.down; ctx.strokeStyle = c; ctx.globalAlpha = big ? 0.85 : 0.5; ctx.lineWidth = 1.25; ctx.setLineDash([4, 3]); ctx.beginPath(); ctx.moveTo(xi, y(t.entry)); ctx.lineTo(xj, y(t.exit)); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    const tip = (k: number, buy: boolean) => (buy ? y(bars[k]!.low) + 4 : y(bars[k]!.high) - 4), yi = tip(i, t.long), yj = tip(j, !t.long); arrow(xi, yi, t.long, t.long ? I.up : I.down, true); if (!t.open) arrow(xj, yj, !t.long, c, false);
    if (labels && !t.open) { ctx.fillStyle = c; ctx.fillText(t.label, xj, t.long ? yj - s * 1.6 - 5 : yj + s * 1.6 + 13); } if (cursor) for (const [x, yy] of [[xi, yi], [xj, yj]] as const) { const d = Math.hypot(cursor.x - x, cursor.y - yy); if (d < best) { best = d; over.trade = t; } }
  }
  const h = over.trade as Mark | null; if (!h || !cursor) return; ctx.textAlign = "left"; ctx.font = `12px ${font}`;
  const w = Math.max(...h.lines.map((l) => ctx.measureText(l).width)) + 20, hh = h.lines.length * 17 + 14, x = Math.min(cursor.x + 14, coords.width - w - 6), top = Math.max(bounds.top + 4, Math.min(cursor.y + 14, bounds.top + bounds.height - hh - 6));
  ctx.fillStyle = I.panel; ctx.strokeStyle = isLight(a) ? "rgb(0 0 0 / .14)" : "rgb(255 255 255 / .16)"; ctx.lineWidth = 1; ctx.beginPath(); ctx.roundRect(x, top, w, hh, 8); ctx.fill(); ctx.stroke(); h.lines.forEach((l, k) => { ctx.fillStyle = k === 0 ? (h.win ? I.up : I.down) : k === 1 ? I.text : I.muted; ctx.fillText(l, x + 10, top + 20 + k * 17); });
};
