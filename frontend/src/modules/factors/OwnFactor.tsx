"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useRef, useState } from "react";
import toast from "react-hot-toast";
import { ChevronDown, Copy, Eye, FilePlus2, History, Pencil, Plus, Save, SquareFunction, Trash2, Upload, X } from "@/kit/icons";
import { day } from "@/modules/portfolio/views/parts";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import type { InputSpec } from "@/modules/research/types";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { ask, useFactors, useFiles, useIdeas, useOwn, type Idea, type ScoreFile } from "./api";
import { Find } from "./FactorPick";
import { SendTo } from "./SendTo";

const FormulaBar = dynamic(() => import("@/modules/screener/formula/FormulaBar").then((m) => m.FormulaBar), { ssr: false, loading: () => <div className="skel" style={{ height: 36 }} /> });
const NONE = ";"; // no factor of the library: an empty setting would mean the usual one
type Part = { key: string; weight: number };
export const partsOf = (text: unknown): Part[] => String(text ?? "").split(",").map((p) => p.replace(/;/g, "").trim()).filter(Boolean).map((p) => { const m = /^(.*?)(?:\s+(-?\d+(?:\.\d+)?))?$/.exec(p)!; return { key: m[1], weight: Number(m[2] ?? 1) }; });
export const textOf = (parts: Part[]) => parts.map((p) => (p.weight === 1 ? p.key : `${p.key} ${p.weight}`)).join(", ") || NONE;
const under = (e: { currentTarget: HTMLElement }): MenuAt => { const r = e.currentTarget.getBoundingClientRect(); return { x: r.left, y: r.bottom + 4 }; };
const on = (seconds: number) => day(new Date(seconds * 1000).toISOString().slice(0, 10));
const failed = (e: unknown) => void toast.error((e as Error).message);

/** Which of the reader's factors this is, its versions, and what can be done with it. */
export function OwnFactor({ run, inputs }: { run: FeatureRun; inputs: InputSpec[] }) {
  const qc = useQueryClient(), ideas = useIdeas(), [menu, setMenu] = useState<MenuAt | null>(null), [naming, setNaming] = useState<"new" | "copy" | "rename" | null>(null), [versions, setVersions] = useState(false);
  const { id, set: setId } = useOwn(), now = ideas.data?.find((i) => i.id === id) ?? null, again = () => qc.invalidateQueries({ queryKey: ["factors", "ideas"] });
  const open = (i: Idea) => { setId(i.id); run.setForm((f) => ({ ...Object.fromEntries(Object.keys(f).map((k) => [k, ""])), ...i.payload })); };
  const fresh = async () => { await ask("POST", "/fresh"); setId(""); run.reset(); };
  const save = async (name?: string) => {
    try {
      const got = naming === "rename" ? await ask<Idea>("PUT", `/ideas/${id}`, { name }) : now && naming !== "copy" ? await ask<Idea>("PUT", `/ideas/${id}`, { payload: run.form }) : await ask<Idea>("POST", "/ideas", { name, payload: { ...run.form, idea: id } });
      setId(got.id); setNaming(null); await again(); toast.success(naming === "rename" ? "Renamed" : `Saved${got.version > 1 ? `, version ${got.version}` : ""}`);
    } catch (e) { failed(e); }
  };
  const follow = async () => { try { await ask("POST", `/ideas/${id}/freeze`); await again(); toast.success("Followed from today"); } catch (e) { failed(e); } };
  const drop = async () => { const was = now; try { await ask("DELETE", `/ideas/${id}`); setId(""); await again(); toast((t) => <span>{was?.name} deleted <button type="button" className="btn sm ghost" onClick={() => { toast.dismiss(t.id); void ask("POST", `/ideas/${id}/restore`).then(again).then(() => setId(id)); }}>Undo</button></span>); } catch (e) { failed(e); } };
  return <>
    {naming ? <NameField start={naming === "rename" ? now?.name ?? "" : naming === "copy" ? `${now?.name} copy` : ""} onSave={save} onClose={() => setNaming(null)} /> : <button type="button" className="fa-name" aria-haspopup="menu" onClick={(e) => setMenu(under(e))}>{now?.name ?? "New factor"}<ChevronDown size={14} /></button>}
    {now?.frozen ? <span>Followed since {on(now.frozen)}</span> : <button type="button" className="btn sm ghost" onClick={() => (now ? void save() : setNaming("new"))}><Save size={13} />Save</button>}
    <SendTo run={run} name={now?.name ?? ""} />
    <PopMenu at={menu} onClose={() => setMenu(null)} width={250}>
      {ideas.data?.map((i) => <MenuItem key={i.id} onClick={() => open(i)}>{i.id === id ? <b>{i.name}</b> : i.name}</MenuItem>)}{ideas.data?.length ? <hr /> : null}
      <MenuItem icon={<FilePlus2 size={14} />} onClick={() => void fresh()}>New factor</MenuItem>
      {now ? <><MenuItem icon={<Copy size={14} />} onClick={() => setNaming("copy")}>Copy</MenuItem><MenuItem icon={<Pencil size={14} />} onClick={() => setNaming("rename")}>Rename</MenuItem><MenuItem icon={<History size={14} />} onClick={() => setVersions(true)}>Versions</MenuItem>
        {now.frozen ? null : <MenuItem icon={<Eye size={14} />} onClick={() => void follow()}>Follow from today</MenuItem>}<MenuItem icon={<Trash2 size={14} />} danger onClick={() => void drop()}>Delete</MenuItem></> : null}
    </PopMenu>
    {versions && now ? <Versions id={now.id} inputs={inputs} onOpen={(payload) => { run.setForm(() => payload); setVersions(false); }} onClose={() => setVersions(false)} /> : null}
  </>;
}

