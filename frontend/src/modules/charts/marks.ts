import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { ask, seal } from "./api";
import { parse } from "./bricks";

/** Results, dividends, splits and large releases on the time axis of every chart. The chart's own settings turn each kind on and off. */
const KIND: Record<string, { group: string; letter: string; color: string }> = { results: { group: "results", letter: "E", color: "#2962ff" }, dividend: { group: "dividends", letter: "D", color: "#089981" }, split: { group: "splits", letter: "S", color: "#ff9800" } };
const RELEASE = { group: "releases", letter: "R", color: "#7e57c2" };
type Cell = ReturnType<VelaWorkspace["cells"]>[number];
type Mark = Parameters<Cell["chart"]["marks"]["set"]>[0][number];
const events = new WeakMap<object, Mark[]>(), own = new WeakMap<object, Mark[]>();
const paint = (c: Cell["chart"]) => c.marks.set([...(events.get(c) ?? []), ...(own.get(c) ?? [])]);
/** Marks of a strategy, beside the events. */
export const addMarks = (c: Cell["chart"], marks: Mark[]) => { own.set(c, marks); paint(c); };
export function mark(ws: VelaWorkspace) {
  const on = new Map<string, () => void>();
  const put = async (c: Cell) => { const s = parse(c.symbol).name; try { const r = await ask<{ events: { time: number; kind: string; said: string; when?: string }[] }>(`/events?symbol=${encodeURIComponent(s)}`); if (ws.cell(c.id) !== c || parse(c.symbol).name !== s) return; const last = seal.until ? Date.parse(seal.until) : Infinity; events.set(c.chart, r.events.filter((e) => e.time <= last).map((e, i) => { const k = KIND[e.kind] ?? RELEASE; return { id: `${e.kind}${e.time}${i}`, time: e.time, group: k.group, title: e.said, tooltip: e.said, glyph: { letter: k.letter, color: k.color }, content: { text: [e.said, new Date(e.time).toISOString().slice(0, 10), e.when].filter(Boolean).join("\n") } }; }) as unknown as Mark[]); paint(c.chart); } catch { /* no events for it */ } };
  const add = (c: Cell) => { for (const [id, label, visible] of [["results", "Results", true], ["dividends", "Dividends", true], ["splits", "Splits", true], ["releases", "Large US releases", false]] as const) c.chart.marks.defineGroup({ id, label, visible }); void put(c); on.set(c.id, c.chart.on("market:changed", () => void put(c))); };
  ws.cells().forEach(add); const a = ws.on("cell:created", ({ id }) => { const c = ws.cell(id); if (c) add(c); }), b = ws.on("cell:destroyed", ({ id }) => { on.get(id)?.(); on.delete(id); }); return () => { a(); b(); on.forEach((f) => f()); };
}
