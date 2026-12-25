import type { Run, Plot } from "./run.ts";
import type { Shape } from "./lib/things.ts";
import { nan } from "./lib/kit.ts";

/** What a run drew, in the plain terms the chart takes from any engine. Series are called s0, s1 and so on; the engine gives them their lasting names. */

export type Drawn = Record<string, unknown> & { series: Record<string, unknown>[]; fills: Record<string, unknown>[] };
const LINES: Record<string, string> = { style_solid: "solid", style_dashed: "dashed", style_dotted: "dotted", linestyle_solid: "solid", linestyle_dashed: "dashed", linestyle_dotted: "dotted" };
const KINDS: Record<string, string> = { style_line: "line", style_linebr: "line", style_stepline: "step", style_stepline_diamond: "step", style_steplinebr: "step", style_histogram: "histogram", style_cross: "cross", style_area: "area", style_areabr: "area", style_columns: "columns", style_circles: "circles" };
const BLUE = "#2962ff";
const size = (s: unknown) => (typeof s === "number" ? (s <= 8 ? "tiny" : s <= 10 ? "small" : s <= 14 ? "normal" : s <= 20 ? "large" : "huge") : s && s !== "auto" ? String(s) : "normal");
const some = <T,>(x: T | null | undefined, d: T): T => (nan(x) ? d : (x as T));

