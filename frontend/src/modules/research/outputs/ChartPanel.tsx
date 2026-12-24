"use client";

import { useMemo, useState, type ReactNode } from "react";
import toast from "react-hot-toast";
import { Link2, Plus, RotateCcw, Save, X } from "@/kit/icons";
import { SERIES } from "@/charts/core";
import type { Fn } from "@/kit/tableView";
import { FUNCTIONS, columnsOf, nameOf, profile, text, type Fields, type Row, type Transform, type Unit, type Where } from "./columns";
import { KIND_GROUPS, VIEW_LABEL, defaults, isLine, isSpread, viewsFor, type ExploreConfig, type RunRef, type Style, type ViewKind } from "./explore";
import "./chart-panel.css";

type Choice = [value: string, label: string];
const Line = ({ label, children }: { label: string; children: ReactNode }) => <label className="cp-line"><span>{label}</span>{children}</label>;
function Pick({ label, value, from, onChange, none }: { label: string; value?: string; from: Choice[]; onChange: (v: string | undefined) => void; none?: string }) {
  return <Line label={label}><select className="input sm" value={value ?? ""} onChange={(e) => onChange(e.target.value || undefined)}>{none !== undefined || value === undefined ? <option value="">{none ?? "Choose"}</option> : null}{from.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Line>;
}
const Switch = ({ label, on, onChange }: { label: string; on: boolean; onChange: (v: boolean) => void }) => <label className="cp-line"><span>{label}</span><input type="checkbox" className="switch" checked={on} onChange={(e) => onChange(e.target.checked)} /></label>;
/** Text that is kept when the field is left or Enter is pressed, so a half-written formula is not drawn. */
function Typed({ label, value, onChange, placeholder, number, wide }: { label: string; value?: string | number; onChange: (v: string) => void; placeholder?: string; number?: boolean; wide?: boolean }) {
  const [draft, setDraft] = useState<string | null>(null), done = () => { if (draft !== null && draft !== String(value ?? "")) onChange(draft); setDraft(null); };
  return <input className={`input sm${number ? " num" : ""}${wide ? " cp-wide" : ""}`} aria-label={label} placeholder={placeholder} inputMode={number ? "decimal" : undefined} spellCheck={false} value={draft ?? value ?? ""} onChange={(e) => setDraft(e.target.value)} onBlur={done} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); done(); } if (e.key === "Escape") { e.stopPropagation(); setDraft(null); } }} />;
}
const Group = ({ title, open, children }: { title: string; open?: boolean; children: ReactNode }) => <details className="cp-group" open={open}><summary>{title}</summary><div>{children}</div></details>;
const Chosen = ({ items, onRemove }: { items: Choice[]; onRemove: (v: string) => void }) => (items.length ? <div className="cp-chosen">{items.map(([v, l]) => <span key={v}>{l}<button type="button" aria-label={`Remove ${l}`} onClick={() => onRemove(v)}><X size={10} /></button></span>)}</div> : null);

const OPS: Choice[] = [["is", "is"], ["not", "is not"], ["has", "contains"], [">", "over"], [">=", "at least"], ["<", "under"], ["<=", "at most"]];
const REDUCE: Choice[] = [["mean", "Average"], ["median", "Middle"], ["sum", "Sum"], ["count", "Count"]];
const SHAPES: Choice[] = [["cumulative", "Running total"], ["change", "Change from the row before"], ["smooth", "Moving average"], ["rebase", "Start at 100"], ["zscore", "Z-score"], ["rank", "Rank"], ["log", "Logarithm"]];
const FORMS: Choice[] = [["pct", "Percent"], ["times", "Times"], ["money", "Money"], ["ratio", "0.00"], ["count", "1,234"]];
const SPANS: Choice[] = [["30", "Last month"], ["91", "3 months"], ["182", "6 months"], ["365", "Year"], ["1095", "3 years"], ["1825", "5 years"]];
const TONES = ["var(--accent)", ...SERIES, "var(--up)", "var(--down)", "var(--warn)", "var(--text-3)"];
const num = (v: string) => (v.trim() === "" || !Number.isFinite(Number(v)) ? undefined : Number(v));
const number = (v: string | undefined) => (v === undefined ? undefined : Number(v));

