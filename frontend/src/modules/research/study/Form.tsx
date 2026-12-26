"use client";

import { useMemo, useState } from "react";
import { DatePick } from "@/kit/DatePick";
import { ArrowRight, Check, Plus, Search, X } from "@/kit/icons";
import { MenuItem, Segmented } from "@/workspace/ui";
import type { Column, Input, Study, Table } from "../api";
import { KIND_NAMES } from "../format";
import { Menu } from "../parts";

export type Options = Record<string, unknown>;
const fits = (c: Column, i: Input) => !i.takes.length || i.takes.includes(c.kind);
export const shownInputs = (study: Study, o: Options) => study.inputs.filter((i) => !i.when || i.when[1].includes(o[i.when[0]] ?? study.inputs.find((x) => x.key === i.when?.[0])?.default));

/** What is still to be chosen before the study can run, in the reader's words. */
export function missing(study: Study, o: Options): string | null {
  const i = shownInputs(study, o).find((x) => !x.optional && (x.default === null || x.default === undefined) && (o[x.key] === undefined || o[x.key] === null || o[x.key] === "" || (Array.isArray(o[x.key]) && !(o[x.key] as unknown[]).length)));
  return i ? `Choose ${i.label[0]?.toLowerCase()}${i.label.slice(1)}` : null;
}

export function Form({ study, table, value, onChange }: { study: Study; table?: Table; value: Options; onChange: (o: Options) => void }) {
  const [more, setMore] = useState(false);
  const all = shownInputs(study, value), first = all.filter((i) => !i.more), rest = all.filter((i) => i.more);
  const set = (k: string, v: unknown) => onChange({ ...value, [k]: v });
  const field = (i: Input) => <Field key={i.key} input={i} table={table} value={value[i.key] ?? i.default} options={value} set={(v) => set(i.key, v)} />;
  return (
    <div className="rs-form">
      {first.map(field)}
      {rest.length ? <><button type="button" className="link rs-more" aria-expanded={more} onClick={() => setMore(!more)}>{more ? "Fewer settings" : "More settings"}</button>{more ? rest.map(field) : null}</> : null}
    </div>
  );
}

