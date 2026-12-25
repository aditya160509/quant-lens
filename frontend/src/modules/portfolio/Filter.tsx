"use client";

import { useEffect, useMemo, useState } from "react";
import { Bookmark, SlidersHorizontal, X } from "@/kit/icons";
import { PopMenu, type MenuAt } from "@/workspace/ui";
import { useChartScope } from "@/charts/ChartScope";
import { DatePick } from "@/kit/DatePick";
import { day } from "./views/parts";
import { useOverview } from "./api";
import { putLook, useSlices, type Look, type Slice } from "./card";

type Held = { ref: string; name: string; group: string; account: string; tags: string };
type Many = "group" | "account" | "tag" | "ref" | "age";
const AGES: [string, string][] = [["long", "Over a year"], ["short", "Under a year"]], AGAINST = ["SPY", "VTI", "QQQ", "AGG", "EFA"], NONE: Slice = {};
const spoken = (s: Slice, name: (r: string) => string) => [...(s.group ?? []), ...(s.account ?? []).map((a) => a || "No account"), ...(s.tag ?? []), ...(s.ref ?? []).map(name), ...(s.age ?? []).map((a) => `lots ${AGES.find(([k]) => k === a)?.[1].toLowerCase()}`), ...(s.against ? [`against ${name(s.against)}`] : []), ...(s.as_of ? [`as on ${day(s.as_of)}`] : []), ...(s.since || s.until ? [`${s.since ? `from ${day(s.since)}` : ""}${s.since && s.until ? " " : ""}${s.until ? `to ${day(s.until)}` : ""}`] : [])];

/** One filter for every page: which holdings to look at, and what to compare them with. A view kept under a name holds the filter and how every card is set, and opens with Alt and its number. */
export function Filter({ id }: { id: string }) {
  const { now, kept, set, keep, forget, hide, setHide } = useSlices(), zoom = useChartScope(), mine = now[id] ?? NONE, [at, setAt] = useState<MenuAt | null>(null), [text, setText] = useState(""), [name, setName] = useState<string | null>(null);
  const look = useOverview(id), rows = useMemo(() => ((look.data?.tables.holdings ?? []) as Held[]).filter((r) => r.ref), [look.data]), called = (r: string) => rows.find((x) => x.ref === r)?.name ?? r.replace(/_/g, "-");
  const all = (f: (r: Held) => string[]) => [...new Set(rows.flatMap(f))].filter((x) => x && x !== "Several accounts").sort(), groups = all((r) => [r.group]), accounts = all((r) => [r.account]), tags = all((r) => r.tags.split(", "));
  const flip = (k: Many, v: string) => { const had = mine[k] ?? []; set(id, { ...mine, [k]: had.includes(v) ? had.filter((x) => x !== v) : [...had, v] }); };
  const words = spoken(mine, called), say = words.length > 2 ? `${words.slice(0, 2).join(", ")} and ${words.length - 2} more` : words.join(", ");
  const go = (k: { slice: Slice; look?: Look }) => { set(id, k.slice); if (k.look) putLook(k.look); };
  useEffect(() => {
    const key = (e: KeyboardEvent) => { const n = Number(e.code.replace("Digit", "")); if (!e.altKey || e.metaKey || e.ctrlKey || !e.code.startsWith("Digit") || !(n >= 0 && n <= kept.length)) return; e.preventDefault(); if (n) go(kept[n - 1]); else set(id, {}); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id, kept, set]);
  const chips = (title: string, k: Many, list: [string, string][]) => list.length ? <section><h3>{title}</h3><div>{list.map(([v, l]) => <button key={v} type="button" className="pf-tick" aria-pressed={Boolean(mine[k]?.includes(v))} onClick={() => flip(k, v)}>{l}</button>)}</div></section> : null;
  return <>
    <span className="pf-filter" data-on={words.length > 0 || undefined}><button type="button" className="btn sm ghost" aria-haspopup="dialog" title={words.join(", ") || undefined} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 6 }); }}><SlidersHorizontal size={13} />{say || "Filter"}</button>
      {words.length ? <button type="button" className="icon-btn" aria-label="Clear the filter" onClick={() => set(id, {})}><X size={12} /></button> : null}</span>
    {zoom?.range ? <button type="button" className="btn sm" onClick={() => { const [a, b] = zoom.range!.map((t) => new Date(t).toISOString().slice(0, 10)); set(id, { ...mine, since: a, until: b }); zoom.setRange(null); }}>Use only these days</button> : null}
    <PopMenu at={at} onClose={() => { setAt(null); setName(null); }} width={320} sticky><div className="pf-slice">
      {kept.length ? <section><h3>Kept</h3>{kept.map((k, i) => <div key={k.name} className="pf-keptrow"><button type="button" className="pf-tick" aria-pressed={JSON.stringify(k.slice) === JSON.stringify(mine)} onClick={() => go(k)}>{k.name}{i < 9 ? <kbd>Alt {i + 1}</kbd> : null}</button><button type="button" className="icon-btn" aria-label={`Forget ${k.name}`} onClick={() => forget(k.name)}><X size={11} /></button></div>)}</section> : null}
      {chips("Group", "group", groups.map((g) => [g, g]))}{accounts.length > 1 || (accounts.length && rows.some((r) => !r.account)) ? chips("Account", "account", accounts.map((a) => [a, a])) : null}{chips("Tag", "tag", tags.map((t) => [t, t]))}{chips("Lots held", "age", AGES)}
      <section><h3>Holding</h3>{rows.length > 12 ? <input className="input sm" type="search" aria-label="Find a holding" placeholder="Find" value={text} onChange={(e) => setText(e.target.value)} /> : null}<div className="pf-many">{rows.filter((r) => r.name.toLowerCase().includes(text.trim().toLowerCase())).slice(0, 80).map((r) => <button key={r.ref} type="button" className="pf-tick" aria-pressed={Boolean(mine.ref?.includes(r.ref))} onClick={() => flip("ref", r.ref)}>{r.name}</button>)}</div></section>
      <section><h3>Days to learn from</h3><div className="pf-days"><DatePick sm label="From" value={mine.since ?? ""} empty="The start" onChange={(since) => set(id, { ...mine, since: since || undefined })} /><DatePick sm label="To" value={mine.until ?? ""} empty="Now" onChange={(until) => set(id, { ...mine, until: until || undefined })} /></div></section>
      <section><h3>As it stood on</h3><div className="pf-days"><DatePick sm label="As it stood on" value={mine.as_of ?? ""} empty="Today" onChange={(as_of) => set(id, { ...mine, as_of: as_of || undefined })} /></div></section>
      <section><h3>Compare with</h3><div>{AGAINST.map((b) => <button key={b} type="button" className="pf-tick" aria-pressed={mine.against === b} onClick={() => set(id, { ...mine, against: mine.against === b ? undefined : b })}>{b}</button>)}</div></section>
      {name === null ? <button type="button" className="btn sm" onClick={() => setName("")}><Bookmark size={13} />Keep this view</button> : <form className="lay-form" onSubmit={(e) => { e.preventDefault(); if (name.trim()) { keep(name.trim(), mine); setName(null); } }}><input className="input sm" autoFocus aria-label="Name of this view" placeholder="Name" maxLength={40} value={name} onChange={(e) => setName(e.target.value)} /><button className="btn sm" disabled={!name.trim()}>Keep</button></form>}
      <label className="pf-inline"><input type="checkbox" checked={hide} onChange={(e) => setHide(e.target.checked)} />Sums as shares of the portfolio</label>
    </div></PopMenu>
  </>;
}
