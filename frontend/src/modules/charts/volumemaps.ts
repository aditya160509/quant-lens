import { registerNativeIndicator, registerRendererLayer, type NativeIndicatorContext, type RendererLayerDefinition } from "@luxalgo/vela/plugin";
import { look } from "./types";
import { bubbles, type Ohlcv, relativeVolume, volumeMap } from "./volume";

/** Two studies of volume drawn on price: a map of where it traded that fades with age, and a circle for each stretch of bars. */

type Args = Parameters<ReturnType<RendererLayerDefinition["create"]>["render"]>[0];
type Paint = (ctx: CanvasRenderingContext2D, a: Args, from: number, to: number) => void;
/** A layer that hands its painter a cleared canvas in CSS pixels, clipped to its pane, and the bars on screen. */
export function layer(id: string, placement: "below-data" | "above-data", make: () => Paint, repaintOnCursor = false): RendererLayerDefinition {
  return { id, placement, repaintOnCursor, create: () => { const draw = make(); let canvas: HTMLCanvasElement | null = null; return { mount: (c) => { canvas = c; }, render: (a) => {
    const ctx = canvas?.getContext("2d"); if (!ctx || !canvas) return; ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, canvas.width, canvas.height);
    const v = a.coords.visibleLogicalRange(), from = Math.max(0, Math.floor(v.from)), to = Math.min(a.bars.length - 1, Math.ceil(v.to)); if (!a.data || to < from) return;
    const dpr = a.coords.dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.save(); ctx.beginPath(); ctx.rect(0, a.bounds.top, a.coords.width, a.bounds.height); ctx.clip(); draw(ctx, a, from, to); ctx.restore();
  } }; } };
}
/** Whether the chart stands on a light ground. */
export const isLight = (a: Args) => { const m = /^#(..)(..)(..)/.exec((a.theme as unknown as { background?: string }).background ?? ""); return !!m && parseInt(m[1]!, 16) + parseInt(m[2]!, 16) + parseInt(m[3]!, 16) > 384; };

// Quiet at low volume, then blue, cyan, yellow, orange and red: the order readers of order book maps know. The light ramp starts from white.
const RAMP: Record<"dark" | "light", [number, number, number, number, number][]> = {
  dark: [[0, 8, 24, 48, 0], [0.06, 8, 26, 52, 150], [0.22, 10, 52, 98, 215], [0.42, 18, 104, 168, 235], [0.6, 60, 176, 214, 240], [0.74, 236, 220, 120, 245], [0.88, 244, 150, 40, 250], [1, 228, 58, 34, 255]],
  light: [[0, 235, 243, 250, 0], [0.06, 226, 238, 249, 170], [0.22, 190, 217, 241, 220], [0.42, 122, 176, 224, 235], [0.6, 66, 140, 205, 240], [0.74, 246, 208, 104, 245], [0.88, 240, 148, 52, 250], [1, 214, 60, 38, 255]],
};
const lut = Object.fromEntries((["dark", "light"] as const).map((k) => [k, Uint8ClampedArray.from(Array.from({ length: 256 }, (_, i) => {
  const t = i / 255, s = RAMP[k], n = Math.max(1, s.findIndex((x) => x[0] >= t)), a = s[n - 1]!, b = s[n]!, f = (t - a[0]) / (b[0] - a[0]);
  return [1, 2, 3, 4].map((c) => a[c]! + (b[c]! - a[c]!) * f);
}).flat())])) as Record<"dark" | "light", Uint8ClampedArray>;
const ROW = 3;
const heat = (): Paint => { let off: HTMLCanvasElement | null = null, heatKey = ""; return (ctx, a, from, to) => {
  const { bars, coords, scale, bounds } = a, half = Number((a.data as { half?: number }).half) || 40, light = isLight(a), rows = Math.max(1, Math.ceil(bounds.height / ROW)), cols = to - from + 1;
  const key = [bars.length, bars[0]!.time, bars.at(-1)!.time, from, to, scale.min, scale.max, scale.log, bounds.height, half, light].join(); off ??= document.createElement("canvas");
  if (key !== heatKey) {
    heatKey = key; const grid = volumeMap(bars as readonly Ohlcv[], from, to, rows, half, (p) => (coords.priceToY(p, scale, bounds) - bounds.top) / ROW);
    // The top of the ramp is the 99th percentile on screen, so one record day does not wash out the rest. A sample of the cells is enough to place it.
    const step = Math.max(1, Math.floor(grid.length / 4000)), some = new Float32Array(Math.ceil(grid.length / step)); let n = 0; for (let i = 0; i < grid.length; i += step) if (grid[i]! > 0) some[n++] = grid[i]!;
    const top = some.subarray(0, n).sort()[Math.floor(n * 0.99)] || 1, L = lut[light ? "light" : "dark"]; off.width = cols; off.height = rows; const c = off.getContext("2d")!, img = c.createImageData(cols, rows);
    for (let x = 0; x < cols; x++) for (let r = 0; r < rows; r++) { const v = grid[x * rows + r]!; if (!v) continue; const k = Math.min(255, Math.round(255 * Math.min(1, v / top) ** 0.85)) * 4, o = (r * cols + x) * 4; for (let q = 0; q < 4; q++) img.data[o + q] = L[k + q]!; }
    c.putImageData(img, 0, 0);
  }
  const px = coords.pxPerBar(); ctx.imageSmoothingEnabled = false; ctx.drawImage(off, coords.logicalToX(from) - px / 2, bounds.top, cols * px, rows * ROW);
}; };
const circles = (): Paint => { let of: { key: string; rel: Float32Array } | null = null; return (ctx, a, from, to) => {
  const { coords, scale, bounds } = a, size = (Number((a.data as { size?: number }).size) || 100) / 100, px = coords.pxPerBar(), group = Math.max(1, Math.round(13 / px)), unit = Math.min(9, Math.max(5, px * group * 0.42)) * size, light = isLight(a);
  const bars = a.bars as readonly Ohlcv[], key = `${bars.length}:${bars[0]!.time}:${bars.at(-1)!.time}:${bars[0]!.close}`; if (of?.key !== key) of = { key, rel: relativeVolume(bars) };
  for (const b of bubbles(bars, of.rel, from, to, group)) {
    const r = Math.min(26 * size, unit * b.size ** 0.9), x = coords.timeToX(b.time), y = coords.priceToY(b.price, scale, bounds); if (r < 1.5) continue;
    // Like a pie from the top: the green part is how high in their range these bars closed.
    const top = -Math.PI / 2, cut = top + b.share * Math.PI * 2; ctx.globalAlpha = 0.92; ctx.fillStyle = look.down; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    ctx.fillStyle = look.up; ctx.beginPath(); ctx.moveTo(x, y); ctx.arc(x, y, r, top, cut); ctx.closePath(); ctx.fill(); ctx.globalAlpha = 1; ctx.lineWidth = 1; ctx.strokeStyle = light ? "rgb(255 255 255 / .9)" : "rgb(0 0 0 / .65)"; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.stroke();
  }
}; };

export function registerVolumeMaps() {
  registerRendererLayer(layer("volume-heatmap", "below-data", heat)); registerRendererLayer(layer("volume-bubbles", "above-data", circles));
  for (const [type, title, key, name, defval, min, max, step] of [["volume-heatmap", "Volume heatmap", "half", "Fades by half after, bars", 40, 5, 500, 5], ["volume-bubbles", "Volume bubbles", "size", "Size, percent", 100, 30, 300, 10]] as const)
    registerNativeIndicator({ type, title, paneHint: "price", overlay: true, inputsSchema: () => [{ key, title: name, type: "int", defval, min, max, step }], defaultInputs: () => ({ [key]: defval }),
      create: () => { let ctx: NativeIndicatorContext | null = null, now: Record<string, unknown> = {}; const run = () => { ctx?.emit({}); ctx?.pushData({ ...now }); }; return { start: (c, i) => { ctx = c; now = i; run(); }, onBars: run, onViewport: () => {}, setInputs: (i) => { now = i; run(); }, suspend: () => {}, resume: run, stop: () => { ctx = null; } }; } });
}
