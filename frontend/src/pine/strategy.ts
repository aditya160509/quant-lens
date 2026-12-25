import { nan } from "./lib/kit.ts";

/** Fills a strategy's orders on bars, by the rules TradingView publishes for its own tester. Orders made at a bar's close wait for the next bar. Within a bar price goes to
 *  the nearer of its high and low first, then to the other, then to the close. */

export type Rules = { capital: number; pyramiding: number; sizing: string; size: number; slippage: number; commission: string; fee: number; atClose: boolean; any: boolean; marginLong: number; marginShort: number; tick: number; step: number; risk: number; verify: number };
export type Trade = { id: string; side: 1 | -1; qty: number; bar: number; time: number; price: number; fee: number; best: number; worst: number; said: string; exit?: string; exitBar?: number; exitTime?: number; exitPrice?: number; exitSaid?: string; profit?: number };
type Order = { id: string; kind: "entry" | "order" | "exit" | "close"; side: 1 | -1; qty: number; limit: number; stop: number; from: string; oca: string; ocaType: string; said: string; made: number;
  profit: number; loss: number; share: number; trailPrice: number; trailPoints: number; trailOffset: number; trail?: number; armed?: boolean; notes?: [string, string, string]; done?: Set<Trade>; all?: boolean };
const NONE = { limit: NaN, stop: NaN, from: "", oca: "", ocaType: "none", said: "", profit: NaN, loss: NaN, share: 100, trailPrice: NaN, trailPoints: NaN, trailOffset: NaN };

export class Broker {
  open: Trade[] = []; closed: Trade[] = []; orders: Order[] = []; equity: number[] = []; peak: number; low: number; drawdown = 0; runup = 0; fees = 0; wins = 0; losses = 0; even = 0; gross = 0; lost = 0; net = 0; calls = 0; most = 0; halted = false;
  marks: { bar: number; time: number; price: number; qty: number; side: 1 | -1; entry: boolean; said: string }[] = [];
  limits = { only: 0, position: Infinity, day: Infinity, drawdown: Infinity, drawdownShare: false, intraday: Infinity, intradayShare: false, lossDays: Infinity }; private day = NaN; private filled = 0; private dayStart = 0; private lossRow = 0; private stopDay = false;
  bar = 0; time = 0; price = 0; rules: Rules;
  constructor(rules: Rules) { this.rules = rules; this.peak = rules.capital; this.low = rules.capital; }

  get size() { return this.open.reduce((p, t) => p + t.side * t.qty, 0); }
  get average() { const q = this.open.reduce((p, t) => p + t.qty, 0); return q ? this.open.reduce((p, t) => p + t.price * t.qty, 0) / q : NaN; }
  profit(price = this.price) { return this.open.reduce((p, t) => p + t.side * (price - t.price) * t.qty - t.fee, 0); }
  worth(price = this.price) { return this.rules.capital + this.net + this.profit(price); }
  private round = (q: number) => Math.floor(q / this.rules.step + 1e-9) * this.rules.step;
  /** How many to trade when the script does not say. */
  amount(price: number): number { const { sizing, size } = this.rules; return this.round(sizing === "cash" ? size / price : sizing === "percent_of_equity" ? (this.worth(price) * size) / 100 / price / (1 + (this.rules.commission === "percent" ? this.rules.fee / 100 : 0)) : size); }

