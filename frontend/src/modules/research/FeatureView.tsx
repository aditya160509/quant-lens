"use client";

import { MODULES } from "@/workspace/modules";
import { GlassContent, GlassScene, GlassScrollEdges, GlassSurface } from "@glass-sdk/liquid-glass";
import "@glass-sdk/liquid-glass/styles.css";
import { ChartScope } from "@/charts/ChartScope";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import { createElement, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertTriangle, X, Trash2, RotateCcw, Plus, Pencil, LayoutGrid, Eye, Bookmark, Braces, GitCompareArrows, Check, ChevronDown, Copy, Download, FileText, Hash, Link2, Loader2, Play, Square } from "@/kit/icons";
import { downloadText } from "@/charts/export";
import toast from "react-hot-toast";
import { DUR } from "@/workspace/prefs";
import { MenuItem, PopMenu, Tabs, type MenuAt } from "@/workspace/ui";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { featureHref, metaFor, pageOf } from "./catalog";
import { lab, runLabel } from "./lab";
import { LedgerChip } from "./Projects";
import { useActiveSignal, useJob, useManifest, useRuns } from "./api";
import { isNum, label, num, out } from "./format";
import { layoutFor, verdictFor, type Item, type Section } from "./layouts";
import { BoardView } from "./BoardView";
import { arrange, boardOf, cardId, isOwn, newOwn, ownItem, placed, useAdded, useCardPrefs, useFeaturePrefs, useLayouts, usePins } from "./cardPrefs";
import { useCardSync } from "./cardSync";
import { Cell } from "./Cells";
import { KpiStrip } from "@/kit/KpiStrip";
import { useLayout } from "@/workspace/layout";
import { OutputCard } from "./OutputCard";
import { useExplore } from "./outputs/explore";
import type { FeatureRun } from "./ResearchApp";
import { Control, encodeSettings, toPayload } from "./StudyForm";
import { Customised } from "./Customised";
import { HeroResult } from "./Hero";
import { RunCompare } from "./RunCompare";
import type { FeatureResult, FeatureSpec, InputSpec } from "./types";

const RUNNING = new Set(["submitting", "queued", "running", "loading"]);

