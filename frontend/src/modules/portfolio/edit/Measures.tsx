"use client";

import { keepPreviousData, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import toast from "react-hot-toast";
import { Plus, Trash2 } from "@/kit/icons";
import { isNum } from "@/modules/research/format";
import { call, KEY, useActive, usePanel } from "../api";
import { dollars, pct, Pick, Say } from "../views/parts";
import { Dialog } from "./Dialog";

export type Measure = { name: string; text: string; unit: "pct" | "ratio" | "money" | "count"; days: number; better: "more" | "less"; headline: boolean; column: boolean };
type Word = { name: string; label: string; unit: string; whole: boolean; each: boolean };
type Kept = { measures: Measure[]; words: Word[]; operators: string[] };
export const useMeasures = () => useQuery({ queryKey: [KEY, "measures"], queryFn: () => call<Kept>("GET", "/measures"), staleTime: 300_000 });
export const said = (unit: string, v: unknown) => (!isNum(v) ? "–" : unit === "pct" ? pct(v, 1) : unit === "money" ? dollars(v) : unit === "count" ? v.toFixed(0) : v.toFixed(2));

const NEW: Measure = { name: "", text: "", unit: "ratio", days: 756, better: "more", headline: true, column: false };
const IDEAS: Measure[] = [{ ...NEW, name: "Return for the worst fall", text: "yearly / fall" }, { ...NEW, name: "Pain", text: "average_fall + 0.5 * fall", unit: "pct", better: "less" }, { ...NEW, name: "Sharpe, less for a deep fall", text: "sharpe - max(fall - 0.2, 0) * 5" }, { ...NEW, name: "Risk for its size", text: "risk / weight", better: "less", headline: false, column: true }];

export function Measures() {
  const { panel, open } = usePanel();
  if (panel?.kind !== "measures") return null;
  return <Window onClose={() => open(null)} />;
}

/** The reader's own figures: a formula over the ones there are, with its answer beside it as it is typed. */
function Window({ onClose }: { onClose: () => void }) {
  const kept = useMeasures(), client = useQueryClient(), pid = useActive((s) => s.id), box = useRef<HTMLTextAreaElement>(null);
  const [was, setWas] = useState<string | null>(null), [m, setM] = useState<Measure | null>(null), [asked, setAsked] = useState(""), [busy, setBusy] = useState(false);
  const list = kept.data?.measures ?? [], now = m ? JSON.stringify([m.text, m.days, m.unit]) : "";
  useEffect(() => { const t = setTimeout(() => setAsked(now), 250); return () => clearTimeout(t); }, [now]);
  const [text, days] = asked ? (JSON.parse(asked) as [string, number]) : ["", 0];
  const tried = useQuery({ queryKey: [KEY, "measure-try", pid, text, days], enabled: Boolean(pid && text.trim()), retry: false, staleTime: 60_000, placeholderData: keepPreviousData, queryFn: () => call<{ value: number | null; why: Record<string, string>; holdings: { name: string; value: number | null }[] | null }>("POST", "/measures/try", { portfolio_id: pid, measure: { ...NEW, name: "x", text, days } }) });
  const pick = (x: Measure | null, name: string | null) => { setM(x ? { ...x } : null); setWas(name); };
  const put = (word: string) => { if (!m) return; const el = box.current, a = el?.selectionStart ?? m.text.length, b = el?.selectionEnd ?? a, before = m.text.slice(0, a), next = `${before}${before && !/[\s(]$/.test(before) ? " " : ""}${word}`; setM({ ...m, text: next + m.text.slice(b) }); setTimeout(() => { el?.focus(); el?.setSelectionRange(next.length, next.length); }); };
  const done = async (work: Promise<unknown>) => { setBusy(true); try { await work; await client.invalidateQueries({ queryKey: [KEY] }); pick(null, null); } catch (e) { toast.error(e instanceof Error ? e.message : "Not kept"); } finally { setBusy(false); } };
  const t = tried.data, error = m?.text.trim() ? (tried.error as Error | null)?.message : undefined;
  return (
    <Dialog wide title={m ? (was ?? "New measure") : "Your measures"} onClose={onClose} foot={m ? <><button type="button" className="btn" onClick={() => pick(null, null)}>Back</button><button type="button" className="btn primary" disabled={busy || !m.name.trim() || !m.text.trim() || Boolean(error)} onClick={() => void done(call("PUT", `/measures/${encodeURIComponent(was ?? m.name.trim())}`, { ...m, name: m.name.trim() }))}>Save</button></> : <button type="button" className="btn primary" onClick={onClose}>Done</button>}>
      {!m ? <>
        {list.length ? <ul className="pf-acts">{list.map((x) => <li key={x.name} className="pf-row"><button type="button" onClick={() => pick(x, x.name)}><span><b>{x.name}</b><span className="mono">{x.text}</span></span></button><button type="button" className="icon-btn" aria-label={`Delete ${x.name}`} onClick={() => void done(call("DELETE", `/measures/${encodeURIComponent(x.name)}`))}><Trash2 size={13} /></button></li>)}</ul> : null}
        <div className="pf-foot"><button type="button" className="btn sm" onClick={() => pick(NEW, null)}><Plus size={13} />New measure</button>{IDEAS.filter((i) => !list.some((x) => x.name === i.name)).map((i) => <button key={i.name} type="button" className="btn sm ghost" onClick={() => pick(i, null)}>{i.name}</button>)}</div>
      </> : <div className="pf-measure">
        <div className="pf-form"><label className="field"><span>Name</span><input className="input" autoFocus={!m.name} maxLength={40} value={m.name} onChange={(e) => setM({ ...m, name: e.target.value })} /></label>
          <label className="field"><span>Shown as</span><select className="input" value={m.unit} onChange={(e) => setM({ ...m, unit: e.target.value as Measure["unit"] })}><option value="ratio">A number</option><option value="pct">A percentage</option><option value="money">Money</option><option value="count">A whole number</option></select></label>
          <label className="field"><span>Over the last</span><select className="input" value={m.days} onChange={(e) => setM({ ...m, days: Number(e.target.value) })}>{[[63, "3 months"], [126, "6 months"], [252, "1 year"], [756, "3 years"], [1260, "5 years"], [2520, "10 years"], [0, "All there is"]].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label></div>
        <label className="field"><span>Formula</span><textarea ref={box} className="input mono" rows={2} spellCheck={false} value={m.text} aria-invalid={Boolean(error) || undefined} onChange={(e) => setM({ ...m, text: e.target.value })} /></label>
        {error ? <p className="pf-say" data-tone="down" role="alert">{error}</p> : t && m.text.trim() ? <div className="pf-tried">{"whole" in t.why ? null : <div><b className="num">{said(m.unit, t.value)}</b><span>The portfolio</span></div>}{t.holdings?.slice(0, 7).map((h) => <div key={h.name}><b className="num">{said(m.unit, h.value)}</b><span>{h.name}</span></div>)}</div> : null}
        <div className="pf-words">{kept.data?.words.map((w) => <button key={w.name} type="button" title={`${w.label}${w.whole ? "" : ". A holding only"}${w.each ? "" : ". The portfolio only"}`} onClick={() => put(w.name)}>{w.name}</button>)}{kept.data?.operators.map((w) => <button key={w} type="button" data-op title={w === "when" ? "when(test, then, otherwise)" : `${w}()`} onClick={() => put(`${w}(`)}>{w}()</button>)}</div>
        <div className="pf-foot"><Pick label="What is better" value={m.better} options={[["more", "More is better"], ["less", "Less is better"]]} onChange={(better) => setM({ ...m, better })} />
          <label className="pf-inline"><input type="checkbox" checked={m.headline} onChange={(e) => setM({ ...m, headline: e.target.checked })} />Above the overview</label><label className="pf-inline"><input type="checkbox" checked={m.column} onChange={(e) => setM({ ...m, column: e.target.checked })} />A column for each holding</label></div>
        {t && m.text.trim() && "aim" in t.why ? <Say>It cannot be an aim in Construct, which works with returns alone.</Say> : null}
      </div>}
    </Dialog>
  );
}

/** Which measure of the reader's own to aim at. */
export function MeasureSelect({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  const kept = useMeasures().data?.measures ?? [], open = usePanel((s) => s.open);
  return <div className="pf-foot"><select className="input" aria-label="Your measure" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">Choose</option>{kept.map((m) => <option key={m.name} value={m.name}>{m.name}</option>)}</select><button type="button" className="btn sm" onClick={() => open({ kind: "measures" })}>Edit measures</button></div>;
}
