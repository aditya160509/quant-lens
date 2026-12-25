"use client";

import { keepPreviousData, useQueries, useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { createElement, useMemo, useState } from "react";
import toast from "react-hot-toast";
import { ChartScope } from "@/charts/ChartScope";
import { Check, Copy, FileText, Link2, MoreHorizontal, Pencil, Plus, SlidersHorizontal, Trash2, X } from "@/kit/icons";
import { cardId, placed } from "@/modules/research/cardPrefs";
import { useCardSync } from "@/modules/research/cardSync";
import { Cell } from "@/modules/research/Cells";
import type { Item } from "@/modules/research/layouts";
import { OutputCard } from "@/modules/research/OutputCard";
import { viewFor } from "@/modules/research/outputs/registry";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { call, KEY } from "../api";
import { CardPlace, extraOf, useSettings, useSlices, useTrial } from "../card";
import { Dialog } from "../edit/Dialog";
import { Filter } from "../Filter";
import { useChosen } from "../Picker";
import { NAME as OURS, placesOf as ownPlaces } from "../portfolioLab";
import { ask as askFactors, useFactorPages } from "@/modules/factors/api";
import { FACTORS_LAB, payloadOf as factorPayload, placesOf as factorPlaces } from "@/modules/factors/factorsLab";
import { ask as askVol, payloadOf as volPayload, useVolPages } from "@/modules/volatility/api";
import { placesOf as volPlaces, VOL_LAB } from "@/modules/volatility/volLab";
import { useStudies } from "@/modules/research/store";
import "@/modules/factors/factors.css";
import "@/modules/volatility/volatility.css";
import { purse, Say } from "../views/parts";
import { uid, usePages, type Own, type Put } from "./pages";

const PERIODS: [string, string][] = [["", "Usual periods"], ["1m", "1 month"], ["3m", "3 months"], ["6m", "6 months"], ["ytd", "This year"], ["1y", "1 year"], ["3y", "3 years"], ["5y", "5 years"], ["10y", "10 years"], ["all", "All"]];
type Form = Record<string, unknown>;
/** Labs that lend their cards to a page, by how their pages' ids begin. They answer with the settings that page has now, for the portfolio of this one. */
const LENT: Record<string, { lab: string; title: string; ask: typeof askFactors; name: (id: string) => string; places: (id: string) => Item[]; payload: (id: string, form: Form, pid?: string | null) => Form }> = {
  fa: { lab: "factors", title: "Factors", ask: askFactors, name: (id) => FACTORS_LAB.catalog[id].name, places: factorPlaces, payload: (id, form, pid) => ({ ...factorPayload(id, form), ...(pid ? { portfolio_id: pid, ...(id === "faexposure" || id === "farisk" ? { list: "" } : {}) } : {}) }) },
  vo: { lab: "volatility", title: "Volatility", ask: askVol, name: (id) => VOL_LAB.catalog[id].name, places: volPlaces, payload: (_, form, pid) => { const p = volPayload(form); return pid ? { ...p, common: { ...p.common, portfolio: pid } } : p; } },
};
const lentBy = (feature: string) => LENT[feature.slice(0, 2)], placesOf = (id: string) => lentBy(id)?.places(id) ?? ownPlaces(id), NAME = (id: string) => { const l = lentBy(id); return l ? `${l.title}, ${l.name(id).toLowerCase()}` : OURS(id); };
const lentAsk = (id: string, pid: string | null | undefined) => lentBy(id).payload(id, useStudies.getState().forms[id] ?? {}, pid);
const AGAINST = ["SPY", "VTI", "QQQ", "AGG", "EFA"];

/** A page the reader put together. Each card is asked for its own portfolio; those that share a page and a portfolio are answered together. */
export function OwnPage({ page, features: ours }: { page: Own; features: FeatureSpec[] }) {
  const factors = useFactorPages(), vol = useVolPages(), features = useMemo(() => [...ours, ...factors, ...vol], [ours, factors, vol]);
  const { id: open, cards: books } = useChosen(), { change, cards: edit, drop, add, back } = usePages(), router = useRouter(), [adding, setAdding] = useState(!page.cards.length), [menu, setMenu] = useState<MenuAt | null>(null), [big, setBig] = useState<string | null>(null), [name, setName] = useState<string | null>(null), [paper, setPaper] = useState(false), [link, setLink] = useState<string | null>(null), [look, setLook] = useState(false);
  const on = useTrial((s) => s.on), mine = useSettings((s) => s.mine), slices = useSlices((s) => s.now);
  useCardSync();
  const known = (x?: string) => (x && books.some((b) => b.id === x) ? x : undefined), whole = known(page.pid) ?? open;
  const items = useMemo(() => Object.fromEntries(features.map((f) => [f.id, new Map(placesOf(f.id).map((i) => [i.keys[0], i]))])), [features]);
  const shown = page.cards.flatMap((c) => { if (c.feature === "words") return [{ put: c, item: null, feature: null, pid: null }]; const item = items[c.feature]?.get(c.card), feature = features.find((f) => f.id === c.feature); return item && feature ? [{ put: c, item, feature, pid: known(c.pid) ?? whole }] : []; }) as ({ put: Put; item: Item; feature: FeatureSpec; pid: string | null } | { put: Put; item: null; feature: null; pid: null })[];
  const groups = useMemo(() => { const g = new Map<string, { feature: string; pid: string; cards: Set<string> }>(); for (const s of shown) { if (!s.item || (!s.pid && !lentBy(s.feature.id))) continue; const k = `${s.feature.id}|${s.pid}`; if (!g.has(k)) g.set(k, { feature: s.feature.id, pid: s.pid ?? "", cards: new Set() }); g.get(k)!.cards.add(String(s.item.opts?.card)); } return [...g.entries()]; }, [shown]);
  const answers = useQueries({ queries: groups.map(([, g]) => {
    const lent = lentBy(g.feature);
    if (lent) { const payload = lentAsk(g.feature, g.pid), asked = [...g.cards].sort(); return { queryKey: [lent.lab, "look", g.feature, payload, asked], staleTime: 300_000, retry: false, placeholderData: keepPreviousData, queryFn: () => lent.ask<FeatureResult>("POST", "/look", { page: g.feature.slice(2), payload, cards: asked }) }; }
    const payload = { portfolio_id: g.pid, ...extraOf(g.pid, g.feature, on, mine, slices), ...(page.period ? { period: page.period } : {}), ...(page.benchmark ? { against_all: page.benchmark } : {}), }, asked = [...g.cards].sort(), updated = books.find((b) => b.id === g.pid)?.updated;
    return { queryKey: [KEY, "look", g.feature, payload, asked, updated], staleTime: 300_000, retry: false, placeholderData: keepPreviousData, queryFn: () => call<FeatureResult>("POST", "/look", { page: g.feature.slice(2), payload, cards: asked }) };
  }) });
  const of = (feature: string, pid: string | null) => answers[groups.findIndex(([k]) => k === `${feature}|${pid}`)];
  const at = usePages.getState().pages.findIndex((p) => p.id === page.id);
  const remove = () => { drop(page.id); router.push("/portfolio"); toast((t) => <span className="pf-toast">{page.name} deleted<button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); back(page, at); router.push(`/portfolio?show=${page.id}`); }}>Undo</button></span>, { duration: 8000 }); };
  const copy = () => { const next = { ...page, id: uid(), name: `${page.name} copy`, cards: page.cards.map((c) => ({ ...c, id: uid() })) }; add(next); router.push(`/portfolio?show=${next.id}`); };
  const move = (from: string, to: string | undefined, after: boolean) => { const a = page.cards.find((c) => c.id === from), b = page.cards.find((c) => c.id === to); if (a && b) edit(page.id, (cs) => placed(cs, cs.find((c) => c.id === from)!, cs.find((c) => c.id === to)!, after)); };
  const print = () => { document.documentElement.classList.add("pf-printing"); setPaper(true); setTimeout(() => { window.print(); document.documentElement.classList.remove("pf-printing"); setPaper(false); }, 250); };
  const share = async (days: number | null) => {
    const body = { name: page.name, days, page: { ...page, pid: undefined, cards: page.cards.map((c) => ({ ...c, pid: c.feature === "words" ? undefined : known(c.pid) ?? whole ?? undefined })) }, groups: groups.map(([key, g]) => lentBy(g.feature) ? { key, lab: lentBy(g.feature).lab, page: g.feature.slice(2), cards: [...g.cards], payload: lentAsk(g.feature, g.pid) } : ({ key, page: g.feature.slice(2), cards: [...g.cards], payload: { portfolio_id: g.pid, ...extraOf(g.pid, g.feature, null, {}, slices), ...(page.period ? { period: page.period } : {}), ...(page.benchmark ? { against_all: page.benchmark } : {}) } })) };
    try { const got = await call<{ token: string }>("POST", "/shares", body), url = `${location.origin}/portfolio?shared=${got.token}`; await navigator.clipboard?.writeText(url).catch(() => undefined); setLink(url); } catch (e) { toast.error(e instanceof Error ? e.message : "Not shared"); }
  };
  const defaults = useMemo(() => (page.period ? { period: page.period } : {}), [page.period]);
  return (
    <ChartScope key={page.id}><div className={`pf-home${paper ? " results-scroll pf-paper" : ""}`} data-lab="portfolio" style={page.colour ? { ["--s1" as string]: page.colour, ["--accent" as string]: page.colour } : undefined}>
      {page.logo || page.line ? <div className="pf-brand">{page.logo ? <img src={page.logo} alt="" /> : null}{page.line ? <span>{page.line}</span> : null}</div> : null}
      <header className="pf-head">
        <input className="pf-title" aria-label="Name of this page" maxLength={60} value={name ?? page.name} onChange={(e) => setName(e.target.value)} onBlur={() => { if (name?.trim()) change(page.id, { name: name.trim() }); setName(null); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
        <span className="pf-btns pf-page-set">
          {whole ? <Filter id={whole} /> : null}
          <select className="input sm" aria-label="Portfolio of this page" value={known(page.pid) ?? ""} onChange={(e) => change(page.id, { pid: e.target.value || undefined })}><option value="">The open portfolio</option>{books.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
          <select className="input sm" aria-label="Period" value={page.period ?? ""} onChange={(e) => change(page.id, { period: e.target.value || undefined })}>{PERIODS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
          <select className="input sm" aria-label="Benchmark" value={page.benchmark ?? ""} onChange={(e) => change(page.id, { benchmark: e.target.value || undefined })}><option value="">Its own benchmark</option>{[...new Set([...AGAINST, ...(page.benchmark && !page.benchmark.startsWith("p:") ? [page.benchmark] : [])])].map((b) => <option key={b} value={b}>{b}</option>)}{books.filter((b) => !b.parent && b.id !== whole).map((b) => <option key={b.id} value={`p:${b.id}`}>{b.name}</option>)}</select>
          <button type="button" className="btn" onClick={() => setAdding(true)}><Plus size={14} />Add cards</button>
          <button type="button" className="btn icon" aria-label="More" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ x: r.right - 200, y: r.bottom + 6 }); }}><MoreHorizontal size={15} /></button></span></header>
      <PopMenu at={menu} onClose={() => setMenu(null)} width={200}><MenuItem icon={<Pencil size={13} />} onClick={() => edit(page.id, (cs) => [...cs, { id: uid(), feature: "words", card: "", span: 12, text: "" }])}>Add words</MenuItem><MenuItem icon={<SlidersHorizontal size={13} />} onClick={() => setLook(true)}>Logo and colour</MenuItem><MenuItem icon={<FileText size={13} />} onClick={print}>Print or save as PDF</MenuItem><MenuItem icon={<Link2 size={13} />} onClick={() => void share(null)}>Link, without sums of money</MenuItem><div className="sep" /><MenuItem icon={<Copy size={13} />} onClick={copy}>Make a copy</MenuItem><div className="sep" /><MenuItem icon={<Trash2 size={13} />} danger onClick={remove}>Delete</MenuItem></PopMenu>
      {!shown.length ? <div className="pf-none"><Say>No cards yet.</Say><button type="button" className="btn sm" onClick={() => setAdding(true)}>Add cards</button></div> : null}
      <div className="out-grid">{shown.filter((s) => !big || s.put.id === big).map((one, i, all) => {
        const { put } = one, words = (c: Partial<Put>) => edit(page.id, (cs) => cs.map((x) => (x.id === put.id ? { ...x, ...c } : x)));
        if (!one.item) return <Cell key={put.id} id={put.id} span={put.span} onPlace={(from, after) => move(from, put.id, after)} onSpan={(span) => words({ span })}><section className="card pf-words-card"><header className="card-h"><h3><input aria-label="Heading" placeholder="Heading" value={put.card} onChange={(e) => words({ card: e.target.value.slice(0, 80) })} /></h3><button type="button" className="icon-btn" aria-label="Take these words off" onClick={() => edit(page.id, (cs) => cs.filter((c) => c.id !== put.id))}><X size={12} /></button></header><div className="card-b"><textarea aria-label="Words" rows={3} placeholder="Write here" value={put.text ?? ""} onChange={(e) => words({ text: e.target.value.slice(0, 5000) })} /><p className="pf-paper-only">{put.text}</p></div></section></Cell>;
        const { item, feature, pid } = one;
        const a = of(feature.id, pid), near = (d: -1 | 1) => move(put.id, all[i + d]?.put.id, d > 0), book = put.pid && books.find((b) => b.id === pid)?.name, title = `${item.title ?? feature.outputs.find((o) => o.key === item.keys[0])?.title ?? item.keys[0]}${book ? `, ${book}` : ""}`;
        return <Cell key={put.id} id={put.id} span={big ? 12 : put.span} onPlace={big ? undefined : (from, after) => move(from, put.id, after)} onSpan={big ? undefined : (span) => edit(page.id, (cs) => cs.map((c) => (c.id === put.id ? { ...c, span } : c)))}>
          {a?.data ? <CardPlace.Provider value={{ at: `${page.id}:${put.id}`, defaults }}><OutputCard item={{ ...item, title, span: put.span, opts: { ...item.opts, second: undefined } }} feature={feature} result={a.data} maximized={big === put.id} onToggleMax={() => setBig(big ? null : put.id)} onMove={near} onHide={() => edit(page.id, (cs) => cs.filter((c) => c.id !== put.id))} onSpan={(span) => edit(page.id, (cs) => cs.map((c) => (c.id === put.id ? { ...c, span } : c)))} scope={`${feature.id}:${page.id}`} /></CardPlace.Provider>
            : a?.error ? <section className="card"><header className="card-h"><h3>{title}</h3></header><div className="card-b"><p className="pf-why" role="alert">{(a.error as Error).message}</p></div></section> : <div className="skel" style={{ height: 300, borderRadius: 12 }} />}
        </Cell>;
      })}</div>
      {look ? <Look page={page} onClose={() => setLook(false)} /> : null}
      {link ? <Dialog title="Anyone with this link can see the page" onClose={() => setLink(null)} foot={<button type="button" className="btn primary" onClick={() => setLink(null)}>Done</button>}><input className="input" readOnly aria-label="Link" value={link} onFocus={(e) => e.target.select()} /><Say>It is copied. It shows the page as it is now, every sum as a share of the portfolio.</Say><textarea className="input mono" readOnly rows={2} aria-label="To embed it" value={`<iframe src="${link}&embed=1" width="800" height="600" style="border:0"></iframe>`} onFocus={(e) => e.target.select()} /><Links /></Dialog> : null}
      {adding ? <Choose page={page} features={features} items={items} onClose={() => setAdding(false)} /> : null}
    </div></ChartScope>
  );
}