function NameField({ start, onSave, onClose }: { start: string; onSave: (name: string) => Promise<void>; onClose: () => void }) {
  const [name, setName] = useState(start);
  return <form className="fa-naming" onSubmit={(e) => { e.preventDefault(); if (name.trim()) void onSave(name); }}><input className="input sm" autoFocus aria-label="Name" placeholder="Name" maxLength={80} value={name} onFocus={(e) => e.target.select()} onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") onClose(); }} />
    <button className="btn sm primary">Save</button><button type="button" className="btn sm ghost" onClick={onClose}>Cancel</button></form>;
}

const plain = (v: unknown, i?: InputSpec) => (v === null || v === undefined || v === "" || v === NONE ? "nothing" : (i as { labels?: Record<string, string> } | undefined)?.labels?.[String(v)] ?? `${String(v)}${i?.unit ? ` ${i.unit}` : ""}`);
function Versions({ id, inputs, onOpen, onClose }: { id: string; inputs: InputSpec[]; onOpen: (payload: Record<string, unknown>) => void; onClose: () => void }) {
  const spec = (k: string) => inputs.find((i) => i.key === k), q = useQuery({ queryKey: ["factors", "ideas", id], queryFn: () => ask<Idea>("GET", `/ideas/${id}`) });
  return <dialog className="ch-search fa-versions" aria-label="Versions" ref={(d) => { if (d && !d.open) d.showModal(); }} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) onClose(); }}>
    <header><h2>Versions of {q.data?.name}</h2><button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><X size={14} /></button></header>
    <ol>{q.data?.versions?.map((v) => <li key={v.n}><div><b>Version {v.n}</b><span>{on(v.at)}</span><button type="button" className="btn sm" onClick={() => onOpen(v.payload)}>Open</button></div>
      {v.changed.length ? <ul>{v.changed.map((c) => <li key={c.key}>{spec(c.key)?.label ?? c.key}: {plain(c.was, spec(c.key))} to {plain(c.now, spec(c.key))}</li>)}</ul> : null}</li>)}</ol>
  </dialog>;
}

