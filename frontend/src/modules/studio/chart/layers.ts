import type { RendererLayerDefinition } from "@luxalgo/vela/plugin";
import type { Ohlcv } from "./bars";
import { bubbles, firstAt, relativeVolume, volumeMap, volumeProfile } from "./volume";

export type TradeMark = { from: number; to: number; entry: number; exit: number; long: boolean; win: boolean; open: boolean; label: string; lines: string[]; date: string };
/** What the canvas layers draw. One object for the chart on screen, written by DevChart. */
export const paint = {
  volume: true, heat: false, bubbles: false, profile: false, htf: "" as "" | "W" | "M", half: 40,
  light: false, up: "#26a69a", down: "#ef5350", text: "#eeeeee", muted: "#888888", panel: "#1a1a1a", font: "system-ui",
  /** Bar time to colour, from code or from relative volume. */
  bars: new Map<number, string>(),
  /** Bar times where the picked rule was true. */
  lit: new Set<number>(),
  trades: [] as TradeMark[], hover: null as TradeMark | null,
};

type Args = Parameters<ReturnType<RendererLayerDefinition["create"]>["render"]>[0];
type Paint = (ctx: CanvasRenderingContext2D, a: Args, from: number, to: number) => void;

/** A layer that gives each chart its own painter and hands it a cleared canvas in CSS pixels, clipped to its pane, and the visible bar range. */
function layer(id: string, placement: "below-data" | "above-data", make: () => Paint, repaintOnCursor = false): RendererLayerDefinition {
  return {
    id, placement, repaintOnCursor,
    create: () => {
      const draw = make();
      let canvas: HTMLCanvasElement | null = null;
      return {
        mount: (c) => { canvas = c; },
        render: (a) => {
          const ctx = canvas?.getContext("2d"); if (!ctx || !canvas) return;
          ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height);
          const v = a.coords.visibleLogicalRange(), from = Math.max(0, Math.floor(v.from)), to = Math.min(a.bars.length - 1, Math.ceil(v.to));
          if (to < from) return;
          const dpr = a.coords.dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
          ctx.save(); ctx.beginPath(); ctx.rect(0, a.bounds.top, a.coords.width, a.bounds.height); ctx.clip();
          draw(ctx, a, from, to); ctx.restore();
        },
      };
    },
  };
}

// Quiet at low volume, then blue, cyan, yellow, orange and red: the order Bookmap readers know. The light ramp starts from white.
const RAMP: Record<"dark" | "light", [number, number, number, number, number][]> = {
  dark: [[0, 8, 24, 48, 0], [0.06, 8, 26, 52, 150], [0.22, 10, 52, 98, 215], [0.42, 18, 104, 168, 235], [0.6, 60, 176, 214, 240], [0.74, 236, 220, 120, 245], [0.88, 244, 150, 40, 250], [1, 228, 58, 34, 255]],
  light: [[0, 235, 243, 250, 0], [0.06, 226, 238, 249, 170], [0.22, 190, 217, 241, 220], [0.42, 122, 176, 224, 235], [0.6, 66, 140, 205, 240], [0.74, 246, 208, 104, 245], [0.88, 240, 148, 52, 250], [1, 214, 60, 38, 255]],
};
const lut = Object.fromEntries((["dark", "light"] as const).map((k) => [k, Uint8ClampedArray.from(Array.from({ length: 256 }, (_, i) => {
  const t = i / 255, s = RAMP[k], n = Math.max(1, s.findIndex((x) => x[0] >= t)), a = s[n - 1]!, b = s[n]!, f = (t - a[0]) / (b[0] - a[0]);
  return [1, 2, 3, 4].map((c) => a[c]! + (b[c]! - a[c]!) * f);
}).flat())])) as Record<"dark" | "light", Uint8ClampedArray>;
/** The heat ramp as a CSS gradient, for the legend. */
export const rampCss = (light: boolean) => `linear-gradient(90deg, ${RAMP[light ? "light" : "dark"].map(([t, r, g, b, a]) => `rgb(${r} ${g} ${b} / ${a / 255}) ${t * 100}%`).join(", ")})`;

