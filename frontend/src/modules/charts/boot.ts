import "@luxalgo/vela/workspace";
import { createTheme } from "@luxalgo/vela";
import { registerDrawingAction, registerIcon, registerLegendAction, registerSidePanel, registerWidgetAction, type WidgetContext } from "@luxalgo/vela/plugin";
import { VelaWorkspace } from "@luxalgo/vela/workspace";
import { desk, fitted, packed, useDesk, type Window_ } from "./desk";
import { cv } from "./ink";
import { registerVolumeMaps } from "./volumemaps";
import { ScriptEngine } from "./engine";
import { INTERVALS, Prices } from "./provider";
import { register } from "./scripts";
import { compose, type How, parse } from "./bricks";
import { BRICK, brickWatch, look, registerTypes } from "./types";

/** Everything the chart library must know before the first chart: our buttons, panels, chart types and studies. */

const svg = (d: string) => `<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const ICONS: Record<string, string> = {
  "a-list": svg('<path d="M4 6h10M4 12h10M4 18h7"/><path d="m18 11 1 2.2 2.3.3-1.7 1.6.4 2.4-2-1.2-2 1.2.4-2.4-1.7-1.6 2.3-.3z"/>'), "a-info": svg('<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M8 9h8M8 13h8M8 17h4"/>'), "a-bell": svg('<path d="M6 10a6 6 0 1 1 12 0c0 5 2 6 2 6H4s2-1 2-6M10 20h4"/>'), "a-date": svg('<rect x="4" y="5" width="16" height="15" rx="3"/><path d="M4 10h16M9 3v4M15 3v4"/>'),
  "a-code": svg('<path d="m9 8-4 4 4 4M15 8l4 4-4 4"/>'), "a-save": svg('<path d="M7 4h10a1 1 0 0 1 1 1v15l-6-4-6 4V5a1 1 0 0 1 1-1"/>'), "a-fx": svg('<path d="M4 18c3 0 3-12 6-12s3 9 6 9 2-4 4-4"/>'), "a-back": svg('<path d="M12 6 5 12l7 6zM19 6l-7 6 7 6z"/>'), "a-test": svg('<path d="M4 19V5M4 19h16M8 15l3-4 3 2 4-6"/>'), "a-max": svg('<path d="M9 4H4v5M20 9V4h-5M15 20h5v-5M4 15v5h5"/>'), "a-run": svg('<path d="M4 18l5-6 4 3 7-9"/><circle cx="9" cy="12" r="1.6"/><circle cx="13" cy="15" r="1.6"/>'), "a-note": svg('<path d="M6 4h12v12l-4 4H6zM14 20v-4h4"/>'),
};
let done = false;
const button = (id: string, label: string, icon: string, w: Exclude<Window_, null>, order: number, align: "left" | "right" = "right") => registerWidgetAction({ id, target: "topbar", label, icon, iconOnly: align === "right", align, order, mobile: "menu", run: (ctx: WidgetContext) => { const b = ctx.host.querySelector<HTMLElement>(`[data-action-id="${id}"]`)?.getBoundingClientRect(); const s = desk(); if (s.open === w) s.show(null); else s.show(w, b ? { x: b.left, y: b.bottom + 6 } : null); } });
function once() {
  if (done) return; done = true; for (const [k, v] of Object.entries(ICONS)) registerIcon(k, v); register(); registerTypes(); registerVolumeMaps();
  registerWidgetAction({ id: "indicators", target: "topbar", label: "Indicators", icon: "indicators", align: "left", run: () => desk().show("indicators") });
  button("atlas.layouts", "Layouts", "a-save", "layouts", 5); button("atlas.replay", "Replay", "a-back", "replay", 3);
  registerWidgetAction({ id: "atlas.code", target: "topbar", label: "Code", icon: "a-code", align: "left", order: 40, mobile: "menu", run: () => useDesk.setState((s) => ({ dock: s.dock === "editor" ? null : "editor" })) });
  registerWidgetAction({ id: "atlas.max", target: "topbar", label: "Whole window", icon: "a-max", iconOnly: true, align: "right", order: 9, run: () => desk().build?.max?.() });
  registerDrawingAction({ id: "atlas.alert", icon: "a-bell", label: "Alert", surfaces: ["toolbar", "menu"], when: (d) => Number.isFinite(desk().ws?.chart.drawings.valueAt(d.id, Date.now()) ?? NaN), run: (_c, d) => desk().show("alert", null, { source: "drawing", drawing: d.id, when: "crossing" }) });
  registerWidgetAction({ id: "atlas.price-alert", target: "context:body", label: "Alert at this price", icon: "a-bell", order: 1, run: (c) => desk().show("alert", null, { value: Number(c.pointer?.price?.toPrecision(6)) }) } as never); registerWidgetAction({ id: "atlas.numbers", target: "context:body", label: "Numbers", order: 60, run: () => desk().show("numbers") } as never);
  registerWidgetAction({ id: "atlas.adjusted", target: "context:price-axis", label: "Adjust for dividends, or not", order: 60, run: (c) => { const { name, raw, how } = parse(c.symbol); c.setSymbol(`atlas:${compose(name, !raw, how)}`); } } as never);
  registerLegendAction({ id: "atlas.source", icon: "a-code", tooltip: "Code", when: (i) => !!i.source, run: (_c, i) => useDesk.setState({ dock: "editor", seed: { source: i.source, name: i.title, on: i.id, lang: i.language === "python" ? "python" : undefined } }) });
  for (const [id, title, icon, order, width] of [["run", "Strategy", "a-run", 0, 340], ["list", "Watchlist", "a-list", 1, 320], ["about", "Details", "a-info", 2, 320], ["alerts", "Alerts", "a-bell", 3, 320], ["dates", "Calendar", "a-date", 4, 320]] as const)
    registerSidePanel({ id, title, icon, order, width, resizable: true, minWidth: 240, maxWidth: 640, header: "none", mount: (_ctx, body) => { useDesk.setState((s) => ({ bodies: { ...s.bodies, [id]: body } })); return { destroy: () => useDesk.setState((s) => { const { [id]: _gone, ...rest } = s.bodies; return { bodies: rest }; }) }; } });
}
export const theme = (el: Element, dark: boolean) => createTheme({ base: dark ? "dark" : "light", colors: { background: cv("--island", el), text: cv("--text", el), accent: cv("--accent", el), up: cv("--up", el), down: cv("--down", el) }, tokens: { font: getComputedStyle(el).fontFamily } as never });

/** Where a chart stands: on its own page, or in Build beside the code. */
export type Place = { place: "page" | "build"; keep: string; symbol?: string; /** Studies and layers of its own, which must be known before the chart is made. */ before?: () => void; /** Fetches what storage must hold before the chart is made. */ load?: () => Promise<void>; /** Read and written in place of this browser's own store. */ storage?: Store };
type Store = { get: (k: string) => string | null; set: (k: string, v: string) => void };
const own: Store = { get: (k) => { try { return localStorage.getItem(k); } catch { return null; } }, set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* blocked or full */ } } };
const dressed = (s: Store): Store => ({ get: (k) => { const v = s.get(k); try { return v && JSON.stringify(fitted(JSON.parse(v))); } catch { return null; } }, set: (k, v) => s.set(k, JSON.stringify(packed(JSON.parse(v)))) });
export function open(el: HTMLElement, dark: boolean, at: Place): VelaWorkspace {
  once(); at.before?.(); const build = at.place === "build", up = (look.up = cv("--up", el)), down = (look.down = cv("--down", el));
  const ws = new VelaWorkspace(el, {
    layout: "1", symbol: at.symbol ? `atlas:${at.symbol}` : "AAPL", timeframe: "1D", bars: 5000, live: !build, theme: theme(el, dark), upColor: up, downColor: down, timezone: "exchange", timeframes: INTERVALS, sidebar: { top: [...(build ? ["run"] : []), "list", "about", "alerts", "dates"], bottom: ["objects", "dataWindow"] }, sync: { drawings: true }, drawings: { clearOnSymbolChange: true }, bottombar: !build, storage: dressed(at.storage ?? own), autofocus: true,
    topbar: { left: ["symbol", "compare", "timeframes", "style", "indicators", "atlas.code", "layout", "undo-redo"], right: build ? ["atlas.layouts", "screenshot", "atlas.max"] : ["atlas.replay", "atlas.layouts", "screenshot", "fullscreen"] },
    providers: { atlas: () => new Prices() }, engines: { pine: () => new ScriptEngine(), python: () => new ScriptEngine("python") }, persist: at.keep, animations: { intro: false }, defaultLanguage: "pine",
  } as never);
  // a type built from price changes what the symbol is made of, and leaving it changes that back
  const set = (cell: (typeof ws)["active"], id: string, s: Record<string, unknown>) => { const kind = BRICK[id] as How["kind"] | undefined; cell.chart.renderer.set({ countdown: !kind }); const { name, raw } = parse(cell.symbol), by = (s.by as How["by"]) ?? "atr", next = compose(name, raw, kind ? { kind, by, size: Number(s[by] ?? (by === "atr" ? 14 : by === "price" ? 2 : 1)), back: Number(s.back ?? 3) } : null); if (cell.symbol.replace(/^atlas:/, "") !== next) cell.setSymbol(`atlas:${next}`); };
  brickWatch.ask = (symbol, id, s) => { const cell = ws.cells().find((c) => c.symbol.replace(/^atlas:/, "") === symbol.replace(/^atlas:/, "") && c.priceStyle === id); if (cell) setTimeout(() => set(cell, id, s)); };
  ws.on("cell:priceStyle", ({ id, to }) => { if (!BRICK[to]) setTimeout(() => { const c = ws.cell(id); if (c && !BRICK[c.priceStyle]) set(c, "", {}); }); });
  return ws;
}