/** Every card there is, found by typing. A click puts it on the page, another takes it off. */
function Choose({ page, features, items, onClose }: { page: Own; features: FeatureSpec[]; items: Record<string, Map<string, Item>>; onClose: () => void }) {
  const [text, setText] = useState(""), [pid, setPid] = useState(""), edit = usePages((s) => s.cards), { cards: books } = useChosen(), want = text.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const has = (feature: string, card: string) => page.cards.find((c) => c.feature === feature && c.card === card && (c.pid ?? "") === pid);
  const list = features.flatMap((f) => { const cards = [...(items[f.id]?.values() ?? [])].map((i) => ({ item: i, title: i.title ?? f.outputs.find((o) => o.key === i.keys[0])?.title ?? i.keys[0] })).filter((c) => want.every((w) => `${c.title} ${NAME(f.id)}`.toLowerCase().includes(w))); return cards.length ? [{ f, cards }] : []; });
  const flip = (feature: string, item: Item) => edit(page.id, (cs) => { const was = has(feature, item.keys[0]); return was ? cs.filter((c) => c.id !== was.id) : [...cs, { id: uid(), feature, card: item.keys[0], span: item.span, ...(pid ? { pid } : {}) }]; });
  return (
    <Dialog wide title="Add cards" onClose={onClose} foot={<button type="button" className="btn primary" onClick={onClose}>Done</button>}>
      <div className="pf-foot"><input className="input" type="search" autoFocus aria-label="Find a card" placeholder="Find a card" value={text} onChange={(e) => setText(e.target.value)} />
        {books.length > 1 ? <select className="input" aria-label="Portfolio of the cards added" value={pid} onChange={(e) => setPid(e.target.value)}><option value="">The page's portfolio</option>{books.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select> : null}</div>
      <div className="pf-shelf">{list.map(({ f, cards }) => <section key={f.id}><h3>{NAME(f.id)}</h3><ul>{cards.map(({ item, title }) => { const on = Boolean(has(f.id, item.keys[0])); return <li key={cardId(item)}><button type="button" aria-pressed={on} onClick={() => flip(f.id, item)}>{title}{on ? <Check size={13} /> : <Plus size={13} />}</button></li>; })}</ul></section>)}
        {list.length ? null : <Say>No card by that name.</Say>}</div>
    </Dialog>
  );
}

/** What the page looks like on paper and behind a link. */
function Look({ page, onClose }: { page: Own; onClose: () => void }) {
  const change = usePages((s) => s.change), take = (f?: File) => { if (!f) return; if (f.size > 300_000) { toast.error("A picture of up to 300 KB"); return; } const r = new FileReader(); r.onload = () => change(page.id, { logo: String(r.result) }); r.readAsDataURL(f); };
  return <Dialog title="Logo and colour" onClose={onClose} foot={<button type="button" className="btn primary" onClick={onClose}>Done</button>}><div className="pf-form">
    <label className="field"><span>Logo</span><input type="file" accept="image/png,image/jpeg,image/svg+xml,image/webp" onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} /></label>
    <label className="field"><span>Colour</span><input type="color" value={page.colour ?? "#2f6bff"} onChange={(e) => change(page.id, { colour: e.target.value })} /></label>
    <label className="field"><span>A line beside the logo</span><input className="input" maxLength={120} value={page.line ?? ""} onChange={(e) => change(page.id, { line: e.target.value || undefined })} /></label></div>
    <div className="pf-foot">{page.logo ? <button type="button" className="btn sm ghost" onClick={() => change(page.id, { logo: undefined })}>Remove the logo</button> : null}{page.colour ? <button type="button" className="btn sm ghost" onClick={() => change(page.id, { colour: undefined })}>Usual colours</button> : null}</div></Dialog>;
}