const ROW = 3;
const heat = (): Paint => { let off: HTMLCanvasElement | null = null, heatKey = ""; return (ctx, a, from, to) => {
  if (!paint.heat) return;
  const { bars, coords, scale, bounds } = a, rows = Math.max(1, Math.ceil(bounds.height / ROW)), cols = to - from + 1;
  const key = [bars.length, bars[0]!.time, bars.at(-1)!.time, from, to, scale.min, scale.max, scale.log, bounds.height, paint.half, paint.light].join();
  off ??= document.createElement("canvas");
  if (key !== heatKey) {
    heatKey = key;
    const grid = volumeMap(bars as readonly Ohlcv[], from, to, rows, paint.half, (p) => (coords.priceToY(p, scale, bounds) - bounds.top) / ROW);
    // The top of the ramp is the 99th percentile on screen, so one record day does not wash out the rest. A sample of the cells is enough to place it.
    const step = Math.max(1, Math.floor(grid.length / 4000)), some = new Float32Array(Math.ceil(grid.length / step)); let n = 0;
    for (let i = 0; i < grid.length; i += step) if (grid[i]! > 0) some[n++] = grid[i]!;
    const seen = some.subarray(0, n).sort(), top = seen[Math.floor(n * 0.99)] || 1, L = lut[paint.light ? "light" : "dark"];
    off.width = cols; off.height = rows;
    const c = off.getContext("2d")!, img = c.createImageData(cols, rows);
    for (let x = 0; x < cols; x++) for (let r = 0; r < rows; r++) {
      const v = grid[x * rows + r]!; if (!v) continue;
      const k = Math.min(255, Math.round(255 * Math.min(1, v / top) ** 0.85)) * 4, o = (r * cols + x) * 4;
      img.data[o] = L[k]!; img.data[o + 1] = L[k + 1]!; img.data[o + 2] = L[k + 2]!; img.data[o + 3] = L[k + 3]!;
    }
    c.putImageData(img, 0, 0);
  }
  const px = coords.pxPerBar(), x0 = coords.logicalToX(from) - px / 2;
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(off, x0, bounds.top, cols * px, rows * ROW);
}; };

const bubble = (): Paint => { let of: { key: string; rel: Float32Array } | null = null; return (ctx, a, from, to) => {
  if (!paint.bubbles) return;
  const { coords, scale, bounds } = a, px = coords.pxPerBar(), group = Math.max(1, Math.round(13 / px)), unit = Math.min(9, Math.max(5, px * group * 0.42));
  const bars = a.bars as readonly Ohlcv[], key = `${bars.length}:${bars[0]!.time}:${bars.at(-1)!.time}:${bars[0]!.close}`;
  if (of?.key !== key) of = { key, rel: relativeVolume(bars) };
  for (const b of bubbles(bars, of.rel, from, to, group)) {
    const r = Math.min(26, unit * b.size ** 0.9), x = coords.timeToX(b.time), y = coords.priceToY(b.price, scale, bounds);
    if (r < 1.5) continue;
    // Like a pie from the top: the green part is how high in their range these bars closed.
    const top = -Math.PI / 2, cut = top + b.share * Math.PI * 2;
    ctx.globalAlpha = 0.92;
    ctx.fillStyle = paint.down; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = paint.up; ctx.beginPath(); ctx.moveTo(x, y); ctx.arc(x, y, r, top, cut); ctx.closePath(); ctx.fill();
    ctx.globalAlpha = 1; ctx.lineWidth = 1; ctx.strokeStyle = paint.light ? "rgb(255 255 255 / .9)" : "rgb(0 0 0 / .65)"; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
  }
}; };

const profile: Paint = (ctx, a, from, to) => {
  if (!paint.profile) return;
  const { coords, scale, bounds } = a, H = 5, rows = Math.max(1, Math.ceil(bounds.height / H));
  const p = volumeProfile(a.bars as readonly Ohlcv[], from, to, rows, (x) => (coords.priceToY(x, scale, bounds) - bounds.top) / H), wide = Math.min(170, coords.width * 0.17), right = coords.width;
  if (!p.max) return;
  for (let r = 0; r < rows; r++) {
    const u = (p.up[r]! / p.max) * wide, d = (p.down[r]! / p.max) * wide, y = bounds.top + r * H; if (u + d < 0.5) continue;
    ctx.globalAlpha = r >= p.va[0] && r <= p.va[1] ? 0.72 : 0.34;
    ctx.fillStyle = paint.up; ctx.fillRect(right - u, y, u, H - 1);
    ctx.fillStyle = paint.down; ctx.fillRect(right - u - d, y, d, H - 1);
  }
  const y = bounds.top + p.poc * H + H / 2;
  ctx.globalAlpha = 0.8; ctx.strokeStyle = paint.text; ctx.setLineDash([2, 3]); ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(right - wide, y); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
};

