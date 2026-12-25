"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { DatePick } from "@/kit/DatePick";
import { call, KEY, useDo, type Saved } from "../api";
import { Box } from "../views/Moves";
import { TickerField } from "./TickerField";

type Problem = { rank: number; what: string; why: string; fix: unknown | null; say: string };
const KINDS = { split: "Split", merge: "Merged or renamed", spin: "Spun off a company", move: "Moved to another account" };

/** What does not add up in the trades, each with a button that puts it right, and what happened to shares after they were bought. */
export function Record({ saved, onChanged }: { saved: Saved; onChanged: () => void }) {
  const q = useQuery({ queryKey: [KEY, "problems", saved.id, saved.updated], queryFn: () => call<{ problems: Problem[] }>("GET", `/portfolios/${saved.id}/problems`), staleTime: 60_000 }), act = useDo(), [open, setOpen] = useState(false), [busy, setBusy] = useState(false);
  const refs = [...new Set(saved.trades.map((t) => t.ref).filter(Boolean))], accounts = [...new Set(saved.trades.map((t) => t.account))], name = (r: string) => saved.names?.[r] ?? r.replace(/_/g, "-");
  const [a, setA] = useState({ kind: "split" as keyof typeof KINDS, ref: refs[0] ?? "", date: "", ratio: 2, into: "", cash: 0, part: 20, account: accounts[0] ?? "", to: "", shares: 0 }), set = (c: Partial<typeof a>) => setA({ ...a, ...c });
  const run = async (work: Promise<unknown>) => { setBusy(true); const ok = await work; setBusy(false); if (ok) onChanged(); return ok; };
  const list = q.data?.problems ?? [];
  return <div className="pf-record">
    {list.length ? <ul className="pf-acts">{list.slice(0, 12).map((p, i) => <li key={i} className="pf-prob"><span><b>{p.what}</b><span>{p.why}</span></span>{p.fix ? <button type="button" className="btn sm" disabled={busy} onClick={() => void run(act.mend(saved.id, p.fix))}>{p.say}</button> : null}</li>)}</ul> : null}
    {list.length > 12 ? <p className="pf-say">{`And ${list.length - 12} more.`}</p> : null}
    {open ? <div className="pf-view"><div className="pf-foot">
      <select className="input sm pf-self" aria-label="Holding" value={a.ref} onChange={(e) => set({ ref: e.target.value })}>{refs.map((r) => <option key={r} value={r}>{name(r)}</option>)}</select>
      <select className="input sm pf-self" aria-label="What happened" value={a.kind} onChange={(e) => set({ kind: e.target.value as keyof typeof KINDS, ratio: e.target.value === "split" ? 2 : 1 })}>{Object.entries(KINDS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
      <span>on</span><DatePick sm label="On" value={a.date} empty="Choose a day" onChange={(date) => set({ date })} />
      {a.kind === "split" ? <><Box label="Shares now for each then" value={a.ratio} width={54} onChange={(t) => set({ ratio: Number(t) || 1 })} /><span>now for each one then</span></> : null}
      {a.kind === "merge" || a.kind === "spin" ? <>{a.into ? <button type="button" className="btn sm" onClick={() => set({ into: "" })}>{a.into.replace(/_/g, "-")}</button> : <TickerField label="The new ticker" onPick={(into) => set({ into })} />}<Box label="New shares for each" value={a.ratio} width={54} onChange={(t) => set({ ratio: Number(t) || 1 })} /><span>for each share</span></> : null}
      {a.kind === "merge" ? <><span>and</span><Box label="Cash for each share" value={a.cash} width={60} unit="$" onChange={(t) => set({ cash: Number(t) || 0 })} /></> : null}
      {a.kind === "spin" ? <><span>taking</span><Box label="Part of the cost" value={a.part} width={50} unit="%" onChange={(t) => set({ part: Number(t) || 0 })} /><span>of the cost</span></> : null}
      {a.kind === "move" ? <><span>from</span><select className="input sm pf-self" aria-label="From account" value={a.account} onChange={(e) => set({ account: e.target.value })}>{accounts.map((x) => <option key={x} value={x}>{x || "No account"}</option>)}</select><span>to</span><Box text label="To account" value={a.to} width={110} onChange={(to) => set({ to: to.trim() })} /><Box label="Shares moved" value={a.shares || ""} width={64} onChange={(t) => set({ shares: Number(t) || 0 })} /><span>shares, or all</span></> : null}
    </div><div className="pf-foot"><button type="button" className="btn sm primary" disabled={busy || !a.date || ((a.kind === "merge" || a.kind === "spin") && !a.into) || (a.kind === "move" && a.to === a.account)} onClick={() => void run(act.happened(saved.id, { ...a, part: a.part / 100 })).then((ok) => { if (ok) setOpen(false); })}>Record it</button><button type="button" className="btn sm ghost" onClick={() => setOpen(false)}>Cancel</button></div></div>
      : <button type="button" className="btn sm ghost" onClick={() => setOpen(true)}>A split, merger, spin-off or move</button>}
  </div>;
}