export function FeatureView({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const layout = useMemo(() => layoutFor(feature), [feature]);
  const meta = metaFor(feature.id, feature.name);
  const Icon = meta.icon;
  const [tab, setTabState] = useState(() => (typeof window !== "undefined" && new URLSearchParams(location.search).get("tab")) || layout.sections[0]?.id || "");
  // The open tab lives in the URL so refresh and shared links restore it.
  const setTab = useCallback((u: string | ((cur: string) => string)) => setTabState((cur) => {
    const id = typeof u === "function" ? u(cur) : u;
    const url = new URL(location.href); url.searchParams.set("tab", id); history.replaceState(history.state, "", url);
    return id;
  }), []);
  const [maxKey, setMaxKey] = useState<string | null>(null);
  const inspectorOpen = useLayout((s) => s.open.right);
  const [stuck, setStuck] = useState(false);
  const prefs = useFeaturePrefs(feature.id);
  const setPref = useCardPrefs((st) => st.set), added = useAdded(feature.id), addCard = useCardPrefs((st) => st.add), dropCard = useCardPrefs((st) => st.drop), pins = usePins((st) => st.pins), manifest = useManifest().data;
  useCardSync();
  const boards = useMemo(() => [...new Set(pins.filter((p) => p.featureId in lab().catalog).map(boardOf))], [pins]);
  // "all": every section; "one": the hero, headline figures and the first section, for a one-page share.
  const [printing, setPrinting] = useState<false | "all" | "one" | "board">(false);
  const [against, setAgainst] = useState<string | null>(null);
  const [againstMenu, setAgainstMenu] = useState<MenuAt | null>(null);
  const earlier = useRuns((st) => st.runs).filter((r) => r.featureId === feature.id && r.status === "completed" && r.jobId !== run.jobId).slice(0, 12);
  // Report: render every section stacked, print once painted, then restore the tabbed view.
  useEffect(() => {
    if (!printing) return;
    // The one-page summary prints on a portrait page (named page in the print CSS).
    document.documentElement.classList.toggle("print-one", printing === "one");
    const done = () => setPrinting(false);
    window.addEventListener("afterprint", done);
    const id = setTimeout(() => window.print(), 400);
    return () => { clearTimeout(id); window.removeEventListener("afterprint", done); document.documentElement.classList.remove("print-one"); };
  }, [printing]);
  const scroller = useRef<HTMLDivElement>(null);
  const glassLook = useWorkspace().theme === "light" ? "light" : "dark";
  const hero = useRef<HTMLDivElement>(null);
  const running = RUNNING.has(run.status);
  // A finished run needs the width more than the form does; the reader can reopen the panel. Where the panel starts shut, the reader opened it to try settings, so it stays.
  const wasRunning = useRef(false);
  useEffect(() => {
    if (wasRunning.current && !running && run.status === "completed" && !lab().inspectorClosed?.includes(feature.id)) useLayout.getState().set("right", false, true);
    wasRunning.current = running;
  }, [running, run.status, feature.id]);
  const result = run.result;
  const placeItems = (s: Section) => [...s.items, ...added.filter((a) => a.section === s.id).map((a) => ownItem(a.id, a.span))];
  const visible = (s: Section) => (result ? placeItems(s).filter((i) => (i.when?.(result) ?? true) && (i.always || i.keys.some((k) => out(result, k).length > 0)) && !repeatsKpis(result, i)) : s.items);
  const shown = (s: Section) => arrange(visible(s), prefs);
  const hiddenIn = (s: Section) => visible(s).filter((i) => prefs[cardId(i)]?.hidden);
  const sections = result ? layout.sections.filter((s) => visible(s).length) : layout.sections;
  const board = result && tab.startsWith("board:") && boards.includes(tab.slice(6)) ? tab.slice(6) : null, active = sections.find((s) => s.id === tab) ?? sections[0], openTab = board ? `board:${board}` : active?.id ?? "", tabs = [...sections.map((s) => ({ id: s.id, label: s.label })), ...(result ? boards.map((b) => ({ id: `board:${b}`, label: b })) : [])];
  const addOutput = () => { const id = newOwn(); if (board && run.jobId) usePins.getState().toggle({ featureId: feature.id, card: id, jobId: run.jobId, board, span: 6 }); else if (active) addCard(feature.id, { id, section: active.id, span: 6 }); setTimeout(() => document.getElementById(`out-${id}`)?.scrollIntoView({ block: "center" }), 60); };

  useEffect(() => {
    const el = hero.current;
    const root = scroller.current;
    if (!el || !root) return;
    const io = new IntersectionObserver(([e]) => setStuck(!e.isIntersecting), { root, threshold: 0, rootMargin: "-50px 0px 0px 0px" });
    io.observe(el);
    return () => io.disconnect();
    // ChartScope remounts the hero per run; observe the new node, not the detached one.
  }, [run.jobId]);

  useEffect(() => {
    // A restored card claims Esc, so the workspace does not also close a panel.
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape" && maxKey) { e.preventDefault(); setMaxKey(null); } };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [maxKey]);

  useEffect(() => {
    const onJump = (e: Event) => {
      const key = (e as CustomEvent<string>).detail;
      const owner = layout.sections.find((s) => s.items.some((i) => i.keys.includes(key)));
      if (owner) setTab(owner.id);
      setMaxKey(null);
      setTimeout(() => {
        const el = document.getElementById(`out-${key}`);
        el?.scrollIntoView({ behavior: "smooth", block: "start" });
        el?.classList.add("flash");
        setTimeout(() => el?.classList.remove("flash"), 1200);
      }, 60);
    };
    window.addEventListener("research:jump", onJump);
    return () => window.removeEventListener("research:jump", onJump);
  }, [layout]);

  // [ and ] step through the section tabs, outside text fields.
  const sectionIds = sections.map((x) => x.id).join(",");
  useEffect(() => {
    const ids = sectionIds.split(",").filter(Boolean);
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (e.metaKey || e.ctrlKey || e.altKey || !ids.length || (t && (t.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName)))) return;
      if (e.key !== "[" && e.key !== "]") return;
      e.preventDefault();
      setTab((cur) => { const i = Math.max(0, ids.indexOf(cur)); return ids[(i + (e.key === "]" ? 1 : ids.length - 1)) % ids.length]; });
      setMaxKey(null);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [sectionIds]);

  // ⌘K: run this page, open the report, or jump straight to any exhibit by number and title.
  const { registerPalette } = useWorkspace();
  const runRef = useRef(run.run);
  runRef.current = run.run;
  const formRef = useRef(run.form);
  formRef.current = run.form;
  const earlierRef = useRef<string | null>(null);
  earlierRef.current = earlier[0]?.jobId ?? null;
  const exhibitList = result ? sections.flatMap((x) => shown(x).map((i) => ({ key: i.keys[0], title: i.title ?? feature.outputs.find((o) => o.key === i.keys[0])?.title ?? label(i.keys[0]) }))) : [];
  const exhibitSig = exhibitList.map((e) => e.key + e.title).join("|");
  useEffect(() => {
    registerPalette("page", [
      { id: "page-run", group: "This page", icon: Play, label: result ? "Run again" : runLabel(feature.id), meta: "⌘↵", run: () => runRef.current() },
      ...(result ? [
        { id: "page-report", group: "This page", icon: FileText, label: "Open the printable report", run: () => setPrinting("all") },
        { id: "page-summary", group: "This page", icon: FileText, label: "One-page summary as PDF", run: () => setPrinting("one") },
        ...(earlierRef.current ? [{ id: "page-compare", group: "This page", icon: GitCompareArrows, label: "Compare with the previous run", run: () => setAgainst(earlierRef.current) }] : []),
        ...(run.jobId ? [{ id: "page-runid", group: "This page", icon: Hash, label: "Copy run id", run: () => void navigator.clipboard?.writeText(run.jobId as string).then(() => toast.success("Run id copied")) }] : []),
      ] : []),
      { id: "page-link", group: "This page", icon: Link2, label: "Copy link with these settings", run: () => { const u = new URL(location.href); u.searchParams.set("s", encodeSettings(formRef.current)); u.searchParams.delete("run"); void navigator.clipboard?.writeText(u.toString()).then(() => toast.success("Link with these settings copied")); } },
      ...sections.map((x, i) => ({ id: `sec-${x.id}`, group: "Sections", label: x.label, meta: i === 0 ? "[ ]" : undefined, run: () => { setTab(x.id); setMaxKey(null); } })),
      ...exhibitList.map((e, i) => ({ id: `ex-${i}`, group: "Exhibits", label: `Exhibit ${i + 1}: ${e.title}`, run: () => window.dispatchEvent(new CustomEvent("research:jump", { detail: e.key })) })),
    ]);
    return () => registerPalette("page", []);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [exhibitSig, feature.id, Boolean(result), registerPalette, sectionIds, run.jobId, Boolean(earlier.length)]);

  const scope = `${feature.id}:${run.jobId ?? "draft"}`;
  // Exhibits are numbered through the whole page, in section order, so "Exhibit 7" means the same card in the tabbed view and the report.
  const exhibitNo = (secId: string, k: number) => {
    let base = 1;
    for (const x of sections) { if (x.id === secId) return base + k; base += shown(x).length; }
    return base + k;
  };
  const maxItem = maxKey && active ? placeItems(active).find((i) => i.keys[0] === maxKey) : null;

  const share = <ShareMenu feature={feature} result={result} jobId={run.jobId} form={run.form} onReport={(one) => setPrinting(one ? "one" : "all")} onCompare={result && earlier.length ? setAgainstMenu : undefined} />;
  const runButton = (
    <div className="fv-run">
      {running && run.status !== "submitting" ? <button className="btn" onClick={run.cancel}><Square size={11} />Cancel</button> : null}
      <button className="btn primary" onClick={run.run} disabled={running} title={`${runLabel(feature.id)} (⌘↵)`}>
        {running ? <Loader2 size={13} className="spin" /> : <Play size={11} weight="fill" />}
        {running ? "Running" : result ? "Run again" : runLabel(feature.id)}
        <span className="kbd" style={{ background: "transparent", color: "inherit", boxShadow: "none", opacity: 0.55 }}>⌘↵</span>
      </button>
    </div>
  );

  return (
    <ChartScope key={run.jobId ?? feature.id} events={result?.meta.events}>
    <GlassScene className="island results" data-lab={lab().id} material="regular" appearance={glassLook}>
    <GlassContent layout="scroll" ref={scroller} className="results-scroll">
      <div ref={hero} style={{ padding: "14px 20px 4px" }}>
        <div className="fv-head" data-inspector={inspectorOpen ? "open" : undefined}>
          <div style={{ minWidth: 0, flex: "1 1 220px" }}>
            <div className="fv-title"><h1>{meta.name}</h1><RunStamp status={run.status} result={result} /><Customised feature={feature} form={run.form} setForm={run.setForm} /><PageSwitch featureId={feature.id} /></div>
            {lab().id !== "ml" && lab().id !== "screener" && lab().id !== "studio" && lab().id !== "portfolio" ? <><p style={{ marginTop: 4, color: "var(--text-2)", fontSize: 13.5 }}>{meta.question}</p><p style={{ marginTop: 6, color: "var(--text-3)", fontSize: 12.5, maxWidth: 860, lineHeight: 1.55 }}>{feature.description !== meta.question ? feature.description : null}</p></> : null}
          </div>
          <div className="fv-tools">
            <PopMenu at={againstMenu} onClose={() => setAgainstMenu(null)} width={240}>
              <div className="hd">Compare this run with</div>
              {earlier.map((r) => <MenuItem key={r.jobId} icon={against === r.jobId ? <Check size={13} /> : <span style={{ width: 13 }} />} onClick={() => { setAgainst(r.jobId); setAgainstMenu(null); }}>{new Date(r.startedAt).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}{r.name ?? r.headline ? ` · ${(r.name ?? r.headline)!.slice(0, 28)}` : ""}</MenuItem>)}
            </PopMenu>
            {share}
            <span className="fv-run-head">{runButton}</span>
          </div>
        </div>
        <div className="fv-ctx" style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
          {lab().contextBar ? createElement(lab().contextBar!, { feature, run }) : <RunContext feature={feature} run={run} />}
          {lab().signal ? <><ActiveSignalChip /><LedgerChip /></> : null}
        </div>
        <AnimatePresence initial={false}>
          {result ? (
            <motion.div key={run.jobId ?? "r"} initial={false}>
              {layout.hero?.(result) ? <HeroResult spec={layout.hero(result)!} /> : null}
              {layout.bare ? null : <VerdictStrip feature={feature} result={result} jobId={run.jobId} />}
              {result.meta.research_caveats?.length ? <Limits items={result.meta.research_caveats} /> : null}
            </motion.div>
          ) : null}
        </AnimatePresence>
        {running ? <Progress startedAt={run.startedAt} status={run.status} progress={run.progress} /> : null}
        {running && lab().liveView ? (() => { const Live = lab().liveView!; return <Live feature={feature} progress={run.progress} />; })() : null}
      </div>

      <div className={`sticky-bar${stuck ? " stuck" : ""}`} inert={stuck}>
        <span className="sticky-title"><Icon size={14} strokeWidth={1.7} style={{ color: "var(--accent)" }} />{meta.name}<span style={{ color: "var(--line-3)" }}>/</span></span>
        <Tabs value={openTab} onChange={(id) => { setTab(id); setMaxKey(null); scroller.current?.scrollTo({ top: Math.min(scroller.current.scrollTop, hero.current?.offsetHeight ?? 0), behavior: "smooth" }); }}
          tabs={tabs} />
        {result ? <Arrange feature={feature} board={board} hidden={active && !board ? hiddenIn(active).map(cardId) : []} onAdd={addOutput} onBoard={(b) => setTab(`board:${b}`)} onLeave={() => setTab(sections[0]?.id ?? "")} onPrint={() => setPrinting("board")} /> : null}
        <span className="sticky-run" data-inspector={inspectorOpen ? "open" : undefined} style={{ marginLeft: "auto" }} aria-hidden={!stuck} inert={!stuck}>{runButton}</span>
      </div>

      <div style={{ padding: "6px 18px 22px" }}>
        {run.error && !running ? <RunError message={run.error} fixes={lab().fixes?.(run.error, feature, run.form) ?? []} onFix={(patch) => run.setForm((c) => ({ ...c, ...patch }))} /> : null}
        {result && !running && !layout.bare ? <Skipped result={result} /> : null}
        {result && against && !printing ? <RunCompare feature={feature} result={result} jobId={run.jobId} againstId={against} onClose={() => setAgainst(null)} /> : null}
        {result && printing ? (
          <div className="report">
            {printing === "board" && board ? <section className="report-sec"><h2 className="report-h">{board}</h2><BoardView board={board} features={manifest ?? []} still /></section> : null}
            {(printing === "board" ? [] : printing === "one" ? sections.slice(0, 1) : sections).map((sec) => (
              <section key={sec.id} className="out-grid report-sec">
                <h2 className="report-h">{sec.label}</h2>
                {sec.intro ? <div className="section-h"><p>{sec.intro}</p></div> : null}
                {shown(sec).map((item, k) => (
                  <div key={item.keys.join("+") + (item.view ?? "")} style={{ gridColumn: `span ${item.span}`, minWidth: 0 }}>
                    <OutputCard item={item} feature={feature} result={result} maximized={false} onToggleMax={() => undefined} scope={scope} index={exhibitNo(sec.id, k)} />
                  </div>
                ))}
              </section>
            ))}
            {result.meta.research_caveats?.length && printing === "all" ? <Caveats items={result.meta.research_caveats} /> : null}
          </div>
        ) : board ? <BoardView board={board} features={manifest ?? []} /> : result && active ? (
          maxItem ? (
            <motion.div key={`max-${maxKey}`} initial={{ opacity: 0, scale: 0.99 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: DUR.base }}>
              <OutputCard item={{ ...maxItem, span: 12 }} feature={feature} result={result} maximized onToggleMax={() => setMaxKey(null)} scope={scope} />
            </motion.div>
          ) : (
            <motion.div key={`${active.id}-${run.jobId}`} className="out-grid" initial={false} animate="show" variants={{ show: { transition: { staggerChildren: 0.035 } } }}>
              {active.intro ? <div className="section-h"><p>{active.intro}</p></div> : null}
              {shown(active).map((item, k) => (
                <Cell key={cardId(item)} id={cardId(item)} span={item.span} onSpan={(span) => setPref(feature.id, cardId(item), { span })}
                  onPlace={(from, after) => { const list = shown(active), a = list.find((x) => cardId(x) === from); if (a) placed(list, a, item, after).forEach((x, n) => setPref(feature.id, cardId(x), { order: n })); }}>
                  <OutputCard item={item} feature={feature} result={result} maximized={false} onToggleMax={() => setMaxKey(item.keys[0])}
                    onHide={() => { const base = cardId({ ...item, copy: undefined }); if (isOwn(item.keys[0])) { dropCard(feature.id, item.keys[0]); useExplore.getState().set(`${feature.id}:${item.keys[0]}:`, null); } else if (item.copy && item.copy === prefs[base]?.copies) setPref(feature.id, base, { copies: item.copy - 1 }); else setPref(feature.id, cardId(item), { hidden: true }); }}
                    onMove={(d) => { const list = shown(active); const i = list.findIndex((x) => cardId(x) === cardId(item)); const j = i + d; if (j < 0 || j >= list.length) return; list.forEach((x, n) => setPref(feature.id, cardId(x), { order: n === i ? j : n === j ? i : n })); }}
                    onSpan={(span) => setPref(feature.id, cardId(item), { span })}
                    onDuplicate={() => { const base = { ...item, copy: undefined }; setPref(feature.id, cardId(base), { copies: (prefs[cardId(base)]?.copies ?? 0) + 1 }); }} scope={scope} index={exhibitNo(active.id, k)} />
                </Cell>
              ))}
            </motion.div>
          )
        ) : (
          <Placeholder items={active?.items ?? []} running={running} onRun={run.run} featureId={feature.id} />
        )}
        {lab().id === "ml" && feature.description ? <details className="ml-method"><summary>Method</summary><p>{feature.description}</p></details> : null}
      </div>
    </GlassContent>
    <GlassScrollEdges target={scroller} edges={["top"]} size={64} blur={16} />
    {/* Once the bar sticks it floats as real glass over the scrolling results. */}
    {stuck ? <GlassSurface radius="capsule" material="clear" tint={glassLook === "dark" ? "#0b0c0f" : "#ffffff"} className="sticky-bar stuck glass-bar">
        <span className="sticky-title"><Icon size={14} strokeWidth={1.7} style={{ color: "var(--accent)" }} />{meta.name}<span style={{ color: "var(--line-3)" }}>/</span></span>
        <Tabs value={openTab} onChange={(id) => { setTab(id); setMaxKey(null); scroller.current?.scrollTo({ top: Math.min(scroller.current.scrollTop, hero.current?.offsetHeight ?? 0), behavior: "smooth" }); }}
          tabs={tabs} />
        {result ? <Arrange feature={feature} board={board} hidden={active && !board ? hiddenIn(active).map(cardId) : []} onAdd={addOutput} onBoard={(b) => setTab(`board:${b}`)} onLeave={() => setTab(sections[0]?.id ?? "")} onPrint={() => setPrinting("board")} /> : null}
        <span style={{ marginLeft: "auto" }}>{share}</span>
        <span className="sticky-run" data-inspector={inspectorOpen ? "open" : undefined} style={{ marginLeft: 0 }} aria-hidden={!stuck} inert={!stuck}>{runButton}</span>
    </GlassSurface> : null}
    </GlassScene>
    </ChartScope>
  );
}

/** The arrangement of a tab: outputs to add, layouts kept by name, boards. */
function Arrange({ feature, board, hidden, onAdd, onBoard, onLeave, onPrint }: { feature: FeatureSpec; board: string | null; hidden: string[]; onAdd: () => void; onBoard: (name: string) => void; onLeave: () => void; onPrint: () => void }) {
  const [at, setAt] = useState<MenuAt | null>(null), [form, setForm] = useState<{ what: "layout" | "rename"; name: string } | null>(null), kept = useLayouts(feature.id), prefs = useCardPrefs(), names = Object.keys(kept), close = () => { setAt(null); setForm(null); };
  const done = (e: React.FormEvent) => { e.preventDefault(); const name = form?.name.trim(); if (!name || !form) return; if (form.what === "layout") { prefs.keep(feature.id, name); toast.success("Layout kept"); } else if (board) { usePins.getState().rename(board, name); onBoard(name); } close(); };
  return (
    <span className="tabs-end">
      <button type="button" className="btn sm icon ghost" aria-haspopup="menu" aria-label="Arrange this tab" title="Arrange" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 6 }); }}><LayoutGrid size={14} /></button>
      <PopMenu at={at} onClose={close} width={232} sticky>
        <MenuItem icon={<Plus size={13} />} onClick={() => { close(); onAdd(); }}>Add an output</MenuItem>
        {hidden.length ? <MenuItem icon={<Eye size={13} />} onClick={() => { hidden.forEach((id) => prefs.set(feature.id, id, { hidden: false })); close(); }}>Show {hidden.length} hidden</MenuItem> : null}
        <div className="sep" />
        {form ? <form className="lay-form" onClick={(e) => e.stopPropagation()} onSubmit={done}><input className="input sm" autoFocus aria-label="Name" placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /><button className="btn sm" disabled={!form.name.trim()}>{form.what === "layout" ? "Keep" : "Rename"}</button></form>
          : board ? <><MenuItem icon={<FileText size={13} />} onClick={() => { close(); onPrint(); }}>Print this board</MenuItem><MenuItem icon={<Pencil size={13} />} onClick={() => setForm({ what: "rename", name: board })}>Rename</MenuItem><MenuItem icon={<Trash2 size={13} />} danger onClick={() => { close(); onLeave(); usePins.getState().clear(board); }}>Delete this board</MenuItem></>
          : <>{names.length ? <div className="hd">Layouts</div> : null}{names.map((n) => <div key={n} className="x-tpl"><MenuItem icon={<LayoutGrid size={13} />} onClick={() => { prefs.use(feature.id, n); close(); }}>{n}</MenuItem><button type="button" className="icon-btn" aria-label={`Remove ${n}`} onClick={() => prefs.forget(feature.id, n)}><X size={11} /></button></div>)}
            <MenuItem icon={<Bookmark size={13} />} onClick={() => setForm({ what: "layout", name: "" })}>Keep this layout</MenuItem><MenuItem icon={<RotateCcw size={13} />} onClick={() => { prefs.reset(feature.id); close(); }}>Back to the first layout</MenuItem></>}
      </PopMenu>
    </span>
  );
}