/** Volume bars along the foot of the price pane, in the colour of the day. */
const volume: Paint = (ctx, a, from, to) => {
  if (!paint.volume) return;
  const { coords, bounds } = a, tall = bounds.height * 0.15, w = Math.max(1, coords.pxPerBar() * 0.7), foot = bounds.top + bounds.height;
  let top = 0; for (let i = from; i <= to; i++) top = Math.max(top, a.bars[i]!.volume ?? 0);
  if (!top) return;
  ctx.globalAlpha = 0.38;
  for (let i = from; i <= to; i++) { const b = a.bars[i]!, h = ((b.volume ?? 0) / top) * tall; ctx.fillStyle = b.close >= b.open ? paint.up : paint.down; ctx.fillRect(coords.logicalToX(i) - w / 2, foot - h, w, h); }
  ctx.globalAlpha = 1;
};

/** Weekly or monthly candles as outlines behind the daily ones. */
const higher: Paint = (ctx, a, from, to) => {
  if (!paint.htf) return;
  const { coords, scale, bounds } = a, bars = a.bars as readonly Ohlcv[], px = coords.pxPerBar();
  const key = (t: number) => { const d = new Date(t); return paint.htf === "M" ? d.getUTCFullYear() * 12 + d.getUTCMonth() : Math.floor((t / 864e5 + 3) / 7); };
  let i = from; while (i > 0 && key(bars[i - 1]!.time) === key(bars[i]!.time)) i--;
  while (i <= to) {
    const k = key(bars[i]!.time), first = bars[i]!; let j = i, hi = first.high, lo = first.low;
    while (j + 1 < bars.length && key(bars[j + 1]!.time) === k) { j++; hi = Math.max(hi, bars[j]!.high); lo = Math.min(lo, bars[j]!.low); }
    const last = bars[j]!, x0 = coords.logicalToX(i) - px / 2 + 1, x1 = coords.logicalToX(j) + px / 2 - 1, y = (v: number) => coords.priceToY(v, scale, bounds);
    const top = y(Math.max(first.open, last.close)), bot = y(Math.min(first.open, last.close)), mid = (x0 + x1) / 2, c = last.close >= first.open ? paint.up : paint.down;
    ctx.globalAlpha = 0.1; ctx.fillStyle = c; ctx.fillRect(x0, top, x1 - x0, Math.max(1, bot - top));
    ctx.globalAlpha = 0.45; ctx.strokeStyle = c; ctx.lineWidth = 1; ctx.strokeRect(x0, top, x1 - x0, Math.max(1, bot - top));
    ctx.beginPath(); ctx.moveTo(mid, y(hi)); ctx.lineTo(mid, top); ctx.moveTo(mid, bot); ctx.lineTo(mid, y(lo)); ctx.stroke();
    i = j + 1;
  }
  ctx.globalAlpha = 1;
};

/** Bars coloured from code (ctx.barcolor) or by relative volume, over the chart's own candles: the same device-pixel sizes Vela uses, so nothing shows at the edges. */
const barColors: Paint = (ctx, a, from, to) => {
  if (!paint.bars.size || !/^(candles|bars)$/.test(a.priceStyle)) return;
  const { coords, scale, bounds } = a, dpr = coords.dpr, gap = coords.bodySpacing(), snap = (v: number) => Math.round(v * dpr) / dpr;
  const wick = Math.max(1, Math.round(Math.max(1, Math.min(1.5, Math.max(0.5, Math.floor(gap * 0.7) / 2))) * dpr)), body = Math.max(wick, Math.round(Math.floor(gap * 0.7) * dpr)), wide = body + ((body - wick) % 2);
  for (let i = from; i <= to; i++) {
    const b = a.bars[i]!, c = paint.bars.get(b.time); if (!c) continue;
    const left = Math.round(coords.logicalToX(i) * dpr - wick / 2), y = (v: number) => snap(coords.priceToY(v, scale, bounds)), top = y(Math.max(b.open, b.close)), high = y(b.high);
    ctx.fillStyle = c; ctx.fillRect(left / dpr, high, wick / dpr, y(b.low) - high);
    if (gap >= 3) ctx.fillRect((left - (wide - wick) / 2) / dpr, top, wide / dpr, Math.max(1 / dpr, y(Math.min(b.open, b.close)) - top));
  }
};

/** Where a rule was true: a band per bar with a solid foot, above the heatmap so it never hides. */
const lit: Paint = (ctx, a, from, to) => {
  if (!paint.lit.size) return;
  const w = Math.max(1, a.coords.pxPerBar()); ctx.fillStyle = paint.text;
  for (let i = from; i <= to; i++) {
    if (!paint.lit.has(a.bars[i]!.time)) continue;
    const x = a.coords.logicalToX(i) - w / 2; ctx.globalAlpha = 0.16; ctx.fillRect(x, a.bounds.top, w, a.bounds.height); ctx.globalAlpha = 1; ctx.fillRect(x, a.bounds.top + a.bounds.height - 4, w, 4);
  }
};