  entry(id: string, side: 1 | -1, o: Partial<Order>, kind: "entry" | "order") {
    if (this.halted || (kind === "entry" && this.limits.only && this.limits.only !== side)) { if (!this.halted && kind === "entry" && this.size * side < 0) this.close("", {}, true); return; }
    const waits = !nan(o.stop) ? o.stop! : !nan(o.limit) ? o.limit! : this.price; // a waiting order is sized at its own price
    const old = this.orders.findIndex((x) => x.id === id && x.kind === kind), next: Order = { ...NONE, ...clean(o), id, kind, side, qty: nan(o.qty) ? this.amount(waits) : o.qty!, made: this.bar };
    if (old >= 0) this.orders[old] = next; else this.orders.push(next);
  }
  exit(id: string, o: Partial<Order>) {
    const next: Order = { ...NONE, ...clean(o), id, kind: "exit", side: 1, qty: nan(o.qty) ? NaN : o.qty!, made: this.bar };
    if ([next.limit, next.stop, next.profit, next.loss, next.trailPrice, next.trailPoints].every(nan)) return;
    const old = this.orders.find((x) => x.id === id && x.kind === "exit" && x.from === next.from);
    if (old) Object.assign(old, next, { trail: old.trail, armed: old.armed, done: old.done }); else this.orders.push(next);
  }
  close(from: string, o: Partial<Order>, all = false, now = false) {
    if (!this.open.some((t) => all || t.id === from)) return;
    const next: Order = { ...NONE, ...clean(o), id: all ? "Close position order" : `Close entry(s) order ${from}`, kind: "close", side: 1, from, qty: nan(o.qty) ? NaN : o.qty!, made: this.bar, all };
    next.said ||= all ? "Close all" : `Close ${from}`;
    if (now) this.leave(next, this.slipped(this.price, -Math.sign(this.size))); else this.orders = [...this.orders.filter((x) => !(x.kind === "close" && x.id === next.id)), next];
  }
  cancel(id?: string) { this.orders = id === undefined ? [] : this.orders.filter((x) => x.id !== id); }

  private slipped = (price: number, dir: number) => price + dir * this.rules.slippage * this.rules.tick;
  private cost(price: number, qty: number) { const { commission, fee } = this.rules; return commission === "percent" ? (price * qty * fee) / 100 : commission === "cash_per_contract" ? qty * fee : fee; }
  private oca(o: Order, qty: number) { if (!o.oca || o.ocaType === "none") return; for (const x of [...this.orders]) if (x !== o && x.oca === o.oca) { if (o.ocaType === "cancel") this.orders = this.orders.filter((y) => y !== x); else { x.qty -= qty; if (x.qty <= 0) this.orders = this.orders.filter((y) => y !== x); } } }

  /** Takes a position on, turning the other way round first when it is held against. */
  private enter(o: Order, price: number) {
    this.orders = this.orders.filter((x) => x !== o); const held = this.size, against = held * o.side < 0; let qty = this.round(o.qty);
    if (!(qty > 0)) return;
    if (o.kind === "entry" && !against && this.open.length >= Math.max(1, this.rules.pyramiding)) return;
    const grows = o.kind === "entry" || !against || qty > Math.abs(held); if (grows && !this.affords(o.side, o.kind === "order" && against ? qty - Math.abs(held) : qty, price)) return;
    if (++this.filled > this.limits.day) { this.stopDay = true; return; }
    const paid = qty; if (o.kind === "order" && against) { const off = Math.min(qty, Math.abs(held)); this.settle(this.open.slice(), off, price, o.id, o.said); qty -= off; } else if (against) this.settle(this.open.slice(), Math.abs(held), price, o.id, o.said);
    if (qty > 1e-12 && Math.abs(this.size) + qty <= this.limits.position + 1e-9) {
this.open.push({ id: o.id, side: o.side, qty, bar: this.bar, time: this.time, price, fee: this.cost(price, qty), best: 0, worst: 0, said: o.said }); this.marks.push({ bar: this.bar, time: this.time, price, qty, side: o.side, entry: true, said: o.said || o.id });
      this.most = Math.max(this.most, Math.abs(this.size));
    }
    this.oca(o, paid);
  }
  /** Gives up so many of some trades, the oldest first. */
  private settle(list: Trade[], qty: number, price: number, id: string, said: string) {
    let left = qty; const side = Math.sign(this.size) as 1 | -1; let gone = 0;
    for (const t of list) {
      if (left <= 1e-12) break; const q = Math.min(t.qty, left), share = q / t.qty, fee = this.cost(price, q), inFee = t.fee * share, profit = t.side * (price - t.price) * q - fee - inFee; left -= q; gone += q;
      this.closed.push({ ...t, qty: q, fee: fee + inFee, exit: id, exitBar: this.bar, exitTime: this.time, exitPrice: price, exitSaid: said || id, profit, best: Math.max(t.best * share, profit, 0), worst: Math.min(t.worst * share, profit, 0) });
      this.net += profit; this.fees += fee + inFee; if (profit > 0) { this.wins++; this.gross += profit; } else if (profit < 0) { this.losses++; this.lost -= profit; } else this.even++;
      t.qty -= q; t.fee -= inFee; t.best *= 1 - share; t.worst *= 1 - share; if (t.qty <= 1e-12) this.open = this.open.filter((x) => x !== t);
    }
    if (gone) this.marks.push({ bar: this.bar, time: this.time, price, qty: gone, side: -side as 1 | -1, entry: false, said: said || id });
    if (!this.open.length) this.orders = this.orders.filter((x) => x.kind !== "exit" || this.orders.some((y) => y.kind === "entry" && (!x.from || y.id === x.from)));
  }
  private leave(o: Order, price: number, said = o.said) {
    const mine = this.open.filter((t) => !o.from || t.id === o.from), had = mine.reduce((p, t) => p + t.qty, 0), qty = Math.min(had, nan(o.qty) ? (o.share >= 100 ? had : this.round((had * o.share) / 100)) : this.round(o.qty));
    this.orders = this.orders.filter((x) => x !== o); if (qty > 0) { this.settle(this.rules.any ? mine : this.open.slice(), qty, price, o.id, said); this.oca(o, qty); }
  }

