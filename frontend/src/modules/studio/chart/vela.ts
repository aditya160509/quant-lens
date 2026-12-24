import type { Draw, DrawShape } from "../build/devTypes";
import { LAYERS, paint } from "./layers";

type Pt = { time: number; value: number | null };
/** What the Vela natives read: ctx.plot series, held spans, the paused bar. Written by DevChart, read by the one chart on screen. */
export const feed = { tradeLines: [] as { price: number; color: string; title: string; from: number; to: number }[], plots: {} as Record<string, Pt[]>, colors: {} as Record<string, string>, draw: null as Draw | null, own: {} as Record<string, boolean>, groups: {} as Record<string, string[]>, hidden: new Set<string>(), over: {} as Record<string, string>, bg: [] as { from: number; to: number; color: string }[], spans: [] as { from: number; to: number; color: string }[], shapes: [] as (Omit<DrawShape, "x1" | "x2" | "color"> & { x1: number; x2: number; color: string })[], subs: new Set<() => void>() };
export const push = () => feed.subs.forEach((f) => f());
let probe: CanvasRenderingContext2D | null = null;
/** A theme token as #rrggbb (tokens resolve to lab() in the browser; Vela wants hex). Read on the chart's own element, where the tokens live. */
export const cv = (n: string, el: Element = document.body) => {
  probe ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const v = getComputedStyle(el).getPropertyValue(n).trim(); if (!probe || !v) return "";
  probe.clearRect(0, 0, 1, 1); probe.fillStyle = v; probe.fillRect(0, 0, 1, 1);
  const [r, g, b] = probe.getImageData(0, 0, 1, 1).data; return `#${[r, g, b].map((x) => x.toString(16).padStart(2, "0")).join("")}`;
};
export const tint = (c: string, a: string) => (/^#[0-9a-f]{6}$/i.test(c) ? c + a : c);
const known = new Set<string>();
export let groupType: ((group: string, title: string, paneHint: "price" | "new") => string) | null = null;
/** Vela loads in the browser only; the native indicators that paint our plots and spans register here. */
function start() {
  return Promise.all([import("@luxalgo/vela"), import("@luxalgo/vela/plugin")]).then(([{ Vela, createTheme }, { registerNativeIndicator, registerRendererLayer, stableSeriesId }]) => {
    LAYERS.forEach(registerRendererLayer);
    // One type per plot group, registered on first use, so each legend reads the indicator's own name ("RSI(14)").
    groupType = (group, title, paneHint) => { const type = `atlas.g.${group}`; if (!known.has(type)) { known.add(type); register(type, title, paneHint); } return type; };
    const register = (type: string, title: string, paneHint: "price" | "new") => registerNativeIndicator({
      type, title, paneHint, overlay: paneHint === "price", multiInstance: true,
      inputsSchema: () => [{ key: "name", title: "Name", type: "string", defval: "" }], defaultInputs: () => ({ name: "" }),
      create: () => {
        let ctx: import("@luxalgo/vela/plugin").NativeIndicatorContext | null = null, name = "", off = () => {};
        // One instance per group: every output of one indicator (`RSI(14).rsi`, ...) shares its pane, fills and level lines, as on TradingView.
        const run = () => {
          const names = feed.groups[name]; if (!ctx || !names) return;
          const d = feed.draw, bars = ctx.bars(), sid = (n: string) => stableSeriesId({ instanceId: "atlas.plot", kind: "line", title: n, ordinal: 0 });
          const own = feed.own[names[0]!], prefix = name.split("|")[0]!, groups = Object.keys(feed.groups);
          const firstOwn = groups.find((g) => feed.own[feed.groups[g]![0]!]) === name, owned = (h: { name: string }) => groups.some((g) => h.name.startsWith(`${g.split("|")[0]} `));
          ctx.emit({
            series: names.filter((n) => !feed.hidden.has(n)).map((n) => {
              const by = new Map((feed.plots[n] ?? []).map((p) => [p.time, p.value])), st = d?.styles[n];
              const kind = ({ step: "step", histogram: "histogram", area: "area", dots: "circles" } as const)[st?.style as "step"] ?? "line";
              return { id: sid(n), title: n, paneId: "", kind, points: bars.map((b) => ({ time: b.time, value: by.get(b.time) ?? null })), style: { color: feed.over[n] ?? st?.color ?? feed.colors[n], width: st?.width ?? 1.5, lineStyle: "solid" as const } };
            }),
            fills: (d?.fills ?? []).filter((f) => names.includes(f.a) && names.includes(f.b) && f.a !== f.b && !feed.hidden.has(f.a) && !feed.hidden.has(f.b)).map((f, i) => ({ id: `fill${i}`, paneId: "", fromSeriesId: sid(f.a), toSeriesId: sid(f.b), color: f.color ?? tint(feed.colors[f.a]!, "1f") })),
            priceLines: own ? (d?.hlines ?? []).filter((h) => h.chart === "own" && (h.name.startsWith(`${prefix} `) || (firstOwn && !owned(h)))).map((h, i) => ({ id: `h${i}`, paneId: "", price: h.value, color: h.color ?? "#787b86", lineStyle: "dashed" as const, width: 1, title: h.name.startsWith(`${prefix} `) ? h.name.slice(prefix.length + 1) : h.name })) : [],
          });
        };
        return { start: (c, i) => { ctx = c; name = String(i.name ?? ""); off = (feed.subs.add(run), () => feed.subs.delete(run)); run(); }, onBars: run, onViewport: () => {}, setInputs: (i) => { name = String(i.name ?? ""); run(); }, suspend: () => {}, resume: run, stop: () => { off(); ctx = null; } };
      },
    });
    // Owns the trade layer (same id), so trades sit above price and only on the chart that holds them.
    registerNativeIndicator({
      type: "atlas.trades", title: "Trades", paneHint: "price", overlay: true, legend: false, inputsSchema: () => [], defaultInputs: () => ({}),
      create: () => {
        let ctx: import("@luxalgo/vela/plugin").NativeIndicatorContext | null = null, off = () => {};
        const run = () => { ctx?.emit({}); ctx?.pushData(paint.trades); };
        return { start: (c) => { ctx = c; off = (feed.subs.add(run), () => feed.subs.delete(run)); run(); }, onBars: run, onViewport: () => {}, setInputs: () => {}, suspend: () => {}, resume: run, stop: () => { off(); ctx = null; } };
      },
    });
    registerNativeIndicator({
      type: "atlas.spans", title: "Trades", paneHint: "price", overlay: true, legend: false,
      inputsSchema: () => [], defaultInputs: () => ({}),
      create: () => {
        let ctx: import("@luxalgo/vela/plugin").NativeIndicatorContext | null = null, off = () => {};
        const run = () => ctx?.emit({
          backgrounds: [...feed.spans, ...feed.bg].map((x, i) => ({ id: `span${i}`, paneId: "", from: x.from, to: x.to, color: x.color, overlay: true })),
          priceLines: [...(feed.draw?.hlines ?? []).filter((h) => h.chart === "main").map((h, i) => ({ id: `h${i}`, paneId: "", price: h.value, color: h.color ?? "#888888", lineStyle: "dashed" as const, width: 1, title: h.name }))],
          boxes: feed.shapes.filter((x) => x.kind === "box").map((x, i) => ({ id: `b${i}`, paneId: "", xloc: "bar_time" as const, left: x.x1, right: x.x2, top: Math.max(x.y1, x.y2), bottom: Math.min(x.y1, x.y2), extend: "none" as const, bgColor: tint(x.color, "26"), borderColor: x.color, borderWidth: 1, borderStyle: "solid" as const, text: x.text, textColor: x.color, textSize: "small" as const, hAlign: "left" as const, vAlign: "top" as const, wrap: false, fontFamily: "default" as const, bold: false, italic: false, overlay: true })),
          // The trade under the cursor: entry, exit, MAE, MFE, stop and target levels drawn across its holding span.
          lines: [...feed.shapes.filter((x) => x.kind === "line").map((x, i) => ({ id: `s${i}`, paneId: "", xloc: "bar_time" as const, x1: x.x1, y1: x.y1, x2: x.x2, y2: x.y2, extend: "none" as const, color: x.color, invisible: false, width: x.width, style: "solid" as const, arrowLeft: false, arrowRight: false, overlay: true })), ...feed.tradeLines.map((l, i) => ({ id: `t${i}`, paneId: "", xloc: "bar_time" as const, x1: l.from, y1: l.price, x2: l.to, y2: l.price, extend: "none" as const, color: l.color, invisible: false, width: 1, style: "dashed" as const, arrowLeft: false, arrowRight: false, overlay: true }))],
          labels: [...feed.shapes.filter((x) => x.kind === "label" && x.text).map((x, i) => ({ id: `sl${i}`, paneId: "", xloc: "bar_time" as const, x: x.x1, y: x.y1, yloc: "price" as const, text: x.text, style: "label_down" as const, color: tint(x.color, "33"), textColor: x.color, size: "small" as const, textAlign: "center" as const, fontFamily: "default" as const, overlay: true })), ...feed.tradeLines.map((l, i) => ({ id: `tl${i}`, paneId: "", xloc: "bar_time" as const, x: l.from, y: l.price, yloc: "price" as const, text: l.title, style: "label_lower_left" as const, color: "#00000000", textColor: l.color, size: "small" as const, textAlign: "left" as const, fontFamily: "default" as const, noFill: true }))],
        });
        return { start: (c) => { ctx = c; off = (feed.subs.add(run), () => feed.subs.delete(run)); run(); }, onBars: run, onViewport: () => {}, setInputs: () => {}, suspend: () => {}, resume: run, stop: () => { off(); ctx = null; } };
      },
    });
    return { Vela, createTheme };
  });
}
let booted: ReturnType<typeof start> | null = null;
export const boot = () => (booted ??= start());
