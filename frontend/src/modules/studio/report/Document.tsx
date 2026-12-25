"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import toast from "react-hot-toast";
import { Upload, X } from "@/kit/icons";
import { cardId, placed } from "@/modules/research/cardPrefs";
import { Cell } from "@/modules/research/Cells";
import { out } from "@/modules/research/format";
import { layoutFor, type Item, type Section } from "@/modules/research/layouts";
import { OutputCard } from "@/modules/research/OutputCard";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { prefClasses, usePrefs } from "@/workspace/prefs";
import { studio } from "../api";
import { metaOf } from "../types";
import "./report.css";

type Placed = { id: string; span?: number };
type Kept = { firm: string; logo: string; color: string; paper: "A4" | "Letter"; turned: boolean; /** Of the cards, against the size they have on their own pages. */ size: number; fine: string; /** The cards on the page now, by feature. */ cards: Record<string, Placed[]>; templates: Record<string, Record<string, Placed[]>> };
type Note = { name?: string; note?: string };

const KEY = ["studio", "report-look"], BLUE = "#1f5fd6", SIDES = { A4: [794, 1123], Letter: [816, 1056] } as const;
const FRESH: Kept = { firm: "", logo: "", color: BLUE, paper: "A4", turned: false, size: 0.8, fine: "Past results are simulated and do not promise future ones.", cards: {}, templates: {} };
const READY: Record<string, string[]> = {
  Short: ["stStats", "stEquity", "stYears", "monthlyHeatmap", "stDrawdowns"],
  Investor: ["stStats", "stEquity", "stYears", "monthlyHeatmap", "stMonths", "stDrawdowns", "stPeriods", "stHoldings", "stCostLab", "stTax", "stWarnings"],
};
const same = (a: Placed[], b: Placed[]) => a.length === b.length && a.every((x, i) => x.id === b[i].id && x.span === b[i].span);
const css = (s: string) => s.replace(/["\\\n<>]/g, " ");

/** The sections a report may hold: everything this run has an answer for, less the tables for working on it. */
function offered(feature: FeatureSpec, result: FeatureResult): Section[] {
  return layoutFor(feature).sections.filter((s) => s.id !== "compare" && s.id !== "export").map((s) => ({ ...s, items: s.items.filter((i) => (!i.when || i.when(result)) && (i.always || i.keys.some((k) => out(result, k).length))) })).filter((s) => s.items.length);
}

/** A logo small enough to keep, redrawn so nothing but its picture is kept. */
async function shrink(file: File): Promise<string> {
  const url = URL.createObjectURL(file), img = new Image();
  try {
    await new Promise((ok, no) => { img.onload = ok; img.onerror = () => no(new Error("That file is not a picture.")); img.src = url; });
    const k = Math.min(1, 480 / (img.naturalWidth || 480), 160 / (img.naturalHeight || 160)), c = document.createElement("canvas");
    c.width = Math.max(1, Math.round((img.naturalWidth || 480) * k)); c.height = Math.max(1, Math.round((img.naturalHeight || 160) * k));
    c.getContext("2d")!.drawImage(img, 0, 0, c.width, c.height);
    return c.toDataURL("image/png");
  } finally { URL.revokeObjectURL(url); }
}

/** One finished run as a paper with the reader's own name, logo, colour, sections and fine print. Cards are dragged and resized on the page itself. */
export function ReportDocument({ id, feature, result }: { id: string; feature: FeatureSpec; result: FeatureResult }) {
  const pref = useKept();
  return pref ? <Sheet id={id} feature={feature} result={result} kept={pref.kept} set={pref.set} /> : <p className="dv-empty">Loading</p>;
}

/** The reader's report settings, kept on the server. Nothing can be changed before they arrive, so a quick click never saves blanks over them. */
function useKept(): { kept: Kept; set: (c: Partial<Kept>) => void } | null {
  const client = useQueryClient(), wait = useRef<ReturnType<typeof setTimeout>>(undefined), q = useQuery({ queryKey: KEY, staleTime: Infinity, retry: 2, queryFn: async () => ({ ...FRESH, ...(await studio<{ value: Partial<Kept> | null }>("GET", "/build/prefs/report")).value }) });
  const set = (c: Partial<Kept>) => {
    client.setQueryData<Kept>(KEY, (p) => ({ ...(p ?? FRESH), ...c }));
    clearTimeout(wait.current);
    wait.current = setTimeout(() => void studio("PUT", "/build/prefs/report", client.getQueryData(KEY)).catch((e: Error) => toast.error(e.message)), 400);
  };
  return q.data ? { kept: q.data, set } : q.error ? { kept: FRESH, set: () => toast.error((q.error as Error).message) } : null;
}

function Sheet({ id, feature, result, kept, set }: { id: string; feature: FeatureSpec; result: FeatureResult; kept: Kept; set: (c: Partial<Kept>) => void }) {
  const sections = useMemo(() => offered(feature, result), [feature, result]), items = useMemo(() => new Map(sections.flatMap((s) => s.items.map((i) => [cardId(i), i] as const))), [sections]);
  const templates = useMemo<Record<string, Placed[]>>(() => {
    const all = [...items.entries()], pick = (views: string[]) => views.flatMap((v) => all.filter(([, i]) => i.view === v).slice(0, 1).map(([k]) => ({ id: k })));
    const own = feature.id === "st01" ? Object.fromEntries(Object.entries(READY).map(([n, views]) => [n, pick(views)])) : { Short: all.slice(0, 4).map(([k]) => ({ id: k })) };
    return { ...own, Everything: all.map(([k]) => ({ id: k })), ...kept.templates[feature.id] };
  }, [items, feature.id, kept.templates]);
  const cards = (kept.cards[feature.id] ?? templates.Short).filter((c) => items.has(c.id)), lay = (next: Placed[]) => set({ cards: { ...kept.cards, [feature.id]: next } });
  const named = Object.entries(templates).find(([, t]) => same(t.filter((c) => items.has(c.id)), cards))?.[0], mine = named !== undefined && named in (kept.templates[feature.id] ?? {}), [saving, setSaving] = useState("");
  const keep = (name: string, list: Placed[] | null) => { const { [name]: _, ...rest } = kept.templates[feature.id] ?? {}; set({ templates: { ...kept.templates, [feature.id]: list ? { ...rest, [name]: list } : rest } }); };

  const client = useQueryClient(), note = useQuery({ queryKey: ["studio", "note", id], queryFn: () => studio<Note>("GET", `/jobs/${id}/note`) }), said = note.data ?? {};
  const write = useMutation({ mutationFn: (c: Note) => studio<Note>("PUT", `/jobs/${id}/note`, c), onSuccess: (n) => client.setQueryData(["studio", "note", id], n), onError: (e: Error) => toast.error(e.message) });

  const prefs = usePrefs(), m = metaOf(result), title = said.name || m.strategy?.name || feature.name, [w, h] = kept.turned ? [...SIDES[kept.paper]].reverse() : SIDES[kept.paper];
  const stage = useRef<HTMLDivElement>(null), [fits, setFits] = useState(1), file = useRef<HTMLInputElement>(null);
  useEffect(() => { const el = stage.current; if (!el) return; const o = new ResizeObserver(() => setFits(Math.min(1, el.clientWidth / w))); o.observe(el); return () => o.disconnect(); }, [w]);
  const brand = { "--accent": kept.color, "--accent-soft": `color-mix(in oklch, ${kept.color} 14%, transparent)`, "--accent-line": `color-mix(in oklch, ${kept.color} 50%, transparent)`, "--brand": kept.color } as React.CSSProperties;

  return (
    <div className="rd">
      <aside className="rd-edit" aria-label="Report settings">
        <div className="rd-row"><label htmlFor="rd-t">Template</label><select id="rd-t" className="input sm" value={named ?? ""} onChange={(e) => lay(templates[e.target.value])}>{named ? null : <option value="" disabled>Changed</option>}{Object.keys(templates).map((n) => <option key={n}>{n}</option>)}</select></div>
        {named === undefined ? <form className="rd-row" onSubmit={(e) => { e.preventDefault(); const n = saving.trim(); if (n) { keep(n, cards); setSaving(""); } }}><input className="input sm" aria-label="Template name" placeholder="Template name" value={saving} maxLength={40} onChange={(e) => setSaving(e.target.value)} /><button className="btn sm" disabled={!saving.trim()}>Save</button></form>
          : mine ? <button type="button" className="btn sm ghost rd-end" onClick={() => { lay(cards); keep(named, null); }}>Delete {named}</button> : null}
        <Field label="Title" value={said.name ?? ""} start={m.strategy?.name ?? feature.name} max={120} onDone={(name) => write.mutate({ name })} />
        <Field label="Introduction" value={said.note ?? ""} long max={4000} onDone={(text) => write.mutate({ note: text })} />
        <Field label="Your name" value={kept.firm} max={80} onDone={(firm) => set({ firm })} />
        <div className="rd-row"><span>Logo</span><span className="rd-logo">{kept.logo ? <>{/* eslint-disable-next-line @next/next/no-img-element */}<img src={kept.logo} alt="Logo" /><button type="button" className="icon-btn" aria-label="Remove the logo" onClick={() => set({ logo: "" })}><X size={12} /></button></> : <button type="button" className="btn sm" onClick={() => file.current?.click()}><Upload size={12} />Choose</button>}</span>
          <input ref={file} type="file" accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) void shrink(f).then((logo) => set({ logo }), (x: Error) => toast.error(x.message)); }} /></div>
        <div className="rd-row"><label htmlFor="rd-c">Colour</label><input id="rd-c" type="color" value={kept.color} onChange={(e) => set({ color: e.target.value })} /></div>
        <div className="rd-row"><span>Paper</span><Segmented label="Paper" value={kept.paper} onChange={(paper) => set({ paper })} options={[{ value: "A4", label: "A4" }, { value: "Letter", label: "Letter" }]} /></div>
        <div className="rd-row"><label htmlFor="rd-l">Landscape</label><input id="rd-l" type="checkbox" className="switch" checked={kept.turned} onChange={(e) => set({ turned: e.target.checked })} /></div>
        <div className="rd-row"><label htmlFor="rd-s">Card size</label><input id="rd-s" type="range" className="range" min={0.6} max={1} step={0.05} value={kept.size} style={{ ["--fill" as string]: `${((kept.size - 0.6) / 0.4) * 100}%` }} onChange={(e) => set({ size: Number(e.target.value) })} /></div>
        <Field label="Fine print" value={kept.fine} long max={4000} onDone={(fine) => set({ fine })} />
        {sections.map((s) => <fieldset key={s.id}><legend>{s.label}</legend>{s.items.map((i) => { const k = cardId(i), on = cards.some((c) => c.id === k); return <label key={k}><input type="checkbox" checked={on} onChange={() => lay(on ? cards.filter((c) => c.id !== k) : [...cards, { id: k }])} />{i.title ?? feature.outputs.find((o) => o.key === i.keys[0])?.title ?? i.keys[0]}</label>; })}</fieldset>)}
      </aside>
      <div ref={stage} className="rd-stage results-scroll">
        <style>{`@media print { @page { size: ${kept.paper} ${kept.turned ? "landscape" : "portrait"}; margin: 12mm 12mm 14mm; @bottom-left { content: "${css(kept.firm || title)}"; font: 8pt sans-serif; color: #777; } @bottom-right { content: counter(page) " of " counter(pages); font: 8pt sans-serif; color: #777; } } }`}</style>
        <article className={`rd-paper ws-tokens is-light${prefClasses(prefs)}`} style={{ ...brand, width: w, minHeight: h, zoom: fits }}>
          <header className="rd-top">
            {kept.logo || kept.firm ? <div className="rd-firm">{/* eslint-disable-next-line @next/next/no-img-element */}{kept.logo ? <img src={kept.logo} alt="" /> : null}{kept.firm ? <b>{kept.firm}</b> : null}<time>{new Date().toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })}</time></div> : null}
            <h2>{title}</h2>
            <p className="rd-line">{[`${(m as { imported?: unknown }).imported ? "From a file" : feature.id === "st05" ? "Paper" : "Simulated"}, ${m.period?.join(" to ") ?? ""}`, m.headline].filter(Boolean).join(". ")}</p>
            {said.note ? <p className="rd-intro">{said.note}</p> : null}
          </header>
          <div className="out-grid" style={{ zoom: kept.size }}>{cards.map((c, at) => { const i = items.get(c.id) as Item, span = c.span ?? (kept.turned ? i.span : 12), resize = (n: number) => lay(cards.map((x) => (x.id === c.id ? { ...x, span: n } : x))); return (
            <Cell key={c.id} id={c.id} span={span} onSpan={resize} onPlace={(from, after) => { const a = cards.find((x) => x.id === from); if (a) lay(placed(cards, a, c, after)); }}>
              <OutputCard item={{ ...i, span }} feature={feature} result={result} maximized={false} onToggleMax={() => undefined} onHide={() => lay(cards.filter((x) => x.id !== c.id))} onSpan={resize} onMove={(d) => { const to = cards[at + d]; if (to) lay(placed(cards, c, to, d > 0)); }} scope={`${feature.id}:${id}`} />
            </Cell>); })}</div>
          <footer className="rd-fine">{kept.fine ? <p>{kept.fine}</p> : null}<p>{[m.run_hash ? `Run ${m.run_hash}` : null, m.result_hash ? `result ${m.result_hash}` : null, m.data_version ? `prices ${m.data_version}` : null].filter(Boolean).join(", ")}</p></footer>
        </article>
      </div>
    </div>
  );
}

/** Text kept when the reader leaves the field. */
function Field({ label, value, start, long, max, onDone }: { label: string; value: string; start?: string; long?: boolean; max: number; onDone: (v: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null), done = () => { if (draft !== null && draft !== value) onDone(draft.trim()); setDraft(null); }, id = `rd-${label.replace(/\W/g, "")}`, shared = { id, className: "input sm", value: draft ?? value, placeholder: start, maxLength: max, onBlur: done };
  return <div className={long ? "rd-row long" : "rd-row"}><label htmlFor={id}>{label}</label>{long ? <textarea {...shared} rows={3} onChange={(e) => setDraft(e.target.value)} /> : <input {...shared} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") done(); }} />}</div>;
}
