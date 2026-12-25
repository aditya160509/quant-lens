"use client";

import { keepPreviousData, useQueries } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { ChartScope } from "@/charts/ChartScope";
import { Check, Copy, MoreHorizontal, Plus, Trash2 } from "@/kit/icons";
import { cardId, placed } from "@/modules/research/cardPrefs";
import { useCardSync } from "@/modules/research/cardSync";
import { Cell } from "@/modules/research/Cells";
import type { Item } from "@/modules/research/layouts";
import { OutputCard } from "@/modules/research/OutputCard";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { call, KEY } from "../api";
import { CardPlace, extraOf, useSettings, useSlices, useTrial } from "../card";
import { Dialog } from "../edit/Dialog";
import { Filter } from "../Filter";
import { useChosen } from "../Picker";
import { NAME, placesOf } from "../portfolioLab";
import { Say } from "../views/parts";
import { uid, usePages, type Own, type Put } from "./pages";

const PERIODS: [string, string][] = [["", "Usual periods"], ["1m", "1 month"], ["3m", "3 months"], ["6m", "6 months"], ["ytd", "This year"], ["1y", "1 year"], ["3y", "3 years"], ["5y", "5 years"], ["10y", "10 years"], ["all", "All"]];
const AGAINST = ["SPY", "VTI", "QQQ", "AGG", "EFA"];

