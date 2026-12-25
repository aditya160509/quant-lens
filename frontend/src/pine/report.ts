import type { Run } from "./run.ts";
import type { Trade } from "./strategy.ts";

/** A strategy's results in the terms its reader knows: everything together, and long and short apart. */

export type Side = { net: number; netShare: number; gross: number; lost: number; factor: number | null; fees: number; trades: number; won: number; lostTrades: number; share: number | null; average: number | null; averageShare: number | null; averageWin: number | null; averageLoss: number | null; payoff: number | null; bestTrade: number | null; worstTrade: number | null; bars: number | null; winBars: number | null; lossBars: number | null; rowWins: number; rowLosses: number };
export type Report = {
  capital: number; currency: string; from: number; to: number; all: Side; long: Side; short: Side; open: number; openTrades: number; drawdown: number; drawdownShare: number; drawdownBars: number; runup: number; hold: number; holdShare: number; year: number | null; sharpe: number | null; sortino: number | null; mostHeld: number; marginCalls: number; invested: number;
  equity: { time: number[]; value: number[]; hold: number[]; fall: number[] }; trades: (Trade & { n: number; open?: boolean })[]; months: { year: number; month: number; share: number }[];
};
const mean = (a: number[]) => (a.length ? a.reduce((p, x) => p + x, 0) / a.length : null);
function side(t: Trade[], capital: number): Side {
  const p = t.map((x) => x.profit!), w = t.filter((x) => x.profit! > 0), l = t.filter((x) => x.profit! < 0), sum = (a: Trade[]) => a.reduce((q, x) => q + x.profit!, 0), gross = sum(w), lost = -sum(l), net = gross - lost, held = (a: Trade[]) => mean(a.map((x) => x.exitBar! - x.bar)); let a = 0, b = 0, rowWins = 0, rowLosses = 0;
  for (const x of p) { if (x > 0) { a++; b = 0; } else if (x < 0) { b++; a = 0; } else a = b = 0; rowWins = Math.max(rowWins, a); rowLosses = Math.max(rowLosses, b); }
  const win = mean(w.map((x) => x.profit!)), loss = mean(l.map((x) => -x.profit!));
  return { net, netShare: net / capital, gross, lost, factor: lost ? gross / lost : null, fees: t.reduce((q, x) => q + x.fee, 0), trades: t.length, won: w.length, lostTrades: l.length, share: t.length ? w.length / t.length : null, average: mean(p), averageShare: mean(t.map((x) => x.profit! / (x.price * x.qty))), averageWin: win, averageLoss: loss, payoff: win && loss ? win / loss : null, bestTrade: p.length ? p.reduce((q, x) => Math.max(q, x)) : null, worstTrade: p.length ? p.reduce((q, x) => Math.min(q, x)) : null, bars: held(t), winBars: held(w), lossBars: held(l), rowWins, rowLosses };
}
export function report(r: Run): Report | null {
  const b = r.broker; if (!b) return null; const cap = b.rules.capital, T = b.closed, eq = b.equity, n = eq.length, off = r.done - n, time: number[] = [], value: number[] = [], hold: number[] = [], fall: number[] = [];
  const first = T[0] ?? b.open[0], start = Math.max(0, Math.min((first?.bar ?? 0) - off, n - 1)), base = r.C[off + start]!; let peak = cap, deep = 0, since = 0, longest = 0;
  for (let i = 0; i < n; i++) { const v = eq[i]!, h = i < start ? cap : cap * (r.C[off + i]! / base); if (v >= peak) { peak = v; since = 0; } else { since++; longest = Math.max(longest, since); } deep = Math.min(deep, v / peak - 1); time.push(r.T[off + i]!); value.push(v); hold.push(h); fall.push(v / peak - 1); }
  // Sharpe and Sortino from months, as the tester people compare with does; from days when there are under four months
  const months: { year: number; month: number; share: number }[] = []; let last = cap; for (let i = 0; i < n; i++) { const d = new Date(time[i]!), e = i + 1 < n ? new Date(time[i + 1]!) : null; if (!e || e.getUTCMonth() !== d.getUTCMonth() || e.getUTCFullYear() !== d.getUTCFullYear()) { months.push({ year: d.getUTCFullYear(), month: d.getUTCMonth(), share: value[i]! / last - 1 }); last = value[i]!; } }
  const monthly = months.length >= 4, rets = monthly ? months.map((m) => m.share) : value.map((v, i) => v / (i ? value[i - 1]! : cap) - 1), free = b.rules.risk / 100 / (monthly ? 12 : 252), m = mean(rets), sd = m === null ? 0 : Math.sqrt(rets.reduce((p, x) => p + (x - m) ** 2, 0) / rets.length), dd = Math.sqrt(rets.reduce((p, x) => p + Math.min(0, x - free) ** 2, 0) / Math.max(1, rets.length));
  const years = n > 1 ? (time[n - 1]! - time[start]!) / 31557600000 : 0, worth = value[n - 1] ?? cap, open = b.open.map((t) => ({ ...t, open: true, exitPrice: b.price, profit: t.side * (b.price - t.price) * t.qty - t.fee }));
  return { capital: cap, currency: String(r.sym.currency), from: time[0] ?? 0, to: time[n - 1] ?? 0, all: side(T, cap), long: side(T.filter((t) => t.side > 0), cap), short: side(T.filter((t) => t.side < 0), cap), open: b.profit(), openTrades: b.open.length, drawdown: b.drawdown, drawdownShare: -deep, drawdownBars: longest, runup: b.runup, hold: (hold[n - 1] ?? cap) - cap, holdShare: (hold[n - 1] ?? cap) / cap - 1, year: years > 0.05 && worth > 0 ? (worth / cap) ** (1 / years) - 1 : null, sharpe: sd && m !== null ? (m - free) / sd : null, sortino: dd && m !== null ? (m - free) / dd : null, mostHeld: b.most, marginCalls: b.calls, invested: T.reduce((p, t) => p + t.exitBar! - t.bar, 0) / Math.max(1, n), equity: { time, value, hold, fall }, trades: [...T, ...open].map((t, i) => ({ ...t, n: i + 1 })), months };
}
