import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { studio } from "@/modules/studio/api";
import { kept } from "./api";
import { parse } from "./bricks";

/** What the reader draws belongs to the symbol: the same lines on every chart of it, on the Chart page and in Build, and on another computer. */

type Doc = { drawings?: unknown[] } & Record<string, unknown>;
type Cell = ReturnType<VelaWorkspace["cells"]>[number];
const KEY = "atlas:drawn:", wait = new Map<string, ReturnType<typeof setTimeout>>();
const nameOf = (symbol: string) => parse(symbol).name.toUpperCase();
const read = (name: string): { at: number; doc: Doc } | null => { try { return JSON.parse(localStorage.getItem(KEY + name) ?? "null"); } catch { return null; } };
const write = (name: string, doc: Doc, at = Date.now()) => { try { localStorage.setItem(KEY + name, JSON.stringify({ at, doc })); } catch { /* blocked or full */ } };
const idOf = (name: string) => `drawn-${[...name].map((c) => (/[A-Z0-9]/.test(c) ? c : `_${c.charCodeAt(0).toString(16)}`)).join("")}`;
const save = (name: string, doc: Doc) => { write(name, doc); clearTimeout(wait.get(name)); wait.set(name, setTimeout(() => void kept.save("drawing", idOf(name), name, { at: Date.now(), doc }).catch(() => undefined), 1200)); };

let pulled: Promise<void> | null = null;
/** The server's copies, where they are newer, and once the drawings Build used to keep for each strategy. */
const pull = () => (pulled ??= (async () => {
  const far = await kept.list<{ at: number; doc: Doc }>("drawing").catch(() => []); for (const k of far) if ((read(k.name)?.at ?? 0) < k.doc.at) write(k.name, k.doc.doc, k.doc.at);
  if (localStorage.getItem("atlas:drawn-moved")) return;
  const old = { ...(await studio<{ value: Record<string, string> | null }>("GET", "/build/prefs/chart").then((r) => r.value ?? {}, () => ({}))) } as Record<string, string>, by = new Map<string, Doc>();
  for (const [k, v] of Object.entries(old)) { const m = /^studio:drawings:[^:]+:(.+)$/.exec(k); if (!m) continue; try { const d = JSON.parse(v) as Doc, had = by.get(m[1]!); by.set(m[1]!, had ? { ...had, drawings: [...(had.drawings ?? []), ...(d.drawings ?? [])] } : d); } catch { /* not a drawing */ } }
  for (const [name, d] of by) if (d.drawings?.length && !read(name)?.doc.drawings?.length) save(name, d); localStorage.setItem("atlas:drawn-moved", "1");
})().catch(() => undefined));

export function follow(ws: VelaWorkspace) {
  const on = new Map<string, () => void>(); let quiet = false;
  /** Puts back what was drawn on the symbol; a chart that arrives with drawings of its own keeps them when there is nothing to put back. */
  const put = (c: Cell) => { const name = nameOf(c.symbol), had = read(name), d = c.chart.drawings; if (had) { quiet = true; d.fromJSON(had.doc as never); quiet = false; } else if ((d.toJSON() as unknown as Doc).drawings?.length) save(name, d.toJSON() as unknown as Doc); };
  const add = (c: Cell) => {
    c.chart.drawings.setClearOnSymbolChange(true); put(c); const keep = () => { const n = nameOf(c.symbol); if (!quiet && (read(n) || (c.chart.drawings.toJSON() as unknown as Doc).drawings?.length)) save(n, c.chart.drawings.toJSON() as unknown as Doc); }; let was = nameOf(c.symbol);
    const offs = [...(["drawing:created", "drawing:edited", "drawing:removed", "drawing:history"] as const).map((e) => c.chart.on(e, keep)), c.chart.on("market:changed", () => { const now = nameOf(c.symbol); if (now !== was) { was = now; put(c); } })]; on.set(c.id, () => offs.forEach((f) => f()));
  };
  ws.cells().forEach(add); let live = true; void pull().then(() => { if (live) ws.cells().forEach(put); });
  const a = ws.on("cell:created", ({ id }) => { const c = ws.cell(id); if (c) add(c); }), b = ws.on("cell:destroyed", ({ id }) => { on.get(id)?.(); on.delete(id); });
  return () => { live = false; a(); b(); on.forEach((f) => f()); };
}