const trades: Paint = (ctx, a, from, to) => {
  const list = (a.data as TradeMark[] | undefined) ?? []; if (!a.data) return; paint.hover = null; if (!list.length) return;
  const { coords, scale, bounds, cursor } = a, bars = a.bars as readonly Ohlcv[], t0 = bars[from]!.time, t1 = bars[to]!.time;
  const seen = list.filter((t) => t.to >= t0 && t.from <= t1), labels = seen.length <= 30, big = seen.length <= 150, s = big ? 5 : 3;
  const at = (t: number) => Math.min(bars.length - 1, firstAt(bars, t)), y = (v: number) => coords.priceToY(v, scale, bounds);
  /** A triangle that points at the bar from below (buy) or above (sell). */
  const arrow = (x: number, tip: number, buy: boolean, c: string, solid: boolean) => {
    const d = buy ? 1 : -1; ctx.beginPath(); ctx.moveTo(x, tip); ctx.lineTo(x - s, tip + d * s * 1.6); ctx.lineTo(x + s, tip + d * s * 1.6); ctx.closePath();
    ctx.lineWidth = 1.5; if (solid) { ctx.fillStyle = c; ctx.fill(); } else { ctx.fillStyle = paint.panel; ctx.fill(); ctx.strokeStyle = c; ctx.stroke(); }
  };
  ctx.font = `500 11px ${paint.font}`; ctx.textAlign = "center";
  let best = 12;
  for (const t of seen) {
    const i = at(t.from), j = at(t.to), xi = coords.logicalToX(i), xj = coords.logicalToX(j), c = t.win ? paint.up : paint.down;
    ctx.strokeStyle = c; ctx.globalAlpha = big ? 0.85 : 0.5; ctx.lineWidth = 1.25; ctx.setLineDash([4, 3]);
    ctx.beginPath(); ctx.moveTo(xi, y(t.entry)); ctx.lineTo(xj, y(t.exit)); ctx.stroke(); ctx.setLineDash([]); ctx.globalAlpha = 1;
    const tip = (k: number, buy: boolean) => (buy ? y(bars[k]!.low) + 4 : y(bars[k]!.high) - 4), yi = tip(i, t.long), yj = tip(j, !t.long);
    arrow(xi, yi, t.long, t.long ? paint.up : paint.down, true);
    if (!t.open) arrow(xj, yj, !t.long, c, false);
    if (labels && !t.open) { ctx.fillStyle = c; ctx.fillText(t.label, xj, t.long ? yj - s * 1.6 - 5 : yj + s * 1.6 + 13); }
    if (cursor) for (const [x, yy] of [[xi, yi], [xj, yj]] as const) { const d = Math.hypot(cursor.x - x, cursor.y - yy); if (d < best) { best = d; paint.hover = t; } }
  }
  const h = paint.hover as TradeMark | null; if (!h || !cursor) return;
  ctx.textAlign = "left"; ctx.font = `12px ${paint.font}`;
  const w = Math.max(...h.lines.map((l) => ctx.measureText(l).width)) + 20, hh = h.lines.length * 17 + 14;
  const x = Math.min(cursor.x + 14, coords.width - w - 6), top = Math.max(bounds.top + 4, Math.min(cursor.y + 14, bounds.top + bounds.height - hh - 6));
  ctx.fillStyle = paint.panel; ctx.strokeStyle = paint.light ? "rgb(0 0 0 / .14)" : "rgb(255 255 255 / .16)"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.roundRect(x, top, w, hh, 8); ctx.fill(); ctx.stroke();
  h.lines.forEach((l, k) => { ctx.fillStyle = k === 0 ? (h.win ? paint.up : paint.down) : k === 1 ? paint.text : paint.muted; ctx.fillText(l, x + 10, top + 20 + k * 17); });
};

export const LAYERS: RendererLayerDefinition[] = [
  layer("atlas.heat", "below-data", heat), layer("atlas.volume", "below-data", () => volume), layer("atlas.higher", "below-data", () => higher), layer("atlas.barcolor", "above-data", () => barColors),
  layer("atlas.bubbles", "above-data", bubble), layer("atlas.profile", "above-data", () => profile), layer("atlas.rule", "above-data", () => lit), layer("atlas.trades", "above-data", () => trades, true),
];
