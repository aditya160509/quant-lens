import { kept, ask, type Kept } from "./api";
import { parse } from "./bricks";
import { desk } from "./desk";
import { answers, listen } from "./engine";
import { newest, theirs } from "./provider";

/** Alerts that only the open chart can see: a script's own conditions, its lines, and lines drawn by hand. Prices are watched by the server. */

export type When = "crossing" | "up" | "down" | "above" | "below" | "inside" | "outside" | "rises" | "falls";
export type AlertDoc = { source: "price" | "script" | "drawing"; symbol: string; tf: string; when: When; value?: number; low?: number; high?: number; base?: number; seen?: number; message?: string; on: boolean; again: boolean; rest?: number; until?: number; sound?: boolean; said?: string; /** A script by its title and either one of its conditions, any alert() of its own, or one of its lines. */ script?: string; part?: string; /** A drawing by its id. */ drawing?: string; fired?: number; last?: number };
export type Fired = { id: string; at: number; symbol: string; tf: string; price: number | null; said: string };
let bell: AudioContext | null = null;
export function ring() { try { bell ??= new AudioContext(); const t = bell.currentTime; for (const [f, at] of [[880, 0], [1174.7, 0.13]] as const) { const o = bell.createOscillator(), g = bell.createGain(); o.frequency.value = f; g.gain.setValueAtTime(0, t + at); g.gain.linearRampToValueAtTime(0.12, t + at + 0.015); g.gain.exponentialRampToValueAtTime(0.0001, t + at + 0.5); o.connect(g).connect(bell.destination); o.start(t + at); o.stop(t + at + 0.55); } } catch { /* no sound allowed yet */ } }
export function tell(title: string, body: string, sound = true) { void import("./scripts").then((m) => m.widget()?.toast(`${title}: ${body}`, "info")); if (sound) ring(); if (typeof Notification !== "undefined" && Notification.permission === "granted" && document.hidden) new Notification(title, { body }); }
const fill = (t: string, v: Record<string, unknown>) => t.replace(/\{\{\s*([\w. ()"]+?)\s*\}\}/g, (m, k: string) => (v[k] === undefined ? m : String(v[k])));

const met = (w: When, was: number, now: number, a: number, b: number) => { const up = was < a && now >= b, down = was > a && now <= b; return w === "up" ? up : w === "down" ? down : w === "above" ? now > b : w === "below" ? now < b : up || down; };
/** Where a drawn line stands at a moment; NaN away from it. */
export function lineAt(d: { type: string; anchors: { time: number; price: number }[] }, t: number): number { const [p, q] = d.anchors; if (!p) return NaN; if (/horizontal/.test(d.type)) return p.price; if (!q || p.time === q.time) return NaN; const [a, b] = p.time <= q.time ? [p, q] : [q, p], on = /ray|extended/.test(d.type) ? t >= a.time || /extended/.test(d.type) : t >= a.time && t <= b.time; return on ? a.price + ((b.price - a.price) * (t - a.time)) / (b.time - a.time) : NaN; }

let mine: Kept<AlertDoc>[] = [], heard = new Map<string, number>(), logAt = 0;
export const refresh = async () => { try { const r = await ask<{ alerts: Kept<AlertDoc>[]; log: Fired[] }>("/alerts"); mine = r.alerts; const newest = r.log[0]?.at ?? 0; if (logAt) for (const f of r.log.filter((x) => x.at > logAt)) { const a = mine.find((x) => x.id === f.id); if (!a || a.doc.source === "price") tell(f.symbol, f.said, a?.doc.sound !== false); } logAt = Math.max(logAt, newest) || Date.now() / 1000; } catch { /* the server may be away for a moment */ } };
const fire = async (a: Kept<AlertDoc>, price: number, said: string) => { const now = Date.now() / 1000; if (a.doc.last && now - a.doc.last < 60 * (a.doc.rest ?? 1)) return; a.doc.last = now; if (!a.doc.again) a.doc.on = false; tell(a.doc.symbol, said, a.doc.sound !== false); await ask(`/alerts/${a.id}/fired`, "POST", { price, said }).catch(() => undefined); logAt = Date.now() / 1000; };
/** Looks at one script after it has run: only at bars that have closed since the last look. */
function look(id: string) {
  const got = answers.get(id); if (!got || got.answer.ok !== true) return; const d = got.answer, tf = theirs(got.tf);
  for (const a of mine) { if (!a.doc.on || a.doc.source !== "script" || a.doc.script !== d.title || a.doc.symbol !== got.symbol || a.doc.tf !== tf) continue; const part = a.doc.part ?? "", key = `${a.id}`, seen = heard.get(key), line = d.drawn.series.find((s) => s.title === part.slice(5)) as { points?: { time: number; value: number | null }[] } | undefined, any = d.drawn.series.find((s) => s.points) as typeof line, last = (line ?? any)?.points?.at(-1)?.time ?? 0; if (seen === undefined) { heard.set(key, last); continue; }
    if (part.startsWith("line:")) { const p = line?.points; if (!p || p.length < 3) continue; const [x, y] = [p.at(-3)!, p.at(-2)!]; if (y.time < seen || x.value === null || y.value === null) continue; const v = a.doc.value ?? 0; if (met(a.doc.when, x.value, y.value, v, v)) void fire(a, y.value, fill(a.doc.message || `${part.slice(5)} ${a.doc.when === "up" ? "rose through" : a.doc.when === "down" ? "fell through" : "reached"} ${v}`, { ticker: got.symbol, interval: got.tf, value: y.value })); }
    else { const n = Math.max(...d.drawn.series.map((s) => (s.points as unknown[] | undefined)?.length ?? 0)), hit = part === "any" ? d.alarms.filter((x) => x.time >= seen && x.bar <= n - 2) : d.offers.filter((o) => o.title === part.slice(5) && o.hits.includes(n - 2)).map((o) => ({ text: o.text, time: 0 })); if (last > seen && hit.length) void fire(a, NaN, fill(a.doc.message || hit[0]!.text || part, { ticker: got.symbol, interval: got.tf })); }
    heard.set(key, last);
  }
}
/** Lines drawn by hand, against each new price. */
function drawn() { const ws = desk().ws; if (!ws) return; for (const c of ws.cells()) { const symbol = parse(c.symbol.replace(/^atlas:/, "")).name, b = newest.get(`${symbol}|${c.timeframe}`); if (!b) continue; for (const a of mine) { if (!a.doc.on || a.doc.source !== "drawing" || a.doc.symbol !== symbol) continue; const d = c.chart.drawings.all().find((x) => x.id === a.doc.drawing) as Parameters<typeof lineAt>[0] | undefined; if (!d) continue; const at = lineAt(d, b.time), k = `${a.id}`, was = heard.get(k); if (!Number.isFinite(at)) continue; heard.set(k, b.close); if (was !== undefined && met(a.doc.when, was, b.close, at, at)) void fire(a, b.close, fill(a.doc.message || `${symbol} crossed your line at ${at.toFixed(2)}`, { ticker: symbol, close: b.close })); } } }
export function watch() { void refresh(); const t = setInterval(refresh, 30_000), u = setInterval(drawn, 5_000), off = listen(look); return () => { clearInterval(t); clearInterval(u); off(); heard = new Map(); }; }
