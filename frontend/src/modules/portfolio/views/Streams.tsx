"use client";

import { Plus, X } from "@/kit/icons";
import { DatePick } from "@/kit/DatePick";
import { Box } from "./Moves";

type Stream = { amount: number; kind: "sum" | "share"; every: "month" | "quarter" | "year" | "once"; grows: number; from: string; to: string };
const NEW: Stream = { amount: -1000, kind: "sum", every: "month", grows: 0, from: "", to: "" };
export const readStreams = (t: unknown): Stream[] => { try { return (JSON.parse(String(t || "[]")) as Partial<Stream>[]).map((s) => ({ ...NEW, ...s })); } catch { return []; } };

/** Further money in and out: each with its own size, days and growth. */
export function Streams({ value, onChange }: { value: unknown; onChange: (text: string) => void }) {
  const rows = readStreams(value), put = (next: Stream[]) => onChange(next.length ? JSON.stringify(next) : ""), change = (i: number, c: Partial<Stream>) => put(rows.map((r, k) => (k === i ? { ...r, ...c } : r)));
  return <div className="pf-streams">{rows.map((s, i) => <div key={i} className="pf-foot">
    <select className="input sm pf-self" aria-label="In or out" value={s.amount < 0 ? "out" : "in"} onChange={(e) => change(i, { amount: Math.abs(s.amount) * (e.target.value === "out" ? -1 : 1) })}><option value="in">Pay in</option><option value="out">Take out</option></select>
    <Box label="How much" value={Math.abs(s.amount)} width={76} onChange={(t) => change(i, { amount: (Number(t.replace(/,/g, "")) || 0) * (s.amount < 0 ? -1 : 1) })} />
    <select className="input sm pf-self" aria-label="Sum or share" value={s.kind} onChange={(e) => change(i, { kind: e.target.value as Stream["kind"], amount: (e.target.value === "share" ? 4 : 1000) * (s.amount < 0 ? -1 : 1) })}><option value="sum">$</option><option value="share">% of it a year</option></select>
    <select className="input sm pf-self" aria-label="How often" value={s.every} onChange={(e) => change(i, { every: e.target.value as Stream["every"] })}><option value="month">each month</option><option value="quarter">each quarter</option><option value="year">each year</option><option value="once">once</option></select>
    <DatePick sm label="From" value={s.from} empty="from the start" onChange={(from) => change(i, { from })} />{s.every === "once" ? null : <DatePick sm label="To" value={s.to} empty="to the end" onChange={(to) => change(i, { to })} />}
    {s.kind === "sum" && s.every !== "once" ? <><span>growing</span><Box label="Growing a year by" value={Number((s.grows * 100).toFixed(2))} width={46} unit="%" onChange={(t) => change(i, { grows: Number(t) / 100 || 0 })} /></> : null}
    <button type="button" className="icon-btn" aria-label="Remove" onClick={() => put(rows.filter((_, k) => k !== i))}><X size={12} /></button></div>)}
    <button type="button" className="btn sm ghost" onClick={() => put([...rows, NEW])}><Plus size={13} />{rows.length ? "Another" : "More money in or out"}</button></div>;
}
