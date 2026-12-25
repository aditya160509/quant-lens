"use client";

import { useRouter } from "next/navigation";
import { TimeSeries } from "@/charts/TimeSeries";
import { Lock, Unlock, X } from "@/kit/icons";
import { featureHref } from "@/modules/research/catalog";
import { isNum } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { Dial } from "@/modules/studio/views/validate/ask";
import { useDo } from "../api";
import { metaOf, useOptions, useTrial } from "../card";
import { TickerField } from "../edit/TickerField";
import { Card, dollars, f2, found, gained, Grid, pct, Pick, rowsOf, Say, type Row } from "./parts";

type Tried = { bought: number; sold: number; changed: boolean; cost: number; tax: number | null; unknown: number; broken: string[]; cash: number };
type Line = { ref: string; name: string; now: number };
const read = (t: unknown) => { try { return JSON.parse(String(t || "{}")) as Record<string, number>; } catch { return {}; } };

/** The weights after one is moved to `to`. The others give way in proportion to their size, except the locked; what they cannot give comes from cash. */
export function giveWay(at: Record<string, number>, ref: string, to: number, locked: string[]): Record<string, number> {
  const others = Object.keys(at).filter((k) => k !== ref && !locked.includes(k) && at[k] > 0), room = others.reduce((s, k) => s + at[k], 0), more = to - (at[ref] ?? 0), next = { ...at, [ref]: to };
  if (room <= 0) return next;
  const scale = Math.max(0, 1 - more / room);
  for (const k of others) next[k] = at[k] * scale;
  return next;
}