export function draw(r: Run): Drawn {
  const overlay = !!(r.said as { overlay?: boolean }).overlay, pane = overlay ? "price" : "own", n = r.n, step = n > 1 ? r.T[n - 1]! - r.T[n - 2]! : r.minutes * 60000, time = (i: number) => (i < 0 ? r.T[0]! + i * step : i < n ? r.T[i]! : r.T[n - 1]! + (i - n + 1) * step);
  const out: Drawn = { series: [], fills: [], backgrounds: [], priceLines: [], lines: [], boxes: [], labels: [], polylines: [], linefills: [], tables: [], barColors: [] }, put = (k: string, x: unknown) => (out[k] as unknown[]).push(x), ids = new Map<string, string>(); let count = 0;
  const shown = (p: Plot) => { const d = (p.o as { display?: number }).display; return d === undefined ? undefined : { pane: !!(d & 1), dataWindow: !!(d & 2), priceScale: !!(d & 4), legend: !!(d & 8) }; };
  const base = (p: Plot) => { const id = `s${count++}`, o = p.o as Record<string, unknown>; ids.set(p.site, id); return { id, title: String(o.title ?? "") || (p.kind === "plot" ? "Plot" : p.kind === "candle" || p.kind === "bar" ? "Bars" : "Shapes"), paneId: o.force_overlay ? "price" : pane, ...(o.force_overlay ? { overlay: true } : {}), ...(shown(p) ? { display: shown(p) } : {}) }; };
  const from = (p: Plot) => { const k = (p.o as { show_last?: number }).show_last; return k ? Math.max(0, n - k) : 0; }, shift = (p: Plot) => Math.trunc((p.o as { offset?: number }).offset ?? 0) || 0;

  for (const p of r.plots.values()) {
    const o = p.o as Record<string, unknown>, off = shift(p), first = from(p);
    if (p.kind === "plot") {
      const kind = KINDS[String(o.style ?? "style_line")] ?? "line", bridges = !/br$/.test(String(o.style ?? "")) && (kind === "line" || kind === "area" || kind === "step"), main = (p.colors.findLast((c) => c) ?? BLUE) as string, points: unknown[] = [];
      for (let i = first; i < n; i++) { const v = p.values[i], c = p.colors[i]; if (nan(v)) { if (!bridges && points.length) points.push({ time: time(i + off), value: null }); continue; } points.push(c === null ? { time: time(i + off), value: null } : { time: time(i + off), value: v, ...(c && c !== main ? { color: c } : {}) }); }
      out.series.push({ ...base(p), kind, points, style: { color: main, width: Math.min(4, Math.max(1, some(o.linewidth as number, 1))), lineStyle: LINES[String(o.linestyle ?? "")] ?? "solid", ...(kind === "histogram" || kind === "columns" || kind === "area" ? { base: some(o.histbase as number, 0) } : {}) } });
      if (o.trackprice && !nan(p.values[n - 1])) put("priceLines", { id: `t${count}`, paneId: pane, price: p.values[n - 1], color: main, lineStyle: "dotted", width: 1 });
    } else if (p.kind === "level") {
      const price = p.values.findLast((v) => !nan(v)), c = (p.colors.findLast((x) => x !== undefined) ?? "#787b86") as string; if (nan(price)) continue; const hidden = (o.display as number | undefined) === 0;
      if (!hidden) put("priceLines", { id: `h${count}`, paneId: pane, price, color: c, lineStyle: LINES[String(o.linestyle ?? "style_dashed")] ?? "dashed", width: some(o.linewidth as number, 1) });
      const b = base(p); out.series.push({ ...b, title: String(o.title ?? "Level"), kind: "line", visible: false, display: { pane: false, priceScale: false, legend: false, dataWindow: false }, points: Array.from({ length: n }, (_, i) => ({ time: r.T[i], value: price })), style: { color: c, width: 1, lineStyle: "solid" } });
    } else if (p.kind === "candle" || p.kind === "bar") {
      const m = p.more!, bars: unknown[] = [], colors: unknown[] = []; for (let i = first; i < n; i++) { if ([m.o![i], m.h![i], m.l![i], m.c![i]].some(nan)) continue; const O = m.o![i] as number, C = m.c![i] as number; bars.push({ time: r.T[i], open: O, high: Math.max(O, C, m.h![i] as number), low: Math.min(O, C, m.l![i] as number), close: C }); colors.push({ color: p.colors[i] ?? BLUE, wickColor: m.w![i] ?? p.colors[i] ?? BLUE, borderColor: m.b![i] ?? p.colors[i] ?? BLUE }); }
      out.series.push({ ...base(p), kind: p.kind, bars, barColors: colors });
    } else if (p.kind === "bg") { // neighbours of one colour are one stretch
      for (let i = first; i < n; i++) { const c = p.colors[i]; if (!c) continue; let j = i; while (j + 1 < n && p.colors[j + 1] === c) j++; put("backgrounds", { id: `b${count}_${i}`, paneId: o.force_overlay ? "price" : pane, from: time(i + off), to: time(j + 1 + off), color: c, ...(o.force_overlay ? { overlay: true } : {}) }); i = j; }
    } else if (p.kind === "tint") { for (let i = first; i < n; i++) if (p.colors[i]) put("barColors", { time: time(i + off), color: p.colors[i] }); }
    else { // shapes, characters and arrows are labels that stay with their bar
      const where = String(o.location ?? "abovebar"), arrow = p.kind === "arrow", most = arrow ? Math.max(...p.values.map((v) => (nan(v) ? 0 : Math.abs(v)))) : 0; let left = 3000;
      for (let i = n - 1; i >= first && left; i--) {
        const v = p.values[i]!, c = p.colors[i]; if (nan(v) || (!v && where !== "absolute") || c === null) continue; left--; const up = v > 0, color = arrow ? String((up ? o.colorup : o.colordown) ?? (up ? "#4caf50" : "#f23645")) : c ?? BLUE, words = p.kind === "char" ? String(o.char ?? "★") : "", t = String(p.more?.t![i] ?? o.text ?? ""), style = String(o.style ?? (p.kind === "shape" ? "xcross" : ""));
        const label = { id: `m${p.order}_${i}`, paneId: pane, xloc: "bar_index", x: i + off, y: where === "absolute" ? v : 0, yloc: arrow ? (up ? "belowbar" : "abovebar") : where === "absolute" ? "price" : where, size: arrow ? (Math.abs(v) > most * 0.66 ? "normal" : Math.abs(v) > most * 0.33 ? "small" : "tiny") : size(o.size ?? "auto") === "normal" && !o.size ? "small" : size(o.size), textAlign: "center", fontFamily: "default", ...(o.force_overlay ? { overlay: true } : {}) };
        const text = [words, t].filter(Boolean).join("\n");
        if (arrow) put("labels", { ...label, style: up ? "arrowup" : "arrowdown", color });
        else if (p.kind === "char") put("labels", { ...label, style: "none", noFill: true, text, color, textColor: String(p.more?.k![i] ?? color) });
        else if (style === "labelup" || style === "labeldown") put("labels", { ...label, style: style === "labelup" ? "label_up" : "label_down", color, text, textColor: String(p.more?.k![i] ?? "#ffffff") });
        else { put("labels", { ...label, style, color }); if (t) put("labels", { ...label, id: `${label.id}t`, style: label.yloc === "belowbar" || label.yloc === "bottom" ? "label_up" : "label_down", noFill: true, text: `${label.yloc === "belowbar" ? "\n" : ""}${t}${label.yloc === "abovebar" ? "\n" : ""}`, color, textColor: String(p.more?.k![i] ?? color) }); }
      }
    }
  }
  for (const f of r.fills.values()) {
    const a = ids.get(f.a), b = ids.get(f.b); if (!a || !b) continue; const id = `f${count++}`, one = f.colors.findLast((c) => c) ?? null, same = f.colors.every((c) => c === one || c === undefined);
    out.fills.push({ id, paneId: pane, fromSeriesId: a, toSeriesId: b, ...(f.fades ? { gradient: Array.from({ length: n }, (_, i) => { const g = f.fades![i]; return g ? { topValue: Math.max(g.top, g.bottom), bottomValue: Math.min(g.top, g.bottom), topColor: g.top >= g.bottom ? g.up : g.down, bottomColor: g.top >= g.bottom ? g.down : g.up } : null; }) } : same && one ? { color: one } : { colors: Array.from({ length: n }, (_, i) => f.colors[i] ?? null) }) });
  }

  // --- drawings ---
  const place = (s: Shape) => ({ id: `${s.$k}${s.id}`, paneId: s.force_overlay ? "price" : pane, ...(s.force_overlay ? { overlay: true } : {}) }), dash = (s: unknown) => LINES[String(s)] ?? "solid", fine = (...x: unknown[]) => x.every((v) => !nan(v));
  const line = (s: Shape) => ({ ...place(s), xloc: s.xloc, x1: s.x1, y1: s.y1, x2: s.x2, y2: s.y2, extend: s.extend, color: s.color ?? undefined, invisible: !s.color, width: some(s.width as number, 1), style: dash(s.style), arrowLeft: /arrow_(left|both)/.test(String(s.style)), arrowRight: /arrow_(right|both)/.test(String(s.style)) });
  for (const s of r.shapes.line!) if (fine(s.x1, s.y1, s.x2, s.y2)) put("lines", line(s));
  for (const s of r.shapes.linefill!) { const a = s.line1 as Shape, b = s.line2 as Shape; if (s.color && fine(a.x1, a.y1, a.x2, a.y2, b.x1, b.y1, b.x2, b.y2)) put("linefills", { ...place(s), line1: line(a), line2: line(b), color: s.color }); }
  for (const s of r.shapes.box!) if (fine(s.left, s.top, s.right, s.bottom)) { const f = Number(s.text_formatting ?? 0); put("boxes", { ...place(s), xloc: s.xloc, left: s.left, top: s.top, right: s.right, bottom: s.bottom, extend: s.extend, bgColor: s.bgcolor ?? undefined, borderColor: s.border_color ?? undefined, borderWidth: some(s.border_width as number, 1), borderStyle: dash(s.border_style), text: s.text || undefined, textColor: s.text_color ?? undefined, textSize: s.text_size === "auto" ? "auto" : size(s.text_size), hAlign: s.text_halign, vAlign: s.text_valign, wrap: s.text_wrap === "wrap_auto", fontFamily: s.text_font_family === "monospace" ? "monospace" : "default", bold: !!(f & 1), italic: !!(f & 2) }); }
  for (const s of r.shapes.label!) if (!nan(s.x) && (s.yloc !== "price" || !nan(s.y))) { const f = Number(s.text_formatting ?? 0); put("labels", { ...place(s), xloc: s.xloc, x: s.x, y: nan(s.y) ? 0 : s.y, yloc: s.yloc, text: s.text ? String(s.text) : undefined, style: String(s.style).replace("style_", ""), color: s.color ?? undefined, noFill: !s.color, textColor: s.textcolor ?? undefined, size: size(s.size), textAlign: s.textalign, tooltip: s.tooltip || undefined, fontFamily: s.text_font_family === "monospace" ? "monospace" : "default", bold: !!(f & 1), italic: !!(f & 2) }); }
  for (const s of r.shapes.polyline!) { const pts = (s.points as { time: number; index: number; price: number }[]).filter((q) => !nan(q.price) && !nan(s.xloc === "bar_time" ? q.time : q.index)); if (pts.length > 1) put("polylines", { ...place(s), points: pts.map((q) => ({ xloc: s.xloc, x: s.xloc === "bar_time" ? q.time : q.index, price: q.price })), curved: !!s.curved, closed: !!s.closed, lineColor: s.line_color ?? undefined, fillColor: s.fill_color ?? undefined, lineWidth: some(s.line_width as number, 1), lineStyle: dash(s.line_style), arrowLeft: false, arrowRight: false }); }
  for (const s of r.shapes.table!) { // one table in each corner: a later one takes the place of an earlier
    const cells = s.cells as Map<string, Record<string, unknown>>, cols = s.columns as number, rows = s.rows as number; if (!cells.size) continue;
    put("tables", { ...place(s), position: s.position, columns: cols, rows, bgColor: s.bgcolor ?? undefined, frameColor: s.frame_color ?? undefined, frameWidth: some(s.frame_width as number, 0), borderColor: s.border_color ?? undefined, borderWidth: some(s.border_width as number, 0), merges: (s.merges as number[][]).map(([a, b, c, d]) => ({ startCol: a, startRow: b, endCol: c, endRow: d })),
      cells: Array.from({ length: rows }, (_, y) => Array.from({ length: cols }, (_, x) => { const c = cells.get(`${x},${y}`); if (!c) return null; const f = Number(c.text_formatting ?? 0), under = (s.merges as number[][]).some(([a, b, q, d]) => x >= a! && x <= q! && y >= b! && y <= d! && (x !== a || y !== b)); return { text: String(c.text ?? ""), textColor: c.text_color ?? undefined, bgColor: c.bgcolor ?? undefined, hAlign: c.text_halign ?? "center", vAlign: c.text_valign ?? "center", textSize: typeof c.text_size === "number" ? c.text_size : size(c.text_size), fontFamily: c.text_font_family === "monospace" ? "monospace" : "default", tooltip: c.tooltip || undefined, bold: !!(f & 1), italic: !!(f & 2), width: c.width || undefined, height: c.height || undefined, merged: under }; })) });
  }
  if (r.broker) out.trades = r.broker.marks.map((m, i) => ({ time: m.time, price: m.price, side: m.side > 0 ? "buy" : "sell", kind: m.entry ? "entry" : "exit", label: m.said, qty: m.qty, tradeId: String(i) }));
  return out;
}