  /** The prices at which an exit gives up a trade: its limit, its stop, and which rule set the stop. */
  private levels(o: Order, t: Trade): { limit: number; stop: number; why: number } {
    const k = this.rules.tick, limit = !nan(o.limit) ? o.limit : t.price + t.side * o.profit * k; let stop = !nan(o.stop) ? o.stop : t.price - t.side * o.loss * k, why = 1;
    if (!nan(o.trail) && (nan(stop) || t.side * (o.trail! - stop) > 0)) { stop = o.trail!; why = 2; } return { limit, stop, why };
  }
  private follow(price: number) {
    for (const o of this.orders) {
      if (o.kind !== "exit" || (nan(o.trailPrice) && nan(o.trailPoints))) continue; const t = this.open.find((x) => !o.from || x.id === o.from); if (!t) continue;
      const from = !nan(o.trailPrice) ? o.trailPrice : t.price + t.side * o.trailPoints * this.rules.tick; if (!o.armed && t.side * (price - from) >= 0) o.armed = true;
      if (o.armed) { const s = price - t.side * o.trailOffset * this.rules.tick; o.trail = nan(o.trail) ? s : t.side > 0 ? Math.max(o.trail!, s) : Math.min(o.trail!, s); }
    }
  }

  /** Every order that price meets on its way from a to b, the nearest first. At the opening a is b, and what is already past its price fills there. */
  private walk(a: number, b: number, opening: boolean) {
    for (let guard = 0; guard < 500; guard++) {
      let best: { o: Order; at: number; limit: boolean; why: number } | null = null; const up = b >= a, on = (p: number) => (up ? p >= a - 1e-12 && p <= b + 1e-12 : p <= a + 1e-12 && p >= b - 1e-12), nearer = (p: number) => !best || Math.abs(p - a) < Math.abs(best.at - a);
      for (const o of this.orders) {
        if (o.kind === "close") { if (opening) best = { o, at: a, limit: false, why: 0 }; if (opening) break; continue; }
        if (o.kind === "exit") {
          const t = this.open.find((x) => !o.from || x.id === o.from); if (!t) continue; const { limit, stop, why } = this.levels(o, t);
          if (!nan(limit)) { if (opening ? t.side * (a - limit) >= 0 : on(limit) && (b - a) * t.side > 0) { const p = opening ? a : limit; if (nearer(p)) best = { o, at: p, limit: true, why: 0 }; } }
          if (!nan(stop)) { if (opening ? t.side * (stop - a) >= 0 : on(stop) && (b - a) * t.side < 0) { const p = opening ? a : stop; if (nearer(p)) best = { o, at: p, limit: false, why }; } }
          continue;
        }
        if (this.stopDay) continue;
        const { limit, stop } = o; if (nan(limit) && nan(stop)) { if (opening) { best = { o, at: a, limit: false, why: 0 }; break; } continue; }
        if (!nan(stop) && !o.armed) { const hit = opening ? o.side * (a - stop) >= 0 : on(stop) && (b - a) * o.side > 0; if (hit) { if (nan(limit)) { const p = opening ? a : stop; if (nearer(p)) best = { o, at: p, limit: false, why: 0 }; } else o.armed = true; } if (nan(limit) || !o.armed) continue; }
        const extra = this.rules.verify * this.rules.tick; if (opening ? o.side * (limit - extra - a) >= 0 : on(limit - o.side * extra) && (b - a) * o.side <= 0) { const p = opening ? a : limit; if (nearer(p)) best = { o, at: p, limit: true, why: 0 }; }
      }
      if (!best) return; const { o, at, limit, why } = best as { o: Order; at: number; limit: boolean; why: number };
      if (o.kind === "entry" || o.kind === "order") { this.enter(o, limit ? at : this.slipped(at, o.side)); this.follow(at); } else { const s = Math.sign(this.size); this.leave(o, limit ? at : this.slipped(at, -s), o.notes?.[limit ? 0 : why] || o.said); }
      a = opening ? a : at;
    }
  }
  /** An account whose worth at a price no longer covers its part of the position sells four times what is missing, cut to whole steps, there and then. */
  private margin(p: number) {
    const q = this.size, m = (q > 0 ? this.rules.marginLong : this.rules.marginShort) / 100; if (!q || !m) return; const free = this.worth(p) - Math.abs(q) * p * m; if (free >= -1e-6) return;
    this.calls++; this.settle(this.open.slice(), Math.min(Math.abs(q), Math.max(4 * this.round(-free / m / p), this.rules.step)), this.slipped(p, -Math.sign(q)), "Margin call", "Margin call");
  }
  /** The price at which a margin call would come. */
  called(): number { const q = this.size, d = Math.sign(q), m = (q > 0 ? this.rules.marginLong : this.rules.marginShort) / 100, k = this.rules.tick; if (!q || !m || m === d) return NaN; const p = ((this.rules.capital + this.net) / Math.abs(q) - d * this.average) / (m - d) / k; return (d > 0 ? Math.floor(p + 1e-9) : Math.ceil(p - 1e-9)) * k; }
  /** Whether the account, as it stood when the order was made, can carry its part of the position that the order would leave. */
  private affords(side: number, qty: number, price: number) { const m = (side > 0 ? this.rules.marginLong : this.rules.marginShort) / 100, held = this.size * side, w = this.worth(); return !m || (Math.max(held, 0) + qty) * price * m <= w + Math.abs(w) * 1e-11; }

