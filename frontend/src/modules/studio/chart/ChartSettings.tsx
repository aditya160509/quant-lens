"use client";

import { Bookmark, Download, Eye, GitCompareArrows, Palette, X } from "lucide-react";
import type { ReactNode } from "react";
import type { Spread, View } from "./view";
import "../build/settings.css";

const PAGES = [["Display", Eye], ["Compare", GitCompareArrows], ["Templates", Bookmark], ["Export", Download]] as const;
export type SettingsPage = (typeof PAGES)[number][0];
const Row = ({ label, children }: { label: ReactNode; children: ReactNode }) => <label className="bd-num"><span>{label}</span>{children}</label>;

/** The chart's settings window: what is drawn, what it is compared with, saved views and exports. */
export function ChartSettings({ page, onPage, onClose, sym, view, setV, onLooks, compare, onCompare, spread, onSpread, baseline, templates, onApply, onSaveTemplate, onDeleteTemplate, onPng, onCsv, onLink }: {
  page: SettingsPage; onPage: (p: SettingsPage) => void; onClose: () => void; sym: string; view: View; setV: (p: Partial<View>) => void; onLooks: () => void;
  compare: string[]; onCompare: (c: string[]) => void; spread: Spread | null; onSpread: (s: Spread | null) => void; baseline: { text: string; pinned: boolean; toggle: () => void };
  templates: string[]; onApply: (n: string) => void; onSaveTemplate: (n: string) => void; onDeleteTemplate: (n: string) => void; onPng: () => void; onCsv: () => void; onLink: () => void;
}) {
  const check = (label: string, k: "dw" | "eq" | "regime" | "vol" | "ad" | "tint" | "blind") => <Row label={label}><input type="checkbox" checked={!!view[k]} onChange={(e) => setV({ [k]: e.target.checked })} /></Row>;
  return (
    <dialog className="sh-import bd-set is-sm" aria-label="Chart settings" ref={(d) => { if (d && !d.open) d.showModal(); }} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <nav className="bd-set-nav" aria-label="Chart settings pages">
        {PAGES.map(([n, I]) => <button key={n} type="button" aria-current={page === n ? "page" : undefined} onClick={() => onPage(n)}><I size={16} />{n}</button>)}
        <button type="button" onClick={(e) => { e.currentTarget.closest("dialog")?.close(); onLooks(); }}><Palette size={16} />Colours and axes…</button>
      </nav>
      <div className="bd-set-main">
        <div className="bd-set-hd"><h2 className="bd-set-crumb">{page}</h2><button type="button" className="icon-btn" aria-label="Close" title="Close" onClick={(e) => e.currentTarget.closest("dialog")?.close()}><X size={15} /></button></div>
        <div className="bd-set-body"><div className="bd-set-col">
          {page === "Display" ? <>
            <h3>Price</h3>
            <div className="bd-nums">
              <Row label="Higher timeframe behind price"><select className="input" value={view.htf ?? ""} onChange={(e) => setV({ htf: e.target.value as View["htf"] })}><option value="">Off</option><option value="W">Weekly candles</option><option value="M">Monthly candles</option></select></Row>
              {check("Shade candles by relative volume", "tint")}
              {check("Market regime behind price", "regime")}
              {check("Data window", "dw")}
            </div>
            <h3>Panes</h3>
            <div className="bd-nums">{check("Volume bars", "vol")}{check("Accumulation and distribution", "ad")}{check("Equity, drawdown and exposure", "eq")}</div>
            <h3>Volume at price</h3>
            <div className="bd-nums"><Row label="Volume fades by half after"><select className="input" value={view.half ?? 40} onChange={(e) => setV({ half: Number(e.target.value) })}>{[10, 20, 40, 80, 160].map((n) => <option key={n} value={n}>{n} bars</option>)}</select></Row></div>
          </> : null}
          {page === "Compare" ? <>
            <div className="bd-nums">
              <Row label="Compare with"><input className="input" placeholder="QQQ, IWM" defaultValue={compare.join(", ")} onBlur={(e) => onCompare(e.currentTarget.value.split(",").map((x) => x.trim().toUpperCase()).filter((x) => x && x !== sym))} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} /></Row>
              <Row label="Spread against"><input className="input" placeholder="QQQ" defaultValue={spread?.sym ?? ""} onBlur={(e) => { const v = e.currentTarget.value.trim().toUpperCase(); onSpread(v && v !== sym ? { sym: v, mode: spread?.mode ?? "ratio" } : null); }} onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} /></Row>
              <Row label="Spread type"><select className="input" value={spread?.mode ?? "ratio"} disabled={!spread} onChange={(e) => spread && onSpread({ ...spread, mode: e.target.value as Spread["mode"] })}><option value="ratio">Ratio A/B</option><option value="diff">Difference A−B</option></select></Row>
              <div className="bd-num"><span>{baseline.text}</span><button type="button" className="btn sm" onClick={baseline.toggle}>{baseline.pinned ? "Clear" : "Pin"}</button></div>
            </div>
          </> : null}
          {page === "Templates" ? <div className="bd-nums">
            {templates.map((n) => <div key={n} className="bd-num"><span>{n}</span><span className="bd-row-acts">
              <button type="button" className="btn sm" onClick={() => onApply(n)}>Apply</button>
              <button type="button" className="icon-btn" aria-label={`Delete ${n}`} title="Delete" onClick={() => onDeleteTemplate(n)}><X size={14} /></button></span></div>)}
            <form className="bd-num" onSubmit={(e) => { e.preventDefault(); const i = e.currentTarget.elements.namedItem("tpl") as HTMLInputElement, n = i.value.trim(); if (n) { onSaveTemplate(n); i.value = ""; } }}>
              <input name="tpl" className="input" placeholder="Name this view" aria-label="Template name" /><button className="btn sm primary">Save current view</button></form>
          </div> : null}
          {page === "Export" ? <div className="bd-nums">
            <div className="bd-num"><span>Link to this view</span><button type="button" className="btn sm" onClick={onLink}>Copy link</button></div>
            <div className="bd-num"><span>Chart image</span><button type="button" className="btn sm" onClick={onPng}>Download PNG</button></div>
            <div className="bd-num"><span>Bars and plots</span><button type="button" className="btn sm" onClick={onCsv}>Download CSV</button></div>
          </div> : null}
        </div></div>
      </div>
    </dialog>
  );
}
