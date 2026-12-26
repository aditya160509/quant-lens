"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import toast from "react-hot-toast";
import { Diff } from "@/kit/Diff";
import { Check, X } from "@/kit/icons";
import { studio, type StrategyCard } from "../api";

type Worlds = { ok: boolean; worlds: { kind: string; name: string; runs: number; trades: number; broken: { rule: string; date: string | null; detail: string; times: number }[] }[] };
type Faults = { made: number; noticed: number; missed: { file: string; line: number; what: string }[] };
/** Two harder tests: the strategy on made-up prices, and its own tests against faults put in on purpose. */
export function Harder({ payload, code, files, hasTests, goto }: { payload: Record<string, unknown>; code: string; files: Record<string, string>; hasTests: boolean; goto: (file: string, line: number) => void }) {
  const [w, setW] = useState<Worlds | null>(null), [f, setF] = useState<Faults | null>(null), [busy, setBusy] = useState(""); useEffect(() => { setW(null); setF(null); }, [code]);
  const go = <T,>(what: string, path: string, body: object, put: (x: T) => void) => { setBusy(what); void studio<T>("POST", path, body).then(put, (e: Error) => toast.error(e.message)).finally(() => setBusy("")); };
  return <><h4 className="dv-sub">Made-up prices</h4>{w ? <div className="dv-tests">{w.worlds.map((x) => <div key={x.kind}><div className="dv-file"><span className="dv-item" data-st={x.broken.length ? "failed" : "passed"} title={`${x.runs} runs, ${x.trades.toLocaleString()} trades`}><i aria-hidden />{x.name}</span></div>{x.broken.map((b) => <p key={b.rule} className="dv-why">{b.rule}. {b.detail}{b.date ? `, ${b.date}` : ""}</p>)}</div>)}</div> : null}
    <button type="button" className="btn sm ghost" disabled={!!busy} onClick={() => go<Worlds>("w", "/build/random-prices", { payload }, setW)}>{busy === "w" ? "Running…" : "Run on made-up prices"}</button>
    {hasTests ? <><h4 className="dv-sub">Faults on purpose</h4>{f ? <div className="dv-tests"><div className="dv-file"><span className="dv-item" data-st={f.missed.length ? "failed" : "passed"}><i aria-hidden />{f.noticed} of {f.made} noticed</span></div>{f.missed.map((m, i) => <button key={i} type="button" className="dv-why" onClick={() => goto(m.file, m.line)}><b>{m.file}:{m.line}</b> {m.what}</button>)}</div> : null}
      <button type="button" className="btn sm ghost" disabled={!!busy} onClick={() => go<Faults>("f", "/build/faults", { code, files }, setF)}>{busy === "f" ? "Trying…" : "See whether the tests notice"}</button></> : null}</>;
}

type Block = { from: number; to: number; new_from: number; new_to: number; old: string; new: string };
type Reads = { fields: { field: string; about: string; used: string[]; own: boolean; known?: number; last?: string | null }[]; bars: number; names: { name: string; from: string; to: string; holes: number; ended: boolean }[]; of: number; missing: string[]; from: string; to: string };
function Sheet({ title, close, children }: { title: string; close: () => void; children: React.ReactNode }) { const ref = useRef<HTMLDialogElement>(null); useEffect(() => ref.current?.showModal(), []); return <dialog ref={ref} className="sh-compare" aria-label={title} onClose={close} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}><div className="sh-compare-head"><b>{title}</b><button type="button" className="icon-btn" aria-label="Close" onClick={() => ref.current?.close()}><X size={15} /></button></div>{children}</dialog>; }

/** The open file against what is on the clipboard, or the same file of another strategy. */
export function Against({ file, text, clip, close }: { file: string; text: string; clip: string | null; close: () => void }) {
  const list = useQuery({ queryKey: ["studio", "strategies"], enabled: clip === null, queryFn: () => studio<{ strategies: StrategyCard[] }>("GET", "/strategies").then((r) => r.strategies) }).data ?? [], [sid, setSid] = useState("");
  const other = useQuery({ queryKey: ["studio", "file-of", sid, file], enabled: !!sid, queryFn: () => studio<{ spec: { code: string; files: Record<string, string> } }>("GET", `/strategies/${sid}`).then((r) => (file === "main.py" ? r.spec.code : r.spec.files?.[file]) ?? "") }).data, old = clip ?? other, d = useQuery({ queryKey: ["studio", "blocks", old, text], enabled: old !== undefined, queryFn: () => studio<{ blocks: Block[] }>("POST", "/build/blocks", { old, new: text }) }).data;
  return <Sheet title={clip === null ? `${file} against another strategy` : `${file} against the clipboard`} close={close}><div className="sh-compare-body">{clip === null ? <select className="input" aria-label="Strategy" value={sid} onChange={(e) => setSid(e.target.value)}><option value="">Choose a strategy</option>{list.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select> : null}{d && old !== undefined ? d.blocks.length ? <Diff old={old} now={text} blocks={d.blocks} /> : <p className="dv-empty">No differences</p> : null}</div></Sheet>;
}
/** What a strategy leans on: fields, names and days, and where they are thin. */
export function ReadsSheet({ payload, close }: { payload: Record<string, unknown>; close: () => void }) {
  const q = useQuery({ queryKey: ["studio", "reads", payload], queryFn: () => studio<Reads>("POST", "/build/reads", { payload }), retry: false }), d = q.data;
  return <Sheet title="What it reads" close={close}><div className="sh-compare-body">{q.error ? <p className="dv-empty">{(q.error as Error).message}</p> : !d ? <p className="dv-empty">Reading…</p> : <><section><h3>Fields</h3><table className="ch-rows"><tbody>{d.fields.map((f) => <tr key={f.field}><th scope="row"><code>{f.field}</code></th><td>{f.about}</td><td>{f.used.map((u) => u.replace(/_/g, " ")).join(", ")}</td><td>{f.own ? `${Math.round((f.known ?? 0) * 100)}% known${f.last ? `, last ${f.last}` : ""}` : ""}</td></tr>)}</tbody></table></section>
    <section><h3>Days</h3><p>{d.from} to {d.to}. It needs {d.bars} bars before the first trade.</p></section>{d.missing.length ? <section><h3>Not held</h3><p>{d.missing.join(", ")}</p></section> : null}
    <section><h3>{d.of} names</h3><table className="ch-rows"><tbody>{d.names.map((n) => <tr key={n.name}><th scope="row">{n.name}</th><td className="num">{n.from}</td><td className="num">{n.to}</td><td className="num">{n.holes ? `${n.holes} missing days` : <Check size={13} aria-label="Complete" />}</td><td>{n.ended ? "Stopped trading" : ""}</td></tr>)}</tbody></table></section></>}</div></Sheet>;
}