function Field({ input: i, table, value, options, set }: { input: Input; table?: Table; value: unknown; options: Options; set: (v: unknown) => void }) {
  const cols = table?.columns ?? [];
  if (i.kind === "flag") return <div className="rs-flag"><span>{i.label}</span><button type="button" className="toggle" aria-pressed={Boolean(value)} aria-label={i.label} onClick={() => set(!value)} /></div>;
  const body = () => {
    switch (i.kind) {
      case "column": return <ColumnSelect columns={cols.filter((c) => fits(c, i))} value={(value as string) ?? ""} onChange={set} none={i.optional ? "None" : "Choose a column"} label={i.label} />;
      case "columns": return <ColumnsPick columns={cols.filter((c) => fits(c, i))} value={(value as string[]) ?? []} onChange={set} label={i.label} />;
      case "choice": return i.options.length <= 3 && i.options.every(([, t]) => t.length < 13) ? <Segmented label={i.label} value={String(value)} options={i.options.map(([v, label]) => ({ value: v, label }))} onChange={set} />
        : <select className="input" aria-label={i.label} value={String(value ?? "")} onChange={(e) => set(e.target.value)}>{i.options.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select>;
      case "number": return <NumberInput value={value as number | null} onChange={set} input={i} />;
      case "date": return <DatePick label={i.label} value={(value as string) ?? ""} onChange={set} empty={i.optional ? "Any" : null} />;
      case "names": return <NamesInput value={(value as string[] | null) ?? []} onChange={set} label={i.label} />;
      default: return i.key === "model" && table ? <Ideas table={table} value={(value as string) ?? ""} onChange={set} /> : i.key === "arrows" ? <Drawing table={table} value={(value as string) ?? ""} onChange={set} /> : typeof options.arrows === "string" && (i.key === "x" || i.key === "y") ? <select className="input" aria-label={i.label} value={(value as string) ?? ""} onChange={(e) => set(e.target.value)}><option value="">Choose from your drawing</option>{[...new Set(readArrows(options.arrows).flat())].map((n) => <option key={n}>{n}</option>)}</select>
        : i.key === "paths" ? <Arrows model={(options.model as string) ?? ""} value={(value as string) ?? ""} onChange={set} />
        : <LineInput value={(value as string) ?? ""} onChange={set} label={i.label} placeholder={i.help} rows={i.key === "questions" ? 8 : i.key === "line" ? 2 : 1} />;
    }
  };
  return <div className="field"><span>{i.label}{i.optional ? <em className="rs-faint">optional</em> : null}</span>{body()}{i.help && i.kind !== "text" ? <span className="hint">{i.help}</span> : null}</div>;
}

export function ColumnSelect({ columns, value, onChange, none = "Choose a column", label }: { columns: Column[]; value: string; onChange: (v: string | null) => void; none?: string; label: string }) {
  return <select className="input" aria-label={label} value={columns.some((c) => c.key === value) ? value : ""} onChange={(e) => onChange(e.target.value || null)}><option value="">{columns.length ? none : "No column fits"}</option>{columns.map((c) => <option key={c.key} value={c.key}>{c.label}</option>)}</select>;
}

/** Several columns: what is chosen as tokens, the rest behind one button with a search. */
export function ColumnsPick({ columns, value, onChange, label }: { columns: Column[]; value: string[]; onChange: (v: string[]) => void; label: string }) {
  const [q, setQ] = useState(""), by = useMemo(() => new Map(columns.map((c) => [c.key, c])), [columns]);
  const list = columns.filter((c) => c.label.toLowerCase().includes(q.toLowerCase())), left = list.filter((c) => !value.includes(c.key));
  return (
    <div className="rs-cols">
      {value.filter((k) => by.has(k)).map((k) => <span key={k} className="rs-token" title={by.get(k)?.label}><span>{by.get(k)?.label}</span><button type="button" aria-label={`Take out ${by.get(k)?.label}`} onClick={() => onChange(value.filter((x) => x !== k))}><X size={11} /></button></span>)}
      <Menu className="btn sm" width={320} sticky title={`Add to ${label}`} label={<><Plus size={13} />{value.length ? "Add" : "Choose"}</>}>
        <label className="search-in rs-search"><Search size={13} /><input value={q} placeholder="Find a column" aria-label="Find a column" onChange={(e) => setQ(e.target.value)} /></label>
        {left.length > 1 ? <MenuItem onClick={() => onChange([...value, ...left.map((c) => c.key)])}>{q ? `All ${left.length} found` : `All ${left.length}`}</MenuItem> : null}
        <div className="rs-list">{list.map((c) => { const on = value.includes(c.key); return <MenuItem key={c.key} icon={<Check size={13} style={{ opacity: on ? 1 : 0 }} />} hint={KIND_NAMES[c.kind]} onClick={() => onChange(on ? value.filter((x) => x !== c.key) : [...value, c.key])}>{c.label}</MenuItem>; })}
          {list.length ? null : <p className="rs-faint rs-pad">No column fits</p>}</div>
      </Menu>
    </div>
  );
}

function NumberInput({ value, onChange, input: i }: { value: number | null; onChange: (v: number | null) => void; input: Input }) {
  const [text, setText] = useState<string | null>(null);
  const done = () => { if (text === null) return; const n = Number(text); onChange(text.trim() === "" || !Number.isFinite(n) ? null : Math.min(i.hi ?? Infinity, Math.max(i.lo ?? -Infinity, n))); setText(null); };
  return <input className="input" inputMode="decimal" aria-label={i.label} value={text ?? (value ?? "")} placeholder={i.optional ? "Not set" : ""} onChange={(e) => setText(e.target.value)} onBlur={done} onKeyDown={(e) => { if (e.key === "Enter") done(); if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); const s = i.step ?? 1; onChange(Math.min(i.hi ?? Infinity, Math.max(i.lo ?? -Infinity, Number(text ?? value ?? 0) + (e.key === "ArrowUp" ? s : -s)))); setText(null); } }} />;
}

