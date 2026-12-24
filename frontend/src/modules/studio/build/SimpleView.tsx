"use client";

import { useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import { Group, Panel, Separator } from "react-resizable-panels";
import { DataTable } from "@/kit/DataTable";
import { useLayout } from "@/workspace/layout";
import { AppearanceSettings } from "@/workspace/WorkspaceShell";
import { Checks, type Check } from "./Checks";
import { DevChart } from "./DevChart";
import { Empty } from "./DevParts";
import { DevRobust } from "./DevRobust";
import { DevTearsheet } from "./DevTearsheet";
import type { DevPreview, QuickRun, RunSum } from "./devTypes";
import { HeadBar } from "./HeadBar";
import { ResultsPane, type Source } from "./ResultsPane";
import { ReportView } from "./ReportView";
import type { Highlight } from "./RuleBoard";
import { RunButton } from "./RunButton";
import { RunConfigsEditor, useRunConfigs } from "./RunConfigs";
import { copyText, studio, type Compiled } from "../api";
import type { Spec } from "./strategySpec";
import "./dev.css";
import "./simple.css";

const WIDE = "(min-width: 961px)";
const watch = (f: () => void) => { const q = matchMedia(WIDE); q.addEventListener("change", f); return () => q.removeEventListener("change", f); };
const sizes = (key: string) => { try { return (JSON.parse(localStorage.getItem(`studio:simple:${key}`) ?? "null") as Record<string, number> | null) ?? undefined; } catch { return undefined; } };
const remember = (key: string) => (v: Record<string, number>) => { try { localStorage.setItem(`studio:simple:${key}`, JSON.stringify(v)); } catch { /* blocked */ } };
type Tab = "overview" | "trades" | "orders" | "page" | "checks" | "tearsheet" | "robust" | "python";

/** The Python the rules run as, read only. */
function Generated({ spec }: { spec: Spec }) {
  const [code, setCode] = useState(spec.code);
  useEffect(() => {
    if (spec.code.trim()) return setCode(spec.code);
    const ac = new AbortController(), t = setTimeout(() => void studio<{ code: string }>("POST", "/to-python", { spec }, ac.signal).then((r) => setCode(r.code), () => undefined), 300);
    return () => { clearTimeout(t); ac.abort(); };
  }, [spec]);
  return code ? <div className="sv-code"><button type="button" className="btn sm" onClick={() => void copyText(code)}>Copy</button><pre>{code}</pre></div> : <Empty text="Rules appear here as Python" />;
}

/** Build without code: the rule board on the left, the chart with its trades and the results on the right. The same chart, results and run menu as Dev. */
export function SimpleView({ spec, previewing, tools, settings, start, board, checks, compiled, symbol, onSymbol, years, onYears, prev, stale, strategyId, saved, version, quick, starting, canRun, onRun, onCancel, onPreview, onBacktest, highlight, paused, onPause }: {
  spec: Spec; previewing: boolean; tools: ReactNode; settings: (pages: [string, ReactNode][], start: string | undefined, close: () => void) => ReactNode; start: ReactNode; board: (hidden: boolean) => ReactNode; checks: Check[]; compiled: Compiled | null;
  symbol: string; onSymbol: (s: string) => void; years: number; onYears: (y: number) => void; prev: DevPreview | null; stale: boolean; strategyId?: string; saved?: RunSum; version?: number; quick: QuickRun | null; starting: boolean; canRun: boolean;
  onRun: (level: "quick" | "full", settings: Record<string, unknown>) => void; onCancel: () => void; onPreview: () => void; onBacktest: () => void; highlight: Highlight | null; paused: string | null; onPause: (d: string | null) => void;
}) {
  const rc = useRunConfigs();
  const [tab, setTab] = useState<Tab>("overview"), [from, setFrom] = useState<Source | null>(null), [asked, setAsked] = useState<string | null>(null), [max, setMax] = useState(false);
  const [playing, setPlaying] = useState(false), [speed, setSpeed] = useState(1);
  const wide = useSyncExternalStore(watch, () => matchMedia(WIDE).matches, () => true);
  const running = quick?.status === "queued" || quick?.status === "running", name = symbol.trim().toUpperCase(), dates = useMemo(() => prev?.bars?.map((b) => b.date) ?? [], [prev?.bars]);
  useEffect(() => { const was = useLayout.getState().open.left; useLayout.getState().set("left", false, true); return () => useLayout.getState().set("left", was, true); }, []);
  useEffect(() => setFrom(null), [quick?.job_id]);
  const run = (level: "quick" | "full" = "quick") => { if (canRun && !starting && !running) { setTab("overview"); onRun(level, rc.settings); } };
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      if ((e.metaKey || e.ctrlKey) && e.key === "Enter") { e.preventDefault(); run(e.shiftKey ? "full" : "quick"); }
      else if ((e.metaKey || e.ctrlKey) && e.key === ",") { e.preventDefault(); setAsked(""); }
      else if (e.key === "Escape" && max && !(e.target as Element).closest?.("input, textarea, select, [role=dialog], [role=menu]")) setMax(false);
    };
    const open = (e: Event) => setAsked((e as CustomEvent<string>).detail);
    window.addEventListener("keydown", on); window.addEventListener("studio:settings", open);
    return () => { window.removeEventListener("keydown", on); window.removeEventListener("studio:settings", open); };
  });
  // Replay without a debugger: step through the preview's bars.
  const go = (date: string | null, step?: 1 | -1) => { if (date) return onPause(date); const i = dates.indexOf(paused ?? ""); const next = dates[i + (step ?? 1)]; if (next) onPause(next); else setPlaying(false); };
  useEffect(() => { if (!playing) return; const t = setTimeout(() => go(null, 1), 700 / speed); return () => clearTimeout(t); });

  const ran = quick?.result?.tables?.trades, rows = ran && (from ?? "run") !== "preview" ? ran : prev?.trades ?? [], orders = quick?.result?.tables?.orders ?? [], failed = checks.filter((c) => c.ok === false).length;
  const tabs: [Tab, string, number | null][] = [["overview", "Overview", null], ["trades", "Trades", rows.length || null], ...(orders.length ? [["orders", "Orders", orders.length] as [Tab, string, number]] : []), ["checks", "Checks", failed || null], ["tearsheet", "Tearsheet", null], ["robust", "Robustness", null], ["python", "Python", null], ...(quick?.result?.report ? [["page", "Your page", null] as [Tab, string, null]] : [])];
  const window_ = <select className="ch-select" aria-label="Preview window" title="Preview window" value={years} onChange={(e) => onYears(+e.target.value)}>{[1, 2, 3, 5].map((y) => <option key={y} value={y}>{y === 1 ? "1 year" : `${y} years`}</option>)}</select>;
  const chart = <div className="dv-side"><div className="dv-chartpane"><DevChart symbol={name} onSymbol={onSymbol} drawKey={strategyId ?? "new"} prev={prev} highlight={highlight?.dates} pausedAt={paused} playing={playing} speed={speed} onPlay={setPlaying} onSpeed={setSpeed} onGo={go} onExit={() => { setPlaying(false); onPause(null); }} max={max} onMax={() => setMax((m) => !m)} /></div></div>;
  const results = (
    <div className="dv-panel">
      <div className="dv-phead"><div className="dv-ptabs" role="tablist" aria-label="Results">{tabs.map(([k, l, n]) => <button key={k} type="button" role="tab" aria-selected={tab === k} data-bad={k === "checks" && n ? "" : undefined} onClick={() => setTab(k)}>{l}{n ? <span className="num">{n}</span> : null}</button>)}</div></div>
      <div className="dv-pbody" role="tabpanel">
        {tab === "overview" ? <ResultsPane quick={quick} prev={prev} symbol={name} saved={saved} version={version} canRun={canRun} starting={starting} stale={stale} pick={from} onPick={setFrom} profile={null} onProfile={() => undefined} onPreview={onPreview} onRun={() => run()} inputs={null} previewing={previewing} span={window_} /> : null}
        {tab === "trades" ? rows.length ? <DataTable rows={rows} opts={{ viewKey: "studio:dev:trades" }} /> : <Empty text="No closed trades" /> : null}
        {tab === "orders" ? <DataTable rows={orders} opts={{ viewKey: "studio:dev:orders" }} /> : null}
        {tab === "page" && quick?.result?.report ? <ReportView report={quick.result.report} onOpen={(s, d) => { onSymbol(s); onPause(d); }} /> : null}
        {tab === "checks" ? <Checks checks={checks} compiled={compiled} /> : null}
        {tab === "tearsheet" ? <DevTearsheet quick={quick} /> : null}
        {tab === "python" ? <Generated spec={spec} /> : null}
        {tab === "robust" ? <DevRobust quick={quick} /> : null}
      </div>
    </div>
  );
  return (
    <>
      <HeadBar>{tools}<RunButton rc={rc} canRun={canRun} starting={starting} running={running} symbol={name} onRun={run} onCancel={onCancel} onPreview={onPreview} onConfigs={() => setAsked("Run")}><button type="button" role="menuitem" disabled={!canRun} onClick={onBacktest}>Open in Backtest</button></RunButton></HeadBar>
      {asked !== null ? settings([["Appearance", <div key="a" className="pop bd-appear"><AppearanceSettings /></div>], ["Run", <RunConfigsEditor key="r" rc={rc} />]], asked || undefined, () => setAsked(null)) : null}
      {wide ? (
        <Group className="sv" orientation="horizontal" id="sv-h" defaultLayout={sizes("h")} onLayoutChanged={remember("h")} data-max={max || undefined}>
          <Panel id="rules" defaultSize="36%" minSize={340}>{board(max)}</Panel>
          <Separator className="dv-gutter" />
          <Panel id="view" minSize={420}>{start ?? (
            <Group className="dv-main" orientation="vertical" id="sv-v" defaultLayout={sizes("v")} onLayoutChanged={remember("v")}>
              <Panel id="chart" defaultSize="58%" minSize={160}>{chart}</Panel>
              <Separator className="dv-gutter" />
              <Panel id="results" minSize={34}>{results}</Panel>
            </Group>)}</Panel>
        </Group>
      ) : <div className="sv sv-stack">{start}{board(false)}{start ? null : <>{chart}{results}</>}</div>}
    </>
  );
}