const CTX: { id: string; label: string; match: (f: InputSpec) => boolean }[] = [
  { id: "period", label: "Period", match: (f) => /lookback|start_date|end_date|period|horizon|window|years/i.test(f.key) },
  { id: "universe", label: "Universe", match: (f) => /^(universe|max_symbols|signal)$/.test(f.key) },
  { id: "costs", label: "Costs", match: (f) => /^(?!cash_).*(cost|fee|slippage|bps|turnover)/i.test(f.key) },
];

const summarize = (f: InputSpec, v: unknown) => {
  if (v === "" || v === undefined || v === null) return null;
  if (f.key === "max_symbols") return `${v} names`;
  if (f.key === "lookback_days" && isNum(Number(v))) return `${(Number(v) / 365).toFixed(0)}y`;
  if (Array.isArray(v)) return v.map(label).join(", ");
  const t = String(v);
  return t.includes(",") ? `${t.split(",").length} tickers` : typeof v === "boolean" ? (v ? "on" : "off") : label(v);
};

/** Run-context bar: what the shown run used, as chips that open the matching study fields. */
export function RunContext({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const [open, setOpen] = useState<{ id: string; at: MenuAt } | null>(null);
  const applies = (f: InputSpec) => !f.depends_on || f.depends_on.values.includes(run.form[f.depends_on.field] as never);
  const groups = CTX.map((g) => ({ ...g, fields: feature.inputs.filter((f) => g.match(f) && applies(f)).slice(0, 5) })).filter((g) => g.fields.length);
  if (!groups.length) return null;
  const cur = groups.find((g) => g.id === open?.id);
  return (
    <div className="ctxbar" style={{ padding: "12px 0 0" }}>
      {groups.map((g) => {
        const tickers = g.fields.find((f) => f.type === "ticker_list");
        const defaultUniverse = g.id === "universe" && tickers && !String(run.form[tickers.key] ?? "").trim() ? lab().defaultUniverse : undefined;
        const parts = g.fields.map((f) => ({ f, v: summarize(f, run.form[f.key]) })).filter((x) => x.v).slice(0, 3);
        // With several values, each carries its field name, so "2y, 6" reads as "Lookback 2y, Horizon 6".
        const text = defaultUniverse ?? (parts.map((x) => (parts.length > 1 && g.id !== "universe" ? `${x.f.label} ${x.v}` : x.v)).join(", ") || "Default");
        return (
          <button key={g.id} type="button" className="chip" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setOpen({ id: g.id, at: { x: r.left, y: r.bottom + 4 } }); }}>
            <span style={{ color: "var(--text-4)" }}>{g.label}</span>{text}<ChevronDown size={11} />
          </button>
        );
      })}
      {run.stale ? <span className="chip stale" title="The form no longer matches the run on screen">Settings changed, results are stale</span> : null}
      <PopMenu at={open?.at ?? null} onClose={() => setOpen(null)} width={300} sticky>
        <div style={{ display: "grid", gap: 10, padding: 8 }}>
          {cur?.fields.map((f) => (
            <label key={f.key} className="field"><span>{f.label}</span>
              <Control field={f} value={run.form[f.key]} onChange={(v) => run.setForm((c) => ({ ...c, [f.key]: v }))} />
            </label>
          ))}
        </div>
      </PopMenu>
    </div>
  );
}