function LineInput({ value, onChange, label, placeholder, rows }: { value: string; onChange: (v: string) => void; label: string; placeholder?: string; rows: number }) {
  const [text, setText] = useState<string | null>(null), done = () => { if (text !== null) onChange(text); setText(null); };
  return <textarea className="input" rows={rows} aria-label={label} placeholder={placeholder} value={text ?? value} spellCheck={false} onChange={(e) => setText(e.target.value)} onBlur={done} onKeyDown={(e) => { if (e.key === "Enter" && (rows < 3 || e.metaKey || e.ctrlKey)) { e.preventDefault(); done(); } }} />;
}

export function NamesInput({ value, onChange, label }: { value: string[]; onChange: (v: string[]) => void; label: string }) {
  const [text, setText] = useState("");
  const add = () => { const more = text.toUpperCase().split(/[\s,;]+/).filter(Boolean); if (more.length) onChange([...new Set([...value, ...more])]); setText(""); };
  return <div className="tokens rs-names">{value.map((v) => <span key={v} className="token">{v}<button type="button" aria-label={`Take out ${v}`} onClick={() => onChange(value.filter((x) => x !== v))}><X size={11} /></button></span>)}
    <input aria-label={label} value={text} placeholder={value.length ? "" : "AAPL, MSFT"} onChange={(e) => setText(e.target.value)} onBlur={add} onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); add(); } if (e.key === "Backspace" && !text) onChange(value.slice(0, -1)); }} /></div>;
}

type Idea = { name: string; cols: string[] };
export const readIdeas = (text: string): Idea[] => text.split("\n").filter((l) => l.includes("=")).map((l) => { const [name, rest = ""] = l.split("="); return { name: (name ?? "").trim(), cols: rest.split(",").map((c) => c.trim()).filter(Boolean) }; });
const writeIdeas = (ideas: Idea[]) => ideas.map((i) => `${i.name} = ${i.cols.join(", ")}`).join("\n");

/** Ideas and the questions that measure each. Scores made on the Data page are offered as a start. */
function Ideas({ table, value, onChange }: { table: Table; value: string; onChange: (v: string) => void }) {
  const ideas = readIdeas(value), made = table.columns.filter((c) => c.from?.length), scales = table.columns.filter((c) => c.kind === "scale" || c.kind === "number" || c.kind === "yesno");
  const set = (n: number, i: Idea | null) => onChange(writeIdeas(i ? ideas.map((x, k) => (k === n ? i : x)) : ideas.filter((_, k) => k !== n)));
  const taken = new Set(ideas.flatMap((i) => i.cols));
  return (
    <div className="rs-ideas">
      {ideas.map((i, n) => (
        <div key={n} className="rs-idea"><div><input className="input sm" aria-label="Name of the idea" defaultValue={i.name} onBlur={(e) => set(n, { ...i, name: e.target.value.replace(/[=,\n]/g, " ").trim() || `Idea ${n + 1}` })} /><button type="button" className="btn icon sm ghost" aria-label={`Take out ${i.name}`} onClick={() => set(n, null)}><X size={13} /></button></div>
          <ColumnsPick label={i.name} columns={scales.filter((c) => i.cols.includes(c.key) || !taken.has(c.key))} value={i.cols} onChange={(cols) => set(n, { ...i, cols })} /></div>))}
      <div className="rs-row">
        <button type="button" className="btn sm" onClick={() => onChange(writeIdeas([...ideas, { name: `Idea ${ideas.length + 1}`, cols: [] }]))}><Plus size={13} />Add an idea</button>
        {!ideas.length && made.length ? <button type="button" className="btn sm ghost" onClick={() => onChange(writeIdeas(made.map((c) => ({ name: c.label, cols: c.from ?? [] }))))}>Use my {made.length} scores</button> : null}
      </div>
    </div>
  );
}