/** Drag a weight; every figure follows. */
export function WhatIf({ rows, result }: ViewProps) {
  const [o, set, reset] = useOptions("whatif", result), tried = rowsOf(result, "whatif_weights"), d = found<Tried>(result, "whatif"), act = useDo(), router = useRouter(), id = metaOf(result).portfolio.id, { on, show } = useTrial();
  const mine = read(o.weights), locked = String(o.locked ?? "").split(" ").filter(Boolean), rest = o.give !== "cash";
  const list: Line[] = [...tried.map((r) => ({ ref: String(r.ref), name: String(r.name), now: Number(r.now) })), ...Object.keys(mine).filter((k) => !tried.some((r) => r.ref === k)).map((ref) => ({ ref, name: ref.replace("_", "-"), now: 0 }))].filter((r) => r.now !== 0 || mine[r.ref] !== undefined);
  const at = Object.fromEntries(list.map((r) => [r.ref, mine[r.ref] ?? r.now])), cash = 1 - Object.values(at).reduce((s, v) => s + v, 0), most = Math.max(...Object.values(at), ...list.map((r) => r.now)) > 0.45 ? 100 : 50;
  const keep = (next: Record<string, number>) => { const now = Object.fromEntries(list.map((r) => [r.ref, r.now])), moved = Object.entries(next).filter(([k, v]) => now[k] === undefined || now[k] === 0 || Math.abs(v - now[k]) > 1e-6).map(([k, v]) => [k, Number(v.toFixed(6))]); set({ weights: moved.length ? JSON.stringify(Object.fromEntries(moved)) : "" }); };
  const move = (ref: string, v: number) => keep(rest ? giveWay(at, ref, v, locked) : { ...at, [ref]: v });
  const drop = (ref: string) => { const next = rest ? giveWay(at, ref, 0, locked) : { ...at }; delete next[ref]; keep(next); };
  const lock = (ref: string) => set({ locked: (locked.includes(ref) ? locked.filter((x) => x !== ref) : [...locked, ref]).join(" ") });
  const text = (r: Row, v: unknown) => (r.unit === "ratio" ? f2(v) : pct(v, 1)), good = (r: Row) => { const a = Number(r.now), b = Number(r.then); if (!isNum(r.now) || !isNum(r.then) || Math.abs(a - b) < 5e-4 || r.key === "cash" || r.key === "beta") return undefined; return (["fall", "crisis", "bets", "yearly"].includes(String(r.key)) ? b > a : b < a) ? "up" : "down"; };
  const clear = () => { reset?.(); show(null); };
  return <Card result={result} card="whatif">{() => (
    <div className="ch-split pf-whatif">
      <div>
        <div className="pf-top"><Pick label="What gives way" value={rest ? "rest" : "cash"} options={[["rest", "The rest gives way"], ["cash", "Cash gives way"]]} onChange={(give) => set({ give })} /><span className="num" data-tone={cash < -0.0005 ? "down" : undefined}>{cash < -0.0005 ? `${pct(-cash, 1)} borrowed` : `${pct(Math.max(cash, 0), 1)} in cash`}</span></div>
        <div className="pf-dials">{list.map((r) => { const shut = locked.includes(r.ref); return <div key={r.ref} data-locked={shut || undefined} style={{ ["--was" as string]: String(Math.min(1, Math.max(0, (r.now * 100) / most))) }}><Dial label={r.name} mark={mine[r.ref] !== undefined} value={Number(at[r.ref].toFixed(4))} min={0} max={most} step={0.5} times={100} unit="%" onChange={(v) => move(r.ref, v)} />
          {r.now === 0 ? <button type="button" className="icon-btn" aria-label={`Take ${r.name} out`} onClick={() => drop(r.ref)}><X size={12} /></button> : rest ? <button type="button" className="icon-btn" aria-pressed={shut} aria-label={shut ? `Let ${r.name} give way` : `Keep ${r.name} where it is`} title={shut ? "Kept where it is" : "Keep where it is"} onClick={() => lock(r.ref)}>{shut ? <Lock size={12} /> : <Unlock size={12} />}</button> : null}</div>; })}</div>
        <div className="pf-foot"><TickerField label="Add a holding" onPick={(s) => { if (at[s] === undefined) move(s, 0.05); }} /></div>
      </div>
      <div><table className="ch-rows pf-few"><thead><tr><th scope="col" /><th scope="col">Now</th><th scope="col">After</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={String(r.key)}><th scope="row">{String(r.measure)}{r.why ? <em className="pf-em">{String(r.why)}</em> : null}</th><td>{text(r, r.now)}</td><td data-tone={good(r)}>{text(r, r.then)}</td></tr>)}
          {d ? <><tr><th scope="row">To trade</th><td /><td>{dollars(d.bought + d.sold)}</td></tr><tr><th scope="row">Costs{isNum(d.tax) ? " and tax" : ""}</th><td /><td>{dollars(d.cost + (d.tax ?? 0))}</td></tr></> : null}</tbody></table>
        {d?.broken.length ? <p className="pf-say" data-tone="down">{`Over your limit: ${d.broken.join(", ")}.`}</p> : null}
        {d && d.unknown > 0 ? <Say>{`Tax leaves out ${dollars(d.unknown)} with no cost on record.`}</Say> : null}
        {d?.changed ? <div className="pf-foot"><button type="button" className="btn sm primary" onClick={() => void act.targets(id, at, Math.max(cash, 0), () => router.push(featureHref("pfrebalance")))}>Save as targets</button>
          <label className="pf-inline"><input type="checkbox" checked={on === id} onChange={(e) => show(e.target.checked ? id : null)} />Show on every page</label><button type="button" className="btn sm ghost" onClick={clear}>Throw away</button></div> : null}</div>
    </div>)}</Card>;
}

export function WhatIfWeights({ rows, result, spec }: ViewProps) {
  const moved = rows.filter((r) => Math.abs(Number(r.now) - Number(r.then)) > 5e-5);
  return <Card result={result} card="whatif">{() => moved.length ? <Grid rows={moved} fields={spec?.fields} cols={["name", { key: "now", write: (v) => pct(v, 1) }, { key: "then", write: (v) => pct(v, 1) }, { key: "money", tone: true, write: gained }, { key: "risk_now", write: (v) => pct(v, 0) }, { key: "risk_then", write: (v) => pct(v, 0) }]} /> : <Say>Nothing changed yet.</Say>}</Card>;
}
export const WhatIfLines = ({ rows, result }: ViewProps) => <Card result={result} card="whatif">{() => <TimeSeries data={rows} height={260} log format={(v) => `${v.toFixed(1)}×`} directLabels series={[{ key: "now", label: "Now", color: "var(--text-3)" }, { key: "then", label: "After", color: "var(--s1)", width: 2 }]} />}</Card>;
