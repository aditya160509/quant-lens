"use client";

import { Ideas } from "../Honest";
import { ParamButton, asPreviewed } from "../views/sweep/ParamPanel";
import { BookOpen, Eye, EyeOff, Search, Trash2, X } from "@/kit/icons";
import { useMemo, useRef, useState, type ReactNode, type SyntheticEvent } from "react";
import { copyText, studio, type Compiled } from "../api";
import { GroupEditor, groupFormula, toGroup, traced } from "./BlockRows";
import type { Group } from "./blocks";
import { AddMenu, EXITS, FieldSection, LIMITS, Num, RISK, Row, Section } from "./fields";
import { BLANK_TREE, TreeEditor } from "./TreeEditor";
import { fail, OPTIONAL_ROLES, ROLES, type Loaded, type Spec, type Values } from "./strategySpec";
import { Truth, TraceContext, useTrace, Value, type Trace } from "./trace";

export type Reference = { name: string; doc: string; example?: string; args?: string[] };
export type Mode = "blocks" | "formula" | "english";
export type Highlight = { role: string; dates: string[] };
type Proposal = { fields: Record<string, string>; exits: Record<string, number>; unmatched: string[]; assumptions?: { word: string; start: number; end: number; meaning: string; formula: string }[]; restated?: string };
type Finding = Compiled["findings"][number];

const SIZING: [string, string][] = [["equal", "Equal share"], ["pct_equity", "% of equity"], ["risk", "Risk per trade"], ["vol_target", "Volatility target"], ["score", "Weight by score"], ["kelly", "Kelly, capped"], ["cash", "Fixed $"], ["shares", "Fixed shares"]];
const SIZE_LABEL: Record<string, string> = { shares: "Shares", cash: "Dollars", vol_target: "Annual volatility", kelly: "Cap" };
const words = (role: string) => ROLES.find((r) => r[0] === role)?.[1] ?? role;

function Findings({ list }: { list: Finding[] }) {
  return <>{list.map((f, i) => <p key={i} className={`bd-find ${f.severity}`}><b>{f.severity === "error" ? "Error" : "Warning"}</b>{f.token ? <code>{f.token}</code> : null}{f.message}</p>)}</>;
}