type Kept = Record<string, { name: string; at: number }>;
/** The links that are open, each of which can be closed. */
function Links() {
  const q = useQuery({ queryKey: [KEY, "shares"], queryFn: () => call<{ shares: Kept }>("GET", "/shares").then((d) => d.shares) }), list = Object.entries(q.data ?? {}).sort((a, b) => b[1].at - a[1].at);
  return list.length > 1 ? <ul className="pf-acts">{list.slice(0, 12).map(([t, s]) => <li key={t} className="pf-prob"><span><b>{s.name}</b><span>{new Date(s.at * 1000).toLocaleString()}</span></span><button type="button" className="btn sm" onClick={() => void call("DELETE", `/shares/${t}`).then(() => q.refetch())}>Close this link</button></li>)}</ul> : null;
}

type Shared = { name: string; page: Own; results: Record<string, FeatureResult>; at: number };
/** A page someone shared: read only, and with no sum of money in it. */
export function SharedPage({ token, features: ours }: { token: string; features: FeatureSpec[] }) {
  const features = [...ours, ...useFactorPages(), ...useVolPages()];
  const q = useQuery({ queryKey: [KEY, "shared", token], retry: false, staleTime: Infinity, queryFn: () => call<Shared>("GET", `/shares/${encodeURIComponent(token)}`) }), d = q.data;
  purse.hidden = true;
  if (q.error) return <div className="pf-home"><p className="pf-why" role="alert">{(q.error as Error).message}</p></div>;
  if (!d || !features.length) return <div className="pf-home"><div className="skel" style={{ height: 320, borderRadius: 12 }} /></div>;
  const { page } = d;
  return <ChartScope><div className="pf-home" data-lab="portfolio" data-shared style={page.colour ? { ["--s1" as string]: page.colour, ["--accent" as string]: page.colour } : undefined}>
    {page.logo || page.line ? <div className="pf-brand">{page.logo ? <img src={page.logo} alt="" /> : null}{page.line ? <span>{page.line}</span> : null}</div> : null}
    <header className="pf-head"><h1 className="pf-name">{page.name}</h1><span>{new Date(d.at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}</span></header>
    <div className="out-grid">{page.cards.map((c) => {
      if (c.feature === "words") return <section key={c.id} className="card" style={{ gridColumn: `span ${c.span}` }}>{c.card ? <header className="card-h"><h3>{c.card}</h3></header> : null}<div className="card-b"><p className="pf-written">{c.text}</p></div></section>;
      const feature = features.find((f) => f.id === c.feature), item = placesOf(c.feature).find((i) => i.keys[0] === c.card), result = d.results[`${c.feature}|${c.pid}`], spec = feature?.outputs.find((o) => o.key === c.card), out = result?.tables[c.card];
      if (!feature || !item || !result) return null;
      return <section key={c.id} className="card" style={{ gridColumn: `span ${c.span}`, minWidth: 0 }}><header className="card-h"><h3>{item.title ?? spec?.title ?? c.card}</h3></header><div className="card-b">{createElement(viewFor(item.view ?? spec?.render ?? "dataTable"), { rows: (out ?? []) as never, result, feature, spec, keys: item.keys, opts: item.opts, scope: `${feature.id}:shared` })}</div></section>;
    })}</div></div></ChartScope>;
}
