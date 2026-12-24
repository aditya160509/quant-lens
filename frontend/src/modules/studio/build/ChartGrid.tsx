"use client";

import type { DataProvider } from "@luxalgo/vela";
import type { VelaWorkspace } from "@luxalgo/vela/workspace";
import { useEffect, useRef, useState } from "react";
import { studio } from "../api";
import { boot, cv } from "../chart/vela";
import { load, store, TOOL_GROUPS, type Tf } from "../chart/view";

type Bar = { time: string; open: number; high: number; low: number; close: number; volume: number };
type State = ReturnType<VelaWorkspace["getState"]>;
const VELA: Record<Tf, string> = { "1d": "1D", "1w": "1W", "1mo": "1M" };
/** Studio's own bars as a Vela data source: any symbol, daily, weekly or monthly, never past the hold-out date. */
const source = (until?: string) => ({
  info: () => ({ name: "Studio", supportedTimeframes: Object.values(VELA) }),
  listSymbols: async () => (await studio<{ symbols: { symbol: string }[] }>("GET", "/data/symbols?limit=200")).symbols.map((s) => ({ ticker: s.symbol })),
  getSymbolInfo: async (ticker: string) => ({ ticker, timeframes: { finest: "1D", list: Object.values(VELA) } }),
  getBars: async (ticker: string, timeframe: string, range: { from?: number; to?: number; limit?: number }) => {
    const tf = /W/i.test(timeframe) ? "1w" : /M/.test(timeframe) ? "1mo" : "1d";
    const { bars } = await studio<{ bars: Record<string, Bar[]> }>("GET", `/bars?symbols=${encodeURIComponent(ticker)}&tf=${tf}`);
    const out = (bars[ticker.toUpperCase()] ?? []).filter((b) => !until || b.time <= until).map((b) => ({ ...b, time: Date.parse(b.time) })).filter((b) => (!range.from || b.time >= range.from) && (!range.to || b.time <= range.to));
    return range.limit ? out.slice(-range.limit) : out;
  },
}) as unknown as DataProvider;

/** Up to 16 charts on Vela's workspace: its layout menu, linked symbol, interval, crosshair, time and drawings, and one replay for all. Kept per strategy. */
export function ChartGrid({ symbols, tf, until, saveKey, light }: { symbols: string[]; tf: Tf; until?: string; saveKey: string; light: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const [failed, setFailed] = useState<string | null>(null);
  useEffect(() => {
    const el = box.current; if (!el) return;
    // `dead` is this run's token: a late import from an earlier run never mounts.
    let dead = false, ws: VelaWorkspace | null = null;
    const key = `studio:chart:grid:${saveKey}`;
    setFailed(null);
    void Promise.all([boot(), import("@luxalgo/vela/workspace")]).then(([{ createTheme }, { VelaWorkspace: Workspace }]) => {
      if (dead) return;
      const cells = symbols.length > 1 ? symbols : [...new Set([symbols[0]!, "SPY", "QQQ", "IWM", "TLT"])].slice(0, 4);
      ws = new Workspace(el, {
        layout: cells.length > 4 ? "8" : cells.length > 2 ? "4" : "2v", timeframe: VELA[tf], bars: 6000, timeframes: Object.values(VELA), bottombar: false, statusline: true, watermark: false,
        theme: createTheme({ base: light ? "light" : "dark", colors: { background: cv("--island", el), accent: cv("--accent", el) } } as Parameters<typeof createTheme>[0]), upColor: cv("--up", el), downColor: cv("--down", el), animations: { intro: false }, volume: false, drawings: { groups: TOOL_GROUPS },
        cells: Object.fromEntries(cells.slice(0, 16).map((s, i) => [`c${i}`, { symbol: s, timeframe: VELA[tf] }])), symbol: cells[0]!,
        providers: { studio: () => source(until) }, sync: { crosshair: true, viewport: true }, topbar: { left: ["symbol", "timeframes", "style", "layout", "undo-redo"], right: ["panels"] },
      });
      const saved = load<State | null>(key, null); if (saved) ws.applyState(saved);
      // Colours stay with the theme, so each chart's own look is left out of what is saved.
      ws.on("state:changed", () => { if (!ws) return; const s = ws.getState(); store(key, { ...s, charts: s.charts.map(({ rendererConfig: _look, ...c }) => c) }); });
    }).catch((e: Error) => { if (!dead) setFailed(e.message); });
    return () => { dead = true; ws?.destroy(); ws = null; };
  }, [saveKey, light, until]); // eslint-disable-line react-hooks/exhaustive-deps
  return <div className="ch-grid" ref={box}>{failed ? <p className="ch-none">The charts could not load: {failed}</p> : null}</div>;
}