/** The strategy as one inspector: rules, exits, sizing, risk, limits, inputs and notes, one line a setting. */
export function RuleBoard({ spec, edit, mode, setMode, compiled, symbol, years, paused, catalogue, reference, highlight, onHighlight, focus, onLift, onFind, onDev, loaded, hidden }: {
  spec: Spec; edit: (next: Partial<Spec>) => void; mode: Mode; setMode: (m: Mode) => void; compiled: Compiled | null; symbol: string; years: number; paused: string | null; catalogue: string[]; reference: Reference[];
  highlight: Highlight | null; onHighlight: (h: Highlight | null) => void; focus: { current: { role: string; start: number; end: number } | null }; onLift: () => void; onFind: () => void; onDev: () => void; loaded: Loaded | null; hidden?: boolean;
}) {
  const [roles, setRoles] = useState<string[]>([]); // optional rules opened but still empty
  const [guide, setGuide] = useState(false);
  const code = !!spec.code.trim() && !spec.tree, groups = (spec.groups ?? {}) as Record<string, Group>;
  const blank = ROLES.every(([r]) => !(spec[r] as string).trim());
  const findings = (role: string) => (blank && !code ? [] : compiled?.findings.filter((f) => f.role === role) ?? []);
  const treeOf = (role: string): Group => groups[role] ?? toGroup(spec[role] as string) ?? { op: "all", items: [{ rule: spec[role] as string, enabled: !!(spec[role] as string).trim() }] };
  const live = !spec.tree && !code;
  const wanted = useMemo(() => (live ? [...new Set(ROLES.flatMap(([r]) => { const text = (spec[r] as string).trim(); return text ? [text, ...(mode === "blocks" ? traced(treeOf(r)) : [])] : []; }))].slice(0, 60) : []), [spec, mode, live]); // eslint-disable-line react-hooks/exhaustive-deps
  const trace = useTrace(spec, symbol.trim().toUpperCase(), years, wanted, !!compiled?.ok && !hidden);
  const ctx = useMemo(() => ({ trace, paused }), [trace, paused]);
  const track = (role: string) => (e: SyntheticEvent<HTMLTextAreaElement>) => { const t = e.currentTarget; focus.current = { role, start: t.selectionStart, end: t.selectionEnd }; };
  const pickMode = (m: Mode | "tree") => {
    if (m === "tree") { if (!spec.tree && (!code || window.confirm("Replace the Python with an allocation tree? Undo brings it back."))) void studio<{ code: string }>("POST", "/build/tree", BLANK_TREE).then((r) => edit({ tree: BLANK_TREE, code: r.code }), fail); return; }
    if (spec.tree) edit({ tree: null, code: "" });
    setMode(m);
  };
  const insert = (r: Reference) => {
    const f = focus.current, text = r.example ?? r.name;
    if (!f) return void copyText(text);
    const cur = spec[f.role] as string;
    edit({ [f.role]: cur.slice(0, f.start) + text + cur.slice(f.end) });
  };
  const current = spec.tree ? "tree" : mode;
  return (
    <TraceContext.Provider value={ctx}>
      <div className="rb">
        <div className="rb-head">
          <span className="ch-seg" role="group" aria-label="Rule editor">{([["blocks", "Blocks"], ["formula", "Formula"], ["english", "English"], ["tree", "Allocation"]] as const).map(([m, l]) => <button key={m} type="button" aria-pressed={current === m} onClick={() => pickMode(m)}>{l}</button>)}</span>
          <span className="ch-gap" />
          <button type="button" className="ch-btn" title="Find rules" aria-label="Find rules" onClick={onFind}><Search size={15} /></button>
          <button type="button" className="ch-btn" title="Functions" aria-label="Functions" aria-pressed={guide} onClick={() => setGuide((g) => !g)}><BookOpen size={15} /></button>
        </div>
        <div className="rb-body">
          {guide ? <Functions reference={reference} onPick={insert} onClose={() => setGuide(false)} /> : null}
          {code ? <div className="rb-code"><p>{blank ? "This strategy runs Python." : "This strategy runs Python. Its rules are kept but not used."}</p><button type="button" className="btn sm bd-ui" onClick={onDev}>Open in Dev</button>{blank ? null : <button type="button" className="btn sm" onClick={() => edit({ code: "", files: {} })}>Use the rules</button>}</div> : null}
          {spec.tree ? <TreeEditor tree={spec.tree} suggestions={catalogue} onChange={(tree, next) => edit({ tree, code: next })} /> : null}
          {mode === "english" && !spec.tree ? <English spec={spec} edit={edit} catalogue={catalogue} onUsed={() => setMode("formula")} /> : null}
          {mode === "english" || spec.tree || (code && blank) ? null : <div className="rb-rules" data-unused={code || undefined}>
            {ROLES.map(([role, label]) => {
              const optional = OPTIONAL_ROLES.some(([r]) => r === role), text = (spec[role] as string).trim();
              if (optional && !text && !roles.includes(role)) return null;
              const blocks = mode === "blocks" && role !== "score" && role !== "scale_in";
              const dropGroup = () => { const { [role]: _, ...rest } = groups; return rest; };
              return (
                <div key={role} className="rb-rule" data-role={role}>
                  <header>
                    {text && role !== "score" && (!blocks || treeOf(role).items.length > 1) ? <Truth of={text} /> : null}<label htmlFor={`r-${role}`}>{label}</label>
                    <Rate role={role} text={text} trace={trace} on={highlight?.role === role} onShow={onHighlight} />
                    {optional ? <button type="button" className="icon-btn" aria-label={`Remove ${label}`} title="Remove" onClick={() => { setRoles((x) => x.filter((r) => r !== role)); edit({ [role]: "", groups: dropGroup() }); }}><X size={13} /></button> : null}
                  </header>
                  {blocks ? <GroupEditor id={`b-${role}`} group={treeOf(role)} suggestions={catalogue} onChange={(g) => edit({ [role]: groupFormula(g), groups: { ...groups, [role]: g } })} />
                    : <span className="gx-side"><textarea id={`r-${role}`} className="input" spellCheck={false} rows={1} placeholder={role === "market_filter" ? "market > sma(market, 200)" : "close > sma(close, 200)"} value={spec[role] as string} onSelect={track(role)} onFocus={track(role)} onChange={(e) => edit({ [role]: e.target.value, ...(role in groups ? { groups: dropGroup() } : {}) })} />{role === "score" ? <Value of={text} /> : null}</span>}
                  {role === "scale_in" && text ? <Row label="Most fills in one position"><Num label="Most fills in one position" value={spec.max_entries ?? 3} onChange={(v) => edit({ max_entries: Math.max(1, Math.min(20, Math.round(v ?? 1))) })} /></Row> : null}
                  {role === "market_filter" && text ? <Row label="Else hold"><input className="input" aria-label="Symbol held while the market rule is false" placeholder="cash" value={spec.defensive ?? ""} onChange={(e) => edit({ defensive: e.target.value.toUpperCase() })} /></Row> : null}
                  <Findings list={findings(role)} />
                </div>
              );
            })}
            <Findings list={[...findings("spec"), ...findings("blocks")]} />
            <div className="rb-more">{OPTIONAL_ROLES.filter(([r]) => !(spec[r] as string).trim() && !roles.includes(r)).map(([r, l]) => <button key={r} type="button" className="rb-add" onClick={() => setRoles((x) => [...x, r])}>{l}</button>)}</div>
          </div>}
          <FieldSection id="bd-exits" title="Exits" add="Add an exit" fields={EXITS} values={spec.exits} off={0} onChange={(v) => edit({ exits: v as Values })} />
          {spec.tree ? null : <Section title="Sizing">
            <Row label="Position size"><select className="input" aria-label="Position size" value={spec.sizing.mode} onChange={(e) => edit({ sizing: { ...spec.sizing, mode: e.target.value } })}>{SIZING.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Row>
            {spec.sizing.mode === "equal" || spec.sizing.mode === "score" ? null : <Row label={SIZE_LABEL[spec.sizing.mode] ?? "Share"}><Num label={SIZE_LABEL[spec.sizing.mode] ?? "Share"} pct={spec.sizing.mode !== "cash" && spec.sizing.mode !== "shares"} value={spec.sizing.value} onChange={(v) => edit({ sizing: { ...spec.sizing, value: v ?? 0 } })} /></Row>}
            <Row label="Max positions"><Num label="Max positions" value={spec.sizing.max_positions} onChange={(v) => edit({ sizing: { ...spec.sizing, max_positions: v ?? 0 } })} /></Row>
            <Row label="Enter on"><select className="input" aria-label="Enter on" value={spec.frequency ?? "daily"} onChange={(e) => edit({ frequency: e.target.value })}><option value="daily">Every session</option><option value="week_start">First of the week</option><option value="month_start">First of the month</option></select></Row>
          </Section>}
          <FieldSection title="Risk" add="Add a risk rule" fields={RISK} values={spec.risk ?? {}} off={0} onChange={(v) => edit({ risk: v as Values })} />
          <FieldSection title="Walk away if" add="Add a limit" fields={LIMITS} values={spec.limits} off={null} onChange={(v) => edit({ limits: v as Record<string, number | null> })} />
          <Inputs spec={spec} edit={edit} compiled={compiled} onAdd={onLift} strategyId={loaded?.id} symbol={symbol} years={years} />
          <Section title="Notes">
            {loaded?.id ? <div className="rb-idea"><span>Idea</span><Ideas sid={loaded.id} /></div> : null}
            {([["hypothesis", "Hypothesis"], ["regime_claim", "Regime it should work in"], ["notes", "Decisions"]] as const).filter(([k]) => k !== "hypothesis" || !loaded?.id || spec.hypothesis).map(([k, l]) => (
              <label key={k} className="rb-note"><span>{l}{k === "regime_claim" && loaded?.regime_written_after ? <b>written after a backtest</b> : null}</span><textarea className="input" rows={1} value={spec[k]} onChange={(e) => edit({ [k]: e.target.value })} /></label>))}
          </Section>
        </div>
      </div>
    </TraceContext.Provider>
  );
}

/** How often the rule is true on the preview name, and a switch that shades those bars on the chart. */
function Rate({ role, text, trace, on, onShow }: { role: string; text: string; trace: Trace | null; on: boolean; onShow: (h: Highlight | null) => void }) {
  const values = role === "score" ? undefined : trace?.values[text];
  const hit = useMemo(() => { if (!values || !trace) return null; let n = 0; const dates: string[] = []; values.forEach((v, i) => { if (v == null) return; n++; if (v > 0) dates.push(trace.dates[i]!); }); return { n, dates }; }, [values, trace]);
  if (!hit?.n) return <span className="ch-gap" />;
  const share = hit.dates.length / hit.n, always = share === 1, never = share === 0;
  return <>
    <span className="rb-rate" data-warn={always || never || undefined} title={never ? undefined : `Last true on ${hit.dates.at(-1)}`}>{always ? "always true" : never ? "never true" : `${share < 0.01 ? "<1" : Math.round(share * 100)}% of bars`}</span>
    {never ? null : <button type="button" className="icon-btn" aria-pressed={on} aria-label={`Show ${words(role)} on the chart`} title={on ? "Hide on the chart" : "Show on the chart"} onClick={() => onShow(on ? null : { role, dates: hit.dates })}>{on ? <Eye size={14} /> : <EyeOff size={14} />}</button>}
  </>;
}

/** Named numbers in the rules, with the range a sweep tries. */
function Inputs({ spec, edit, compiled, onAdd, strategyId, symbol, years }: { spec: Spec; edit: (next: Partial<Spec>) => void; compiled: Compiled | null; onAdd: () => void; strategyId?: string; symbol: string; years: number }) {
  const own = Object.entries(spec.params), code = Object.entries(compiled?.parameters ?? {}).filter(([k]) => !(k in spec.params));
  const sweep = own.reduce((n, [, p]) => (p.min != null && p.max != null && p.step ? n * (Math.floor((p.max - p.min) / p.step + 1e-9) + 1) : n), own.length ? 1 : 0);
  const set = (k: string, next: object) => edit({ params: { ...spec.params, [k]: { ...spec.params[k]!, ...next } } });
  return (
    <Section id="bd-params" title="Inputs" note={sweep > 1 ? <span className="rb-rate">{sweep.toLocaleString()} settings in a sweep</span> : null} add={<AddMenu label="Add an input" items={[{ key: "lift", label: "Name an input…", run: onAdd }]} />}>
      {own.length + code.length ? <table className="rb-inputs">
        <thead><tr><th>Name</th><th>Value</th><th>Min</th><th>Max</th><th>Step</th><th>Log</th><th aria-label="Remove" /></tr></thead>
        <tbody>
          {own.map(([k, p]) => <tr key={k}><th scope="row"><ParamButton className="rb-move" title={`Move ${k}`} payload={asPreviewed(spec, symbol, years, strategyId)} params={spec.params} start={k} onUse={(n, value) => set(n, { value })}><code>{k}</code></ParamButton></th>
            <td><Num label={`${k} value`} value={p.value} onChange={(v) => set(k, { value: v ?? 0 })} /></td>
            {(["min", "max", "step"] as const).map((f) => <td key={f}><Num label={`${k} ${f}`} value={p[f]} empty onChange={(v) => set(k, { [f]: v })} /></td>)}
            <td><input type="checkbox" aria-label={`Search ${k} on a log scale`} checked={!!p.log} onChange={(e) => set(k, { log: e.target.checked })} /></td>
            <td><button type="button" className="icon-btn" aria-label={`Remove ${k}`} title="Remove" onClick={() => { const { [k]: _, ...rest } = spec.params; edit({ params: rest }); }}><Trash2 size={13} /></button></td></tr>)}
          {code.map(([k, p]) => <tr key={k} data-code title="Set in the code"><th scope="row"><code>{k}</code></th><td>{p.value}</td><td>{p.min ?? "–"}</td><td>{p.max ?? "–"}</td><td>{p.step ?? "–"}</td><td /><td /></tr>)}
        </tbody>
      </table> : null}
    </Section>
  );
}

/** Words to rules: what was understood is marked in the sentence and shown as conditions before it is used. */
function English({ spec, edit, catalogue, onUsed }: { spec: Spec; edit: (next: Partial<Spec>) => void; catalogue: string[]; onUsed: () => void }) {
  const [text, setText] = useState("");
  const [got, setGot] = useState<Proposal | { error: string } | null>(null);
  const read = () => void studio<Proposal>("POST", "/plain-english", { text }).then(setGot, (e) => setGot({ error: e instanceof Error ? e.message : "Failed" }));
  const p = got && !("error" in got) ? got : null;
  const said = (q: Proposal) => {
    const marks = [...(q.assumptions ?? []).map((a) => ({ ...a, kind: "assumed" })), ...q.unmatched.flatMap((w) => { const i = text.toLowerCase().indexOf(w.toLowerCase()); return i < 0 ? [] : [{ word: w, start: i, end: i + w.length, meaning: "not understood", formula: "", kind: "ignored" }]; })].sort((a, b) => a.start - b.start);
    const out: ReactNode[] = []; let at = 0;
    for (const m of marks) { if (m.start < at) continue; out.push(text.slice(at, m.start), <mark key={m.start} data-kind={m.kind} title={m.formula ? `${m.meaning}: ${m.formula}` : m.meaning}>{text.slice(m.start, m.end)}</mark>); at = m.end; }
    return [...out, text.slice(at)];
  };
  return (
    <div className="rb-rules">
      <textarea className="input rb-say" rows={3} aria-label="Describe the strategy" placeholder="buy when the 50 day sma crosses above the 200 day sma; sell when rsi(2) above 70; stop 8%" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && text.trim() && !e.metaKey && !e.ctrlKey) { e.preventDefault(); read(); } }} />
      <div className="rb-acts">
        <button type="button" className="btn sm" disabled={!text.trim()} onClick={read}>Translate</button>
        {p ? <button type="button" className="btn sm primary" onClick={() => { edit({ ...p.fields, groups: Object.fromEntries(Object.entries((spec.groups ?? {}) as object).filter(([k]) => !(k in p.fields))), exits: { ...spec.exits, ...p.exits } }); setGot(null); onUsed(); }}>Use this rule</button> : null}
      </div>
      {got && "error" in got ? <p className="bd-find error"><b>Not understood</b>{got.error}</p> : null}
      {p ? <>
        <p className="bd-said">{said(p)}</p>
        {p.assumptions?.map((a) => <p key={a.start} className="bd-find"><b>{a.word}</b>read as <code>{a.formula}</code></p>)}
        {Object.entries(p.fields).map(([k, v]) => <div key={k} className="rb-rule"><header><label>{words(k)}</label></header>
          <GroupEditor id={`p-${k}`} group={toGroup(v) ?? { op: "all", items: [{ rule: v, enabled: true }] }} suggestions={catalogue} onChange={(g) => setGot({ ...p, fields: { ...p.fields, [k]: groupFormula(g) } })} /></div>)}
        {Object.entries(p.exits).map(([k, v]) => <Row key={k} label={EXITS.find((f) => f.key === k)?.label ?? k}><output>{k === "time_stop" ? v : `${+(v * 100).toFixed(2)}%`}</output></Row>)}
        {p.unmatched.length ? <p className="bd-find warning"><b>Ignored</b>{p.unmatched.join(", ")}</p> : null}
      </> : null}
    </div>
  );
}

/** Every function a rule can use; a click puts it at the cursor. */
function Functions({ reference, onPick, onClose }: { reference: Reference[]; onPick: (r: Reference) => void; onClose: () => void }) {
  const [q, setQ] = useState(""), box = useRef<HTMLInputElement>(null);
  const found = reference.filter((r) => !q || `${r.name} ${r.doc}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="rb-guide" onKeyDown={(e) => { if (e.key === "Escape") onClose(); }}>
      <input ref={box} autoFocus className="input" type="search" placeholder="Search functions" aria-label="Search functions" value={q} onChange={(e) => setQ(e.target.value)} />
      <div>{found.map((r) => <button key={r.name} type="button" title="Insert at the cursor" onMouseDown={(e) => e.preventDefault()} onClick={() => onPick(r)}><code>{r.args ? `${r.name}(${r.args.join(", ")})` : r.name}</code><span>{r.doc}</span></button>)}</div>
    </div>
  );
}