function VerdictStrip({ feature, result, jobId }: { feature: FeatureSpec; result: FeatureResult; jobId?: string | null }) {
  const v = verdictFor(feature, result);
  // The run before this one, for "change since last run" under each number.
  const prevId = useRuns((st) => st.runs.find((r) => r.featureId === feature.id && r.status === "completed" && r.jobId !== jobId && (st.runs.find((x) => x.jobId === jobId)?.startedAt ?? Infinity) > r.startedAt)?.jobId ?? null);
  const prev = useJob(prevId);
  const before = new Map((prev.data?.result?.summary_cards ?? []).filter((c) => isNum(c.value)).map((c) => [c.label, c.value as number]));
  const stamped = lab().id === "ml" && Boolean(STAMP[v.tone ?? ""]);
  // The stamp already says the verdict; a "Verdict" card would repeat it.
  const cards = (result.summary_cards ?? []).filter((c) => !(typeof c.value === "string" && ["red", "amber", "green"].includes(c.value)) && !(stamped && /^verdict$/i.test(c.label))).slice(0, 5);
  const color = v.tone === "up" ? "var(--up)" : v.tone === "down" ? "var(--down)" : v.tone === "warn" ? "var(--warn)" : "var(--accent)";
  const [lead, ...rest] = (v.headline ?? "").split(/(?<=\.)\s/);
  return (
    <div className="verdict">
      {v.headline ? (
        <div className="verdict-lead" style={{ ["--tone" as string]: color }}>
          {stamped ? <span className="verdict-stamp">{STAMP[v.tone ?? ""]}</span> : null}
          <p><b>{lead}</b>{rest.length ? <> {rest.join(" ")}</> : null}</p>
        </div>
      ) : null}
      {lab().signal && explain(cards).length ? <p className="verdict-explain">{explain(cards).join(" ")}</p> : null}
      {cards.length ? (
        <KpiStrip items={cards.map((c) => {
          const b = before.get(c.label);
          const d = isNum(c.value) && b !== undefined && Math.abs(c.value - b) >= 1e-9 ? c.value - b : null;
          const f = UNIT_FMT[c.unit ?? ""] ?? kpi;
          const signed = isNum(c.value) && c.value !== 0 && /return|alpha|sharpe|t-stat|spread|premium/i.test(c.label);
          return {
            label: c.label,
            delta: d === null ? undefined : `${d > 0 ? "▲" : "▼"} ${f(Math.abs(d))}`,
            word: !isNum(c.value),
            tone: signed ? ((c.value as number) > 0 ? "var(--up)" : "var(--down)") : undefined,
            value: isNum(c.value) ? f(c.value) : typeof c.value === "string" && /^[a-z][a-z0-9_]*$/.test(c.value) ? label(c.value) : String(c.value),
          };
        })} />
      ) : null}
    </div>
  );
}