  /** One bar: what waits is filled along its way. */
  begin(i: number, t: number, day: number, o: number, h: number, l: number, c: number) {
    this.bar = i; this.time = t;
    if (day !== this.day) { if (!nan(this.day)) this.lossRow = this.worth() < this.dayStart ? this.lossRow + 1 : 0; this.day = day; this.filled = 0; this.dayStart = this.worth(nan(this.price) ? o : this.price || o); this.stopDay = false; if (this.lossRow >= this.limits.lossDays) this.halt(); }
    if (nan(o) || nan(c)) return;
    this.walk(o, o, true); this.follow(o); this.margin(o);
    const way = h - o < o - l ? [h, l, c] : [l, h, c]; let at = o; for (const p of way) { this.walk(at, p, false); this.follow(p); this.margin(p); at = p; }
    for (const t_ of this.open) { const x = t_.side > 0 ? h : l, y = t_.side > 0 ? l : h; t_.best = Math.max(t_.best, t_.side * (x - t_.price) * t_.qty - t_.fee); t_.worst = Math.min(t_.worst, t_.side * (y - t_.price) * t_.qty - t_.fee); }
    this.price = c;
  }
  private halt() { this.halted = true; this.orders = []; if (this.open.length) this.close("", {}, true); }
  /** After the script has spoken: orders at the close, and the account as the bar ends. */
  end(c: number) {
    this.price = c; if (this.rules.atClose) this.walk(c, c, true);
    const w = this.worth(c); this.equity.push(w); this.peak = Math.max(this.peak, w); if (this.peak - w > this.drawdown) this.drawdown = this.peak - w; this.low = Math.min(this.low, w); this.runup = Math.max(this.runup, w - this.low);
    const L = this.limits; if (this.peak - w > (L.drawdownShare ? (L.drawdown / 100) * this.peak : L.drawdown)) this.halt(); if (this.dayStart - w > (L.intradayShare ? (L.intraday / 100) * this.dayStart : L.intraday)) { this.stopDay = true; if (this.open.length) this.close("", {}, true); }
  }
}
const clean = <T extends object>(o: T) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== undefined && v !== null)) as Partial<T>;
