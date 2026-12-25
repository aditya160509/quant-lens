"use client";

import { useSearchParams } from "next/navigation";
import { useState } from "react";
import { FileText, Redo2, Sigma, Undo2, SlidersHorizontal, ClipboardPaste, Copy, Download, MoreHorizontal, Pencil, Trash2 } from "@/kit/icons";
import { ChartScope } from "@/charts/ChartScope";
import { KpiStrip } from "@/kit/KpiStrip";
import { useCardSync } from "@/modules/research/cardSync";
import { OutputCard } from "@/modules/research/OutputCard";
import type { FeatureSpec, SummaryCard } from "@/modules/research/types";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { useDo, useOverview, usePanel, wholeOf } from "../api";
import { PORTFOLIO_BASE } from "../base";
import { said } from "../edit/Measures";
import { metaOf, useExtra, useTrial } from "../card";
import { TrialNote } from "../ContextBar";
import { Filter } from "../Filter";
import { copyText } from "../Palette";
import { PortfolioSelect, useChosen } from "../Picker";
import { OVERVIEW } from "../portfolioLab";
import { day, dollars, gained, pct, purse, signed, tone } from "../views/parts";
import { All } from "./All";
import { OwnPage, SharedPage } from "./OwnPage";
import { usePages } from "./pages";
import { Start } from "./Start";

type Figure = SummaryCard & { key: string; share?: number | null };
const COLOR: Record<string, string> = { up: "var(--up)", down: "var(--down)" };

export function Home({ features }: { features: FeatureSpec[] }) {
  const query = useSearchParams(), shared = query?.get("shared"), show = query?.get("show"), page = usePages((s) => s.pages.find((p) => p.id === show));
  if (shared) return <SharedPage token={shared} features={features} />;
  return show === "all" ? <All /> : page ? <OwnPage key={page.id} page={page} features={features} /> : <One features={features} />;
}

/** The first screen: what it is worth, how it did, what to do about it, and everything held. */
function One({ features }: { features: FeatureSpec[] }) {
  const { id, set, cards, loading, error } = useChosen(), extra = useExtra(id, "pfoverview"), stop = useTrial((s) => s.show), overview = useOverview(id, extra), open = usePanel((s) => s.open), act = useDo(), [menu, setMenu] = useState<MenuAt | null>(null), [max, setMax] = useState<string | null>(null);
  useCardSync();
  const feature = features.find((f) => f.id === "pfoverview"), result = overview.data, card = cards.find((c) => c.id === id);
  if (error) return <div className="pf-home"><p className="pf-why" role="alert">{error.message}. Start the backend and reload.</p></div>;
  if (!loading && !cards.length) return <Start />;
  if (result) purse.value = metaOf(result).portfolio.value;
  const m = result ? metaOf(result) : null, figures = (result?.summary_cards ?? []) as Figure[], shown = OVERVIEW.filter((i) => !max || i.keys[0] === max);
  return (
    <ChartScope key={id ?? "none"}><div className="pf-home" data-lab="portfolio">
      <header className="pf-head"><PortfolioSelect bare />{m ? <span>Prices to {day(m.as_of)}</span> : null}{id ? <Filter id={id} /> : null}{extra.draft ? <TrialNote stop={() => stop(null)} /> : null}
        <span className="pf-btns"><button type="button" className="btn" onClick={() => open({ kind: "import", into: id })}><ClipboardPaste size={14} />Import</button><button type="button" className="btn" onClick={() => open({ kind: "edit", id })}><Pencil size={14} />Edit</button>
          <button type="button" className="btn icon" aria-label="More" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ x: r.right - 200, y: r.bottom + 6 }); }}><MoreHorizontal size={15} /></button></span></header>
      <PopMenu at={menu} onClose={() => setMenu(null)} width={200}>
        {card?.parent ? null : <MenuItem icon={<Copy size={13} />} onClick={() => { if (id && card) void act.copy(id, `${card.name} copy`.slice(0, 80)); }}>Make a copy</MenuItem>}
        <MenuItem icon={<Undo2 size={13} />} hint="Ctrl Z" onClick={() => { if (id) void act.undo(id); }}>Undo the last change</MenuItem>
        <MenuItem icon={<Redo2 size={13} />} hint="Ctrl Shift Z" onClick={() => { if (id) void act.redo(id); }}>Bring it back</MenuItem>
        <MenuItem icon={<Download size={13} />} onClick={() => location.assign(`${PORTFOLIO_BASE}/portfolios/${id}/file`)}>Download CSV</MenuItem>
        <MenuItem icon={<Download size={13} />} onClick={() => location.assign(`${PORTFOLIO_BASE}/portfolios/${id}/workbook`)}>Workbook with formulas</MenuItem>
        <MenuItem icon={<FileText size={13} />} onClick={() => { if (id) void copyText(id); }}>Copy for an assistant</MenuItem>
        <div className="sep" />
        <MenuItem icon={<SlidersHorizontal size={13} />} onClick={() => open({ kind: "presets" })}>Where settings start</MenuItem>
        <MenuItem icon={<Sigma size={13} />} onClick={() => open({ kind: "measures" })}>Your measures</MenuItem>
        <MenuItem icon={<SlidersHorizontal size={13} />} onClick={() => open({ kind: "line" })}>Change a line before use</MenuItem>
        {card?.parent ? null : <><div className="sep" /><MenuItem icon={<Trash2 size={13} />} danger onClick={() => { if (id && card) void act.remove(id, card.name, cards.find((c) => wholeOf(c.id) !== id)?.id ?? null); }}>Delete</MenuItem></>}
      </PopMenu>
      {overview.error && id ? <div className="pf-none"><p className="pf-why" role="alert">{(overview.error as Error).message}</p><button type="button" className="btn sm" onClick={() => open({ kind: "edit", id })}>Edit holdings</button></div> : null}
      {result ? <KpiStrip items={figures.filter((f) => f.key !== "holdings" && f.value !== null).map((f) => {
        if (f.key.startsWith("own:")) return { label: f.label, value: said(f.unit ?? "", f.value) };
        const money = f.unit === "money", t = ["day", "gain", "yearly"].includes(f.key) ? tone(f.value) : undefined;
        return { label: f.label, value: money ? (f.key === "value" ? dollars(f.value) : gained(f.value)) : f.key === "vol" ? pct(f.value, 1) : signed(f.value, 1), tone: t ? COLOR[t] : undefined, delta: typeof f.share === "number" ? signed(f.share, f.key === "day" ? 2 : 1) : undefined };
      })} /> : overview.isLoading || loading ? <div className="skel pf-skel" /> : null}
      {result?.meta.research_caveats?.length ? <p className="pf-caveat">{result.meta.research_caveats.join(" ")}</p> : null}
      <div className="out-grid">{result && feature ? shown.map((item) => (
        <div key={item.keys[0]} data-card={item.keys[0]} style={{ gridColumn: `span ${max ? 12 : item.span}`, minWidth: 0 }}><OutputCard item={item} feature={feature} result={result} maximized={Boolean(max)} onToggleMax={() => setMax(max ? null : item.keys[0])} scope={`pfoverview:${m?.portfolio.id}`} /></div>
      )) : overview.isLoading || loading ? OVERVIEW.slice(0, 3).map((i) => <div key={i.keys[0]} className="skel" style={{ gridColumn: `span ${i.span}`, height: 320, borderRadius: 12 }} />) : null}</div>
      {cards.length && id === null && !loading ? <button type="button" className="btn" onClick={() => set(cards[0].id)}>Open {cards[0].name}</button> : null}
    </div></ChartScope>
  );
}