/** A page the reader put together. Each card is asked for its own portfolio; those that share a page and a portfolio are answered together. */
export function OwnPage({ page, features }: { page: Own; features: FeatureSpec[] }) {
  const { id: open, cards: books } = useChosen(), { change, cards: edit, drop, add, back } = usePages(), router = useRouter(), [adding, setAdding] = useState(!page.cards.length), [menu, setMenu] = useState<MenuAt | null>(null), [big, setBig] = useState<string | null>(null), [name, setName] = useState<string | null>(null);
  const on = useTrial((s) => s.on), mine = useSettings((s) => s.mine), slices = useSlices((s) => s.now);
  useCardSync();
  const known = (x?: string) => (x && books.some((b) => b.id === x) ? x : undefined), whole = known(page.pid) ?? open;
  const items = useMemo(() => Object.fromEntries(features.map((f) => [f.id, new Map(placesOf(f.id).map((i) => [i.keys[0], i]))])), [features]);
  const shown = page.cards.flatMap((c) => { const item = items[c.feature]?.get(c.card), feature = features.find((f) => f.id === c.feature); return item && feature ? [{ put: c, item, feature, pid: known(c.pid) ?? whole }] : []; });
  const groups = useMemo(() => { const g = new Map<string, { feature: string; pid: string; cards: Set<string> }>(); for (const s of shown) { if (!s.pid) continue; const k = `${s.feature.id}|${s.pid}`; if (!g.has(k)) g.set(k, { feature: s.feature.id, pid: s.pid, cards: new Set() }); g.get(k)!.cards.add(String(s.item.opts?.card)); } return [...g.entries()]; }, [shown]);
  const answers = useQueries({ queries: groups.map(([, g]) => {
    const payload = { portfolio_id: g.pid, ...extraOf(g.pid, g.feature, on, mine, slices), ...(page.period ? { period: page.period } : {}), ...(page.benchmark ? { against_all: page.benchmark } : {}), }, asked = [...g.cards].sort(), updated = books.find((b) => b.id === g.pid)?.updated;
    return { queryKey: [KEY, "look", g.feature, payload, asked, updated], staleTime: 300_000, retry: false, placeholderData: keepPreviousData, queryFn: () => call<FeatureResult>("POST", "/look", { page: g.feature.slice(2), payload, cards: asked }) };
  }) });
  const of = (feature: string, pid: string | null) => answers[groups.findIndex(([k]) => k === `${feature}|${pid}`)];
  const at = usePages.getState().pages.findIndex((p) => p.id === page.id);
  const remove = () => { drop(page.id); router.push("/portfolio"); toast((t) => <span className="pf-toast">{page.name} deleted<button type="button" className="btn sm" onClick={() => { toast.dismiss(t.id); back(page, at); router.push(`/portfolio?show=${page.id}`); }}>Undo</button></span>, { duration: 8000 }); };
  const copy = () => { const next = { ...page, id: uid(), name: `${page.name} copy`, cards: page.cards.map((c) => ({ ...c, id: uid() })) }; add(next); router.push(`/portfolio?show=${next.id}`); };
  const move = (from: string, to: string | undefined, after: boolean) => { const a = page.cards.find((c) => c.id === from), b = page.cards.find((c) => c.id === to); if (a && b) edit(page.id, (cs) => placed(cs, cs.find((c) => c.id === from)!, cs.find((c) => c.id === to)!, after)); };
  const defaults = useMemo(() => (page.period ? { period: page.period } : {}), [page.period]);
  return (
    <ChartScope key={page.id}><div className="pf-home" data-lab="portfolio">
      <header className="pf-head">
        <input className="pf-title" aria-label="Name of this page" maxLength={60} value={name ?? page.name} onChange={(e) => setName(e.target.value)} onBlur={() => { if (name?.trim()) change(page.id, { name: name.trim() }); setName(null); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
        <span className="pf-btns pf-page-set">
          {whole ? <Filter id={whole} /> : null}
          <select className="input sm" aria-label="Portfolio of this page" value={known(page.pid) ?? ""} onChange={(e) => change(page.id, { pid: e.target.value || undefined })}><option value="">The open portfolio</option>{books.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}</select>
          <select className="input sm" aria-label="Period" value={page.period ?? ""} onChange={(e) => change(page.id, { period: e.target.value || undefined })}>{PERIODS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select>
          <select className="input sm" aria-label="Benchmark" value={page.benchmark ?? ""} onChange={(e) => change(page.id, { benchmark: e.target.value || undefined })}><option value="">Its own benchmark</option>{[...new Set([...AGAINST, ...(page.benchmark && !page.benchmark.startsWith("p:") ? [page.benchmark] : [])])].map((b) => <option key={b} value={b}>{b}</option>)}{books.filter((b) => !b.parent && b.id !== whole).map((b) => <option key={b.id} value={`p:${b.id}`}>{b.name}</option>)}</select>
          <button type="button" className="btn" onClick={() => setAdding(true)}><Plus size={14} />Add cards</button>
          <button type="button" className="btn icon" aria-label="More" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ x: r.right - 200, y: r.bottom + 6 }); }}><MoreHorizontal size={15} /></button></span></header>
      <PopMenu at={menu} onClose={() => setMenu(null)} width={200}><MenuItem icon={<Copy size={13} />} onClick={copy}>Make a copy</MenuItem><div className="sep" /><MenuItem icon={<Trash2 size={13} />} danger onClick={remove}>Delete</MenuItem></PopMenu>
      {!shown.length ? <div className="pf-none"><Say>No cards yet.</Say><button type="button" className="btn sm" onClick={() => setAdding(true)}>Add cards</button></div> : null}
      <div className="out-grid">{shown.filter((s) => !big || s.put.id === big).map(({ put, item, feature, pid }, i, all) => {
        const a = of(feature.id, pid), near = (d: -1 | 1) => move(put.id, all[i + d]?.put.id, d > 0), book = put.pid && books.find((b) => b.id === pid)?.name, title = `${item.title ?? feature.outputs.find((o) => o.key === item.keys[0])?.title ?? item.keys[0]}${book ? `, ${book}` : ""}`;
        return <Cell key={put.id} id={put.id} span={big ? 12 : put.span} onPlace={big ? undefined : (from, after) => move(from, put.id, after)} onSpan={big ? undefined : (span) => edit(page.id, (cs) => cs.map((c) => (c.id === put.id ? { ...c, span } : c)))}>
          {a?.data ? <CardPlace.Provider value={{ at: `${page.id}:${put.id}`, defaults }}><OutputCard item={{ ...item, title, span: put.span, opts: { ...item.opts, second: undefined } }} feature={feature} result={a.data} maximized={big === put.id} onToggleMax={() => setBig(big ? null : put.id)} onMove={near} onHide={() => edit(page.id, (cs) => cs.filter((c) => c.id !== put.id))} onSpan={(span) => edit(page.id, (cs) => cs.map((c) => (c.id === put.id ? { ...c, span } : c)))} scope={`${feature.id}:${page.id}`} /></CardPlace.Provider>
            : a?.error ? <section className="card"><header className="card-h"><h3>{title}</h3></header><div className="card-b"><p className="pf-why" role="alert">{(a.error as Error).message}</p></div></section> : <div className="skel" style={{ height: 300, borderRadius: 12 }} />}
        </Cell>;
      })}</div>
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