/** The stamp over a verdict: what the colour means, in a word, for labs that judge (ML). */
const STAMP: Record<string, string> = { up: "Held up", warn: "Mixed", down: "Failed" };

/** Units the API states explicitly are formatted as such; anything else falls back to kpi(). */
const UNIT_FMT: Record<string, (v: number) => string> = {
  "%": (v) => (v === 0 ? "0%" : `${(v * 100).toFixed(Math.abs(v) < 0.1 ? 2 : 1)}%`),
  "×": (v) => `${v.toFixed(2)}×`,
  "Δ Sharpe": (v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}`,
  days: (v) => `${Math.round(v)} days`,
  trials: (v) => v.toLocaleString(undefined, { maximumFractionDigits: 1 }),
};

/** Headline numbers: enough precision to see small slopes, never more than four decimals. */
const kpi = (v: number) => (Number.isInteger(v) ? num(v) : Math.abs(v) < 0.1 ? num(v, 4) : Math.abs(v) < 10 ? num(v, 3) : num(v, 1));

/** Screener stage ids, as the API reports them, in words. */
const STAGE_NAME: Record<string, string> = { load: "Loading data", compute: "Computing metrics", filter: "Filtering", rank: "Ranking" };

/** Elapsed time, plus the stage and percent when the API reports them ({ percent, message }). */
function Progress({ startedAt, status, progress }: { startedAt: number | null; status: string; progress?: unknown }) {
  const p = progress && typeof progress === "object" ? progress as { percent?: number; message?: string } : null;
  const percent = typeof p?.percent === "number" ? Math.max(0, Math.min(100, p.percent)) : null;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 200); return () => clearInterval(id); }, []);
  const secs = startedAt ? Math.max(0, (now - startedAt) / 1000) : 0;
  // Each distinct stage message the API reports becomes a step; earlier ones are done.
  const [stages, setStages] = useState<{ text: string; at: number }[]>([]);
  const msg = p?.message && (STAGE_NAME[p.message] ?? p.message);
  // Adjusting state while rendering (not in an effect): a new message appends a step, timed by the 200 ms clock.
  if (msg && stages[stages.length - 1]?.text !== msg) setStages([...stages, { text: msg, at: now }]);
  return (
    <div style={{ marginTop: 16 }}>
    {stages.length > 1 ? (
      <ol className="run-stages" aria-label="Run stages">
        {stages.slice(0, -1).map((st, i) => (
          <li key={`${st.text}-${i}`} data-done><Check size={11} />{st.text}<span className="num">{((stages[i + 1].at - st.at) / 1000).toFixed(1)}s</span></li>
        ))}
      </ol>
    ) : null}
    <div style={{ display: "flex", alignItems: "center", gap: 12, padding: "10px 14px", borderRadius: 10, background: "var(--panel)", boxShadow: "inset 0 0 0 1px var(--line)", fontSize: 12.5, color: "var(--text-2)" }}>
      <Loader2 size={14} className="spin" style={{ color: "var(--accent)" }} />
      <span>{status === "queued" ? "Queued" : status === "submitting" ? "Submitting the study" : msg || "Estimating"}</span>
      <div className="progress">{percent !== null && percent > 0 ? <i style={{ animation: "none", width: `${percent}%`, transition: "width .4s var(--ease)" }} /> : <i />}</div>
      {percent !== null && percent > 0 ? <span className="num" style={{ color: "var(--text-3)" }}>{Math.round(percent)}%</span> : null}
      <span className="num" style={{ marginLeft: "auto", color: "var(--text-3)" }}>{secs.toFixed(1)}s</span>
    </div>
    </div>
  );
}

function Placeholder({ items, running, onRun, featureId }: { items: Item[]; running: boolean; onRun: () => void; featureId: string }) {
  return (
    <div style={{ position: "relative" }}>
      <div className="out-grid" aria-hidden style={{ opacity: running ? 1 : 0.4 }}>
        {items.map((i, n) => (
          <div key={i.keys.join("+") + (i.view ?? "")} className="card" style={{ gridColumn: `span ${i.span}`, height: i.span >= 8 ? 320 : 220 }}>
            <div className="card-h"><span className="skel" style={{ width: 110 + (n % 3) * 34, height: 11 }} /></div>
            <div className="card-b">{running ? <span className="skel" style={{ display: "block", height: "100%" }} /> : null}</div>
          </div>
        ))}
      </div>
      {!running ? (
        <div style={{ position: "absolute", inset: 0, display: "grid", placeItems: "start center", paddingTop: 70 }}>
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: DUR.base }}
            style={{ textAlign: "center", background: "var(--panel)", padding: 14, borderRadius: 14, boxShadow: "var(--shadow)", maxWidth: 400 }}>
            <button className="btn primary" onClick={onRun}><Play size={11} weight="fill" />{lab().runLabel ? runLabel(featureId) : "Run with these settings"}<span className="kbd" style={{ background: "transparent", color: "inherit", boxShadow: "none", opacity: 0.55 }}>⌘↵</span></button>
          </motion.div>
        </div>
      ) : null}
    </div>
  );
}

/** Designs or tests the backend skipped, with its reason: e.g. an event study without an event file. */
function Skipped({ result }: { result: FeatureResult }) {
  const rows = Object.values(result.tables ?? {}).flat()
    .filter((r): r is Record<string, unknown> => Boolean(r) && typeof r === "object" && /not run|skipped/i.test(String((r as Record<string, unknown>).status ?? "")) && Boolean((r as Record<string, unknown>).reason));
  if (!rows.length) return null;
  return (
    <div className="card" style={{ height: "auto", marginBottom: 12, background: "var(--warn-soft)", boxShadow: "inset 0 0 0 1px color-mix(in oklch, var(--warn) 30%, transparent)" }}>
      <div className="card-b" style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <AlertTriangle size={16} style={{ color: "var(--warn)", flex: "none", marginTop: 2 }} />
        <div style={{ display: "grid", gap: 4 }}>
          <div style={{ fontWeight: 600 }}>{rows.length === 1 ? "One part did not run" : `${rows.length} parts did not run`}</div>
          {rows.map((r, i) => (
            <div key={i} style={{ color: "var(--text-2)", fontSize: 12.5 }}>
              <b style={{ fontWeight: 500, color: "var(--text)" }}>{label(String(r.design ?? r.test ?? r.name ?? "Step"))}:</b> {String(r.reason)}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

const PILL: Record<string, string> = { completed: "green", failed: "red", cancelled: "red", running: "amber", queued: "amber", submitting: "amber" };

/** Status, as-of date and coverage beside the page title. */
function RunStamp({ status, result }: { status: string; result: FeatureResult | null }) {
  const asOf = result?.meta.as_of_date;
  const n = result?.meta.universe_count;
  return (
    <span className="fv-stamp">
      {PILL[status] && status !== "completed" ? <span className={`st-pill ${PILL[status]}`}>{status}</span> : null}
      {typeof asOf === "string" ? <span className="num">as of {asOf}</span> : null}
      {isNum(n) && n > 0 ? <span className="num">{n.toLocaleString()} names</span> : null}
    </span>
  );
}

function RunError({ message, fixes, onFix }: { message: string; fixes: { label: string; patch: Record<string, unknown> }[]; onFix: (patch: Record<string, unknown>) => void }) {
  return (
    <div className="card" style={{ height: "auto", marginBottom: 12, background: "var(--down-soft)", boxShadow: "inset 0 0 0 1px color-mix(in oklch, var(--down) 30%, transparent)" }}>
      <div className="card-b" style={{ display: "flex", gap: 12, alignItems: "flex-start" }}>
        <AlertTriangle size={16} style={{ color: "var(--down)", flex: "none", marginTop: 2 }} />
        <div>
          <div style={{ fontWeight: 600, marginBottom: 2 }}>The study could not run</div>
          <div style={{ color: "var(--text-2)", fontSize: 12.5 }}>{message}</div>
          {fixes.length ? <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 8 }}>{fixes.map((f) => <button key={f.label} type="button" className="btn sm" onClick={() => onFix(f.patch)}>{f.label}</button>)}</div> : null}
        </div>
      </div>
    </div>
  );
}

/** The run's limits as one pill under the verdict; the list opens on demand. */
function Limits({ items }: { items: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="limits">
      <button type="button" className="chip" aria-expanded={open} onClick={() => setOpen((v) => !v)}><AlertTriangle size={11} style={{ color: "var(--warn)" }} />{items.length} {items.length === 1 ? "limit" : "limits"}<ChevronDown size={11} style={{ transform: open ? "rotate(180deg)" : undefined }} /></button>
      {!open ? <span className="limits-first">{items[0]}</span> : <ul>{items.map((c) => <li key={c}>{c}</li>)}</ul>}
    </div>
  );
}

/** Report, raw data and the run's identity in one menu. */
/** Everything that takes a run elsewhere, under one button. */
function ShareMenu({ feature, result, jobId, form, onReport, onCompare }: { feature: FeatureSpec; result: FeatureResult | null; jobId?: string | null; form: Record<string, unknown>; onReport: (onePage?: boolean) => void; onCompare?: (at: MenuAt) => void }) {
  const [at, setAt] = useState<MenuAt | null>(null), router = useRouter();
  const copy = (text: string, what: string) => void navigator.clipboard?.writeText(text).then(() => toast.success(`${what} copied`));
  const link = () => { const u = new URL(location.href); u.searchParams.set("s", encodeSettings(form)); u.searchParams.delete("run"); copy(u.toString(), "Link"); };
  const save = () => { const name = window.prompt("Save as")?.trim(); if (name) void lab().save!(name, feature, toPayload(feature, form)).then(() => toast.success(`Saved ${name}`), (e: Error) => toast.error(e.message)); };
  return (
    <>
      <button className="btn sm ghost" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.right - 220, y: r.bottom + 4 }); }}>Share<ChevronDown size={11} /></button>
      <PopMenu at={at} onClose={() => setAt(null)} width={220}>
        <MenuItem icon={<Link2 size={14} />} onClick={link}>Copy link</MenuItem>
        {lab().save ? <MenuItem icon={<Bookmark size={14} />} onClick={save}>Save settings as</MenuItem> : null}
        <MenuItem icon={<Copy size={14} />} onClick={() => copy(JSON.stringify(toPayload(feature, form), null, 2), "Settings")}>Copy settings</MenuItem>
        {onCompare ? <MenuItem icon={<GitCompareArrows size={14} />} onClick={() => at && onCompare(at)}>Compare with an earlier run</MenuItem> : null}
        {result ? <>
          <div className="sep" />
          {lab().report && jobId && jobId !== "draft" ? <MenuItem icon={<FileText size={14} />} onClick={() => router.push(lab().report!(jobId))}>Report</MenuItem> : <>
            <MenuItem icon={<FileText size={14} />} onClick={() => { setAt(null); onReport(true); }}>One-page PDF</MenuItem>
            <MenuItem icon={<FileText size={14} />} onClick={() => { setAt(null); onReport(); }}>Full PDF</MenuItem></>}
          <MenuItem icon={<Braces size={13} />} onClick={() => { setAt(null); downloadText(JSON.stringify({ feature: feature.id, run: jobId ?? null, meta: result.meta, summary: result.summary_cards ?? [], tables: result.tables ?? {}, charts: result.charts ?? {} }), `${feature.id}_${jobId ?? "run"}.json`, "application/json"); }}>Every output as JSON</MenuItem>
        </> : null}
      </PopMenu>
    </>
  );
}

function Caveats({ items }: { items: string[] }) {
  return (
    <div className="card" style={{ gridColumn: "1 / -1", height: "auto" }}>
      <div className="card-h"><h3>Caveats</h3></div>
      <ul style={{ margin: 0, padding: "8px 14px 14px 32px", color: "var(--text-2)", fontSize: 12.5, lineHeight: 1.65 }}>
        {items.map((c) => <li key={c}>{c}</li>)}
      </ul>
    </div>
  );
}

/** The tests that share this page, as pills: one question, several ways to answer it. */
function PageSwitch({ featureId }: { featureId: string }) {
  const page = pageOf(featureId);
  if (!page || page.features.length < 2) return null;
  // Each test already has its own header tab (Studio): pills would repeat them.
  if (page.features.every((id) => MODULES.some((m) => m.pages?.some((p) => p.href === featureHref(id))))) return null;
  return (
    <div className="page-switch" role="tablist" aria-label={page.label}>
      <span className="pg">{page.label}</span>
      {page.features.map((id) => (
        <Link key={id} href={featureHref(id)} role="tab" aria-selected={id === featureId} className="pill">{metaFor(id).name}</Link>
      ))}
    </div>
  );
}

/** When a formula from the Signal page is in use, say so: it replaces the page's own signal setting. */
function ActiveSignalChip() {
  const { expr, name, set } = useActiveSignal();
  if (!expr) return null;
  return (
    <span className="chip accent" title={expr} style={{ gap: 6 }}>
      <Link href={`${lab().root}/signal`} style={{ color: "inherit", textDecoration: "none" }}>Signal: {name ?? "formula"}</Link>
      <button aria-label="Use the built-in signal instead" onClick={() => set({ expr: null, name: null })} style={{ display: "grid", placeItems: "center" }}>×</button>
    </span>
  );
}

/** A one-row output whose every number already sits in the key stats strip adds nothing; leave it out. */
function repeatsKpis(result: FeatureResult, item: Item): boolean {
  if (item.keys.length !== 1 || item.view) return false;
  const rows = out(result, item.keys[0]);
  if (rows.length !== 1) return false;
  const shown = new Set((result.summary_cards ?? []).map((c) => (isNum(c.value) ? Number(c.value.toPrecision(6)) : null)).filter((v): v is number => v !== null));
  const nums = Object.values(rows[0]).filter(isNum).map((v) => Number(v.toPrecision(6)));
  return nums.length > 0 && nums.length <= 4 && nums.every((v) => shown.has(v));
}

/**
 * What the headline numbers mean, in words, from fixed templates (no model): t-statistics against
 * the usual and factor-zoo hurdles, p-values against 5%, Sharpe ratios against costs-free noise.
 */
function explain(cards: { label: string; value: unknown }[]): string[] {
  const out: string[] = [];
  const t = cards.find((c) => /t[- ]?stat|\bt\b/i.test(c.label) && isNum(c.value));
  if (t && isNum(t.value)) {
    const a = Math.abs(t.value);
    out.push(a >= 3 ? `A t-statistic of ${t.value.toFixed(2)} clears even the factor-zoo hurdle of 3.` : a >= 2 ? `A t-statistic of ${t.value.toFixed(2)} is significant at 5% on its own, but below the factor-zoo hurdle of 3 that applies after many tried signals.` : `A t-statistic of ${t.value.toFixed(2)} is within what chance alone produces; it is not evidence of a premium.`);
  }
  const p = cards.find((c) => /\bp\b|p-value|p value/i.test(c.label) && isNum(c.value));
  if (p && isNum(p.value)) out.push(p.value < 0.05 ? `${p.label} of ${p.value.toFixed(3)} rejects the null at 5%.` : `${p.label} of ${p.value.toFixed(3)} does not reject the null at 5%.`);
  return out.slice(0, 2);
}
