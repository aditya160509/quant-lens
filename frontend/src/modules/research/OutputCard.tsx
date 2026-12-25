"use client";

import { createElement, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import toast from "react-hot-toast";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { BarChart3, BookOpen, Check, ChevronDown, Copy, EyeOff, Link2, Loader2, Maximize2, Minimize2, MoreHorizontal, Pin, Plus, RotateCcw, Settings2, SlidersHorizontal, X } from "@/kit/icons";
import { Exhibit } from "@/kit/Exhibit";
import { copyPng, download, downloadCsv, downloadJson, downloadTickers, downloadXlsx } from "@/charts/export";
import { CardCharts, useChartScope } from "@/charts/ChartScope";
import type { Drawn, Look } from "@/charts/look";
import { Empty } from "@/kit/DataTable";
import { useLayout } from "@/workspace/layout";
import { MenuItem, MenuRow, PopMenu, Tooltip, type MenuAt } from "@/workspace/ui";
import { useManifest, useRunRows, useRuns, useScript } from "./api";
import { FIRST_BOARD, boardOf, cardId, isOwn, usePins } from "./cardPrefs";
import { ExportCard } from "./ExportCard";
import { label, out } from "./format";
import { lab } from "./lab";
import type { Item } from "./layouts";
import { LookPanel } from "./LookPanel";
import { ChartPanel } from "./outputs/ChartPanel";
import { columnsOf, type Fields } from "./outputs/columns";
import { Explore, KIND_GROUPS, VIEW_LABEL, defaults, packed, prepare, unpacked, useExplore, viewsFor, type ExploreConfig, type RunRef, type ViewKind } from "./outputs/explore";
import { ALT_VIEWS, CHART_VIEWS, LIVE_VIEWS, viewFor } from "./outputs/registry";
import type { FeatureResult, FeatureSpec } from "./types";

/** Which designed lens a reader picked for a card, remembered on this device. */
export const useLens = create<{ lens: Record<string, string>; set: (id: string, view: string | null) => void }>()(
  persist((set) => ({ lens: {}, set: (id, view) => set((s) => { const lens = { ...s.lens }; if (view) lens[id] = view; else delete lens[id]; return { lens }; }) }),
    { name: "lab-card-lens", storage: createJSONStorage(() => localStorage), version: 1 }),
);
const anchor = (e: { currentTarget: Element }, width: number): MenuAt => { const r = e.currentTarget.getBoundingClientRect(); return { x: r.right - width, y: r.bottom + 4 }; };
const when = (t: number) => new Date(t).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
/** Every output of a run that holds rows, by name. */
const outputsOf = (r: FeatureResult) => [...new Set([...Object.keys(r.tables ?? {}), ...Object.keys(r.charts ?? {})])].filter((k) => { const rows = out(r, k); return rows.length > 0 && typeof rows[0] === "object" && columnsOf(rows, "number").length > 0; });

export function OutputCard({ item, feature, result: given, maximized, onToggleMax, onHide, onMove, onSpan, onDuplicate, scope, index }: {
  item: Item;
  feature: FeatureSpec;
  result: FeatureResult;
  maximized: boolean;
  onToggleMax: () => void;
  onHide?: () => void;
  onMove?: (d: -1 | 1) => void;
  onSpan?: (span: number) => void;
  onDuplicate?: () => void;
  scope: string;
  /** Exhibit number on the page, for labs that number them. */
  index?: number;
}) {
  const body = useRef<HTMLDivElement>(null), card = (lab().useCard ?? plainCard)({ item, feature, result: given }), result = card.result;
  const mine = isOwn(item.keys[0]), currentJob = scope.split(":")[1];
  const specOf = (k: string) => feature.outputs.find((o) => o.key === k), key = item.keys.find((k) => out(result, k).length) ?? item.keys[0], spec = specOf(key), designed = item.view ?? spec?.render ?? "dataTable", dup = item.copy ? `#${item.copy}` : "", lensId = `${feature.id}:${item.keys[0]}:${designed}${dup}`, cfgId = `${feature.id}:${item.keys[0]}:${item.view ?? ""}${dup}`;
  const alts = mine ? [] : ALT_VIEWS[designed] ?? [], lens = useLens((st) => st.lens[lensId]), setLens = useLens((st) => st.set), viewName = lens && alts.some((a) => a.view === lens) ? lens : designed, isChart = CHART_VIEWS.has(viewName), live = LIVE_VIEWS.has(designed);
  const kept = useExplore((st) => st.configs[cfgId]), first0 = useMemo(() => (mine && !kept ? outputsOf(result)[0] : undefined), [mine, kept, result]);
  // An output just added starts as the first thing the run holds.
  const own = useMemo<ExploreConfig | undefined>(() => { if (kept || !first0) return kept; const rows = out(result, first0), f = feature.outputs.find((o) => o.key === first0)?.fields; return { ...defaults(rows, viewsFor(rows, f)[0], f), source: first0, name: "New output" }; }, [kept, first0, result, feature]), typeDefault = useExplore((st) => st.configs[`type:${viewName}`]), templates = useExplore((st) => st.templates), setCustom = useExplore((st) => st.set), keepAs = useExplore((st) => st.keepAs);
  const script = useScript(own?.source === "python" ? currentJob : undefined, own?.python), first = out(result, key), source = own?.source && (own.source === "python" || out(result, own.source).length) ? own.source : key, raw = source === "python" ? script.data?.rows ?? NO_ROWS : source === key ? first : out(result, source), fields = useMemo(() => fieldsOf(feature, source, own), [feature, source, own]);
  const kinds: ViewKind[] = raw.length ? viewsFor(raw, fields) : [];
  // A reader's default for this kind of output applies until they choose something for this card.
  const custom: ExploreConfig | undefined = own?.source === "python" ? (raw.length ? { ...fit(own, raw, undefined), kind: own.kind } : own) : own ?? (typeDefault && first.length && viewsFor(first, spec?.fields).includes(typeDefault.kind) ? defaults(first, typeDefault.kind, spec?.fields) : undefined);
  const others = useRunRows(custom?.runs, source), also = custom?.also, asked = useMemo(() => (also ?? []).map((k) => ({ name: (feature.outputs.find((o) => o.key === k)?.title ?? label(k)).toLowerCase(), rows: out(result, k) })).filter((o) => o.rows.length), [also, feature, result]);
  const made = useMemo(() => (custom ? prepare(raw, custom, asked) : { rows: raw, errors: {} }), [custom, raw, asked]);
  const [viewMenu, setViewMenu] = useState<MenuAt | null>(null), [menu, setMenu] = useState<MenuAt | null>(null), [editing, setEditing] = useState(mine && !kept), [exporting, setExporting] = useState(false), [about, setAbout] = useState(false);
  const history = useRuns((st) => st.runs), manifest = useManifest().data;
  const runs = useMemo<RunRef[]>(() => history.filter((r) => r.status === "completed" && r.jobId !== currentJob && r.featureId in lab().catalog).slice(0, 40).flatMap((r) => {
    const at = `${r.name ?? r.featureName}${r.sweep ? `, ${label(r.sweep.key)} ${r.sweep.value}` : ""}, ${when(r.startedAt)}`;
    if (r.featureId === feature.id) return [{ id: r.jobId, name: at }];
    const outs = manifest?.find((f) => f.id === r.featureId)?.outputs ?? [], other = outs.find((o) => o.key === source) ?? outs.find((o) => o.primary && o.source === "charts") ?? outs.find((o) => o.source === "charts");
    return other ? [{ id: r.jobId, name: `${r.name ?? r.featureName}, ${other.title.toLowerCase()}, ${when(r.startedAt)}`, key: other.key }] : [];
  }), [history, currentJob, feature.id, manifest, source]);
  const sources = useMemo(() => { const has = outputsOf(result), name = (k: string): [string, string] => [k, feature.outputs.find((o) => o.key === k)?.title ?? label(k)], mine = item.keys.filter((k) => has.includes(k)); return { own: mine.map(name), all: has.filter((k) => !mine.includes(k)).map(name) }; }, [result, feature, item.keys]);
  const pins = usePins((st) => st.pins), togglePin = usePins((st) => st.toggle), zoomed = useChartScope(), boards = [...new Set([FIRST_BOARD, ...pins.map(boardOf)])], on = (board: string) => pins.some((p) => p.featureId === feature.id && p.card === cardId(item) && boardOf(p) === board), [naming, setNaming] = useState<string | null>(null);
  const logged = lens0(useLens((st) => st.lens[`log:${cfgId}`])), lookText = useLens((st) => st.lens[`look:${cfgId}`]), look = useMemo(() => readLook(lookText), [lookText]);
  // A card can hold several charts; the settings list the lines of all of them once each.
  const [drawnBy, setDrawnBy] = useState<{ lines: Drawn[]; format: (v: number) => string } | null>(null), [lookAt, setLookAt] = useState<MenuAt | null>(null), timed = drawnBy !== null, own_ = Boolean(custom), charts = useMemo(() => ({ log: logged, look: own_ ? undefined : look, seen: (lines: Drawn[], format: (v: number) => string) => setDrawnBy((d) => { const was = d?.lines ?? [], next = [...was.map((l) => lines.find((x) => x.key === l.key) ?? l), ...lines.filter((l) => !was.some((x) => x.key === l.key))]; return JSON.stringify(next) === JSON.stringify(was) && d?.format === format ? d : { lines: next, format }; }) }), [logged, look, own_]);
  const title = (mine ? custom?.name : undefined) ?? item.title ?? spec?.title ?? (mine ? "New output" : label(key)), hint = item.hint ?? spec?.description, finding = custom ? null : lab().takeaway?.(feature.id, key, item.view, result) ?? null, name = `${feature.id}_${source}`, rows = made.rows;
  const svg = () => body.current?.querySelector("svg[role='img'], svg[role='group']") as SVGSVGElement | null;
  const screens = lab().id === "screener";
  const cols = Object.keys(rows[0] ?? {}), cell = (v: unknown) => (v === null || v === undefined ? "" : String(v));
  const tsv = () => [cols.join("\t"), ...rows.map((r) => cols.map((c) => cell(r[c]).replace(/[\t\n]/g, " ")).join("\t"))].join("\n");
  const markdown = () => [`| ${cols.join(" | ")} |`, `|${cols.map(() => " --- ").join("|")}|`, ...rows.map((r) => `| ${cols.map((c) => cell(r[c]).replace(/\|/g, "\\|")).join(" | ")} |`)].join("\n");
  // An output the run returned as an empty list: say so instead of drawing an empty frame.
  const held = result.tables?.[key] ?? result.charts?.[key] ?? result.sections?.[key], empty = !item.always && Array.isArray(held) && held.length === 0;
  const exportable = rows.length > 0 && !["latex", "csv", "pdf"].includes(viewName);
  const choose = (kind: ViewKind) => { const keepData = own ? { source: own.source, python: own.python, name: own.name, also: own.also, runs: own.runs, formulas: own.formulas, where: own.where, style: own.style } : {}; setCustom(cfgId, { ...defaults(raw, kind, fields), ...keepData }); setEditing(true); setViewMenu(null); };
  const designedView = (view: string | null) => { setCustom(cfgId, null); setLens(lensId, view); setEditing(false); setViewMenu(null); };
  const link = () => { if (!custom) return; const u = new URL(location.href); u.searchParams.set("card", cardId(item)); u.searchParams.set("chart", packed(custom)); void navigator.clipboard?.writeText(u.toString()).then(() => toast.success("Link copied")); };
  // A link to a chart opens it on its card, once.
  useEffect(() => {
    const u = new URL(location.href), c = u.searchParams.get("card") === cardId(item) ? unpacked(u.searchParams.get("chart") ?? "") : null;
    if (!c) return;
    u.searchParams.delete("card"); u.searchParams.delete("chart"); history_(u);
    setCustom(cfgId, c); setTimeout(() => body.current?.closest("section")?.scrollIntoView({ block: "center" }), 80);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chart = custom ? (
    <div className="cp-body"><div className={editing ? "cp-wrap" : undefined}>
      <div aria-busy={others.loading || undefined}>{rows.length ? <Explore rows={rows} config={custom} fields={fields} runs={others.rows} /> : <p className="chart-empty">{source === "python" ? (script.isFetching ? "Running…" : script.data?.error ? "The script stopped" : "Run the script") : "No rows match."}</p>}{others.missing.length ? <p className="chart-empty">Not on the server any more: {others.missing.join(", ")}</p> : null}</div>
      {editing ? <ChartPanel rows={rows} raw={raw} config={custom} fields={fields} errors={made.errors} sources={sources} runs={runs} onChange={(c) => { const other = c.source && c.source !== "python" && c.source !== custom.source && c.source !== source ? out(result, c.source) : null; setCustom(cfgId, other ? { ...defaults(other, viewsFor(other, specOf(c.source!)?.fields)[0], specOf(c.source!)?.fields), source: c.source, name: c.name, style: c.style } : c); }}
        onClose={() => setEditing(false)} script={lab().script && currentJob !== "draft" ? { said: script.data?.stdout ?? "", error: script.error?.message ?? script.data?.error ?? null, line: script.data?.error_line ?? null, busy: script.isFetching } : undefined} onReset={() => { if (!mine) designedView(null); else setCustom(cfgId, { kind: "table", source: custom.source, python: custom.python, name: custom.name }); }} onTemplate={(n) => keepAs(n, custom)} onLink={link} /> : null}
    </div></div>
  ) : undefined;
  // Without the settings beside it, for a picture of the card.
  const plain = custom && rows.length ? <Explore rows={rows} config={custom} fields={fields} runs={others.rows} /> : null;
  const drawn = plain && !live ? plain : createElement(viewFor(plain ? designed : viewName), { rows: first, result, feature, spec, keys: item.keys, opts: item.opts, scope, chart: plain ?? undefined });
  const tick = (on: boolean) => (on ? <Check size={13} /> : <span style={{ width: 13 }} />);

  return (
    <Exhibit id={item.keys[0]} name={title} finding={finding} hint={hint} note={item.note} flush={item.flush && !custom} bodyRef={body}
      style={maximized ? { minHeight: "100%" } : undefined} onContextMenu={(e) => { e.preventDefault(); setMenu({ x: e.clientX, y: e.clientY }); }}
      tools={<>
          {card.busy ? <Loader2 size={13} className="spin card-busy" aria-label="Working it out" /> : null}
          {item.toggle && alts.length && !custom ? (
            <div className="ub-seg card-toggle" role="radiogroup" aria-label="View">
              {[{ label: item.toggle, view: designed }, ...alts].map((a) => <button key={a.view} type="button" role="radio" aria-checked={viewName === a.view} onClick={() => setLens(lensId, a.view === designed ? null : a.view)}>{a.label}</button>)}
            </div>
          ) : null}
          {card.tool}
          {(kinds.length > 1 || alts.length > 0) && viewName !== "latex" ? (
            <button className="btn sm ghost view-as" aria-haspopup="menu" aria-label={`View of ${title}`} onClick={(e) => setViewMenu(anchor(e, 268))}>
              {custom ? VIEW_LABEL[custom.kind] : alts.find((a) => a.view === viewName)?.label ?? "View"}<ChevronDown size={11} />
            </button>
          ) : null}
          <Tooltip label="More">
            <button className="btn sm icon ghost" aria-haspopup="menu" aria-label={`More for ${title}`} onClick={(e) => setMenu(anchor(e, 220))}><MoreHorizontal size={14} /></button>
          </Tooltip>
          {maximized ? <Tooltip label={<span>Restore <span className="kbd">Esc</span></span>}><button className="btn sm icon ghost" onClick={onToggleMax} aria-label="Restore"><Minimize2 size={13} /></button></Tooltip> : null}
      </>}
      after={<>
      <PopMenu at={viewMenu} onClose={() => setViewMenu(null)} width={268}>
        {mine ? null : <MenuItem icon={tick(!custom && viewName === designed)} onClick={() => designedView(null)}>{alts.length && item.toggle ? item.toggle : "Designed"}</MenuItem>}
        {alts.map((a) => <MenuItem key={a.view} icon={tick(!custom && viewName === a.view)} onClick={() => designedView(a.view)}>{a.label}</MenuItem>)}
        {custom ? <><div className="sep" /><MenuItem icon={<SlidersHorizontal size={13} />} onClick={() => { setEditing(true); setViewMenu(null); }}>Edit this chart</MenuItem></> : null}
        {Object.keys(templates).length ? <><div className="sep" /><div className="hd">Templates</div>{Object.entries(templates).map(([n, c]) => <div key={n} className="x-tpl"><MenuItem icon={<span style={{ width: 13 }} />} onClick={() => { setCustom(cfgId, fit(c, raw, fields)); setViewMenu(null); }}>{n}</MenuItem><button type="button" className="icon-btn" aria-label={`Remove ${n}`} onClick={() => keepAs(n, null)}><X size={11} /></button></div>)}</> : null}
        {KIND_GROUPS.map(([g, list]) => { const can = list.filter((k) => kinds.includes(k)); return can.length ? <div key={g} role="group" aria-label={g}><div className="hd">{g}</div><div className="x-kinds">{can.map((k) => <button key={k} type="button" role="menuitem" data-on={custom?.kind === k || undefined} onClick={() => choose(k)}>{VIEW_LABEL[k]}</button>)}</div></div> : null; })}
        {custom && !mine ? <><div className="sep" /><MenuItem icon={<span style={{ width: 13 }} />} onClick={() => setCustom(`type:${viewName}`, { kind: custom.kind })}>{VIEW_LABEL[custom.kind]} for every card like this</MenuItem></> : null}
        {typeDefault ? <MenuItem icon={<span style={{ width: 13 }} />} onClick={() => setCustom(`type:${viewName}`, null)}>Stop using {VIEW_LABEL[typeDefault.kind].toLowerCase()} for cards like this</MenuItem> : null}
      </PopMenu>
      <PopMenu at={menu} onClose={() => { setMenu(null); setNaming(null); }}>
        <MenuItem icon={maximized ? <Minimize2 size={13} /> : <Maximize2 size={13} />} onClick={onToggleMax} hint={maximized ? "Esc" : undefined}>{maximized ? "Restore" : "Expand"}</MenuItem>
        {kinds.length ? <MenuItem icon={<BarChart3 size={13} />} onClick={() => { if (!custom) choose(kinds[0]); setEditing(true); }}>{custom ? "Edit this chart" : "Make your own chart"}</MenuItem> : null}
        {timed && !custom ? <MenuItem icon={<SlidersHorizontal size={13} />} onClick={() => setLookAt(menu)}>Lines and axis</MenuItem> : null}
        {zoomed && timed ? <MenuItem icon={tick(zoomed.linked)} onClick={() => zoomed.setLinked(!zoomed.linked)}>Zoom every chart together</MenuItem> : null}
        {currentJob && currentJob !== "draft" ? <><div className="sep" /><div className="hd">Boards</div>{boards.map((b) => <MenuItem key={b} icon={on(b) ? <Check size={13} /> : <Pin size={13} />} onClick={() => togglePin({ featureId: feature.id, card: cardId(item), jobId: currentJob, board: b, span: item.span })}>{b}</MenuItem>)}
          {naming === null ? <span onClick={(e) => e.stopPropagation()}><MenuItem icon={<Plus size={13} />} onClick={() => setNaming("")}>New board</MenuItem></span> : <form className="lay-form" onClick={(e) => e.stopPropagation()} onSubmit={(e) => { e.preventDefault(); if (!naming.trim()) return; togglePin({ featureId: feature.id, card: cardId(item), jobId: currentJob, board: naming.trim(), span: item.span }); setNaming(null); setMenu(null); }}><input className="input sm" autoFocus aria-label="Board name" placeholder="Name" value={naming} onChange={(e) => setNaming(e.target.value)} /><button className="btn sm" disabled={!naming.trim()}>Add</button></form>}</> : null}
        <div className="sep" />
        <MenuRow label="Copy" items={[rows.length ? ["Data", () => void navigator.clipboard?.writeText(tsv()).then(() => toast.success("Copied"))] : null, rows.length ? ["Markdown", () => void navigator.clipboard?.writeText(markdown()).then(() => toast.success("Copied"))] : null,
          ["Image", () => { const sv = svg(); if (sv) void copyPng(sv, name).then((ok) => { if (ok) toast.success("Copied"); }); else setExporting(true); }], custom ? ["Link", link] : null]} />
        <MenuRow label="Export" items={[exportable ? ["CSV", () => downloadCsv(rows, name)] : null, exportable && !screens ? ["TSV", () => download(`${name}.tsv`, new Blob([tsv()], { type: "text/tab-separated-values" }))] : null, ["Print", () => setExporting(true)],
          exportable && screens ? ["JSON", () => downloadJson(rows, name, (result.meta as { limitations?: string[] }).limitations)] : null, exportable && screens ? ["Excel", () => void downloadXlsx(rows, name, `${lab().base}/export/xlsx`)] : null, exportable && screens && "ticker" in rows[0] ? ["Tickers", () => downloadTickers(rows, name)] : null]} />
        {onSpan ? <><div className="sep" /><MenuRow label="Width" items={([[4, "⅓"], [6, "½"], [8, "⅔"], [12, "Full"]] as const).map(([sp, w]) => [w, () => onSpan(sp), item.span === sp])} /></> : null}
        {onMove ? <MenuRow label="Move" items={[["Earlier", () => onMove(-1)], ["Later", () => onMove(1)]]} /> : null}
        {onDuplicate && !mine ? <MenuItem icon={<Copy size={13} />} onClick={onDuplicate}>Duplicate</MenuItem> : null}
        {onHide ? <MenuItem icon={<EyeOff size={13} />} onClick={onHide}>{item.copy ? "Remove copy" : mine ? "Remove" : "Hide"}</MenuItem> : null}
        <div className="sep" />
        <MenuItem icon={<Settings2 size={13} />} onClick={() => useLayout.getState().set("right", true, true)}>Run settings</MenuItem>
        {hint || feature.description || lab().about ? <MenuItem icon={<BookOpen size={13} />} onClick={() => setAbout(true)}>About this method</MenuItem> : null}
        {(custom || lens || lookText || logged !== undefined) && !mine ? <MenuItem icon={<RotateCcw size={13} />} onClick={() => { designedView(null); setLens(`look:${cfgId}`, null); setLens(`log:${cfgId}`, null); }}>Reset this card</MenuItem> : null}
        <MenuItem icon={<RotateCcw size={13} />} onClick={() => { useExplore.setState({ configs: {} }); useLens.setState({ lens: {} }); }}>Reset every card</MenuItem>
      </PopMenu>
      <PopMenu at={lookAt} onClose={() => setLookAt(null)} width={300} sticky>{drawnBy ? <LookPanel lines={drawnBy.lines} format={drawnBy.format} look={look} log={logged} onLook={(l) => setLens(`look:${cfgId}`, Object.keys(l).length ? JSON.stringify(l) : null)} onLog={(on) => setLens(`log:${cfgId}`, on ? "on" : "off")} onReset={() => { setLens(`look:${cfgId}`, null); setLens(`log:${cfgId}`, null); }} /> : null}</PopMenu>
      {exporting ? <ExportCard name={name} title={title} onClose={() => setExporting(false)}>{drawn}</ExportCard> : null}
      {about ? <MethodDrawer title={title} hint={hint} feature={feature} result={result} own={lab().about?.({ item, feature, result })} onClose={() => setAbout(false)} /> : null}
      </>}>
        <CardCharts value={charts}>{empty && !custom ? <Empty text={`No rows for ${title.toLowerCase()} with these settings.`} /> : chart && !live ? chart : createElement(viewFor(chart ? designed : viewName), { rows: first, result, feature, spec, keys: item.keys, opts: item.opts, scope, chart })}</CardCharts>
    </Exhibit>
  );
}
const NO_ROWS: Record<string, unknown>[] = [];
const readLook = (text?: string): Look | undefined => { try { return text ? (JSON.parse(text) as Look) : undefined; } catch { return undefined; } };
/** A kept "on" or "off"; anything else leaves the chart as designed. */
const lens0 = (v: string | undefined) => (v === "on" ? true : v === "off" ? false : undefined);
const plainCard = ({ result }: { item: Item; feature: FeatureSpec; result: FeatureResult }): { result: FeatureResult; tool?: undefined; busy?: boolean } => ({ result });
const history_ = (u: URL) => window.history.replaceState(window.history.state, "", u);

/** What the columns mean, with the outputs joined on carrying their own meaning under their new names. */
function fieldsOf(feature: FeatureSpec, source: string, c?: ExploreConfig): Fields | undefined {
  const own = feature.outputs.find((o) => o.key === source)?.fields;
  const joined = (c?.also ?? []).flatMap((k) => { const o = feature.outputs.find((x) => x.key === k); return Object.entries(o?.fields ?? {}).map(([col, f]) => [`${col} @ ${o!.title.toLowerCase()}`, { ...f, label: f.label }] as const); });
  return own || joined.length ? { ...own, ...Object.fromEntries(joined) } : undefined;
}
/** A template on other data: its columns where they exist, and sensible ones where they do not. */
export function fit(t: ExploreConfig, rows: Parameters<typeof viewsFor>[0], fields?: Fields): ExploreConfig {
  const can = viewsFor(rows, fields), kind = can.includes(t.kind) ? t.kind : can[0], start = defaults(rows, kind, fields), cols = new Set([...columnsOf(rows), ...(t.formulas ?? []).map((f) => f.name)]), ok = (c?: string) => (c && cols.has(c) ? c : undefined), ys = (t.ys ?? []).filter((y) => cols.has(y));
  return { ...t, kind, x: ok(t.x) ?? start.x, ys: ys.length ? ys : start.ys, group: ok(t.group) ?? (t.group ? undefined : start.group), facet: ok(t.facet), size: ok(t.size), color: ok(t.color), agg: t.agg && cols.has(t.agg.by) ? t.agg : undefined, where: t.where?.filter((w) => cols.has(w.col)) };
}

function MethodDrawer({ title, hint, feature, result, own, onClose }: { own?: ReactNode; title: string; hint?: string; feature: FeatureSpec; result: FeatureResult; onClose: () => void }) {
  const assumptions = feature.inputs.filter((i) => i.help).slice(0, 12);
  return (
    <aside className="drawer" role="dialog" aria-label="About this method">
      <div style={{ display: "flex", alignItems: "center", marginBottom: 10 }}>
        <h3 style={{ fontSize: 15, fontWeight: 600, color: "var(--text)", flex: 1 }}>{title}</h3>
        <button className="btn sm icon ghost" onClick={onClose} aria-label="Close"><X size={13} /></button>
      </div>
      {own ?? <>{hint ? <p style={{ marginBottom: 12 }}>{hint}</p> : null}
      <h4 className="insp-h">{feature.name}</h4>
      <p style={{ marginBottom: 14 }}>{feature.description}</p></>}
      {assumptions.length && !own ? <><h4 className="insp-h">Inputs and assumptions</h4>
        <dl style={{ margin: "0 0 14px" }}>{assumptions.map((i) => <div key={i.key} style={{ marginBottom: 8 }}><dt style={{ color: "var(--text)", fontWeight: 500 }}>{i.label}</dt><dd style={{ margin: 0 }}>{i.help}</dd></div>)}</dl></> : null}
      {result.meta.research_caveats?.length ? <><h4 className="insp-h">Caveats</h4><ul style={{ paddingLeft: 18 }}>{result.meta.research_caveats.map((c) => <li key={c}>{c}</li>)}</ul></> : null}
    </aside>
  );
}