/** Everything about one chart, beside it. Each change draws at once. */
export function ChartPanel({ rows, raw, config: c, fields, errors, sources, runs, onChange, onClose, onReset, onTemplate, onLink, script }: {
  /** The rows after joins, formulas and filters, and before them. */
  rows: Row[]; raw: Row[]; config: ExploreConfig; fields?: Fields; errors: Record<string, string>;
  sources: { own: Choice[]; all: Choice[] }; runs: RunRef[];
  onChange: (c: ExploreConfig) => void; onClose: () => void; onReset: () => void; onTemplate: (name: string) => void; onLink: () => void;
  /** Offered where the lab can run a script on the run's tables. */
  script?: { said: string; error: string | null; line: number | null; busy: boolean };
}) {
  const base = rows.length ? rows : raw, p = profile(base), cols = Object.keys(p), k = c.kind, style = c.style ?? {}, [naming, setNaming] = useState<string | null>(null);
  const named = (list: string[]): Choice[] => list.map((x) => [x, nameOf(x, fields)]), nums = cols.filter((x) => p[x] === "number"), cats = cols.filter((x) => p[x] !== "number"), kinds = useMemo(() => new Set(viewsFor(base, fields)), [base, fields]);
  const set = (part: Partial<ExploreConfig>) => onChange({ ...c, ...part }), dress = (part: Partial<Style>) => { const next = Object.fromEntries(Object.entries({ ...style, ...part }).filter(([, v]) => v !== undefined && v !== "" && v !== false)) as Style; set({ style: Object.keys(next).length ? next : undefined }); };
  const change = (kind: ViewKind) => onChange({ ...defaults(base, kind, fields), source: c.source, python: c.python, name: c.name, also: c.also, runs: c.runs, formulas: c.formulas, where: c.where, style });
  const line = isLine(k), several = line || isSpread(k) || k === "radar" || k === "dumbbell" || (k === "heatmap" && !c.x), ys = c.ys ?? [], date = p[c.x ?? ""] === "date", spare = (list: string[]) => named(list.filter((x) => !ys.includes(x)));
  const series = c.group && line ? [...new Set(base.slice(0, 2000).map((r) => text(r[c.group!])))].slice(0, 8) : k === "bars" || isSpread(k) ? [] : ys.map((y) => nameOf(y, fields));
  const filters = c.where ?? [], made = c.formulas ?? [], filter = (i: number, w: Partial<Where>) => set({ where: filters.map((x, j) => (j === i ? { ...x, ...w } : x)) });
  const free = runs.filter((r) => !c.runs?.some((x) => x.id === r.id));
  return (
    <aside className="cp" aria-label="Chart settings">
      <div className="cp-top">
        <select className="input sm" aria-label="Chart" value={k} onChange={(e) => change(e.target.value as ViewKind)}>{KIND_GROUPS.map(([g, list]) => { const can = list.filter((x) => kinds.has(x) || x === k); return can.length ? <optgroup key={g} label={g}>{can.map((x) => <option key={x} value={x}>{VIEW_LABEL[x]}</option>)}</optgroup> : null; })}</select>
        <button type="button" className="icon-btn" aria-label="Copy a link to this chart" title="Copy link" onClick={onLink}><Link2 size={14} /></button>
        <button type="button" className="icon-btn" aria-label="Keep as a template" title="Keep as a template" onClick={() => setNaming("")}><Save size={14} /></button>
        <button type="button" className="icon-btn" aria-label="Back to the designed view" title="Reset" onClick={onReset}><RotateCcw size={14} /></button>
        <button type="button" className="icon-btn" aria-label="Close" title="Close" onClick={onClose}><X size={14} /></button></div>
      {naming !== null ? <form className="cp-pair" onSubmit={(e) => { e.preventDefault(); if (naming.trim()) { onTemplate(naming.trim()); setNaming(null); toast.success("Kept in View"); } }}><input className="input sm cp-wide" autoFocus aria-label="Template name" placeholder="Name" value={naming} onChange={(e) => setNaming(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.stopPropagation(); setNaming(null); } }} /><button className="btn sm" disabled={!naming.trim()}>Keep</button></form> : null}
      {c.name !== undefined ? <Line label="Name"><Typed label="Name" value={c.name} onChange={(name) => set({ name })} /></Line> : null}
      {k !== "table" ? <Group title="Columns" open>
        {k !== "histogram" && !isSpread(k) ? <Pick label={k === "heatmap" || k === "pivot" ? "Columns" : line || k === "scatter" || k === "bars" ? "Across" : "Names"} value={c.x} none={k === "heatmap" ? "Each value" : undefined} from={named(k === "scatter" ? nums : k === "pivot" ? cats : cols)} onChange={(x) => set({ x, ...(k === "heatmap" ? { ys: x ? ys.slice(0, 1) : nums.slice(0, 8) } : {}) })} /> : null}
        {several ? <><Chosen items={named(ys)} onRemove={(y) => set({ ys: ys.filter((x) => x !== y), left: c.left?.filter((x) => x !== y) })} />
          {spare(nums).length ? <Pick label="Add" value={undefined} from={spare(nums)} onChange={(y) => (y ? set({ ys: k === "dumbbell" ? [...ys, y].slice(-2) : [...ys, y] }) : undefined)} /> : null}</> : <Pick label={k === "treemap" ? "Area" : "Value"} value={ys[0]} from={named(nums)} onChange={(y) => (y ? set({ ys: [y] }) : undefined)} />}
        {line || isSpread(k) || k === "scatter" || k === "heatmap" || k === "treemap" || k === "pivot" ? <Pick label={k === "heatmap" || k === "pivot" ? "Rows" : line ? "One line for each" : k === "treemap" ? "Group" : k === "scatter" ? "Colour" : "One row for each"} value={c.group} none={k === "heatmap" || k === "pivot" || k === "treemap" ? undefined : "None"} from={named(k === "heatmap" ? cols : cats)} onChange={(group) => set({ group })} /> : null}
        {k === "scatter" ? <Pick label="Size" value={c.size} none="Same" from={named(nums)} onChange={(size) => set({ size })} /> : null}
        {k === "treemap" ? <Pick label="Colour" value={c.color} none="None" from={named(nums)} onChange={(color) => set({ color })} /> : null}
        {cats.length && k !== "pivot" ? <Pick label="One chart for each" value={c.facet} none="None" from={named(cats)} onChange={(facet) => set({ facet })} /> : null}
        {(k === "line" || k === "step") && date && !c.group && ys.length > 1 ? <Pick label="Second scale" value={c.left?.[0]} none="None" from={named(ys)} onChange={(y) => set({ left: y ? [y] : undefined })} /> : null}
      </Group> : null}
      <Group title="Data" open={k === "table" || c.source === "python"}>
        {sources.own.length + sources.all.length > 1 || script ? <Line label="From"><select className="input sm" value={c.source ?? sources.own[0]?.[0] ?? ""} onChange={(e) => onChange(e.target.value === "python" ? { kind: "table", source: "python", python: c.python ?? `tables["${c.source ?? sources.own[0]?.[0] ?? sources.all[0]?.[0] ?? "edge"}"].tail(20)`, name: c.name, style } : { kind: c.kind, source: e.target.value, name: c.name, style })}>{sources.own.length ? <optgroup label="This card">{sources.own.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</optgroup> : null}{sources.all.length ? <optgroup label="Every output">{sources.all.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</optgroup> : null}{script ? <option value="python">Python</option> : null}</select></Line> : null}
        {c.source === "python" && script ? <Code key={c.python} value={c.python ?? ""} tables={[...sources.own, ...sources.all].map(([v]) => v)} onRun={(python) => set({ python })} {...script} /> : null}
        <Chosen items={(c.also ?? []).map((x) => [x, [...sources.own, ...sources.all].find(([v]) => v === x)?.[1] ?? x])} onRemove={(x) => set({ also: c.also?.filter((y) => y !== x) })} />
        {sources.all.length ? <Pick label="Join" value={undefined} none="Another output" from={[...sources.own, ...sources.all].filter(([v]) => v !== (c.source ?? sources.own[0]?.[0]) && !c.also?.includes(v))} onChange={(x) => (x ? set({ also: [...(c.also ?? []), x] }) : undefined)} /> : null}
        <Chosen items={(c.runs ?? []).map((r) => [r.id, r.name])} onRemove={(id) => set({ runs: c.runs?.filter((r) => r.id !== id) })} />
        {free.length && (c.runs?.length ?? 0) < 7 ? <Pick label="Compare" value={undefined} none="Another run" from={free.map((r) => [r.id, r.name])} onChange={(id) => { const r = runs.find((x) => x.id === id); if (r) set({ runs: [...(c.runs ?? []), r] }); }} /> : null}
        {filters.map((w, i) => <div key={i} className="cp-rule"><select className="input sm" aria-label="Column" value={w.col} onChange={(e) => filter(i, { col: e.target.value })}>{named(columnsOf(raw).concat(made.map((f) => f.name))).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select><select className="input sm" aria-label="Test" value={w.op} onChange={(e) => filter(i, { op: e.target.value as Where["op"] })}>{OPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select><Typed label="Value" value={w.value} onChange={(value) => filter(i, { value })} /><button type="button" className="icon-btn" aria-label="Remove filter" onClick={() => set({ where: filters.filter((_, j) => j !== i) })}><X size={11} /></button></div>)}
        {made.map((f, i) => <div key={i} className="cp-rule" data-made><Typed label="Name" placeholder="Name" value={f.name} onChange={(name) => set({ formulas: made.map((x, j) => (j === i ? { ...x, name } : x)), ys: ys.map((y) => (y === f.name ? name : y)) })} /><Typed label="Formula" placeholder={`${nums[0] ?? "value"} / 2`} value={f.expr} onChange={(expr) => set({ formulas: made.map((x, j) => (j === i ? { ...x, expr } : x)), ...(!ys.includes(f.name) && f.name && several ? { ys: [...ys, f.name] } : {}) })} /><button type="button" className="icon-btn" aria-label="Remove column" onClick={() => set({ formulas: made.filter((_, j) => j !== i), ys: ys.filter((y) => y !== f.name) })}><X size={11} /></button>{errors[f.name] ? <em role="alert">{errors[f.name]}</em> : null}</div>)}
        <div className="cp-pair"><button type="button" className="btn sm ghost" onClick={() => set({ where: [...filters, { col: cats[0] ?? cols[0], op: "is", value: "" }] })}><Plus size={12} />Filter</button><button type="button" className="btn sm ghost" title={`Functions: ${FUNCTIONS.join(", ")}`} onClick={() => set({ formulas: [...made, { name: `Column ${made.length + 1}`, expr: "" }] })}><Plus size={12} />Formula</button></div>
      </Group>
      {k !== "table" ? <><Group title="Shape">
        {cats.length && k !== "pivot" && !c.group ? <Pick label="Combine rows by" value={c.agg?.by} none="Nothing" from={named(cats)} onChange={(by) => set({ agg: by ? { by, fn: c.agg?.fn ?? "mean" } : undefined, ...(by && k !== "histogram" ? { x: by } : {}) })} /> : null}
        {c.agg || k === "pivot" ? <Pick label="Using" value={c.agg?.fn ?? c.fn ?? "median"} from={REDUCE} onChange={(fn) => (c.agg ? set({ agg: { by: c.agg.by, fn: (fn ?? "mean") as Fn } }) : set({ fn: fn as Fn }))} /> : null}
        {line ? <Pick label="Show as" value={c.transform === "none" ? undefined : c.transform} none="It is" from={SHAPES} onChange={(t) => set({ transform: t as Transform | undefined })} /> : null}
        {line && c.transform === "smooth" ? <Line label="Over"><Typed number label="Rows in the average" value={c.window ?? 20} onChange={(v) => set({ window: Math.max(2, Math.round(num(v) ?? 20)) })} /></Line> : null}
        {line && date ? <Pick label="Dates" value={c.range ? String(c.range) : undefined} none="All" from={SPANS} onChange={(v) => set({ range: number(v) })} /> : null}
        {["bars", "hbars", "rank", "box", "violin", "dots"].includes(k) ? <Pick label="Order" value={c.sort === "none" ? undefined : c.sort} none="As it came" from={[["desc", "Highest first"], ["asc", "Lowest first"]]} onChange={(v) => set({ sort: (v ?? "none") as ExploreConfig["sort"] })} /> : null}
        {["bars", "hbars", "rank", "dumbbell", "waterfall", "heatmap"].includes(k) ? <Line label="Most rows"><Typed number label="Most rows" value={c.limit ?? 40} onChange={(v) => set({ limit: num(v) ? Math.max(1, Math.round(num(v)!)) : undefined })} /></Line> : null}
        <Switch label="Table beside it" on={Boolean(c.split)} onChange={(split) => set({ split })} />
      </Group>
      <Group title="Look">
        <Line label="Title"><Typed label="Title" value={style.title} onChange={(title) => dress({ title })} /></Line>
        {k !== "histogram" && !isSpread(k) ? <Line label="Name across"><Typed label="Name across" placeholder={nameOf(c.x ?? "", fields)} value={style.x} onChange={(x) => dress({ x })} /></Line> : null}
        <Line label="Name up"><Typed label="Name up" placeholder={ys.map((y) => nameOf(y, fields)).join(", ")} value={style.y} onChange={(y) => dress({ y })} /></Line>
        {line || k === "bars" || k === "scatter" ? <Line label="From, to"><span className="cp-two"><Typed number label="Lowest" placeholder="Auto" value={style.min} onChange={(v) => dress({ min: num(v) })} /><Typed number label="Highest" placeholder="Auto" value={style.max} onChange={(v) => dress({ max: num(v) })} /></span></Line> : null}
        {line || k === "scatter" ? <Switch label="Log scale" on={Boolean(style.log)} onChange={(log) => dress({ log })} /> : null}
        <Pick label="Numbers" value={style.as} none="Auto" from={FORMS} onChange={(as) => dress({ as: as as Unit | undefined })} />
        <Line label="Decimals"><Typed number label="Decimals" placeholder="Auto" value={style.digits} onChange={(v) => dress({ digits: num(v) === undefined ? undefined : Math.min(8, Math.max(0, Math.round(num(v)!))) })} /></Line>
        <Line label="Height"><Typed number label="Height" value={style.height ?? 280} onChange={(v) => dress({ height: num(v) ? Math.min(900, Math.max(120, num(v)!)) : undefined })} /></Line>
        {line || k === "scatter" || k === "bars" ? <Switch label="Label the points" on={Boolean(style.labels)} onChange={(labels) => dress({ labels })} /> : null}
        {line || k === "bars" ? <Switch label="Shade the range" on={!c.bare} onChange={(on) => set({ bare: on ? undefined : true })} /> : null}
        {k === "area" ? <Switch label="Green over zero, red under" on={Boolean(c.zeroFill)} onChange={(zeroFill) => set({ zeroFill })} /> : null}
        {series.map((s, i) => <div key={s} className="cp-line"><span>{s}</span><button type="button" className="cp-swatch" aria-label={`Colour of ${s}, next`} title="Next colour" style={{ background: style.colors?.[s] ?? (series.length === 1 ? TONES[0] : SERIES[i % SERIES.length]) }} onClick={() => { const now = TONES.indexOf(style.colors?.[s] ?? (series.length === 1 ? TONES[0] : SERIES[i % SERIES.length])); dress({ colors: { ...style.colors, [s]: TONES[(now + 1) % TONES.length] } }); }} /></div>)}
        <Line label="Mark a level"><span className="cp-two"><Typed number label="Level" value={c.ref?.y} onChange={(v) => set({ ref: num(v) === undefined ? undefined : { y: num(v)!, note: c.ref?.note } })} /><Typed label="Name of the level" placeholder="Name" value={c.ref?.note} onChange={(note) => (c.ref ? set({ ref: { ...c.ref, note: note || undefined } }) : undefined)} /></span></Line>
        {line ? <>{(style.notes ?? []).map((n, i) => <div key={i} className="cp-rule" data-made><Typed label="At" placeholder={date ? "2020-03-16" : "At"} value={n.at} onChange={(at) => dress({ notes: style.notes!.map((x, j) => (j === i ? { ...x, at } : x)) })} /><Typed label="Note" placeholder="Note" value={n.text} onChange={(t) => dress({ notes: style.notes!.map((x, j) => (j === i ? { ...x, text: t } : x)) })} /><button type="button" className="icon-btn" aria-label="Remove note" onClick={() => dress({ notes: style.notes!.filter((_, j) => j !== i) })}><X size={11} /></button></div>)}
          <button type="button" className="btn sm ghost" style={{ justifySelf: "start" }} onClick={() => dress({ notes: [...(style.notes ?? []), { at: "", text: "" }] })}><Plus size={12} />Note</button></> : null}
      </Group></> : null}
    </aside>
  );
}

/** A script on the run's tables. Its last line, or a variable called out, is what the card shows. */
function Code({ value, tables, onRun, said, error, line, busy }: { value: string; tables: string[]; onRun: (code: string) => void; said: string; error: string | null; line: number | null; busy: boolean }) {
  const [code, setCode] = useState(value);
  return <><textarea className="input cp-code" aria-label="Python" spellCheck={false} title={`tables: ${tables.join(", ")}`} value={code} onChange={(e) => setCode(e.target.value)} onKeyDown={(e) => {
    if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); e.stopPropagation(); onRun(code); }
    if (e.key === "Tab" && !e.shiftKey) { e.preventDefault(); const t = e.currentTarget, at = t.selectionStart; setCode(`${code.slice(0, at)}    ${code.slice(t.selectionEnd)}`); requestAnimationFrame(() => t.setSelectionRange(at + 4, at + 4)); }
  }} />{error ? <p role="alert">{line ? `Line ${line}: ` : ""}{error}</p> : null}{said ? <pre className="cp-said">{said}</pre> : null}<button type="button" className="btn sm" style={{ justifySelf: "start" }} disabled={busy} onClick={() => onRun(code)}>{busy ? "Running…" : "Run"}</button></>;
}