const readArrows = (text: string): [string, string][] => text.split("\n").filter((l) => l.includes("->")).map((l) => l.split("->").map((x) => x.trim()) as [string, string]);

function Arrows({ model, value, onChange }: { model: string; value: string; onChange: (v: string) => void }) {
  const names = readIdeas(model).map((i) => i.name), arrows = readArrows(value), [from, setFrom] = useState(""), [to, setTo] = useState("");
  const put = (a: [string, string][]) => onChange(a.map(([x, y]) => `${x} -> ${y}`).join("\n"));
  const pick = (v: string, on: (v: string) => void, label: string) => <select className="input sm" aria-label={label} value={v} onChange={(e) => on(e.target.value)}><option value="">{label}</option>{names.map((n) => <option key={n}>{n}</option>)}</select>;
  if (names.length < 2) return <p className="rs-faint">Add two ideas first</p>;
  return (
    <div className="rs-ideas">
      {arrows.map(([x, y], n) => <span key={`${x}${y}`} className="rs-token"><span>{x} <ArrowRight size={11} aria-label="leads to" /> {y}</span><button type="button" aria-label={`Take out the arrow from ${x} to ${y}`} onClick={() => put(arrows.filter((_, k) => k !== n))}><X size={11} /></button></span>)}
      <div className="rs-row">{pick(from, setFrom, "From")}{pick(to, setTo, "To")}<button type="button" className="btn sm" disabled={!from || !to || from === to || arrows.some(([x, y]) => x === from && y === to)} onClick={() => { put([...arrows, [from, to]]); setTo(""); }}>Add</button></div>
    </div>
  );
}

/** What leads to what, among the columns and anything else the reader names. */
function Drawing({ table, value, onChange }: { table?: Table; value: string; onChange: (v: string) => void }) {
  const arrows = readArrows(value), [from, setFrom] = useState(""), [to, setTo] = useState(""), names = [...new Set([...arrows.flat(), ...(table?.columns ?? []).filter((c) => c.kind !== "text" && c.kind !== "id").map((c) => c.label)])];
  const put = (a: [string, string][]) => onChange(a.map(([x, y]) => `${x} -> ${y}`).join("\n")), tidy = (v: string) => v.replace(/->|\n/g, " ").trim(), ready = tidy(from) && tidy(to) && tidy(from) !== tidy(to) && !arrows.some(([x, y]) => x === tidy(from) && y === tidy(to));
  const add = () => { if (!ready) return; put([...arrows, [tidy(from), tidy(to)]]); setFrom(""); setTo(""); };
  return (
    <form className="rs-ideas" onSubmit={(e) => { e.preventDefault(); add(); }}>
      <datalist id="rs-drawn">{names.map((n) => <option key={n} value={n} />)}</datalist>
      {arrows.map(([x, y], n) => <span key={`${x}>${y}`} className="rs-token"><span>{x} <ArrowRight size={11} aria-label="leads to" /> {y}</span><button type="button" aria-label={`Take out the arrow from ${x} to ${y}`} onClick={() => put(arrows.filter((_, k) => k !== n))}><X size={11} /></button></span>)}
      <div className="rs-row rs-arrow-in"><input className="input sm" list="rs-drawn" aria-label="From" placeholder="This" value={from} onChange={(e) => setFrom(e.target.value)} /><ArrowRight size={13} aria-hidden /><input className="input sm" list="rs-drawn" aria-label="To" placeholder="moves this" value={to} onChange={(e) => setTo(e.target.value)} /><button className="btn sm" disabled={!ready}>Add</button></div>
    </form>
  );
}