/** What the factor is made of: factors of the library with their weights, a formula, the reader's own scores. */
export function Recipe({ run }: { run: FeatureRun }) {
  const list = useFactors("usa"), files = useFiles(), qc = useQueryClient(), parts = partsOf(run.form.parts), formula = String(run.form.formula ?? ""), file = String(run.form.file ?? ""), input = useRef<HTMLInputElement>(null);
  const [find, setFind] = useState(false), [writing, setWriting] = useState(false), [said, setSaid] = useState<ScoreFile | null>(null), [busy, setBusy] = useState(false), kept = files.data?.find((f) => f.id === file) ?? null;
  const put = (next: Part[]) => run.setForm((f) => ({ ...f, parts: textOf(next) })), name = (k: string) => list.data?.find((f) => f.key === k)?.name ?? k, many = parts.length + (formula ? 1 : 0) + (file ? 1 : 0);
  const words = useQuery({ queryKey: ["factors", "formula"], enabled: writing || Boolean(formula), staleTime: Infinity, queryFn: () => ask<{ fields: string[]; functions: string[] }>("GET", "/formula") });
  const bring = async (f?: File) => {
    if (!f) return;
    const body = new FormData(); body.append("file", f); setBusy(true);
    try { const got = await ask<ScoreFile>("POST", "/files", body); if (got.kind === "returns") throw new Error("This file holds returns, not scores by name. Open it in Library to see its record"); setSaid(got); await qc.invalidateQueries({ queryKey: ["factors", "files"] }); run.setForm((x) => ({ ...x, file: got.id })); } catch (e) { failed(e); } finally { setBusy(false); if (input.current) input.current.value = ""; }
  };
  return <div className="fa-recipe">
    <div className="fa-parts" role="group" aria-label="Made of">
      {parts.map((p, i) => <span key={p.key} className="fa-part"><span>{name(p.key)}</span>{many > 1 ? <Weight label={`Weight of ${name(p.key)}`} value={p.weight} onChange={(weight) => put(parts.map((q, j) => (j === i ? { ...q, weight } : q)))} /> : null}
        <button type="button" aria-label={`Remove ${name(p.key)}`} onClick={() => put(parts.filter((_, j) => j !== i))}><X size={12} /></button></span>)}
      {file ? <span className="fa-part"><span>{kept?.name ?? "Your scores"}</span>{kept ? <small>{kept.names.toLocaleString("en-US")} names, {day(kept.from)} to {day(kept.to)}</small> : null}<button type="button" aria-label="Remove your scores" onClick={() => { run.setForm((f) => ({ ...f, file: "" })); setSaid(null); }}><X size={12} /></button></span> : null}
      <button type="button" className="btn sm ghost" onClick={() => setFind(true)}><Plus size={13} />Factor</button>
      {formula || writing ? null : <button type="button" className="btn sm ghost" onClick={() => setWriting(true)}><SquareFunction size={13} />Formula</button>}
      {file ? null : <button type="button" className="btn sm ghost" disabled={busy} onClick={() => input.current?.click()}><Upload size={13} />{busy ? "Reading…" : "Your scores"}</button>}
      <input ref={input} type="file" hidden accept=".csv,.tsv,.txt,.xlsx" onChange={(e) => void bring(e.target.files?.[0])} />
      {many > 1 ? <select className="input sm" aria-label="Put together" value={String(run.form.mix ?? "rank")} onChange={(e) => run.setForm((f) => ({ ...f, mix: e.target.value }))}><option value="rank">Average rank</option><option value="z">Average standard score</option><option value="ic">By how well each has told returns</option><option value="adds">By what each adds</option><option value="steps">One after the other</option></select> : null}
    </div>
    {formula || writing ? <div className="fa-formula"><FormulaBar value={formula} hint="delay(close, 21) / delay(close, 252) - 1" fields={words.data?.fields ?? []} functions={words.data?.functions ?? []} onChange={(v) => run.setForm((f) => ({ ...f, formula: v }))} onSubmit={run.run} />
      <button type="button" className="icon-btn" aria-label="Remove the formula" onClick={() => { run.setForm((f) => ({ ...f, formula: "" })); setWriting(false); }}><X size={14} /></button></div> : null}
    {said?.problem_count ? <details className="fa-problems"><summary>{said.problem_count.toLocaleString("en-US")} {said.problem_count === 1 ? "thing" : "things"} to know about this file</summary><ul>{said.problems.map((p, i) => <li key={i}>{p.row ? `Row ${p.row}: ` : ""}{p.why}</li>)}</ul></details> : null}
    {find ? <Find current="" onClose={() => setFind(false)} take={(f) => { if (!parts.some((p) => p.key === f.key)) put([...parts, { key: f.key, weight: 1 }]); }} /> : null}
  </div>;
}

export function Weight({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  const [typed, setTyped] = useState<string | null>(null), take = (t: string) => { const v = Number(t); setTyped(null); if (t.trim() && Number.isFinite(v) && v !== 0) onChange(v); };
  return <input className="num" inputMode="decimal" aria-label={label} value={typed ?? String(value)} onFocus={(e) => e.target.select()} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} />;
}
