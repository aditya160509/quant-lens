import { type DataProvider, DataUnavailableError } from "@luxalgo/vela";
import type { Bar } from "@/pine/run";
import { about, ask, everyName, getBars, seal } from "./api";
import { make, parse } from "./bricks";

/** Our prices as the chart library asks for them. Its days are "1D", its months "1M"; ours are "D" and "M". */

export const ours = (tf: string) => tf.toUpperCase().replace(/^1(?=[DWM]$)/, "");
export const theirs = (tf: string) => (/^[DWM]$/i.test(tf) ? (tf.toUpperCase() === "W" ? "W" : `1${tf.toUpperCase()}`) : tf.toUpperCase());
export const INTERVALS = ["1", "2", "3", "5", "10", "15", "30", "45", "60", "120", "180", "240", "1D", "2D", "3D", "W", "2W", "1M", "3M", "6M", "12M"];

/** The newest bar of every series the page has asked for, by "NAME|interval". */
export const newest = new Map<string, Bar>();

export class Prices implements DataProvider {
  info() { return { name: "ATLAS" } as never; }
  async listSymbols() { return (await everyName()).map((n) => ({ ticker: n.symbol, description: n.name, type: n.kind })); }
  async getSymbolInfo(symbol: string) {
    const ticker = parse(symbol).name, a = await about(ticker) as Awaited<ReturnType<typeof about>> & { daily_only?: boolean; one_value?: boolean; no_volume?: boolean };
    return { ticker: a.symbol, description: a.name, type: a.kind, currency: a.currency, exchange: a.exchange, timezone: a.zone, session: a.session, ...(a.extended ? { session_extended: a.extended } : {}), mintick: a.tick, pricescale: Math.round(1 / (a.tick ?? 0.01)), sector: a.sector, timeframes: { finest: a.daily_only ? "1D" : "1", default: "1D" }, ohlc: !a.one_value, volume: !a.no_volume };
  }
  async getBars(ticker: string, timeframe: string, range: { from?: number; to?: number; limit?: number; session?: string }): Promise<Bar[]> {
    const session = range.session === "all" ? "extended" : range.session ?? "regular", { name, how, raw } = parse(ticker), adjusted = !raw;
    if (how) { const a = await about(name), all = make(await getBars(name, ours(timeframe), { session, adjusted }), how, a.tick), from = range.from ?? -Infinity, to = range.to ?? Infinity, some = all.filter((b) => b.time >= from && b.time <= to); return range.limit ? some.slice(-range.limit) : some; }
    const got = await getBars(name, ours(timeframe), { session, start: range.from, end: range.to, limit: range.limit, adjusted });
    // Minutes and hours go back about two years, so before a hold-out there may be none.
    if (!got.length && seal.until && !/[DWM]$/i.test(timeframe) && !(range.to! < Date.parse(seal.until))) throw new DataUnavailableError({ reason: "timeframe", symbol: name, timeframe, finest: "1D", default: "1D" });
    const last = got.at(-1), key = `${name}|${timeframe}`; if (last && !(newest.get(key)?.time! > last.time)) newest.set(key, last); return got;
  }
  /** The bar still forming, looked at every fifteen seconds while the page is on screen. */
  subscribe(ticker: string, timeframe: string, onBar: (b: Bar) => void, opts?: { session?: string }) {
    let on = true; const look = async () => { if (!on || document.hidden) return; try { for (const b of await this.getBars(ticker, timeframe, { session: opts?.session, limit: 2 })) if (on) onBar(b); } catch { /* the next look may answer */ } };
    const t = setInterval(look, 15_000); return () => { on = false; clearInterval(t); };
  }
  async getCalendar(symbol: string, range: { from: number; to: number; session?: string }) {
    const ticker = parse(symbol).name, a = await about(ticker); if (a.session === "24x7") return []; const r = await ask<{ windows: [number, number][] }>(`/windows?symbol=${encodeURIComponent(ticker)}&start=${Math.round(range.from)}&end=${Math.round(range.to)}&session=${range.session === "regular" || !range.session ? "regular" : "extended"}`); return r.windows;
  }
}
