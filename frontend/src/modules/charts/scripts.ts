import type { InputValue } from "@luxalgo/vela";
import { registerStatePersistence, registerWidgetAttachment, type WidgetContext } from "@luxalgo/vela/plugin";
import { kept } from "./api";
import { desk } from "./desk";
import { EVERYTHING, type Item } from "./library";

/** Putting studies and scripts on the active chart, and bringing them back with a saved layout. */

let ctx: WidgetContext | null = null;
export const widget = () => ctx;
export const titleOf = (source: string) => /\b(?:indicator|strategy|library|study)\s*\(\s*(?:title\s*=\s*)?(["'])(.*?)\1/.exec(source)?.[2] ?? "Untitled";
type Saved = { id: string; name: string; script: string; lib?: string; hidden?: boolean; inputs?: Record<string, InputValue>; props?: Record<string, InputValue> };
/** A script from our own list is saved by its name alone, so a later repair to it reaches every layout. */
const listed = new Map(EVERYTHING.map((x) => [x.source, x.name])), byName = new Map(EVERYTHING.map((x) => [x.name, x]));
const changed = (now: Record<string, InputValue>, schema: readonly { key: string; defval: InputValue }[]) => { const d = Object.fromEntries(Object.entries(now).filter(([k, v]) => schema.some((s) => s.key === k && s.defval !== v))); return Object.keys(d).length ? d : undefined; };

export function register() {
  registerWidgetAttachment({ id: "atlas.context", mount: (c) => { ctx = c; return () => { ctx = null; }; } });
  registerStatePersistence({
    key: "atlas.scripts", scope: "cell",
    serialize: (c) => { const list = (c as { chart: WidgetContext["chart"] }).chart.indicators().filter((h) => h.source && h.language === "pine").map((h): Saved => { const lib = listed.get(h.source!); return { id: h.id, name: h.title, script: lib ? "" : h.source!, ...(lib ? { lib } : {}), ...(h.visible ? {} : { hidden: true }), inputs: changed(h.inputValues(), h.inputs), props: changed(h.propValues(), h.props) }; }); return list.length ? list : undefined; },
    restore: (payload, c) => { if (!Array.isArray(payload)) return; for (const s of payload as Saved[]) { const script = s.lib ? byName.get(s.lib)?.source : s.script; if (typeof script === "string" && script) (c as unknown as WidgetContext).addIndicator({ name: String(s.name), script, id: s.id, language: "pine", inputs: s.inputs, props: s.props, hidden: s.hidden } as never); } },
  });
}
export const addScript = (source: string, name = titleOf(source), id?: string) => { ctx?.addIndicator({ name, script: source, language: "pine", ...(id ? { id } : {}) }); return id; };
export const addItem = (x: Item) => addScript(x.source, x.name);
export const addNative = (type: string, inputs?: Record<string, InputValue>) => ctx?.addNativeIndicator(type, inputs ? { inputs } : undefined);
export const compare = (symbol: string) => ctx?.addNativeIndicator("compare", { inputs: { symbol } });
/** The studies on the active chart, ours and the library's. */
export const onChart = () => desk().ws?.chart?.indicators() ?? [];

export type Mine = { source: string; title: string; type: string; lines: number };
export const mine = { list: () => kept.list<Mine>("script"), save: (name: string, source: string, id?: string, note = "") => { const doc: Mine = { source, title: titleOf(source), type: /^\s*strategy\s*\(/m.test(source) ? "strategy" : /^\s*library\s*\(/m.test(source) ? "library" : "indicator", lines: source.split("\n").length }; return id ? kept.save("script", id, name, doc, note) : kept.make("script", name, doc, note); } };
