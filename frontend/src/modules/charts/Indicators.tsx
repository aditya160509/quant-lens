"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Code2, Search, Star, X } from "@/kit/icons";
import { studio } from "@/modules/studio/api";
import { desk, type InCode, useDesk } from "./desk";
import { COMPANY, LABS, SCRIPTS, STRATEGIES } from "./library";
import { ALSO, GROUPS } from "./natives";
import { usePref } from "./prefs";
import { addNative, addScript, mine } from "./scripts";

type Row = { key: string; name: string; group: string; words: string; native?: string; source?: string; kept?: string; lang?: "python"; code?: InCode };
type Shelf = "code" | "stars" | "mine" | "studies" | "patterns" | "strategies" | "company" | "labs";
const SHELVES: [Shelf, string][] = [["code", "In the strategy"], ["stars", "Favourites"], ["mine", "My scripts"], ["studies", "Indicators"], ["patterns", "Patterns"], ["strategies", "Strategies"], ["company", "Company"], ["labs", "Our labs"]];
const ORDER = ["Averages", "Bands and stops", "Trend", "Oscillators", "Volatility", "Volume", "Order flow", "Price levels", "Smart money", "Sessions and time", "Statistics"];

/** Everything that can be put on a chart, by shelf or by a few letters. Stays open while things are added. */
export function Indicators() {
  const open = useDesk((s) => s.open === "indicators"), ws = useDesk((s) => s.ws), [q, setQ] = useState(""), [shelf, setShelf] = useState<Shelf>("studies"), [at, setAt] = useState(0), [stars, setStars] = usePref<string[]>("stars", []), list = useRef<HTMLDivElement>(null), input = useRef<HTMLInputElement>(null);
  const natives = useQuery({ queryKey: ["charts", "natives", !!ws], enabled: open && !!ws, queryFn: () => ws!.chart.availableNativeIndicators(), staleTime: Infinity }), own = useQuery({ queryKey: ["charts", "scripts"], enabled: open, queryFn: mine.list }), write = useDesk((s) => s.build?.add), usable = useQuery({ queryKey: ["studio", "indicators"], enabled: open && !!write, queryFn: () => studio<{ indicators: InCode[] }>("GET", "/indicators").then((r) => r.indicators), staleTime: Infinity });
  const all = useMemo(() => {
    const row = (x: { name: string; group: string; source: string }): Row => ({ key: `s:${x.name}`, name: x.name, group: x.group, words: `${x.name} ${x.group} ${/"([A-Z][\w %]{1,18})"/.exec(x.source.split("\n")[1] ?? "")?.[1] ?? ""}`.toLowerCase(), source: x.source });
    const lib = (natives.data ?? []).filter((n) => n.supported && !n.type.startsWith("atlas.") && n.type !== "compare").map((n): Row => ({ key: `n:${n.type}`, name: n.title, group: GROUPS[n.type] ?? "Statistics", words: `${n.title} ${n.type} ${ALSO[n.type] ?? ""}`.toLowerCase(), native: n.type }));
    const scripts = SCRIPTS.map(row), by = (r: Row[]) => [...r].sort((a, b) => ORDER.indexOf(a.group) - ORDER.indexOf(b.group) || a.name.localeCompare(b.name));
    const code = write ? (usable.data ?? []).map((x): Row => ({ key: `c:${x.name}`, name: x.title, group: x.overlay ? "On price" : "In its own pane", words: `${x.title} ${x.name}`.toLowerCase(), code: x })).sort((a, b) => b.group.localeCompare(a.group) || a.name.localeCompare(b.name)) : []; return { code, studies: by([...lib, ...scripts.filter((r) => r.group !== "Patterns")]), patterns: scripts.filter((r) => r.group === "Patterns"), strategies: STRATEGIES.map(row), company: COMPANY.map(row), labs: LABS.map(row), mine: (own.data ?? []).map((k): Row => ({ key: `m:${k.id}`, name: k.name, group: k.doc.type === "strategy" ? "Strategies" : k.doc.type === "library" ? "Libraries" : "Indicators", words: k.name.toLowerCase(), source: k.doc.source, kept: k.id, lang: k.doc.lang })) };
  }, [natives.data, own.data, usable.data, write]);
  const every = useMemo(() => [...all.code, ...all.mine, ...all.studies, ...all.patterns, ...all.strategies, ...all.company, ...all.labs], [all]);
  const shown = useMemo(() => { const w = q.toLowerCase().split(/\s+/).filter(Boolean); if (w.length) return every.filter((r) => w.every((x) => r.words.includes(x))).sort((a, b) => Number(!!b.code) - Number(!!a.code) || Number(b.words.startsWith(w[0]!)) - Number(a.words.startsWith(w[0]!))); return shelf === "stars" ? every.filter((r) => stars.includes(r.key)) : all[shelf]; }, [q, shelf, all, every, stars]);
  useEffect(() => { if (open) { setQ(""); setAt(0); requestAnimationFrame(() => input.current?.focus()); } }, [open]); useEffect(() => { setAt(0); list.current?.scrollTo({ top: 0 }); }, [q, shelf]);
  useEffect(() => { list.current?.querySelector(`[data-i="${at}"]`)?.scrollIntoView({ block: "nearest" }); }, [at]);
  if (!open) return null; const close = () => { desk().show(null); ws?.chart && (document.querySelector<HTMLElement>(".cht-main canvas")?.focus?.()); };
  const add = (r: Row) => { if (r.code) { write?.(r.code); close(); } else if (r.native) addNative(r.native); else if (r.source) addScript(r.source, r.name, undefined, r.lang); };
  const read = (r: Row) => { useDesk.setState({ dock: "editor", open: null, seed: { source: r.source, name: r.name, kept: r.kept, lang: r.lang } }); };
  const keys = (e: React.KeyboardEvent) => { if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((i) => Math.max(0, Math.min(shown.length - 1, i + (e.key === "ArrowDown" ? 1 : -1)))); } else if (e.key === "Enter" && shown[at]) { e.preventDefault(); add(shown[at]!); } else if (e.key === "Escape") { e.preventDefault(); close(); } };
  let group = "";
  return createPortal(<div className="cht-veil" onMouseDown={(e) => e.target === e.currentTarget && close()}><div className="cht-window" role="dialog" aria-label="Indicators and strategies" onKeyDown={keys}>
    <header><Search size={15} /><input ref={input} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" aria-label="Search" spellCheck={false} /><button type="button" className="icon-btn" aria-label="Close" onClick={close}><X size={15} /></button></header>
    <div className="cht-window-in">
      <nav>{SHELVES.filter(([id]) => id !== "code" || write).map(([id, label]) => <button key={id} type="button" aria-pressed={!q && shelf === id} onClick={() => { setQ(""); setShelf(id); }}>{label}<span>{id === "stars" ? stars.length || "" : all[id].length || ""}</span></button>)}</nav>
      <div className="cht-rows" ref={list}>{shown.map((r, i) => { const head = r.group !== group && !q; group = r.group; return <div key={r.key}>{head ? <h4>{r.group}</h4> : null}<div className="cht-row" data-i={i} data-on={i === at || undefined} onMouseEnter={() => setAt(i)}>
        <button type="button" className="cht-star" aria-label="Favourite" aria-pressed={stars.includes(r.key)} onClick={() => setStars((s) => (s.includes(r.key) ? s.filter((x) => x !== r.key) : [...s, r.key]))}><Star size={14} weight={stars.includes(r.key) ? "fill" : "regular"} /></button>
        <button type="button" className="cht-add" onClick={() => add(r)}>{r.name}</button>{q ? <span className="cht-dim">{r.code ? "In the strategy" : r.group}</span> : null}{r.source ? <button type="button" className="icon-btn" aria-label="Open the code" onClick={() => read(r)}><Code2 size={14} /></button> : null}
      </div></div>; })}{!shown.length ? <p className="cht-none">{q ? "Nothing by that name" : shelf === "mine" ? "No scripts saved yet" : "Nothing starred yet"}</p> : null}</div>
    </div>
  </div></div>, document.querySelector(".ws") ?? document.body);
}
