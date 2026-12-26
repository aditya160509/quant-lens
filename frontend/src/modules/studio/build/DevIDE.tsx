"use client";

import { DiffEditor } from "@monaco-editor/react";
import { Group, Panel, Separator, type GroupImperativeHandle } from "react-resizable-panels";
import Link from "next/link";
import { DatePick } from "@/kit/DatePick";
import { Bug, CircleX, TriangleAlert, ArrowDownToLine, Settings, Eraser, WrapText, BookOpen, CircleAlert, Gauge, SquareTerminal, Play, Maximize2, Minimize2, CaseSensitive, Pin, Lock, RotateCcw, Tag, Unlock, FileCode2, FilePlus2, FlaskConical, GitBranch, LayoutTemplate, ListTree, Pencil, Regex, Search, Trash2, Upload, WholeWord, X } from "@/kit/icons";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import toast from "react-hot-toast";
import type { InCode } from "@/modules/charts/desk";
import { insertUse } from "./useIndicator";
import { SERIES } from "@/charts/core";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { studio, usePyTemplates } from "../api";
import { RECIPES } from "./recipes";
import { useLayout } from "@/workspace/layout";
import { CodeEditor, type EditorAction, type Problem, userKeys } from "./CodeEditor";
import { useServerPref } from "./serverPref";
import { useStyleFilter } from "./StyleFilter";
import "./dev.css";
import { DevChart } from "./DevChart";
import { chartChannel } from "./ChartPopout";
import { RunConfigsEditor, useRunConfigs } from "./RunConfigs";
import { AppearanceSettings } from "@/workspace/WorkspaceShell";
import { fitWorkspace, LayoutsDialog, targets, useWorkspaces, WorkspaceItems, type PanelId } from "./Workspace";
import { DevRobust } from "./DevRobust";
import { Against, Harder, ReadsSheet } from "./Harder";
import { DevRuns, type RunEntry } from "./DevRuns";
import { DevTearsheet } from "./DevTearsheet";
import { PaneBoundary } from "./PaneBoundary";
import { bpExtra, DebugPane, NO_BP_OPT } from "./DebugPane";
import { HeadBar } from "./HeadBar";
import { RunButton } from "./RunButton";
import { ResultsPane, type Source } from "./ResultsPane";
import { Starters, type Starter } from "./Starters";
import { YourPage } from "./YourPage";
import { toCsv } from "@/charts/export";
import { NotifyBell } from "./NotifyBell";
import { CellPlots, Empty, finder, KV, pct, show, Spark, tableOf, VarGrid } from "./DevParts";
import type { Point, DevPreview, Profile, QuickRun, Sym, Debug, QC, Member, Version, Timeline, Snapshot, Shelved, Snippet, RunSum, Logpoint, Tab, CellPlot, CellRow, View, Rail, TestRow, Spec, Saved } from "./devTypes";
import { ParamButton, asPreviewed } from "../views/sweep/ParamPanel";
import { useChosen, WhyKept } from "./WhyKept";
import { Terminal, type TerminalHost } from "./Terminal";

const hasCellsFor = (src?: string) => /^\s*# %%/m.test(src ?? "");
const VIEW_LABEL = { selection: "Selection" } as const;
const TEST_FILE = "from studio.testing import bars\n\n\ndef test_closes_are_positive():\n    b = bars(50)\n    assert min(b[\"close\"]) > 0\n";

const DOC_SCOPES = ["ctx", "portfolio_ctx", "numpy", "pandas", "math", "statistics"];
const RAILS: [Rail, ReactNode, string][] = [
  ["files", <FileCode2 key="f" size={18} />, "Explorer"], ["outline", <ListTree key="o" size={18} />, "Outline"], ["search", <Search key="s" size={18} />, "Search"],
  ["versions", <GitBranch key="v" size={18} />, "Versions"], ["tests", <FlaskConical key="x" size={18} />, "Tests"], ["docs", <BookOpen key="d" size={18} />, "Docs"], ["templates", <LayoutTemplate key="t" size={18} />, "Starters"],
];

const EMPTY_CODE: Starter = { name: "Empty strategy", rule: "A class with on_bar, nothing else", spec: { code: "class Strategy:\n    def on_bar(self, ctx):\n        pass\n" } };

/** Build › Dev: a project rail, the editor in tabs, Problems / Output / Plots / Trades / Debug below, preview and checks on the right, a status bar. */
/** The branch of the project a strategy is in, and what waits there. */
function GitLine({ id, version }: { id?: string; version?: number }) { const g = useQuery({ queryKey: ["studio", "git", "of", id, version], enabled: !!id, refetchInterval: 30_000, retry: false, queryFn: () => studio<{ project: string | null; name: string; branch: string; changes: number; ahead: number | null; behind: number | null }>("GET", `/strategies/${id}/git`) }).data; return g?.project ? <a href={`/studio/projects?project=${g.project}&tab=changes`} title={g.name}><GitBranch size={13} />{g.branch}{g.changes ? `, ${g.changes} changed` : ""}{g.behind ? ` ↓${g.behind}` : ""}{g.ahead ? ` ↑${g.ahead}` : ""}</a> : null; }

export function DevIDE({ years, tools, settings, spec, edit, symbol, prev, previewing, checks, failing = 0, onSymbol, canRun, starting, onPreview, onSave, compileProblems, strategyId, versions, runs, saved, readOnly, onReload, version, stale, font, quick, onQuickRun, onCancel, onOpenFeature, savedFiles, logpoints = [], onLogpoints, coverage = false, onCoverage }: {
  years: number; tools?: ReactNode; settings?: (pages: [string, ReactNode][], start: string | undefined, close: () => void) => ReactNode; spec: Spec; edit: (next: Partial<Spec>) => void; symbol: string; prev: DevPreview | null; previewing?: boolean; checks: ReactNode; failing?: number; onSymbol?: (s: string) => void; canRun: boolean; starting: boolean; onPreview: () => void;
  onSave: () => void; compileProblems: Problem[];
  strategyId?: string; versions: Version[]; runs: Record<string, RunSum>; saved: Saved; readOnly?: boolean; onReload?: () => void; version?: number; stale?: boolean; font?: number; savedFiles?: Record<string, string>;
  quick?: QuickRun | null; onQuickRun: (level: "quick" | "full", settings?: Record<string, unknown>) => void; onCancel?: () => void; onOpenFeature?: (fid: string, slug: string) => void; logpoints?: Logpoint[]; onLogpoints?: (l: Logpoint[]) => void; coverage?: boolean; onCoverage?: (on: boolean) => void;
}) {
  // Scratch files live in this browser only: they sit in `files` for the editor but never reach the spec, runs or saves.
  const [scratch, setScratch] = useState<Record<string, string>>(() => { try { return JSON.parse(localStorage.getItem("studio:dev:scratch") ?? "{}"); } catch { return {}; } });
  useEffect(() => { try { localStorage.setItem("studio:dev:scratch", JSON.stringify(scratch)); } catch { /* blocked */ } }, [scratch]);
  const files = useMemo(() => ({ "main.py": spec.code, ...(spec.files ?? {}), ...scratch }), [spec.code, spec.files, scratch]);
  const [open, setOpen] = useState<string[]>(["main.py"]);
  const [active, setActive] = useState("main.py");
  const [rail, setRail] = useState<Rail>("files");
  const ws = useWorkspaces();
  const open_ = ws.cur.layout.open;
  const setOpenP = (p: PanelId, v: boolean | ((o: boolean) => boolean)) => ws.patch((l) => ({ ...l, open: { ...l.open, [p]: typeof v === "function" ? v(l.open[p]) : v } }));
  const [iconsOpen, setIconsOpen] = useState(true);
  // Zen hides the rail, icons, bottom panel and chart without touching the saved layout, so leaving it restores exactly.
  const [zen, setZen] = useState(false);
  // Maximised chart or results: one takes the whole body (CSS collapses the other panels), the saved layout is untouched.
  const [maxChart, setMaxChart] = useState(false), [panelMax, setPanelMax] = useState(false);
  useEffect(() => {
    if (!maxChart && !panelMax) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape" && !(e.target instanceof Element && e.target.closest("input, textarea, select, .monaco-editor, [role=dialog]"))) { setMaxChart(false); setPanelMax(false); } };
    window.addEventListener("keydown", esc); return () => window.removeEventListener("keydown", esc);
  }, [maxChart, panelMax]);
  useEffect(() => {
    if (!zen) return;
    let last = 0;
    const esc = (e: KeyboardEvent) => { if (e.key !== "Escape") return; if (Date.now() - last < 600) setZen(false); last = Date.now(); };
    window.addEventListener("keydown", esc, true); return () => window.removeEventListener("keydown", esc, true);
  }, [zen]);
  const setRailOpen = (v: boolean | ((o: boolean) => boolean)) => setOpenP("rail", v);
  const setPanelOpen = (v: boolean | ((o: boolean) => boolean)) => setOpenP("tester", v);
  const hRef = useRef<GroupImperativeHandle>(null), vRef = useRef<GroupImperativeHandle>(null);
  const chartSeen = useRef(false);
  const [view, setView] = useState<View>("code");
  const railOpen = iconsOpen && open_.rail && !zen;
  const panelOpen = open_.tester && !zen;
  const bodyRef = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const body = bodyRef.current;
    if (!body) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.floor(entry.contentRect.width)));
    observer.observe(body);
    return () => observer.disconnect();
  }, []);
  const chartFirst = ws.cur.id === "chart-first";
  // A layout can bring its own focus: Debug opens the Debug tab.
  useEffect(() => { const f = ws.cur.layout.focus; if (f?.tab) setTab(f.tab); }, [ws.cur.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const dock = ws.cur.layout.dock ?? {};
  // `under`: results sit below the chart in the right column, beside the code, which keeps its full height.
  const under = dock.panel === "chart", showChart = open_.chart && !zen;
  const layout = fitWorkspace({ ...ws.cur.layout, open: { ...open_, rail: railOpen, tester: panelOpen, chart: showChart || (under && panelOpen), preview: false } }, width, chartFirst);
  const rightOpen = layout.open.chart, chartOpen = rightOpen && showChart;
  // Docking (W-5): the chart sits left or right of the editor; the panel sits under the chart, under or beside the editor, or across the full width.
  const full = dock.panel === "full", chartLeft = dock.chart === "left", pside = dock.panel === "left" || dock.panel === "right" ? dock.panel : null;
  const vKeys = (v: { editor: number; tester: number }): Record<string, number> => (full ? { top: v.editor, tester: v.tester } : under ? { chart: chartOpen ? v.editor : 0, tester: chartOpen ? v.tester : 100 } : v);

  if (chartOpen) chartSeen.current = true;
  const [extra, setExtra] = useState<Exclude<View, "code">[]>([]);
  const tabStrip = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const strip = tabStrip.current;
    const selected = strip?.querySelector<HTMLElement>('[aria-selected="true"]');
    if (!strip || !selected) return;
    const bounds = strip.getBoundingClientRect();
    const tab = selected.getBoundingClientRect();
    if (tab.right > bounds.right) strip.scrollLeft += tab.right - bounds.right;
    else if (tab.left < bounds.left) strip.scrollLeft -= bounds.left - tab.left;
  }, [active, view, extra]);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const stepping = useRef(false);
  const debugRef = useRef<(b: Record<string, unknown>, quiet?: boolean) => Promise<void> | void>(() => undefined);
  const [tab, setTab] = useState<Tab>("tester");
  const [lint, setLint] = useState<Problem[]>([]);
  const [types, setTypes] = useState<Problem[]>([]);
  const [sev, setSev] = useState<Record<string, string>>({});
  useServerPref("inspections", sev, setSev);
  const [scope, setScope] = useState<"file" | "project">("file");
  const [report, setReport] = useState<Problem[]>([]);
  const [outline, setOutline] = useState<Sym[]>([]);
  const [cursor, setCursor] = useState({ line: 1, column: 1 });
  const [reveal, setReveal] = useState<{ line: number; column?: number; n: number } | null>(null);
  // Dev wants the width: the workspace sidebar closes while Dev is open and comes back after (user feedback 2026-11-20).
  useEffect(() => useLayout.getState().borrow("left"), []);
  const [logQ, setLogQ] = useState("");
  const [logWrap, setLogWrap] = useState(false);
  const [logCleared, setLogCleared] = useState<unknown>(null); // the cleared logs array; the next preview brings new output back
  const [logLevel, setLogLevel] = useState<string>("all");
  const [logSym, setLogSym] = useState("");
  const [logFrom, setLogFrom] = useState("");
  const [plotsOn, setPlotsOn] = useState<Record<string, boolean>>({});
  const [dbg, setDbg] = useState<Debug | null>(null);
  const [dbgDate, setDbgDate] = useState("");
  const [bpOpt, setBpOpt] = useState(NO_BP_OPT);
  const lastRun = useRef<{ level: "quick" | "full"; settings: Record<string, unknown> } | null>(null);
  const [bps, setBps] = useState<Record<string, number[]>>({});
  const [q, setQ] = useState(""); const [rep, setRep] = useState("");
  const [opt, setOpt] = useState({ regex: false, caseSensitive: false, word: false });
  const [docs, setDocs] = useState<(Member & { scope: string })[] | null>(null);
  const [docQ, setDocQ] = useState("");
  const [diff, setDiff] = useState<{ version: number; name?: string; files: Record<string, string>; to?: { version: number; files: Record<string, string> } } | null>(null);
  const shelfKey = `studio:shelf:${strategyId ?? "draft"}`;
  const [shelf, setShelf] = useState<Shelved[]>(() => { try { return JSON.parse(localStorage.getItem(shelfKey) ?? "[]"); } catch { return []; } });
  const writeShelf = (next: Shelved[]) => { setShelf(next); try { localStorage.setItem(shelfKey, JSON.stringify(next)); } catch { toast.error("Shelf could not be saved"); } };
  const [lastPreview, setLastPreview] = useState<string | null>(null);
  const [qc, setQc] = useState<QC | null>(null);
  const [split, setSplit] = useState<string | null>(null);
  const [layoutsOpen, setLayoutsOpen] = useState(false);
  const rc = useRunConfigs();
  const [settingsAt, setSettingsAt] = useState<string | null>(null);
  const [splitDown, setSplitDown] = useState(false);
  const editorSplitRef = useRef<GroupImperativeHandle>(null);
  const [dropSide, setDropSide] = useState<"main" | "split" | null>(null); // a tab dragged over the editor: right half opens it in the second group
  useEffect(() => {
    const primary = split && !diff ? (ws.cur.layout.size.split ?? 50) : 100;
    editorSplitRef.current?.setLayout({ primary, secondary: 100 - primary });
  }, [split, splitDown, diff, ws.cur.id, ws.cur.layout.size.split]);
  const [preview, setPreview] = useState<string | null>(null);
  const [pinned, setPinned] = useState<string[]>([]);
  const [logTop, setLogTop] = useState(0);
  // Results shown: a new run takes the screen, before any run the preview does. Overview and Trades share the choice.
  const [from, setFrom] = useState<Source | null>(null);
  useEffect(() => setFrom(null), [quick?.job_id]);
  const [profile, setProfile] = useState<Profile | "loading" | null>(null);
  const [strict, setStrict] = useState(() => { try { return localStorage.getItem("studio:dev:strict") === "1"; } catch { return false; } });
  const chosen = useChosen(strategyId);
  const [timeline, setTimeline] = useState<Timeline[]>([]);
  const [snaps, setSnaps] = useState<Snapshot[]>([]);
  const [snippets, setSnippets] = useState<Snippet[]>([]);
  const [snipTag, setSnipTag] = useState<string | null>(null);
  // Artefacts: a file saved by name and kind (indicator, transform, filter, sweep, plot) that any strategy can add as lib_<name>.py.
  // Adding copies the code into the project, so a strategy's hash and results never change when the artefact is edited later.
  type Artefact = { name: string; kind: string; code: string; updated: number };
  const [artefacts, setArtefacts] = useState<Artefact[]>([]);
  useServerPref("artefacts", artefacts, setArtefacts);
  const saveArtefact = (file: string) => {
    const name = window.prompt("Artefact name", file.replace(/^lib_|\.py$/g, ""))?.trim().replace(/\W+/g, "_").toLowerCase(); if (!name) return;
    const kind = window.prompt("Kind: indicator, transform, filter, sweep or plot", "indicator")?.trim().toLowerCase() || "indicator";
    setArtefacts((a) => [...a.filter((x) => x.name !== name), { name, kind, code: files[file] ?? "", updated: Date.now() }]); toast.success(`Saved artefact ${name}`);
  };
  const addArtefact = (a: Artefact) => {
    const f = `lib_${a.name}.py`;
    if (f in files && files[f] !== a.code && !window.confirm(`${f} differs from the saved artefact. Replace it?`)) return;
    edit({ files: { ...(spec.files ?? {}), [f]: a.code } }); goto(f, 1); toast(`Added ${f}: import it with from lib_${a.name} import …`);
  };
  const selection = useRef("");
  const insertAt = useRef<((text: string) => void) | null>(null);
  const qcRef = useRef<HTMLDialogElement>(null);
  const pyTemplates = usePyTemplates();
  const pyStarters = useStyleFilter(pyTemplates.data ?? []);
  const source = files[active] ?? "";

  // Inputs: params = {"name": (default, min, max, step)} in class Strategy, plus saved overrides; editing one re-runs the preview.
  const inputs = useMemo(() => {
    const out: Spec["params"] = {};
    // Strategy's params, then each indicator class's inputs as Class_name (the backend reads both the same way).
    for (const cls of spec.code.split(/^class\s+/m).slice(1)) {
      const name = /^(\w+)/.exec(cls)?.[1] ?? "", strat = name === "Strategy";
      const body = new RegExp(`^\\s+${strat ? "params" : "inputs"}\\s*=\\s*\\{([^}]*)\\}`, "m").exec(cls)?.[1] ?? "";
      for (const m of body.matchAll(/["'](\w+)["']\s*:\s*\(\s*([-\d.e]+)\s*,\s*([-\d.e]+)\s*,\s*([-\d.e]+)\s*,\s*([-\d.e]+)\s*\)/g)) out[strat ? m[1] : `${name}_${m[1]}`] = { value: +m[2], min: +m[3], max: +m[4], step: +m[5] };
    }
    return { ...out, ...Object.fromEntries(Object.entries(spec.params).map(([k, p]) => [k, { ...out[k], ...p }])) };
  }, [spec.code, spec.params]);
  const setInput = (n: string, p: Spec["params"][string], value: number) => Number.isFinite(value) && edit({ params: { ...spec.params, [n]: { ...p, value } } });
  // One inputs list, shown in the Files rail and in the Tester's settings (TradingView Strategy Tester "Inputs").
  const inputList = Object.keys(inputs).length ? Object.entries(inputs).map(([n, p]) => (
    <div key={n} className="dv-input">
      <span><ParamButton className="rb-move" title={`Move ${n}`} payload={asPreviewed(spec, symbol, years, strategyId)} params={inputs} start={n} onUse={(k, v) => setInput(k, inputs[k], v)}><code>{n}</code></ParamButton><input className="input sm" type="number" aria-label={n} value={p.value} min={p.min ?? undefined} max={p.max ?? undefined} step={p.step ?? "any"} onChange={(e) => setInput(n, p, +e.target.value)} /></span>
      {p.min != null && p.max != null ? <input type="range" className="range" style={{ ["--fill" as string]: `${((p.value - p.min) / Math.max(1e-9, p.max - p.min)) * 100}%` }} aria-label={n} value={p.value} min={p.min} max={p.max} step={p.step ?? "any"} onChange={(e) => setInput(n, p, +e.target.value)} /> : null}
    </div>
  )) : <p className="dv-empty">None</p>;
  // Name the browser tab after the strategy.
  useEffect(() => { document.title = spec.name ? `${spec.name}, Build, ATLAS` : "Build, ATLAS"; }, [spec.name]);
  // Recent strategies (palette: "Open recent"), newest first.
  const [recentStrats, setRecentStrats] = useState<{ id: string; name: string }[]>([]);
  useEffect(() => {
    let list: { id: string; name: string }[] = [];
    try { list = JSON.parse(localStorage.getItem("studio:recent") ?? "[]"); } catch { /* none */ }
    if (strategyId) { list = [{ id: strategyId, name: String(spec.name || "Untitled") }, ...list.filter((r) => r.id !== strategyId)].slice(0, 10); try { localStorage.setItem("studio:recent", JSON.stringify(list)); } catch { /* blocked */ } }
    setRecentStrats(list.filter((r) => r.id !== strategyId));
  }, [strategyId, spec.name]);
  const setFile = (name: string, text: string) => (keep(name), name in scratch ? setScratch((s) => ({ ...s, [name]: text })) : name === "main.py" ? edit({ code: text }) : edit({ files: { ...(spec.files ?? {}), [name]: text } }));
  // Toast with an Undo button that puts back the files as they were when it was called (⌘Z cannot reach this inside the editor).
  const undoable = (msg: string) => { const before = { code: spec.code, files: spec.files }; toast((t) => <span className="dv-undo">{msg}<button type="button" className="btn sm ghost" onClick={() => { edit(before); toast.dismiss(t.id); }}>Undo</button></span>, { duration: 6000 }); };
  const replaceFiles = (next: Record<string, string>) => {
    const all: Record<string, string> = { ...files, ...next };
    const { "main.py": code, ...rest } = all;
    setScratch((s) => Object.fromEntries(Object.keys(s).map((f) => [f, rest[f] ?? s[f]])));
    edit({ code, files: Object.fromEntries(Object.entries(rest).filter(([f]) => !(f in scratch))) });
  };
  const params = () => Object.fromEntries(Object.entries(spec.params).map(([k, p]) => [k, p.value]));
  const inspectProject = async () => {
    const found: Problem[] = [], failed = new Set<string>();
    setPanelOpen(true); setTab("problems"); setScope("project"); setReport([]);
    for (const f of Object.keys(files).filter((n) => n.endsWith(".py") && files[n].trim())) {
      const body = { code: files[f], file: f, files, params: params() };
      const [a, b] = await Promise.all([
        studio<{ problems: Problem[] }>("POST", "/build/check", { ...body, strictness: strict ? "strict" : "basic", severity: sev }).catch(() => { failed.add(f); return { problems: [] as Problem[] }; }),
        studio<{ problems: Problem[] }>("POST", "/build/typecheck", body).catch(() => { failed.add(f); return { problems: [] as Problem[] }; }),
      ]);
      found.push(...[...a.problems, ...b.problems].map((p) => ({ ...p, file: f })));
      setReport([...found]);
    }
    // A checker that could not run never reads as a clean project.
    if (failed.size) toast.error(`Could not inspect ${[...failed].join(", ")}; ${found.length} problem${found.length === 1 ? "" : "s"} found elsewhere`);
    else toast(found.length ? `${found.length} problem${found.length === 1 ? "" : "s"} in ${new Set(found.map((p) => p.file)).size} file(s)` : "No problems in the project");
  };
  const setSeverity = (code: string) => {
    const v = window.prompt(`Severity for ${code} (error, warning, info, off; empty resets)`, sev[code] ?? "")?.trim().toLowerCase();
    if (v === undefined) return;
    if (v && !["error", "warning", "info", "off"].includes(v)) return toast.error("Use error, warning, info or off");
    setSev((m) => { const { [code]: _, ...rest } = m; return v ? { ...rest, [code]: v } : rest; });
  };
  const refactor = (r: Record<string, unknown>) => {
    let extra: Record<string, unknown> = {};
    if (r.op === "move") { const target = window.prompt("Move to file", "helpers.py")?.trim(); if (!target) return; extra = { target }; }
    if (r.op === "signature") {
      const list = window.prompt("Parameters in order: name, or name=default for a new one", (r.params as string[]).join(", "));
      if (list === null) return;
      extra = { params: list.split(",").map((x) => x.trim()).filter(Boolean).map((x) => { const [name, ...d] = x.split("="); return { name: name.trim(), default: d.join("=").trim() || undefined }; }) };
    }
    void studio<Record<string, string>>("POST", "/build/refactor", { code: source, file: active, files, ...r, ...extra }).then((out) => { replaceFiles(out); undoable("Refactored"); }, (e: Error) => toast.error(e.message));
  };
  const addScratch = () => {
    let n = 1; while (`scratch_${n}.py` in files) n++;
    const name = `scratch_${n}.py`;
    setScratch((s) => ({ ...s, [name]: "" })); setDiff(null); setOpen((o) => [...o, name]); setActive(name);
  };
  const dropScratch = (f: string) => { setScratch(({ [f]: _, ...rest }) => rest); close(f); };
  const [cellOut, setCellOut] = useState<{ file: string; titles: string[]; rows: CellRow[] } | "running" | null>(null);
  const hasCells = /^\s*# %%/m.test(files[active] ?? "");
  // Cells run in a live kernel per file: variables survive between runs. If the kernel (re)started, the cells above re-run first.
  const cellParts = (src: string) => { const lines = src.split("\n"), starts = [0, ...lines.flatMap((t, i) => (i && /^\s*# %%/.test(t) ? [i] : []))]; return starts.map((a, k) => lines.slice(a, starts[k + 1] ?? lines.length).join("\n")); };
  const lastRan = useRef<Record<string, string[]>>({});
  const runCells = (want: number[], quiet = false) => {
    const file = active, src = files[file] ?? "", parts = cellParts(src), key = `cells:${strategyId ?? "draft"}:${file}`;
    if (!quiet) { setPanelOpen(true); setTab("cells"); }
    setCellOut("running");
    const call = (cells: number[]) => studio<{ cells: { title: string }[]; outputs: CellRow[]; restarted: boolean }>("POST", "/build/kernel", { key, code: spec.code, files: spec.files ?? {}, file, cells, symbols: [symbol] });
    void call(want).then(async (r) => {
      if (r.restarted && Math.min(...want) > 0) r = await call([...Array(Math.max(...want) + 1).keys()]);
      lastRan.current[file] = parts;
      setCellOut({ file, titles: r.cells.map((c) => c.title), rows: r.outputs.filter((o) => o.index == null || want.includes(o.index)) });
    }).catch((e: Error) => { setCellOut(null); toast.error(e.message); });
  };
  const runCell = (line: number, only = true, below = false, quiet = false) => {
    const starts = [1, ...(files[active] ?? "").split("\n").flatMap((t, i) => (i && /^\s*# %%/.test(t) ? [i + 1] : []))];
    const at = starts.filter((s0) => s0 <= line).length - 1, n = starts.length;
    runCells(below ? [...Array(n - at).keys()].map((k) => k + at) : only ? [at] : [...Array(at + 1).keys()], quiet);
  };
  // Reactive cells: with Auto-run on, an edit re-runs the changed cells and every later cell that reads a name they assign.
  const [autoCells, setAutoCells] = useState(false);
  const cellSrc = hasCellsFor(files[active]) ? files[active] : null;
  const reactive = () => {
    const parts = cellParts(files[active] ?? ""), before = lastRan.current[active] ?? [];
    const dirty = new Set(parts.flatMap((t, i) => (t !== before[i] ? [i] : [])));
    for (let i = 0; i < parts.length; i++) {
      if (!dirty.has(i)) continue;
      const names = [...parts[i]!.matchAll(/^\s*([A-Za-z_]\w*)\s*(?:[-+*/]?=)(?!=)/gm)].map((m) => m[1]!);
      for (let j = i + 1; j < parts.length; j++) if (names.some((n) => new RegExp(`\\b${n}\\b`).test(parts[j]!))) dirty.add(j);
    }
    if (dirty.size) runCells([...dirty].sort((a, b) => a - b), true);
  };
  useEffect(() => { if (!autoCells || !cellSrc) return; const t = setTimeout(reactive, 900); return () => clearTimeout(t); }, [autoCells, cellSrc]); // eslint-disable-line react-hooks/exhaustive-deps
  // Back/forward history: positions left behind by jumps and file switches, newest last, capped at 50.
  const nav = useRef({ s: [] as { file: string; line: number }[], i: -1, jumping: false });
  const mark = (file: string, line: number) => { const n = nav.current, l = n.s[n.i]; if (l?.file === file && l.line === line) return; n.s = [...n.s.slice(0, n.i + 1), { file, line }].slice(-50); n.i = n.s.length - 1; };
  const hop = (d: 1 | -1) => { const n = nav.current; if (n.i === n.s.length - 1) mark(active, cursor.line); const t = n.s[n.i + d]; if (!t) return; n.i += d; n.jumping = true; goto(t.file, t.line); n.jumping = false; };
  const goto = (file: string, line: number, column?: number) => { if (!(file in files)) return; if (!nav.current.jumping) { mark(active, cursor.line); mark(file, line); } setDiff(null); setOpen((o) => (o.includes(file) ? o : [...o, file])); setActive(file); setReveal({ line, column, n: Date.now() }); };
  // Single click opens a preview tab that the next single click replaces; double click or an edit keeps it (B-13).
  const peek = (f: string) => { if (!(f in files)) return; mark(active, cursor.line); setDiff(null); setOpen((o) => (o.includes(f) ? o : [...o.filter((x) => x !== preview || pinned.includes(x)), f])); if (!open.includes(f)) setPreview(f); setActive(f); };
  const keep = (f: string) => { if (preview === f) setPreview(null); };
  const close = (f: string) => { const rest = open.filter((x) => x !== f); setOpen(rest.length ? rest : ["main.py"]); if (active === f) setActive(rest.at(-1) ?? "main.py"); };
  const editLogpoint = (line: number) => {
    const old = logpoints.find((p) => p.file === active && p.line === line);
    const message = window.prompt(`Log at ${active}:${line} (an expression, or text with {expressions}; empty removes)`, old?.message ?? "")?.trim();
    if (message === undefined) return;
    onLogpoints?.([...logpoints.filter((p) => p !== old), ...(message ? [{ file: active, line, message }] : [])]);
  };
  const inlineValues = (() => {
    const b = dbg?.breakpoint; if (!b || b.file !== active) return [];
    const lines = source.split("\n"), at = Math.min(b.line, lines.length) - 1, indent = (t: string) => t.length - t.trimStart().length;
    let from = at; while (from > 0 && !/^\s*(async\s+)?def\s/.test(lines[from]!)) from--; // paused function starts at the nearest def above
    const out: { line: number; text: string }[] = [];
    for (let i = from; i <= at; i++) {
      const m = /^\s*(?:self\.)?([A-Za-z_]\w*)\s*(?:[-+*/]?=)(?!=)/.exec(lines[i]!); const v = m && b.locals[m[1]!];
      if (m && v !== undefined && indent(lines[i]!) >= indent(lines[from]!)) out.push({ line: i + 1, text: `${m[1]} = ${typeof v === "string" ? v : JSON.stringify(v)}`.slice(0, 80) });
    }
    return out;
  })();
  const toggleBp = (line: number) => setBps((b) => { const cur = b[active] ?? []; return { ...b, [active]: cur.includes(line) ? cur.filter((x) => x !== line) : [...cur, line].sort((x, y) => x - y) }; });
  const [bms, setBms] = useState<Record<string, number[]>>({});
  const toggleBm = (line: number) => setBms((b) => { const cur = b[active] ?? []; return { ...b, [active]: cur.includes(line) ? cur.filter((x) => x !== line) : [...cur, line].sort((x, y) => x - y) }; });
  // Numbered bookmarks (JetBrains): Ctrl+Shift+N sets mark N on this line, Ctrl+N jumps to it in any file.
  const [nbm, setNbm] = useState<Record<number, { file: string; line: number }>>({});
  const setNumbered = (n: number, line: number) => setNbm((b) => { const cur = b[n]; const { [n]: _gone, ...rest } = b; return cur && cur.file === active && cur.line === line ? rest : { ...rest, [n]: { file: active, line } }; });
  const goNumbered = (n: number) => { const m = nbm[n]; if (m) goto(m.file, m.line); else toast(`No bookmark ${n}`); };
  const orderLines = prev?.order_lines;
  // Chart › Indicators: the picked indicator becomes a `self.use(ta.X, ...)` line in Strategy.init, so the code stays the one source.
  const addRef = useRef<(ind: InCode) => void>(() => {});
  addRef.current = (ind) => {
    if (readOnly) return void toast.error("Read-only: take over to edit");
    const next = insertUse(spec.code, ind);
    if (next == null) return void toast.error("main.py has no class Strategy");
    edit({ code: next });
    toast.success(`${ind.title} added to Strategy.init`);
  };
  const addIndicator = useCallback((ind: InCode) => addRef.current(ind), []);
  const markToCode = useCallback((d: string) => { const o = orderLines?.find((x) => x.dates.some((y) => y.slice(0, 10) === d)); if (o) gotoRef.current(o.file, o.line); else toast(`No order line for ${d}`); }, [orderLines]);
  const bmJump = (dir: 1 | -1, line: number) => {
    const marks = [...(bms[active] ?? [])].sort((x, y) => x - y);
    if (!marks.length) return toast("No bookmarks in this file");
    goto(active, dir === 1 ? marks.find((x) => x > line) ?? marks[0] : marks.findLast((x) => x < line) ?? marks.at(-1)!);
  };

  useEffect(() => {
    if (!source.trim() || !active.endsWith(".py")) { setLint([]); setTypes([]); setOutline([]); return; }
    const t = setTimeout(() => {
      void studio<{ problems: Problem[] }>("POST", "/build/check", { code: source, file: active, files, strictness: strict ? "strict" : "basic", severity: sev, params: Object.fromEntries(Object.entries(spec.params).map(([k, p]) => [k, p.value])) }).then((r) => setLint(r.problems), () => undefined);
      void studio<Sym[]>("POST", "/build/outline", { code: source }).then(setOutline, () => undefined);
      void studio<{ problems: Problem[] }>("POST", "/build/typecheck", { code: source, file: active, files }).then((r) => setTypes(r.problems), () => setTypes([]));
    }, 300);
    return () => clearTimeout(t);
  }, [source, active, files, spec.params, strict, sev]);
  useEffect(() => {
    if (rail !== "versions" || !strategyId) return;
    void studio<Timeline[]>("GET", `/strategies/${strategyId}/timeline`).then(setTimeline, () => undefined);
    void studio<Snapshot[]>("GET", `/strategies/${strategyId}/history`).then(setSnaps, () => undefined);
  }, [rail, strategyId, versions.length, saved]);
  useEffect(() => { void studio<Snippet[]>("GET", "/snippets").then(setSnippets, () => undefined); }, []);
  const versionAct = (path: string, body?: unknown, msg?: string) => strategyId && void studio("POST", `/strategies/${strategyId}${path}`, body).then(() => { if (msg) toast.success(msg); onReload?.(); }, (e: Error) => toast.error(e.message));
  const labelVersion = (v: Timeline) => {
    const name = window.prompt(`Name v${v.version}`, v.name); if (name === null) return;
    const tags = window.prompt("Tags, comma separated", v.tags.join(", ")); if (tags === null) return;
    void studio("PUT", `/strategies/${strategyId}/versions/${v.version}/label`, { name, tags: tags.split(",").map((t) => t.trim()).filter(Boolean) }).then(() => studio<Timeline[]>("GET", `/strategies/${strategyId}/timeline`).then(setTimeline), (e: Error) => toast.error(e.message));
  };
  const lockVersion = (v: number | null) => void studio("PUT", `/strategies/${strategyId}/lock`, { version: v }).then(() => studio<Timeline[]>("GET", `/strategies/${strategyId}/timeline`).then(setTimeline), (e: Error) => toast.error(e.message));
  const saveSnippet = () => {
    const body = selection.current; if (!body.trim()) return toast.error("Select some code first");
    const name = window.prompt("Snippet name")?.trim(); if (!name) return;
    const prefix = window.prompt("Trigger prefix", name.toLowerCase().replace(/\W+/g, "_").slice(0, 20))?.trim(); if (!prefix) return;
    const tags = (window.prompt("Tags (comma separated)", "") ?? "").split(",").map((t) => t.trim()).filter(Boolean);
    void studio<Snippet>("POST", "/snippets", { name, prefix, body, tags }).then((sn) => { setSnippets((x) => [...x, sn]); toast.success(`Saved ${name}`); }, (e: Error) => toast.error(e.message));
  };
  const actionsRef = useRef<EditorAction[]>([]);
  const gotoRef = useRef<(f: string | null, l: number, c?: number) => void>(() => undefined);
  gotoRef.current = (f, l, c) => goto(f ?? active, l, c);
  // Recent files (newest first) and the symbols of every file feed the shared palette (Search Everywhere, go to symbol).
  const [recent, setRecent] = useState<string[]>([]);
  useEffect(() => setRecent((r) => [active, ...r.filter((x) => x !== active)].slice(0, 20)), [active]);
  const symCache = useRef(new Map<string, { code: string; syms: Sym[] }>());
  const [projSyms, setProjSyms] = useState<{ file: string; name: string; line: number; column: number }[]>([]);
  useEffect(() => {
    const t = setTimeout(() => {
      const flat = (ss: Sym[], q = ""): { name: string; line: number; column: number }[] => ss.flatMap((x) => [{ name: q + x.name, line: x.line, column: x.column }, ...flat(x.children, `${q}${x.name}.`)]);
      void Promise.all(Object.entries(files).map(async ([file, code]) => {
        const c = symCache.current.get(file);
        const syms = c?.code === code ? c.syms : code.trim() ? await studio<Sym[]>("POST", "/build/outline", { code }).catch(() => [] as Sym[]) : [];
        symCache.current.set(file, { code, syms });
        return flat(syms).map((x) => ({ file, ...x }));
      })).then((all) => setProjSyms(all.flat()));
    }, 600);
    return () => clearTimeout(t);
  }, [files]);
  useEffect(() => {
    const item = (group: string, label: string, file: string, line: number, column: number, hidden: boolean) => ({ id: `nav:${JSON.stringify([file, line, column, group])}`, group, label, hidden });
    const flat = (ss: Sym[], q = ""): Sym[] => ss.flatMap((x) => [{ ...x, name: q + x.name }, ...flat(x.children, `${q}${x.name}.`)]);
    const names = Object.keys(files), order = [...recent.filter((f) => names.includes(f)), ...names.filter((f) => !recent.includes(f))];
    window.dispatchEvent(new CustomEvent("studio:devitems", { detail: [
      ...order.map((f, i) => item("File", f, f, 1, 1, i >= 5)),
      ...flat(outline).map((x) => item("Outline", x.name, active, x.line, x.column, true)),
      ...projSyms.map((x) => item("Symbol", `${x.name}  ${x.file}:${x.line}`, x.file, x.line, x.column, true)),
      ...actionsRef.current.filter((a) => !/^studio\.(nbm|recent)/.test(a.id)).map((a) => { const [g, ...l] = a.label.split(": "), own = userKeys()[a.id]; return { id: a.id, group: l.length ? g! : "Go", label: `${(l.join(": ") || a.label).replace(/^./, (x) => x.toUpperCase())}${own ? `  ${own}` : ""}`, hidden: true }; }),
    ] }));
  }, [files, recent, outline, projSyms, active]);
  useEffect(() => () => { window.dispatchEvent(new CustomEvent("studio:devitems", { detail: [] })); }, []);
  useEffect(() => {
    const on = (e: Event) => {
      const id = (e as CustomEvent<string>).detail;
      if (id.startsWith("nav:")) { const [f, l, c] = JSON.parse(id.slice(4)); gotoRef.current(f, l, c); return; }
      if (id.startsWith("line:")) { const n = Number(id.slice(5)); if (n >= 1) gotoRef.current(null, Math.floor(n)); return; }
      if (id.startsWith("goto:")) { setOpenP("chart", true); replayGo(id.slice(5), undefined); return; }
      actionsRef.current.find((a) => a.id === id)?.run(cursor.line);
    };
    window.addEventListener("studio:dev", on); return () => window.removeEventListener("studio:dev", on);
  }, [cursor.line]);
  useEffect(() => { if (prev) setLastPreview(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })); }, [prev]);
  useEffect(() => {
    if (rail !== "docs" || docs) return;
    void Promise.all(DOC_SCOPES.map((scope) => studio<Member[]>("POST", "/build/complete", { scope, code: "" }).then((ms) => ms.map((m) => ({ ...m, scope })), () => []))).then((all) => setDocs(all.flat()));
  }, [rail, docs]);

  const runtime: Problem[] = prev?.status === "error" ? [{ severity: "error", file: prev.problem?.file ?? "main.py", line: prev.problem?.line ?? prev.line ?? 1, column: prev.problem?.column ?? 1, end_column: 200, code: prev.problem?.exception_type ?? "runtime", message: prev.reason ?? "Run failed" }] : [];
  const broken: Problem[] = (prev?.invariants?.rows ?? []).filter((r) => r.file === active).slice(0, 50).map((r) => ({ severity: "error", file: r.file, line: r.line, column: 1, end_column: 200, code: "invariant", message: `${r.text} (${r.symbol ?? ""} ${r.date})` }));
  // Look-ahead guard: the preview re-runs on cut-off history; signals that change mean the code reads future bars.
  const lookahead: Problem[] = prev?.repaint?.changed && active === "main.py" ? [{ severity: "warning", file: active, line: 1, column: 1, end_column: 200, code: "look-ahead",
    message: `Signals changed at ${prev.repaint.changed} of ${prev.repaint.cuts} history cuts (${prev.repaint.dates.slice(0, 5).join(", ")}): the code reads bars that were not known yet` }] : [];
  const pageErr = stale ? null : quick?.result?.report?.error;
  const page: Problem[] = pageErr ? [{ severity: "error", file: pageErr.file, line: pageErr.line ?? 1, column: 1, end_column: 200, code: "results-page", message: pageErr.message }] : [];
  const problems = [...page, ...lint, ...types, ...compileProblems.filter((p) => p.file === active), ...runtime, ...broken, ...lookahead];
  const errors = problems.filter((p) => p.severity === "error").length, warnings = problems.length - errors;
  // The editor keeps the space; the panel opens on its own only when an error appears.
  const hadErrors = useRef(0);
  useEffect(() => { if (errors && !hadErrors.current) { setPanelOpen(true); setTab("problems"); } hadErrors.current = errors; }, [errors]);
  const logRe = finder(logQ, opt);
  // Pinned outputs (JetBrains pin tab): keep a preview's Output under a name to compare with later previews.
  const [pinnedOut, setPinnedOut] = useState<{ id: number; label: string; logs: NonNullable<DevPreview["logs"]> }[]>([]);
  const [outSrc, setOutSrc] = useState(0); // 0 = the live preview
  const srcLogs = outSrc ? pinnedOut.find((p) => p.id === outSrc)?.logs : prev?.logs;
  const logs = (logCleared === srcLogs ? [] : srcLogs ?? []).filter((l) => (logLevel === "all" || l.level === logLevel) && (!logSym || l.symbol === logSym) && (!logFrom || l.date >= logFrom) && (!logRe || (logRe.lastIndex = 0, logRe.test(`${l.date} ${l.symbol ?? ""} ${l.text}${l.fields ? Object.entries(l.fields).map(([k, v]) => ` ${k}=${show(v)}`).join("") : ""}`))));
  const plots = Object.entries(prev?.plots ?? {});
  // B-81: the plots of the preview before this one, overlaid dashed when "Previous run" is on.
  const [before, setBefore] = useState<Record<string, Point[]> | null>(null);
  const [showBefore, setShowBefore] = useState(false);
  const lastPlots = useRef(prev?.plots);
  useEffect(() => { if (lastPlots.current && prev?.plots && lastPlots.current !== prev.plots) setBefore(lastPlots.current); if (prev?.plots) lastPlots.current = prev.plots; }, [prev?.plots]);
  const re = finder(q, opt);
  const hits = re ? Object.entries(files).flatMap(([f, text]) => text.split("\n").flatMap((line, i) => { re.lastIndex = 0; return re.test(line) ? [{ file: f, line: i + 1, text: line }] : []; })) : [];

  type Cmt = { id: string; thread_id: string; file: string; line: number; text: string; author: string; created: number; date?: string | null; symbol?: string | null; resolved?: boolean };
  const [cmts, setCmts] = useState<Cmt[]>([]);
  const [thread, setThread] = useState<{ file: string; line: number; date?: string; symbol?: string } | null>(null);
  const inThread = (c: Cmt, t: { file: string; line: number; date?: string; symbol?: string }) => (t.date ? c.date === t.date && (!c.symbol || c.symbol === t.symbol) : !c.date && c.file === t.file && c.line === t.line);
  // Shift+click a chart bar: a comment thread on that bar's date.
  const openBarThread = useCallback((date: string) => { if (!strategyId) return toast.error("Save the strategy to comment"); setThread({ file: "main.py", line: 1, date, symbol: (dbg?.symbol ?? symbol).toUpperCase() }); setCmtText(""); }, [strategyId, dbg?.symbol, symbol]);
  const resolveThread = (tid: string, resolved: boolean) => void studio("PUT", `/strategies/${strategyId}/comments/threads/${tid}/resolved?resolved=${resolved}`).then(loadCmts, (e: Error) => toast.error(e.message));
  const [cmtText, setCmtText] = useState("");
  const loadCmts = () => { if (strategyId) void studio<Cmt[]>("GET", `/strategies/${strategyId}/comments`).then(setCmts, () => undefined); };
  useEffect(loadCmts, [strategyId]); // eslint-disable-line react-hooks/exhaustive-deps
  const openThread = (line: number) => { if (!strategyId) return toast.error("Save the strategy to comment"); setThread({ file: active, line }); setCmtText(""); setTimeout(() => document.querySelector<HTMLInputElement>(".dv-thread input")?.focus(), 80); };
  const postCmt = () => {
    if (!thread || !cmtText.trim()) return;
    const first = cmts.find((c) => inThread(c, thread));
    void studio("POST", `/strategies/${strategyId}/comments`, { ...thread, text: cmtText.trim(), ...(first ? { thread_id: first.thread_id } : {}) }).then(() => { setCmtText(""); loadCmts(); }, (e: Error) => toast.error(e.message));
  };
  const dropCmt = (id: string) => void studio("DELETE", `/strategies/${strategyId}/comments/${id}`).then(loadCmts, (e: Error) => toast.error(e.message));
  const stepLine = (cursorLine?: number, how: "into" | "over" | "out" = "into") => {
    const b = dbg?.breakpoint;
    debug({ date: dbg?.date, step_line: how, breakpoint: { file: b?.file ?? active, line: b?.line ?? cursorLine ?? cursor.line } });
  };
  const debug = (body: Record<string, unknown>, quiet = false): Promise<void> | void => {
    const date = String(body.date || dbg?.date || dbgDate || (prev?.trades.at(-1)?.entry_date ?? prev?.bars?.[0]?.date ?? ""));
    if (!date) return void toast.error("Pick a date to stop at");
    if (!quiet) { setTab("debug"); setPanelOpen(true); }
    return studio<Debug>("POST", "/build/debug", { spec, symbol, date, ...body }).then((d) => { setDbg(d); setDbgDate(d.date); if (d.breakpoint) goto(d.breakpoint.file, d.breakpoint.line); if (!d.next_date) setPlaying(false); }, (e: Error) => { setPlaying(false); toast.error(e.message); });
  };
  /** Replay moves the debugger one bar or to a date; chart, Debug locals, watches and Console follow dbg. Overlapping requests are dropped. */
  // Pop-out chart: send it the chart's state; it sends replay moves back.
  const chartChan = useRef<BroadcastChannel | null>(null), chartId = useRef(""), chartListening = useRef(false);
  const chartState = { type: "state", symbol: dbg?.symbol ?? symbol, prev, pausedAt: dbg?.date ?? null, drawKey: strategyId ?? "new" };
  const chartStateRef = useRef(chartState); chartStateRef.current = chartState;
  useEffect(() => {
    if (typeof BroadcastChannel === "undefined") return;
    chartId.current ||= crypto.randomUUID();
    const c = chartChan.current = new BroadcastChannel(chartChannel(chartId.current));
    c.onmessage = (e: MessageEvent<{ type: string; date: string | null; step?: 1 | -1 }>) => { if (e.data.type === "hello") { chartListening.current = true; c.postMessage(chartStateRef.current); } else if (e.data.type === "go") replayRef.current(e.data.date, e.data.step); };
    return () => c.close();
  }, []);
  // The preview is only cloned across windows once a pop-out has said hello.
  useEffect(() => { if (chartListening.current) chartChan.current?.postMessage(chartState); }, [symbol, prev, dbg?.date, strategyId]); // eslint-disable-line react-hooks/exhaustive-deps
  const replayRef = useRef<(date: string | null, step?: 1 | -1) => void>(() => undefined);
  const replayGo = useCallback((date: string | null, step?: 1 | -1) => {
    if (stepping.current) return;
    stepping.current = true;
    void Promise.resolve(date ? debugRef.current({ date }, true) : debugRef.current({ step }, true)).finally(() => { stepping.current = false; });
  }, []);
  replayRef.current = replayGo;
  const [runLog, setRunLog] = useState<RunEntry[]>([]);
  useEffect(() => {
    if (quick?.status !== "completed" || !quick.result?.meta) return;
    setRunLog((l) => (l.some((r) => r.id === quick.job_id) ? l : [{ id: quick.job_id, label: `${quick.level === "full" ? "Full" : "Quick"} run ${l.length + 1}`, at: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }), pinned: false, run: quick, settings: lastRun.current?.settings }, ...l].slice(0, 20)));
  }, [quick]);
  const pinRun = (id: string) => setRunLog((l) => l.map((r) => (r.id === id ? { ...r, pinned: !r.pinned } : r)));
  const renameRun = (id: string, label: string) => setRunLog((l) => l.map((r) => (r.id === id ? { ...r, label } : r)));
  const openView = (v: Exclude<View, "code">) => { setExtra((x) => (x.includes(v) ? x : [...x, v])); setView(v); };
  const openTab = (t: Tab) => { setZen(false); setPanelOpen(true); setTab(t); };
  const closeView = (v: Exclude<View, "code">) => { setExtra((x) => x.filter((y) => y !== v)); if (view === v) setView("code"); };
  useEffect(() => { if (!open_.chart) setPlaying(false); }, [open_.chart]);
  const startDebug = () => {
    const bp = Object.entries(bps).flatMap(([file, lines]) => lines.map((line) => ({ file, line })))[0];
    debug(bp ? { date: dbgDate || (prev?.bars?.[0]?.date ?? ""), breakpoint: { ...bp, ...bpExtra(bpOpt) } } : {});
  };
  const [tests, setTests] = useState<TestRow[]>([]);
  const [testing, setTesting] = useState(false);
  const testFiles = Object.keys(files).filter((f) => /^test_.*\.py$/.test(f));
  const runTests = (only?: TestRow[]) => {
    setTesting(true);
    const call = (body: { file?: string; name?: string }) => studio<{ tests: TestRow[] }>("POST", "/build/test", { code: spec.code, files: spec.files ?? {}, ...body }).then((r) => r.tests);
    void Promise.all(only ? only.map((t) => call({ file: t.file, name: t.name })) : [call({})]).then((rs) => {
      const got = rs.flat();
      setTests((old) => (only ? old.map((t) => got.find((g) => g.file === t.file && g.name === t.name) ?? t) : got));
    }, (e: Error) => toast.error(e.message)).finally(() => setTesting(false));
  };
  // Watching runs the test files an edit can reach: those that import the open file, or the open test file itself.
  const [watch, setWatch] = useState(false), watched = useRef<string | null>(null);
  useEffect(() => {
    const now = files[active] ?? ""; if (!watch || watched.current === `${active}\n${now}`) return;
    const t = setTimeout(() => {
      watched.current = `${active}\n${now}`; const reach = new Set([active.replace(/\.py$/, "")]), py = Object.entries(files).filter(([f]) => f.endsWith(".py"));
      for (let grew = true; grew;) { grew = false; for (const [f, src] of py) { const stem = f.replace(/\.py$/, ""); if (!reach.has(stem) && [...src.matchAll(/^\s*(?:from\s+(\w+)\s+import|import\s+(\w+))/gm)].some((m) => reach.has(m[1] ?? m[2] ?? ""))) { reach.add(stem); grew = true; } } }
      for (const f of testFiles) if (reach.has(f.replace(/\.py$/, ""))) runTestFile(f);
    }, 700); return () => clearTimeout(t);
  }, [watch, files, active]); // eslint-disable-line react-hooks/exhaustive-deps
  const [against, setAgainst] = useState<{ clip: string | null } | null>(null), [readsOpen, setReadsOpen] = useState(false);
  const runTestFile = (file: string) => {
    setTesting(true);
    void studio<{ tests: TestRow[] }>("POST", "/build/test", { code: spec.code, files: spec.files ?? {}, file }).then((r) => setTests((old) => [...old.filter((t) => t.file !== file), ...r.tests]), (e: Error) => toast.error(e.message)).finally(() => setTesting(false));
  };
  const runTestAtCursor = (line: number) => {
    const name = (files[active] ?? "").split("\n").slice(0, line).reverse().map((t) => /^def (test_\w+)/.exec(t)?.[1]).find(Boolean);
    if (!/^test_.*\.py$/.test(active) || !name) return toast("Put the cursor in a def test_ function");
    revealRail("tests"); runTests([{ file: active, name, line, status: "passed", seconds: 0 }]);
    setTests((old) => (old.some((t) => t.file === active && t.name === name) ? old : [...old, { file: active, name, line, status: "passed", seconds: 0 }]));
  };
  // Snapshot test: pin the preview's headline numbers; every later preview is compared with them.
  const snapKey = `studio:snapshot:${strategyId ?? "draft"}`;
  const [snap, setSnap] = useState<{ total_return: number; trades: number; last: string; orders?: string } | null>(() => { try { return JSON.parse(localStorage.getItem(`studio:snapshot:${strategyId ?? "draft"}`) ?? "null"); } catch { return null; } });
  const nowSnap = prev?.status === "ok" ? { total_return: Number((prev as { total_return?: number }).total_return ?? 0), trades: prev.trades.length, last: String(prev.trades.at(-1)?.entry_date ?? ""), orders: JSON.stringify((prev.order_lines ?? []).map((o) => [o.file, o.line, o.count, o.dates[0]])) } : null;
  const pinSnap = (v: typeof snap) => { setSnap(v); try { if (v) localStorage.setItem(snapKey, JSON.stringify(v)); else localStorage.removeItem(snapKey); } catch { /* blocked */ } };
  const snapSame = !!snap && !!nowSnap && Math.abs(snap.total_return - nowSnap.total_return) < 1e-9 && snap.trades === nowSnap.trades && snap.last === nowSnap.last && (snap.orders ?? nowSnap.orders) === nowSnap.orders;
  /** Adds a file to the strategy and opens it; goto() only knows files that exist already. */
  const createFile = (n: string, text = "") => { edit({ files: { ...(spec.files ?? {}), [n]: text } }); setDiff(null); setView("code"); setOpen((o) => (o.includes(n) ? o : [...o, n])); setActive(n); };
  const addFile = () => {
    const n = window.prompt("File name", "helpers.py")?.trim();
    if (!n) return;
    if (n !== "report.html" && !/^[a-z_][a-z0-9_]*\.py$/i.test(n)) return toast.error("Use a Python file name like helpers.py, or report.html");
    if (n in files) return toast.error("That file exists");
    createFile(n);
  };
  const renameFile = (f: string) => {
    const n = window.prompt("Rename to", f)?.trim();
    if (!n || n === f) return;
    if (!/^[a-z_][a-z0-9_]*\.py$/i.test(n) || n in files) return toast.error("Pick a new Python file name");
    const { [f]: text, ...rest } = spec.files ?? {};
    edit({ files: { ...rest, [n]: text ?? "" } }); setOpen((o) => o.map((x) => (x === f ? n : x))); if (active === f) setActive(n);
  };
  const dupFile = (f: string) => { let n = f.replace(/\.py$/, "_copy.py"); while (n in files) n = n.replace(/\.py$/, "_copy.py"); createFile(n, files[f]); };
  const dropFile = (f: string) => { const { [f]: _, ...rest } = spec.files ?? {}; edit({ files: rest }); close(f); undoable(`${f} deleted`); };
  const replaceAll = () => {
    if (!re) return;
    const next = Object.fromEntries(Object.entries(files).map(([f, t]) => [f, t.replace(re, rep)]));
    replaceFiles(next); toast.success(`Replaced ${hits.length} line${hits.length === 1 ? "" : "s"}`);
  };
  // Diff a saved version against the draft, or against a second version when `right` is given.
  const openDiff = (v: number, right?: number) => {
    if (!strategyId) return;
    const load = (n: number) => studio<{ files: Record<string, string> }>("GET", `/strategies/${strategyId}/files?version=${n}`).then((r) => r.files);
    void Promise.all([load(v), right == null ? null : load(right)]).then(([files, to]) => setDiff({ version: v, files, to: right != null && to ? { version: right, files: to } : undefined }), (e: Error) => toast.error(e.message));
  };
  // Diff the open file against any other file of the project.
  const compareFile = () => {
    const others = Object.keys(files).filter((f) => f !== active);
    if (!others.length) return toast("There is no second file to compare with");
    const name = window.prompt(`Compare ${active} with`, others[0])?.trim();
    if (!name) return;
    if (!(name in files)) return toast.error(`There is no ${name}. Choose from ${others.join(", ")}`);
    setView("code"); setDiff({ version: 0, name, files: { [active]: files[name] } });
  };
  // Park the draft's files on the shelf, then reset the draft to the latest saved version (⌘Z undoes the reset).
  const shelveChanges = () => {
    const last = timeline[timeline.length - 1]?.version;
    if (!strategyId || last == null) return;
    const name = window.prompt("Shelf name", `Shelf ${shelf.length + 1}`)?.trim(); if (!name) return;
    const draft = files;
    void studio<{ files: Record<string, string> }>("GET", `/strategies/${strategyId}/files?version=${last}`).then((r) => {
      writeShelf([{ name, at: Date.now(), files: draft }, ...shelf]);
      const { "main.py": code = "", ...rest } = r.files;
      edit({ code, files: Object.fromEntries(Object.entries(rest).filter(([f]) => !(f in scratch))) });
      undoable(`Shelved ${name}, draft reset to v${last}`);
    }, (e: Error) => toast.error(e.message));
  };
  const unshelve = (s: Shelved) => { replaceFiles(s.files); undoable(`${s.name} unshelved`); };
  const dropShelf = (s: Shelved) => { if (window.confirm(`Delete shelf "${s.name}"? This cannot be undone.`)) writeShelf(shelf.filter((x) => x.at !== s.at)); };
  const runProfile = () => {
    openTab("tester"); setProfile("loading");
    void studio<{ profile?: Profile }>("POST", "/build/profile", { spec, symbol }).then((r) => setProfile(r.profile ?? {}), (e: Error) => { setProfile(null); toast.error(e.message); });
  };
  useEffect(() => {
    if (!quick || !["queued", "running"].includes(quick.status)) return;
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onCancel?.(); };
    window.addEventListener("keydown", esc); return () => window.removeEventListener("keydown", esc);
  }, [quick, onCancel]);
  useEffect(() => { const t = targets(layout); hRef.current?.setLayout(t.h); vRef.current?.setLayout(vKeys(t.v)); }, [ws.cur.id, pside, under, railOpen, chartOpen, panelOpen, width, full, chartLeft]); // eslint-disable-line react-hooks/exhaustive-deps
  /** Remember the exact panel sizes and close a panel pulled to the edge. */
  const onH = (l: Record<string, number>, m: { isUserInteraction: boolean }) => {
    if (!m.isUserInteraction) return;
    const right = l.right;
    ws.patch((x) => ({ open: { ...x.open, rail: railOpen ? l.rail >= 6 : x.open.rail, chart: rightOpen ? x.open.chart && right >= 8 : x.open.chart },
      size: { ...x.size, rail: railOpen && l.rail >= 6 ? l.rail : x.size.rail, right: right >= 8 ? right : x.size.right } }));
  };
  const onV = (l: Record<string, number>, m: { isUserInteraction: boolean }) => {
    if (!m.isUserInteraction) return;
    ws.patch((x) => ({ open: { ...x.open, tester: x.open.tester && l.tester >= 8 }, size: { ...x.size, tester: x.open.tester && l.tester >= 8 ? l.tester : x.size.tester } }));
  };

  const running = quick?.status === "queued" || quick?.status === "running";
  // Settings > Run: a finished run opens the full-page chart (watchlist, replay, trades).
  const [chartAfterRun, setChartAfterRun] = useState(() => { try { return localStorage.getItem("studio:dev:chartafterrun") === "1"; } catch { return false; } });
  const wasRunning = useRef(false);
  useEffect(() => { if (wasRunning.current && !running && quick?.result && chartAfterRun) { setZen(false); setOpenP("chart", true); setMaxChart(true); } wasRunning.current = running; }, [running]); // eslint-disable-line react-hooks/exhaustive-deps
  const runCode = (level: "quick" | "full" = "quick") => {
    if (!canRun || starting || running) return;
    openTab("tester");
    lastRun.current = { level, settings: rc.settings };
    onQuickRun(level, rc.settings);
  };
  const rerunLast = () => { const l = lastRun.current; if (!l || !canRun || starting || running) return; openTab("tester"); onQuickRun(l.level, l.settings); };
  // Paper: the strategy's paper record (freeze, stop and flatten, debug a paper day) in the status bar.
  type PaperSeg = { version: number; from: string; to?: string; backdated: boolean };
  const [paper, setPaper] = useState<{ segments: PaperSeg[]; last: { total_return?: number; paper_day?: number; at?: number } | null; freshness: { tone: string; age_days: number } } | null>(null);
  const [paperOpen, setPaperOpen] = useState(false);
  const loadPaper = useCallback(() => { if (strategyId) void studio<NonNullable<typeof paper>>("GET", `/strategies/${strategyId}/paper`).then(setPaper, () => setPaper(null)); }, [strategyId]);
  useEffect(loadPaper, [loadPaper]);
  const paperRun = paper?.segments.find((x) => !x.to);
  const paperAct = (path: string, body: object, msg: string) => void studio("POST", `/strategies/${strategyId}${path}`, body).then(() => { toast.success(msg); loadPaper(); }, (e: Error) => toast.error(e.message));
  // ?debug=YYYY-MM-DD (from Live): open with the debugger paused on that paper day.
  useEffect(() => { const d = new URLSearchParams(window.location.search).get("debug"); if (d && /^\d{4}-\d{2}-\d{2}$/.test(d)) { setPanelOpen(true); setTab("debug"); debug({ date: d }); } }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const [savedTick, setSavedTick] = useState(0); // terminal tasks added with --on-save run on each tick
  const [termSplit, setTermSplit] = useState(false);
  // Views moved from the bottom panel to the side bar (drag a panel tab onto the side bar; drag it back or use Move to panel).
  const [moved, setMoved] = useState<Tab[]>(() => { try { return JSON.parse(localStorage.getItem("studio:dev:moved") ?? "[]"); } catch { return []; } });
  useEffect(() => { try { localStorage.setItem("studio:dev:moved", JSON.stringify(moved)); } catch { /* blocked */ } }, [moved]);
  const [sideTab, setSideTab] = useState<Tab | null>(null);
  const movedTab = (t: Tab) => moved.includes(t);
  const toSide = (t: Tab) => { setMoved((m) => (m.includes(t) ? m : [...m, t])); setSideTab(t); setRailOpen(true); };
  const toPanel = (t: Tab) => { setMoved((m) => m.filter((x) => x !== t)); if (sideTab === t) setSideTab(null); setPanelOpen(true); setTab(t); };
  const [termCmd, setTermCmd] = useState({ cmd: "", n: 0 }); // "Run selection in Console" sends code here
  // Run selection on a date range: the selected code runs with load() cut to the range; its output opens in a Selection tab.
  const [selOut, setSelOut] = useState<{ code: string; range: string; row: CellRow | null } | null>(null);
  const runSelection = () => {
    const code = selection.current.trim(); if (!code) return toast("Select some Python first");
    const dflt = [rc.settings.start, rc.settings.end].filter(Boolean).join(" ");
    const range = window.prompt("Date range: from to (YYYY-MM-DD YYYY-MM-DD, blank for all)", String(dflt)); if (range === null) return;
    const [from = "", to = ""] = range.trim().split(/\s+/);
    const ok = (d: string) => !d || /^\d{4}-\d{2}-\d{2}$/.test(d); if (!ok(from) || !ok(to)) return toast.error("Use YYYY-MM-DD");
    const prelude = `from studio.research import load as load_all, plot, sql\nimport numpy as np\nimport pandas as pd\n\n\ndef load(symbol=""):\n    return load_all(symbol).loc[${from ? `"${from}"` : "None"}:${to ? `"${to}"` : "None"}]`;
    setSelOut({ code, range: range.trim() || "all dates", row: null }); openView("selection");
    void studio<{ outputs: CellRow[] }>("POST", "/build/cells", { code: spec.code, files: { ...(spec.files ?? {}), "__selection__.py": `# %%\n${prelude}\n# %%\n${code}` }, file: "__selection__.py", upto: 1, only: true, symbols: [symbol] })
      .then((r) => setSelOut((x) => x && { ...x, row: r.outputs.at(-1) ?? null }), (e: Error) => setSelOut((x) => x && { ...x, row: { index: null, stdout: "", value: null, error: e.message, error_line: null, seconds: 0 } }));
  };
  // Blame: walk saved versions newest to oldest while this line's text is still in the file; the last one is where it came from.
  const blame = (line: number) => {
    const text = (files[active] ?? "").split("\n")[line - 1]?.trim();
    if (!strategyId || !text) return toast(strategyId ? "Empty line" : "Save a version first");
    const vs = [...versions].sort((a, b) => b.version - a.version).slice(0, 30);
    void (async () => {
      let from: Version | null = null;
      for (const v of vs) {
        const r = await studio<{ files: Record<string, string> }>("GET", `/strategies/${strategyId}/files?version=${v.version}`).catch(() => null);
        if (!r || !(r.files[active] ?? "").split("\n").some((x) => x.trim() === text)) break;
        from = v;
      }
      toast(from ? `Line ${line} unchanged since v${from.version}, ${new Date(from.created * 1000).toLocaleDateString()}, ${from.actor}` : `Line ${line} is new in the draft`, { duration: 6000 });
    })();
  };
  const saveAndRun = () => { onSave(); setSavedTick((n) => n + 1); if (rc.runOnSave && !readOnly) runCode("quick"); };
  // ⌘B and ⌘J mean Dev's own side bar and panel wherever the focus is; caught before the workspace shell sees them.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.shiftKey || e.altKey || (e.key !== "b" && e.key !== "j") || document.querySelector("dialog[open]")) return;
      e.preventDefault(); e.stopImmediatePropagation();
      if (e.key === "j") setPanelOpen((o) => !o); else if (railOpen) setRailOpen(false); else revealRail(rail);
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  });
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.isComposing) return;
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && (e.key === "\\" || e.key === "|")) { e.preventDefault(); setLayoutsOpen(true); return; }
      if ((e.metaKey || e.ctrlKey) && !e.shiftKey && e.key === ",") { e.preventDefault(); setSettingsAt(""); return; }
      // Hide all tool windows (JetBrains Cmd+Shift+F12): outside the editor here, inside it through the action below.
      if ((e.metaKey || e.ctrlKey) && e.shiftKey && e.key === "F12" && !(e.target instanceof Element && e.target.closest(".monaco-editor"))) { e.preventDefault(); setZen((z) => !z); return; }
      if (e.defaultPrevented || e.repeat || e.key !== "Enter" || !(e.metaKey || e.ctrlKey) || (e.target instanceof Element && e.target.closest(".monaco-editor"))) return;
      e.preventDefault();
      runCode(e.shiftKey ? "full" : "quick");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const revealRail = (next: Rail) => {
    setView("code");
    setIconsOpen(true);
    setRail(next); setSideTab(null);
    setRailOpen(true);
  };
  const actions: EditorAction[] = [
    { id: "studio.debug", label: "Debug: start", keys: (m) => [m.KeyCode.F5], run: () => startDebug() },
    { id: "studio.bp", label: "Debug: toggle breakpoint", keys: (m) => [m.KeyCode.F9], run: (line) => toggleBp(line) },
    { id: "studio.logpoint", label: "Debug: add or edit logpoint", keys: (m) => [m.KeyMod.Shift | m.KeyCode.F9], run: (line) => editLogpoint(line) },
    { id: "studio.step", label: "Debug: step one bar", keys: (m) => [m.KeyCode.F10], run: () => debug({ step: 1 }) },
    { id: "studio.stepline", label: "Debug: step line", keys: (m) => [m.KeyCode.F11], run: (l) => stepLine(l) },
    { id: "studio.stepover", label: "Debug: step over", run: (l) => stepLine(l, "over") },
    { id: "studio.stepout", label: "Debug: step out", keys: (m) => [m.KeyMod.Shift | m.KeyCode.F11], run: (l) => stepLine(l, "out") },
    { id: "studio.breakexc", label: "Debug: stop at the next exception", run: () => debug({ breakpoint: { file: active, line: 1, exceptions: true } }) },
    { id: "studio.stepback", label: "Debug: step back one bar", keys: (m) => [m.KeyMod.Shift | m.KeyCode.F10], run: () => debug({ step: -1 }) },
    { id: "studio.layouts", label: "View: customise layouts", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.Backslash], run: () => setLayoutsOpen(true) },
    { id: "studio.chartfirst", label: "View: chart first", run: () => ws.flipChartFirst() },
    { id: "studio.popchart", label: "View: pop out chart", run: () => window.open(`${window.location.pathname}?popout=chart&ch=${chartId.current}`, `atlas-chart-${chartId.current}`, "popup,width=1200,height=760") },
    { id: "studio.panel", label: "View: toggle panel", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyCode.KeyJ], run: () => setPanelOpen((o) => !o) },
    { id: "studio.rail", label: "View: toggle side bar", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyCode.KeyB], run: () => { if (railOpen) setRailOpen(false); else revealRail(rail); } },
    { id: "studio.files", label: "Go to file", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyCode.KeyP], run: () => revealRail("files") },
    { id: "studio.search", label: "Search project", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.KeyF], run: () => revealRail("search") },
    { id: "studio.docs", label: "Docs: open reference", keys: (m) => [m.KeyCode.F1], run: () => revealRail("docs") },
    { id: "studio.fullrun", label: "Run: full backtest (recorded)", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.Enter], run: () => runCode("full") },
    { id: "studio.quickrun", label: "Run: quick (top 50, 5 years)", run: () => runCode() },
    { id: "studio.runconfigs", label: "Run: edit configurations", run: () => setSettingsAt("Run") },
    { id: "studio.settings", label: "Settings", run: () => setSettingsAt("") },
    { id: "studio.cell", label: "Cells: run cell", keys: (m) => [m.KeyMod.WinCtrl | m.KeyCode.Enter], run: (line) => runCell(line) },
    { id: "studio.cellabove", label: "Cells: run above and this cell", keys: (m) => [m.KeyMod.WinCtrl | m.KeyMod.Shift | m.KeyCode.Enter], run: (line) => runCell(line, false) },
    { id: "studio.tests", label: "Test: run all", run: () => { revealRail("tests"); runTests(); } },
    { id: "studio.testcursor", label: "Test: run at cursor", run: (line) => runTestAtCursor(line) },
    ...recentStrats.map((r) => ({ id: `studio.recent.${r.id}`, label: `Open recent: ${r.name}`, run: () => window.location.assign(`/studio/build/${r.id}?ui=dev`) })),
    { id: "studio.blame", label: "Blame: when did this line change", run: (line) => blame(line) },
    { id: "studio.runsel", label: "Run selection in Console", keys: (m) => [m.KeyMod.Shift | m.KeyMod.Alt | m.KeyCode.KeyE], run: () => { const t = selection.current.trim(); if (!t) return toast("Select some Python first"); setPanelOpen(true); setTab("console"); setTermCmd((c) => ({ cmd: t, n: c.n + 1 })); } },
    { id: "studio.runselrange", label: "Run selection on a date range", keys: (m) => [m.KeyMod.Shift | m.KeyMod.Alt | m.KeyCode.KeyR], run: () => runSelection() },
    { id: "studio.coverage", label: "Test: toggle coverage gutter", run: () => { onCoverage?.(!coverage); onPreview(); } },
    { id: "studio.cancel", label: "Run: cancel", run: () => onCancel?.() },
    { id: "studio.chart", label: "View: chart with replay", run: () => setOpenP("chart", true) },
    { id: "studio.results", label: "View: results", run: () => openTab("tester") },
    { id: "studio.tearsheet", label: "View: tearsheet", run: () => openTab("tearsheet") },
    { id: "studio.runs", label: "View: compare runs", run: () => openTab("runs") },
    { id: "studio.page", label: "View: your page", run: () => openTab("page") },
    { id: "studio.robust", label: "Run: robustness (Monte Carlo)", run: () => openTab("robust") },
    { id: "studio.profile", label: "Run: profile the preview", run: () => runProfile() },
    { id: "studio.save", label: "Strategy: save version", run: () => saveAndRun() },
    { id: "studio.rerun", label: "Run: rerun last", run: () => rerunLast() },
    { id: "studio.runonsave", label: `Run: run on save ${rc.runOnSave ? "(on)" : "(off)"}`, run: () => rc.setRunOnSave(!rc.runOnSave) },
    { id: "studio.newfile", label: "File: new", run: () => addFile() },
    { id: "studio.comparefile", label: "File: compare with another file", run: () => compareFile() },
    { id: "studio.compareclip", label: "File: compare with the clipboard", run: () => void navigator.clipboard.readText().then((clip) => setAgainst({ clip }), () => toast.error("The browser did not allow reading the clipboard")) },
    { id: "studio.comparestrategy", label: "File: compare with another strategy", run: () => setAgainst({ clip: null }) },
    { id: "studio.reads", label: "Strategy: what it reads", run: () => setReadsOpen(true) },
    { id: "studio.newscratch", label: "File: new scratch file", run: () => addScratch() },
    { id: "studio.bm", label: "Bookmark: toggle", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Alt | m.KeyCode.KeyK], run: (line) => toggleBm(line) },
    { id: "studio.bmnext", label: "Bookmark: next", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Alt | m.KeyCode.Period], run: (line) => bmJump(1, line) },
    { id: "studio.bmprev", label: "Bookmark: previous", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Alt | m.KeyCode.Comma], run: (line) => bmJump(-1, line) },
    ...[1, 2, 3, 4, 5, 6, 7, 8, 9].flatMap((n): EditorAction[] => [
      { id: `studio.nbm${n}`, label: `Bookmark ${n}: set`, keys: (m) => [m.KeyMod.WinCtrl | m.KeyMod.Shift | (m.KeyCode.Digit0 + n)], run: (line) => setNumbered(n, line) },
      { id: `studio.nbmgo${n}`, label: `Bookmark ${n}: go`, keys: (m) => [m.KeyMod.WinCtrl | (m.KeyCode.Digit0 + n)], run: () => goNumbered(n) }]),
    { id: "studio.maxchart", label: "View: maximise chart", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.KeyE], run: () => { setZen(false); if (!chartOpen) setOpenP("chart", true); setMaxChart((x) => !x); } },
    { id: "studio.zen", label: "View: zen mode", keys: (m) => [m.KeyMod.chord(m.KeyMod.CtrlCmd | m.KeyCode.KeyK, m.KeyMod.CtrlCmd | m.KeyCode.KeyZ)], run: () => setZen((z) => !z) },
    { id: "studio.hidetools", label: "View: hide all tool windows", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.F12], run: () => setZen((z) => !z) },
    { id: "studio.split", label: "View: split editor", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyCode.Backslash], run: () => setSplit((x) => (x ? null : Object.keys(files).find((f) => f !== active) ?? active)) },
    { id: "studio.snippet", label: "Snippet: save selection", run: () => saveSnippet() },
    { id: "studio.back", label: "Go: back", keys: (m) => [m.KeyMod.WinCtrl | m.KeyCode.Minus], run: () => hop(-1) },
    { id: "studio.fwd", label: "Go: forward", keys: (m) => [m.KeyMod.WinCtrl | m.KeyMod.Shift | m.KeyCode.Minus], run: () => hop(1) },
    { id: "studio.symproj", label: "Go to symbol in project", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyCode.KeyT], run: () => window.dispatchEvent(new CustomEvent("studio:palette", { detail: "Symbol " })) },
    { id: "studio.outline", label: "Go to symbol in file", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.KeyO], run: () => window.dispatchEvent(new CustomEvent("studio:palette", { detail: "Outline " })) },
    { id: "studio.inspect", label: "Inspect: whole project", run: () => void inspectProject() },
    { id: "studio.snippets", label: "Snippet: insert", keys: (m) => [m.KeyMod.CtrlCmd | m.KeyMod.Shift | m.KeyCode.KeyS], run: () => revealRail("templates") },
  ];
  actionsRef.current = actions;
  debugRef.current = debug;
  // Breadcrumbs: at each depth the last symbol that starts at or above the cursor (the outline has no end lines).
  const crumbs: Sym[] = [];
  for (let level = outline; ;) { const s0 = level.filter((x) => x.line <= cursor.line).at(-1); if (!s0) break; crumbs.push(s0); level = s0.children; }
  const outlineRows = (items: Sym[], depth = 0): ReactNode => items.map((s) => (
    <div key={`${s.name}${s.line}`}>
      <button className="dv-item" style={{ paddingLeft: 10 + depth * 14 }} title={`${s.kind}, line ${s.line}`} onClick={() => goto(active, s.line, s.column)}><i className="dv-k" aria-hidden>{s.kind === "class" ? "◇" : "ƒ"}</i>{s.name}</button>
      {outlineRows(s.children, depth + 1)}
    </div>
  ));
  const todos = useMemo(() => Object.entries(files).filter(([f]) => !(f in scratch)).flatMap(([f, text]) => text.split("\n").flatMap((line, i) => /#.*\b(TODO|FIXME|XXX)\b/.test(line) ? [{ file: f, line: i + 1, text: line.trim().replace(/^#\s*/, "") }] : [])), [files, scratch]);
  const docRows = (docs ?? []).filter((d) => !docQ || `${d.scope}.${d.name} ${d.documentation ?? ""}`.toLowerCase().includes(docQ.toLowerCase()));
  const termHost: TerminalHost = { open: (fid, slug) => onOpenFeature?.(fid, slug), action: (aid) => { const a = actions.find((x) => x.id === aid); if (!a) return false; a.run(1); return true; }, context: { trades: prev?.trades ?? [], plots: prev?.plots ?? {} }, inject: termCmd, files, code: spec.code, extra: spec.files ?? {}, active, symbol, storeKey: strategyId ?? "draft", spec, paused: dbg ? { symbol: dbg.symbol ?? symbol, date: dbg.date } : null, preview: onPreview, goto, saved: savedTick, atDate: (d: string) => { setTab("debug"); debug({ date: d }); },
                  run: (level, settings) => { if (!canRun || starting || running) throw new Error("A run is already going or runs are off here"); const s = { ...rc.settings, ...settings }; openTab("tester"); lastRun.current = { level, settings: s }; onQuickRun(level, s); },
                  plots: (p) => <CellPlots plots={p as CellPlot[]} />,
                  render: (v) => (tableOf(v) ? <VarGrid t={tableOf(v)!} open /> : typeof v === "object" ? <KV rows={v as Record<string, unknown>} /> : <pre>{show(v)}</pre>) };
  // Two tab rows, one at a time: what the run gave, and the tools. The strip on the left picks the row.
  const runTrades = quick?.result?.tables?.trades, tradeRows = runTrades && (from ?? "run") !== "preview" ? runTrades : prev?.trades ?? [];
  const runOrders = quick?.result?.tables?.orders ?? [];
  const RESULTS: Tab[] = ["tester", "trades", "orders", "plots", "tearsheet", "robust", "page", "runs"];
  const TABS: [Tab, string, number | null][] = [["tester", "Overview", null], ["trades", "Trades", tradeRows.length || null], ...(runOrders.length ? [["orders", "Orders", runOrders.length] as [Tab, string, number]] : []), ["plots", "Plots", plots.length + Object.keys(prev?.tables ?? {}).length || null], ["tearsheet", "Tearsheet", null], ["robust", "Robustness", null], ["page", "Your page", null], ["runs", "Runs", runLog.length || null],
    ["problems", "Problems", problems.length || null], ["output", "Output", prev?.logs?.length || null], ["debug", "Debug", null], ["console", "Console", null], ...(hasCells || cellOut ? [["cells", "Cells", null] as [Tab, string, null]] : []), ["preview", "Checks", failing || null]];
  // Tabs that do not fit the panel width move into a More menu (measured, so it follows panel resizes).
  const shownTabs = TABS.filter(([k]) => !moved.includes(k) && RESULTS.includes(k) === RESULTS.includes(tab));
  const ptabs = useRef<HTMLDivElement>(null), tabW = useRef<Record<string, number>>({});
  const [fit, setFit] = useState(99);
  const tabKeys = shownTabs.map(([k]) => k).join(",");
  useEffect(() => {
    const el = ptabs.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const measure = () => {
      el.querySelectorAll<HTMLElement>("[data-tab]").forEach((b) => { if (!b.hidden) tabW.current[b.dataset.tab!] = b.offsetWidth + 2; });
      const keys = tabKeys.split(","), room = el.clientWidth - 16, w = (k: string) => tabW.current[k] ?? 96;
      if (room <= 0) return; // hidden or still being laid out
      if (keys.reduce((a, k) => a + w(k), 0) <= room) return setFit(99);
      let used = 0, n = 0;
      while (n < keys.length && used + w(keys[n]!) <= room - 72) used += w(keys[n++]!);
      setFit(Math.max(1, n));
    };
    const ro = new ResizeObserver(measure); ro.observe(el); el.querySelectorAll<HTMLElement>("[data-tab]").forEach((b) => { tabW.current[b.dataset.tab!] ??= Math.max(b.offsetWidth, b.textContent!.length * 7.5 + 20); }); measure();
    return () => ro.disconnect();
  }, [tabKeys]);
  const toggles = <span className="dv-toggles">
    <button className="icon-btn" aria-pressed={opt.caseSensitive} title="Match case" onClick={() => setOpt((o) => ({ ...o, caseSensitive: !o.caseSensitive }))}><CaseSensitive size={14} /></button>
    <button className="icon-btn" aria-pressed={opt.word} title="Whole word" onClick={() => setOpt((o) => ({ ...o, word: !o.word }))}><WholeWord size={14} /></button>
    <button className="icon-btn" aria-pressed={opt.regex} title="Regular expression" onClick={() => setOpt((o) => ({ ...o, regex: !o.regex }))}><Regex size={14} /></button>
  </span>;
  const priceRows = panelOpen && tab === "plots" ? (prev?.bars ?? []).map((b) => ({ date: b.date, close: b.close, ...Object.fromEntries(plots.filter(([n]) => prev?.plot_charts?.[n] === "main" && plotsOn[n] !== false).map(([n, pts]) => [n, pts.find((p) => p.date === b.date)?.value ?? null])) })) : [];
  const mainPlots = plots.filter(([n]) => prev?.plot_charts?.[n] === "main");


  const focus = !iconsOpen && !railOpen && !panelOpen;
  // Layout, run and appearance pages for the one settings window (gear at the foot of the activity bar).
  const layoutPage = <WorkspaceItems ws={ws} onCustomise={() => { setSettingsAt(null); setLayoutsOpen(true); }}>
      <div className="hd">Show</div>
      <button role="menuitemcheckbox" aria-checked={chartOpen} onClick={() => { if (!chartOpen && open_.chart) setRailOpen(false); else setOpenP("chart", !chartOpen); }}>Chart</button>
      <button role="menuitemcheckbox" aria-checked={panelOpen} onClick={() => setPanelOpen(!panelOpen)}>Results and tools</button>
      <button role="menuitemradio" aria-checked={under} onClick={() => ws.patch((l) => ({ ...l, dock: { ...l.dock, panel: "chart" } }))}>Panel under chart</button>
      <button role="menuitemradio" aria-checked={!full && !pside && !under} onClick={() => ws.patch((l) => ({ ...l, dock: { ...l.dock, panel: "center" } }))}>Panel under editor</button>
      <button role="menuitemradio" aria-checked={pside === "left"} onClick={() => ws.patch((l) => ({ ...l, dock: { ...l.dock, panel: "left" } }))}>Panel left of editor</button>
      <button role="menuitemradio" aria-checked={pside === "right"} onClick={() => ws.patch((l) => ({ ...l, dock: { ...l.dock, panel: "right" } }))}>Panel right of editor</button>
      <button role="menuitemradio" aria-checked={full} onClick={() => ws.patch((l) => ({ ...l, dock: { ...l.dock, panel: "full" } }))}>Panel full width</button>
      <button role="menuitemcheckbox" aria-checked={!!split} onClick={() => setSplit((x) => (x ? null : Object.keys(files).find((f) => f !== active) ?? active))}>Split editor</button>
      <button role="menuitemcheckbox" aria-checked={iconsOpen} onClick={() => setIconsOpen((o) => !o)}>Tool strip</button>
      {view === "code" ? <button role="menuitemcheckbox" aria-checked={pinned.includes(active)} onClick={() => {
        keep(active);
        setPinned((current) => current.includes(active) ? current.filter((file) => file !== active) : [...current, active]);
      }}>Pin active file</button> : null}
      <hr />
      <button role="menuitemcheckbox" aria-checked={chartFirst} onClick={ws.flipChartFirst}>Chart first</button>
      <button role="menuitemcheckbox" aria-checked={focus} onClick={() => { const on = !focus; setIconsOpen(!on); setRailOpen(!on); setPanelOpen(!on); }}>Focus mode</button>
  </WorkspaceItems>;
  const runPage = <>
    <h3>Configurations</h3>
    <RunConfigsEditor rc={rc} />
    <h3>After a run</h3>
    <div className="bd-nums">
      <label className="bd-num"><span>Run on save</span><input type="checkbox" checked={rc.runOnSave} onChange={(e) => rc.setRunOnSave(e.target.checked)} /></label>
      <label className="bd-num"><span>Full-page chart after a run</span><input type="checkbox" checked={chartAfterRun} onChange={(e) => { setChartAfterRun(e.target.checked); try { localStorage.setItem("studio:dev:chartafterrun", e.target.checked ? "1" : "0"); } catch { /* blocked */ } }} /></label>
    </div>
  </>;
  const bar = <>
    <LayoutsDialog ws={ws} open={layoutsOpen} onClose={() => setLayoutsOpen(false)} />
    {settingsAt !== null ? settings?.([["Appearance", <div key="a" className="pop bd-appear"><AppearanceSettings /></div>], ["Layout", layoutPage], ["Run", runPage]], settingsAt || undefined, () => setSettingsAt(null)) : null}
    {tools}
    <RunButton rc={rc} canRun={canRun} starting={starting} running={running} symbol={symbol} onRun={(l) => runCode(l)} onCancel={() => onCancel?.()} onPreview={onPreview} onConfigs={() => setSettingsAt("Run")}><button type="button" role="menuitem" onClick={runProfile}>Profile the preview</button></RunButton>
  </>;

  // One renderer for a bottom-panel view, so a view dragged to the side bar draws the same content there.
  const panelBody = (tab: Tab, inSide: boolean) => (
            <>
              {panelOpen && tab === "preview" ? checks : null}
              {tab === "problems" ? <label className="dv-strict"><input type="checkbox" checked={strict} onChange={(e) => { setStrict(e.target.checked); try { localStorage.setItem("studio:dev:strict", e.target.checked ? "1" : "0"); } catch { /* blocked */ } }} />Strict</label> : null}
              {tab === "problems" ? <div className="seg dv-strict" role="group" aria-label="Scope">{(["file", "project"] as const).map((k) => <button key={k} type="button" aria-pressed={scope === k} onClick={() => (k === "project" && !report.length ? void inspectProject() : setScope(k))}>{k === "file" ? "Current file" : "Project"}</button>)}</div> : null}
              {tab === "problems" && scope === "project" ? (report.length ? Object.entries(Object.groupBy(report, (p) => p.file)).map(([f, list]) => (
                <div key={f}><h4 className="dv-sub">{f}, {list!.length}</h4>
                  {Object.entries(Object.groupBy(list!, (p) => p.code || "other")).map(([c, group]) => group!.map((p, i) => (
                    <button key={`${c}${i}`} className="dv-prob" onClick={() => { setScope("file"); goto(p.file, p.line, p.column); }}><b className={p.severity}>{p.severity}</b><span>{p.message}</span><i>{p.line}:{p.column} {c}</i></button>
                  )))}
                </div>
              )) : <p className="dv-empty">No problems</p>) : null}
              {tab === "problems" && scope === "file" ? (problems.length ? <>
                {problems.map((p, i) => (
                  <button key={i} className="dv-prob" title={lint.includes(p) ? "Right-click to set severity" : undefined} onContextMenu={(e) => { if (lint.includes(p) && p.code) { e.preventDefault(); setSeverity(p.code); } }} onClick={() => goto(p.file, p.line, p.column)}><b className={p.severity}>{p.severity}</b><span>{p.message}</span><i>{p.file}:{p.line}:{p.column}{p.code ? ` ${p.code}` : ""}</i></button>
                ))}
                {prev?.locals ? <div className="dv-trace"><h4 className="dv-sub">At the failing bar</h4><KV rows={prev.locals} /></div> : null}
                {prev?.problem?.traceback?.length ? <div className="dv-trace">{prev.problem.traceback.map((f, i) => <button key={i} className="dv-item" onClick={() => goto(f.file, f.line, f.column)}>{f.function}<span>{f.file}:{f.line}</span></button>)}</div> : null}
              </> : <p className="dv-empty">No problems</p>) : null}
              {tab === "output" ? (
                <>
                  <div className="dv-search dv-logbar">
                    <input className="input" placeholder="Filter" aria-label="Filter output" value={logQ} onChange={(e) => setLogQ(e.target.value)} />{toggles}
                    <div className="seg" role="group" aria-label="Level">{["all", "info", "warning", "error"].map((l) => <button key={l} type="button" aria-pressed={logLevel === l} onClick={() => setLogLevel(l)}>{l}</button>)}</div>
                    {(() => { const syms = [...new Set((srcLogs ?? []).map((l) => l.symbol).filter(Boolean))] as string[]; return syms.length > 1 ? <select className="input" aria-label="Symbol" style={{ width: "auto" }} value={logSym} onChange={(e) => setLogSym(e.target.value)}><option value="">All symbols</option>{syms.map((x) => <option key={x}>{x}</option>)}</select> : null; })()}
                    <DatePick sm label="From date" empty="Any date" value={logFrom} onChange={setLogFrom} />
                    <button className="btn sm ghost" disabled={!logs.length} onClick={() => { const csv = toCsv([["level", "date", "symbol", "line", "message"], ...logs.map((l) => [l.level, l.date, l.symbol, l.line, l.text])]); const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([csv], { type: "text/csv" })); a.download = "output.csv"; a.click(); URL.revokeObjectURL(a.href); }}>CSV</button>
                    <select className="input" aria-label="Output source" style={{ width: "auto" }} value={outSrc} onChange={(e) => setOutSrc(Number(e.target.value))}><option value={0}>Preview</option>{pinnedOut.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}</select>
                    <button className="icon-btn" aria-label="Pin output" title="Keep this preview's output in its own tab" disabled={!prev?.logs?.length || !!outSrc} onClick={() => { const id = Date.now(); setPinnedOut((x) => [...x.slice(-9), { id, label: `Pinned ${new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`, logs: prev!.logs! }]); setOutSrc(id); }}><Pin size={13} /></button>
                    {outSrc ? <button className="icon-btn" aria-label="Unpin output" title="Remove this pinned output" onClick={() => { setPinnedOut((x) => x.filter((p) => p.id !== outSrc)); setOutSrc(0); }}><X size={13} /></button> : null}
                    <button className="icon-btn" aria-label="Soft wrap" title="Soft wrap" aria-pressed={logWrap} onClick={() => setLogWrap((w) => !w)}><WrapText size={13} /></button>
                    <button className="icon-btn" aria-label="Scroll to end" title="Scroll to end" onClick={(e) => { const b = e.currentTarget.closest(".dv-pbody"); b?.scrollTo({ top: b.scrollHeight }); }}><ArrowDownToLine size={13} /></button>
                    <button className="icon-btn" aria-label="Clear output" title="Clear until the next preview" disabled={!srcLogs?.length} onClick={() => setLogCleared(srcLogs ?? null)}><Eraser size={13} /></button>
                    <span className="dv-count">{logs.length.toLocaleString()} of {(srcLogs?.length ?? 0).toLocaleString()}</span>
                  </div>
                  {logs.length ? (() => {
                    // Virtual list: only the rows in view (plus a margin) are in the page, so 5,000 lines scroll smoothly (B-79).
                    // Soft wrap gives rows their own height, so it renders the last 2,000 lines without the virtual list.
                    if (logWrap) return <div className="dv-logs-wrap">{logs.slice(-2000).map((l, i) => (
                      <button key={i} className="dv-log" data-level={l.level} onClick={() => { goto("main.py", l.line); }}><time>{l.date}</time><span>{l.symbol ?? ""}</span>
                        <code>{l.text}{l.fields ? <em>{Object.entries(l.fields).map(([k, v]) => ` ${k}=${show(v)}`).join("")}</em> : null}</code><i>:{l.line}</i></button>))}</div>;
                    const ROW = 24, first = Math.max(0, Math.floor(logTop / ROW) - 20), rows = logs.slice(first, first + 80);
                    return <div className="dv-logs" style={{ height: logs.length * ROW }}>
                      {rows.map((l, i) => (
                        <button key={first + i} className="dv-log" data-level={l.level} style={{ top: (first + i) * ROW }} onClick={() => { goto("main.py", l.line); }}><time>{l.date}</time><span>{l.symbol ?? ""}</span>
                          <code>{l.text}{l.fields ? <em>{Object.entries(l.fields).map(([k, v]) => ` ${k}=${show(v)}`).join("")}</em> : null}</code><i>:{l.line}</i></button>
                      ))}</div>;
                  })() : <p className="dv-empty">{srcLogs?.length ? "Nothing matches" : "No output"}</p>}
                </>
              ) : null}
              {tab === "plots" ? (
                <div className="dv-plotlist">
                  {plots.length ? <div className="dv-chips">{plots.map(([n], i) => <button key={n} className="pill" aria-pressed={plotsOn[n] !== false} onClick={() => setPlotsOn((o) => ({ ...o, [n]: o[n] === false }))}><i style={{ background: SERIES[i % SERIES.length] }} />{n}</button>)}{before ? <button className="pill" aria-pressed={showBefore} onClick={() => setShowBefore(!showBefore)}>Previous run</button> : null}</div> : null}
                  {mainPlots.length && priceRows.length ? <div className="dv-plot"><b>Price, {symbol}</b><TimeSeries data={priceRows} height={200} legend={false}
                    series={[{ key: "close", label: symbol, color: "var(--text-3)" }, ...mainPlots.filter(([n]) => plotsOn[n] !== false).map(([n]) => ({ key: n, label: n, color: SERIES[plots.findIndex(([x]) => x === n) % SERIES.length] }))]}
                    markers={(prev?.marks ?? []).filter((m) => m.symbol === symbol).map((m) => ({ date: m.date, label: m.label, color: "var(--accent)" }))} /></div> : null}
                  {plots.filter(([n]) => prev?.plot_charts?.[n] !== "main" && plotsOn[n] !== false).map(([name, pts]) => (
                    <div key={name} className="dv-plot"><b>{name}</b>{(() => {
                      const old = showBefore ? new Map((before?.[name] ?? []).map((p) => [p.date, p.value])) : null;
                      const color = SERIES[plots.findIndex(([x]) => x === name) % SERIES.length];
                      return <TimeSeries data={pts.filter((p) => p.value !== null).map((p) => ({ date: p.date, v: p.value, ...(old ? { b: old.get(p.date) ?? null } : {}) }))} series={[{ key: "v", label: name, color }, ...(old?.size ? [{ key: "b", label: `${name} (previous)`, color: "var(--text-4)" }] : [])]} height={140} legend={!!old?.size} />;
                    })()}</div>
                  ))}
                  {Object.entries(prev?.tables ?? {}).map(([name, rows]) => <div key={name} className="dv-plot"><b>{name}</b><DataTable rows={rows.map((r) => ({ date: r.date, symbol: r.symbol, ...r.cells }))} opts={{ viewKey: `studio:dev:table:${name}` }} /></div>)}
                  {!plots.length && !Object.keys(prev?.tables ?? {}).length ? <p className="dv-empty">No plots</p> : null}
                </div>
              ) : null}
              {tab === "tester" ? <ResultsPane previewing={previewing} quick={quick ?? null} prev={prev} symbol={dbg?.symbol ?? symbol} saved={version ? runs[version] : undefined} version={version} canRun={canRun && !starting} starting={starting} stale={!!stale} pick={from} onPick={setFrom} profile={profile} onProfile={setProfile} onPreview={onPreview} onRun={() => runCode()} inputs={Object.keys(inputs).length ? inputList : null} /> : null}
              {tab === "tearsheet" ? <DevTearsheet quick={quick ?? null} strategy={strategyId ?? "new"} /> : null}
              {tab === "robust" ? <DevRobust quick={quick ?? null} /> : null}
              {tab === "orders" ? <DataTable rows={runOrders} opts={{ viewKey: "studio:dev:orders" }} /> : null}
              {tab === "page" ? <YourPage quick={quick ?? null} files={files} canEdit={!readOnly} onRun={() => runCode()} onStart={createFile}
                onOpen={(sym, date) => debug({ symbol: sym, date })} /> : null}
              {tab === "runs" ? <DevRuns runs={runLog} onPin={pinRun} onRename={renameRun} /> : null}
              {tab === "trades" ? <>
                {runTrades && prev ? <div className="dv-srcbar"><span className="ch-seg" role="group" aria-label="Trades from">{(["run", "preview"] as const).map((k) => <button key={k} type="button" aria-pressed={(from ?? "run") === k} onClick={() => setFrom(k)}>{k === "preview" ? "Preview" : quick?.level === "full" ? "Full run" : "Quick run"}</button>)}</span></div> : null}
                {tradeRows.length ? <DataTable rows={tradeRows} opts={{ viewKey: "studio:dev:trades", rowActions: (r: Record<string, unknown>) => {
                  const d = String(r.entry_date ?? "").slice(0, 10), o = d ? prev?.order_lines?.find((x) => x.dates.some((y) => y.slice(0, 10) === d)) : undefined;
                  return o ? <button className="icon-btn" title={`Go to ${o.file}:${o.line}`} aria-label="Go to the line that placed this order" onClick={() => goto(o.file, o.line)}><FileCode2 size={12} /></button> : null;
                } }} /> : <Empty text="No closed trades" />}
              </> : null}
              {tab === "cells" ? <label className="dv-strict"><input type="checkbox" checked={autoCells} onChange={(e) => setAutoCells(e.target.checked)} />Auto-run on edit</label> : null}
              {tab === "cells" ? (cellOut === "running" ? <p className="dv-empty">Running…</p> : !cellOut ? <p className="dv-empty">Ctrl+Enter runs the cell at the cursor</p> : (
                <div className="dv-cells">{cellOut.rows.map((r, i) => (
                  <section key={i}>
                    <h4><button className="dv-item" onClick={() => r.line && goto(cellOut.file, r.line)}>{r.index === null ? "Cells" : `Cell ${r.index + 1}${cellOut.titles[r.index] ? `, ${cellOut.titles[r.index]}` : ""}`}</button><i>{r.seconds.toFixed(3)} s</i></h4>
                    {r.stdout ? <pre>{r.stdout}</pre> : null}
                    <CellPlots plots={r.plots} />
                    {r.error ? <p className="bd-find error"><b>{r.error_line ? <button className="dv-item" onClick={() => goto(cellOut.file, r.error_line!)}>line {r.error_line}</button> : "Error"}</b>{r.error}</p> : null}
                    {r.value !== null && r.value !== undefined ? (tableOf(r.value) ? <VarGrid t={tableOf(r.value)!} open /> : typeof r.value === "object" ? <KV rows={r.value as Record<string, unknown>} /> : <pre>{show(r.value)}</pre>) : null}
                  </section>
                ))}</div>
              )) : null}
              {/* Kept mounted while the panel is open so --on-save tasks run from any tab. */}
              {inSide === moved.includes("console") ? <div hidden={tab !== "console"} className={termSplit ? "dv-term-split" : "dv-term-host"}>
                <Terminal host={{ ...termHost, split: { on: termSplit, toggle: () => setTermSplit((x) => !x) } }} />
                {termSplit ? <Terminal host={{ ...termHost, storeKey: `${termHost.storeKey}:2`, saved: 0 }} /> : null}
              </div> : null}
              {tab === "debug" ? <DebugPane spec={spec} dbg={dbg} date={dbgDate} onDate={setDbgDate} debug={debug} onStepLine={(how) => stepLine(undefined, how)} bps={bps} at={{ file: active, line: cursor.line }} opt={bpOpt} onOpt={setBpOpt} goto={goto} onTrades={() => setTab("trades")} /> : null}
            </>
  );
  const railPanel = (
      <Panel id="rail" minSize={0} maxSize={sideTab ? "520px" : "210px"}>
        <nav className="dv-rail" inert={!railOpen} aria-hidden={!railOpen} aria-label={sideTab ? TABS.find(([k]) => k === sideTab)?.[1] : RAILS.find((r) => r[0] === rail)?.[2]}
          onDragOver={(e) => { if (e.dataTransfer.types.includes("text/x-studio-view")) e.preventDefault(); }} onDrop={(e) => { const t = e.dataTransfer.getData("text/x-studio-view") as Tab; if (t) { e.preventDefault(); toSide(t); } }}>
          {sideTab ? <>
            <h4><span className="dv-rail-tabs" role="tablist">{moved.map((k) => <button key={k} role="tab" aria-selected={sideTab === k} draggable onDragStart={(e) => e.dataTransfer.setData("text/x-studio-view", k)} onClick={() => setSideTab(k)}>{TABS.find(([x]) => x === k)?.[1] ?? k}</button>)}</span>
              <button className="icon-btn" aria-label="Move to panel" title="Move back to the bottom panel" onClick={() => toPanel(sideTab)}><Minimize2 size={12} /></button>
              <button className="icon-btn" aria-label="Close side bar" onClick={() => setRailOpen(false)}><X size={13} /></button></h4>
            <div className="dv-side-view"><PaneBoundary name="Side panel">{panelBody(sideTab, true)}</PaneBoundary></div>
          </> : <>
          <h4>{RAILS.find((r) => r[0] === (rail === "outline" ? "files" : rail))?.[2]}<button className="icon-btn" aria-label="Close side bar" title="Close side bar (⌘B)" onClick={() => setRailOpen(false)}><X size={13} /></button></h4>
          {rail === "files" || rail === "outline" ? (
            <div className="dv-list dv-explorer">
              <details open><summary>Files</summary>
              {Object.keys(files).filter((f) => !(f in scratch)).map((f) => (
                <div key={f} className="dv-file dv-source-file" data-on={f === active || undefined}>
                  <button className="dv-item" onClick={() => peek(f)} onDoubleClick={() => { goto(f, 1); keep(f); }}><FileCode2 size={13} />{f}</button>
                  <span className="dv-file-actions"><button className="icon-btn" title="Duplicate" aria-label={`Duplicate ${f}`} onClick={() => dupFile(f)}><FilePlus2 size={12} /></button>
                  {f !== "main.py" ? <><button className="icon-btn" title="Rename" aria-label={`Rename ${f}`} onClick={() => renameFile(f)}><Pencil size={12} /></button><button className="icon-btn" title="Delete" aria-label={`Delete ${f}`} onClick={() => dropFile(f)}><Trash2 size={12} /></button></> : null}</span>
                </div>
              ))}
              <button className="btn sm ghost" onClick={addFile}><FilePlus2 size={13} />New file</button>
              </details>
              <details open><summary>Scratch</summary>
              {Object.keys(scratch).map((f) => (
                <div key={f} className="dv-file dv-source-file" data-on={f === active || undefined}>
                  <button className="dv-item" onClick={() => peek(f)}><FileCode2 size={13} />{f}</button>
                  <span className="dv-file-actions"><button className="icon-btn" title="Delete" aria-label={`Delete ${f}`} onClick={() => dropScratch(f)}><Trash2 size={12} /></button></span>
                </div>
              ))}
              <button className="btn sm ghost" onClick={addScratch}><FilePlus2 size={13} />New scratch file</button>
              </details>
              {Object.keys(inputs).length ? <details open><summary>Inputs<span>{Object.keys(inputs).length}</span></summary>
                {inputList}
              </details> : null}
              {/* VS Code's Explorer stacks Outline under the files, so the side bar has no dead space and no second tab. */}
              {outline.length ? <details open><summary>Outline</summary>{outlineRows(outline)}</details> : null}
              {todos.length ? <details open><summary>TODO<span>{todos.length}</span></summary>{todos.map((t) => <button key={`${t.file}:${t.line}`} className="dv-item" onClick={() => goto(t.file, t.line)}>{t.text}<span>{t.file}:{t.line}</span></button>)}</details> : null}
            </div>
          ) : rail === "search" ? (
            <div className="dv-list">
              <div className="dv-search"><input className="input" autoFocus placeholder="Search" aria-label="Search project" value={q} onChange={(e) => setQ(e.target.value)} />{toggles}</div>
              <div className="dv-search"><input className="input" placeholder="Replace" aria-label="Replace with" value={rep} onChange={(e) => setRep(e.target.value)} /><button className="btn sm" disabled={!hits.length} onClick={replaceAll}>All</button></div>
              {q && !re ? <p className="dv-empty">Invalid pattern</p> : null}
              {re ? <p className="dv-count">{hits.length} line{hits.length === 1 ? "" : "s"} in {new Set(hits.map((h) => h.file)).size} file{new Set(hits.map((h) => h.file)).size === 1 ? "" : "s"}</p> : null}
              {hits.slice(0, 400).map((h, i) => {
                re!.lastIndex = 0;
                const after = rep && re ? h.text.replace(re, rep) : null;
                return <button key={i} className="dv-hit" onClick={() => goto(h.file, h.line)}><i>{h.file}:{h.line}</i><code>{h.text.trim()}</code>{after !== null && after !== h.text ? <code className="dv-after">{after.trim()}</code> : null}</button>;
              })}
            </div>
          ) : rail === "versions" ? (
            <div className="dv-list">
              {timeline.length ? [...timeline].reverse().map((v) => (
                <div key={v.version} className="dv-ver" data-on={diff?.version === v.version || undefined}>
                  <button className="dv-tpl" onClick={(e) => (e.shiftKey && diff && diff.version !== v.version ? openDiff(diff.version, v.version) : diff?.version === v.version ? setDiff(null) : openDiff(v.version))} title="Shift-click another version to compare it with the open one">
                    <b>v{v.version}{v.name ? ` ${v.name}` : ""}{v.locked ? <Lock size={11} style={{ marginLeft: 5 }} aria-label="Locked" /> : null} <span className="dv-muted">{new Date(v.created * 1000).toLocaleDateString()}, {v.actor}</span></b>
                    {v.tags.length ? <span className="dv-tags">{v.tags.map((t) => <i key={t}>{t}</i>)}</span> : null}
                    <span>{v.total_return != null ? `${pct(v.total_return)}, Sharpe ${v.sharpe?.toFixed(2) ?? "–"}` : "not run"}</span>
                    {v.spark?.length > 1 ? <Spark values={v.spark} /> : null}
                    <WhyKept note={chosen[v.version]} />
                  </button>
                  <div className="dv-vact">
                    <button className="icon-btn" title="Name and tags" aria-label={`Name v${v.version}`} onClick={() => labelVersion(v)}><Tag size={12} /></button>
                    <button className="icon-btn" title={v.locked ? "Unlock" : "Lock (live)"} aria-label={v.locked ? "Unlock" : "Lock"} onClick={() => lockVersion(v.locked ? null : v.version)}>{v.locked ? <Unlock size={12} /> : <Lock size={12} />}</button>
                    <button className="icon-btn" title="Restore as latest" aria-label={`Restore v${v.version}`} onClick={() => versionAct(`/versions/${v.version}/restore`, undefined, `Restored v${v.version}`)}><RotateCcw size={12} /></button>
                    <button className="icon-btn" title="Branch" aria-label={`Branch v${v.version}`} onClick={() => strategyId && void studio<{ id: string }>("POST", `/strategies/${strategyId}/versions/${v.version}/branch`).then((b) => window.location.assign(`/studio/build/${b.id}?ui=dev`), (e: Error) => toast.error(e.message))}><GitBranch size={12} /></button>
                  </div>
                </div>
              )) : versions.length ? null : <p className="dv-empty">Save to start versions</p>}
              {snaps.length ? <><h4 className="dv-sub">Local history, 7 days</h4>
                {snaps.slice(0, 60).map((sn) => <button key={sn.at} className="dv-item" title="Restore these files into the draft" onClick={() => { replaceFiles(sn.files); undoable("Snapshot restored into the draft"); }}>
                  {new Date(sn.at * 1000).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}<span>{Object.keys(sn.files).length} file{Object.keys(sn.files).length === 1 ? "" : "s"}</span></button>)}</> : null}
              <div className="shelf-head"><h4 className="dv-sub">Shelf</h4><button className="btn sm ghost" disabled={!timeline.length} onClick={shelveChanges}>Shelve changes</button></div>
              {shelf.map((s) => <div key={s.at} className="dv-file shelf-row"><span className="dv-item" title={`${s.name}, ${new Date(s.at).toLocaleString()}`}>{s.name}<span>{Object.keys(s.files).length} files</span></span>
                <button className="btn sm ghost" onClick={() => unshelve(s)}>Unshelve</button>
                <button className="icon-btn" aria-label={`Delete shelf ${s.name}`} onClick={() => dropShelf(s)}><Trash2 size={12} /></button></div>)}
            </div>
          ) : rail === "tests" ? (
            <div className="dv-list">
              {testFiles.length ? <span className="dv-dbar">
                <button className="btn sm" disabled={testing} onClick={() => runTests()}><Play size={12} />{testing ? "Running…" : "Run all"}</button>
                <button className="btn sm ghost" disabled={testing || !tests.some((t) => t.status !== "passed")} onClick={() => runTests(tests.filter((t) => t.status !== "passed"))}><RotateCcw size={12} />Failed</button>
                {tests.length ? <span className="dv-count">{tests.filter((t) => t.status === "passed").length}/{tests.length}</span> : null}
              </span> : <button className="btn sm ghost" onClick={() => { const n = "test_main.py" in files ? `test_${Date.now().toString(36)}.py` : "test_main.py"; edit({ files: { ...(spec.files ?? {}), [n]: TEST_FILE } }); goto(n, 4); }}><FilePlus2 size={13} />New test file</button>}
              {testFiles.map((f) => (
                <div key={f} className="dv-tests">
                  <div className="dv-file"><button className="dv-item" onClick={() => goto(f, 1)}><FileCode2 size={12} />{f}</button><button className="icon-btn" aria-label={`Run ${f}`} disabled={testing} onClick={() => runTestFile(f)}><Play size={11} /></button></div>
                  {tests.filter((t) => t.file === f).map((t) => (
                    <div key={t.name} className="dv-file">
                      <button className="dv-item" data-st={t.status} title={t.message ?? `${t.seconds.toFixed(3)} s`} onClick={() => goto(f, t.error_line ?? t.line)}>
                        <i aria-label={t.status} />{t.name}{t.message ? <span>{t.message}</span> : null}</button>
                      <button className="icon-btn" aria-label={`Run ${t.name}`} disabled={testing} onClick={() => runTests([t])}><Play size={11} /></button>
                    </div>
                  ))}
                </div>
              ))}
              {testFiles.length ? <label className="dv-strict"><input type="checkbox" checked={watch} onChange={(e) => setWatch(e.target.checked)} />Run as I type</label> : null}
              <Harder payload={{ spec, strategy_id: strategyId, symbols: [symbol] }} code={spec.code} files={spec.files ?? {}} hasTests={testFiles.length > 0} goto={goto} />
              <h4 className="dv-sub">Snapshot</h4>
              {snap ? <div className="dv-tests"><div className="dv-file"><span className="dv-item" data-st={!nowSnap || stale ? undefined : snapSame ? "passed" : "failed"}><i aria-hidden />{!nowSnap || stale ? "Preview is out of date" : snapSame ? "Results unchanged" : `Changed: return ${pct(snap.total_return)} → ${pct(nowSnap.total_return)}, trades ${snap.trades} → ${nowSnap.trades}${snap.orders !== nowSnap.orders ? ", orders differ" : ""}`}</span>
                <button className="icon-btn" aria-label="Clear snapshot" onClick={() => pinSnap(null)}><X size={11} /></button></div></div> : null}
              <button className="btn sm ghost" disabled={!nowSnap} onClick={() => { pinSnap(nowSnap); toast("Results pinned"); }}>{snap ? "Pin these results instead" : "Pin current results"}</button>
              <label className="dv-strict"><input type="checkbox" checked={coverage} onChange={(e) => { onCoverage?.(e.target.checked); onPreview(); }} />Coverage gutter</label>
            </div>
          ) : rail === "docs" ? (
            <div className="dv-list">
              <input className="input" placeholder="Search the API" aria-label="Search the API" value={docQ} onChange={(e) => setDocQ(e.target.value)} />
              {RECIPES.filter(([t]) => !docQ || t.toLowerCase().includes(docQ.toLowerCase())).map(([title, code]) => (
                <details key={title} className="dv-doc"><summary><code>{title}</code><i>recipe</i>
                  <button className="icon-btn" title="Insert at the cursor" aria-label={`Insert ${title}`} onClick={(e) => { e.preventDefault(); insertAt.current?.(code); }}><FilePlus2 size={12} /></button></summary>
                  <pre className="bd-code">{code}</pre></details>
              ))}
              {docs === null ? <p className="dv-empty">Loading…</p> : docRows.slice(0, 300).map((d) => (
                <details key={`${d.scope}.${d.name}`} className="dv-doc"><summary><code>{d.scope === "portfolio_ctx" ? "ctx" : d.scope}.{d.name}</code><i>{d.kind}</i>
                  <button className="icon-btn" title="Insert at the cursor" aria-label={`Insert ${d.name}`} onClick={(e) => { e.preventDefault(); insertAt.current?.(`${d.scope === "portfolio_ctx" ? "ctx" : d.scope === "numpy" ? "np" : d.scope === "pandas" ? "pd" : d.scope}.${d.signature ? d.signature.replace(/\(.*\)/, "($1)") : d.name}`); }}><FilePlus2 size={12} /></button></summary>
                  {d.signature ? <code className="dv-sig">{d.signature}</code> : null}{d.documentation ? <p>{d.documentation}</p> : null}</details>
              ))}
            </div>
          ) : (
            <div className="dv-list">
              {pyStarters.chips}
              {pyStarters.shown.map((t) => <button key={t.name} className="dv-tpl" onClick={() => { edit({ ...(t.spec as Partial<Spec>) }); setOpen(["main.py"]); setActive("main.py"); }}><b>{t.name}</b><span>{t.rule}</span></button>)}
              <button className="btn sm ghost" onClick={() => { setQc(null); qcRef.current?.showModal(); }}><Upload size={13} />QuantConnect algorithm</button>
              <h4 className="dv-sub">My snippets</h4>
              {(() => { const all = [...new Set(snippets.flatMap((sn) => sn.tags ?? []))].sort(); return all.length ? <div className="dv-chips">{all.map((t) => <button key={t} className="pill" aria-pressed={snipTag === t} onClick={() => setSnipTag((x) => (x === t ? null : t))}>{t}</button>)}</div> : null; })()}
              {snippets.filter((sn) => !snipTag || sn.tags?.includes(snipTag)).map((sn) => (
                <div key={sn.id} className="dv-file">
                  <button className="dv-item" title={sn.body} onClick={() => insertAt.current?.(sn.body)}><code>{sn.prefix}</code>{sn.name}</button>
                  <button className="icon-btn" title="Try in Console" aria-label={`Try ${sn.name} in Console`} onClick={() => { setPanelOpen(true); setTab("console"); setTermCmd((c) => ({ cmd: sn.body, n: c.n + 1 })); }}><Play size={12} /></button>
                  <button className="icon-btn" aria-label={`Delete ${sn.name}`} onClick={() => void studio("DELETE", `/snippets/${sn.id}`).then(() => setSnippets((x) => x.filter((y) => y.id !== sn.id)))}><Trash2 size={12} /></button>
                </div>
              ))}
              <button className="btn sm ghost" onClick={saveSnippet}><FilePlus2 size={13} />Save selection as snippet</button>
              <h4 className="dv-sub">Artefacts</h4>
              {artefacts.map((a) => (
                <div key={a.name} className="dv-file">
                  <button className="dv-item" title={`Add lib_${a.name}.py to this strategy`} onClick={() => addArtefact(a)}><code>{a.kind}</code>{a.name}</button>
                  {`lib_${a.name}.py` in files && files[`lib_${a.name}.py`] !== a.code ? <button className="btn sm" title={`lib_${a.name}.py here is not the saved version`} onClick={() => addArtefact(a)}>Update</button> : null}
                  <button className="icon-btn" aria-label={`Delete artefact ${a.name}`} onClick={() => { if (window.confirm(`Delete artefact ${a.name}?`)) setArtefacts((x) => x.filter((y) => y.name !== a.name)); }}><Trash2 size={12} /></button>
                </div>
              ))}
              <button className="btn sm ghost" disabled={active === "main.py"} title={active === "main.py" ? "Open a module file to save it" : undefined} onClick={() => saveArtefact(active)}><FilePlus2 size={13} />Save {active} as artefact</button>
            </div>
          )}
          </>}
        </nav>
      </Panel>
  );
  const editorPanel = (
      <Panel id="editor" minSize="15%" className="dv-edpane" data-drop={dropSide ?? undefined}
        onDragOver={(e) => { if (!e.dataTransfer.types.includes("text/x-studio-file")) return; e.preventDefault(); const r = e.currentTarget.getBoundingClientRect(); setDropSide(e.clientX > r.left + r.width / 2 ? "split" : "main"); }}
        onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropSide(null); }}
        onDrop={(e) => { const f = e.dataTransfer.getData("text/x-studio-file"); setDropSide(null); if (!f || !(f in files)) return; e.preventDefault(); setDiff(null); setView("code"); if (dropSide === "split") setSplit(f); else setActive(f); }}>
        <div ref={tabStrip} className="dv-tabs" role="tablist" aria-label="Open files and reports" onDoubleClick={(e) => { if (e.target === e.currentTarget) setZen((z) => !z); }}>
          {open.map((f) => (
            <div key={f} role="tab" aria-selected={view === "code" && !diff && f === active} className="dv-tab" tabIndex={0} draggable onDragStart={(e) => { e.dataTransfer.setData("text/x-studio-file", f); e.dataTransfer.effectAllowed = "move"; }} onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.currentTarget.click(); } }} data-preview={preview === f || undefined} data-pinned={pinned.includes(f) || undefined}
              onClick={() => { setDiff(null); setView("code"); setActive(f); }} onDoubleClick={() => keep(f)} onAuxClick={(e) => { if (e.button === 1) close(f); }}>
              {pinned.includes(f) ? <Pin size={10} aria-label="Pinned" /> : null}{f}
              {savedFiles && !(f in scratch) && (savedFiles[f] ?? "") !== (files[f] ?? "") ? <i className="dv-dirty" aria-label="Unsaved" /> : null}
              {open.length > 1 && !pinned.includes(f) ? <button className="icon-btn" aria-label={`Close ${f}`} onClick={(e) => { e.stopPropagation(); close(f); }}><X size={11} /></button> : null}
            </div>
          ))}
          {extra.map((v) => <div key={v} role="tab" aria-selected={view === v} className="dv-tab" tabIndex={0} onKeyDown={(e) => { if (e.target === e.currentTarget && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); setView(v); } }} onClick={() => setView(v)}>{VIEW_LABEL[v]}<button className="icon-btn" aria-label={`Close ${v}`} onClick={(e) => { e.stopPropagation(); closeView(v); }}><X size={11} /></button></div>)}
          {diff ? <div role="tab" aria-selected className="dv-tab">{diff.name ?? `v${diff.version}`} ↔ {diff.name ? active : <>{diff.to ? `v${diff.to.version}` : "draft"}, {active}</>}<button className="icon-btn" aria-label="Close diff" onClick={() => setDiff(null)}><X size={11} /></button></div> : null}
          {view === "code" && !diff && crumbs.length ? <nav className="dv-crumbs" aria-label="Breadcrumbs">{crumbs.map((c) => <button key={`${c.name}${c.line}`} onClick={() => goto(active, c.line, c.column)}>{c.name}</button>)}</nav> : null}
        </div>
        <div className="dv-editor">
          {view !== "code" ? (
            <div key={view} className="dv-view-pane" data-kind={view}>
              <div className="dv-pbody">{view === "selection" ? (selOut ? <div className="dv-cells"><section>
                <h4><span>{selOut.range}</span>{selOut.row ? <i>{selOut.row.seconds.toFixed(3)} s</i> : null}</h4>
                <pre className="dv-sel-code">{selOut.code}</pre>
                {!selOut.row ? <p className="dv-empty">Running…</p> : <>
                  {selOut.row.stdout ? <pre>{selOut.row.stdout}</pre> : null}
                  <CellPlots plots={selOut.row.plots} />
                  {selOut.row.error ? <p className="bd-find error"><b>Error</b>{selOut.row.error}</p> : null}
                  {selOut.row.value !== null && selOut.row.value !== undefined ? (tableOf(selOut.row.value) ? <VarGrid t={tableOf(selOut.row.value)!} open /> : typeof selOut.row.value === "object" ? <KV rows={selOut.row.value as Record<string, unknown>} /> : <pre>{show(selOut.row.value)}</pre>) : null}
                </>}</section></div> : <p className="dv-empty">Select code and press Shift+Alt+R</p>) : null}</div>
            </div>
          ) : null}
          <div className="dv-code" hidden={view !== "code"}>
          <Group orientation={splitDown ? "vertical" : "horizontal"} id="dv-editor-split" groupRef={editorSplitRef}
            defaultLayout={split && !diff ? { primary: ws.cur.layout.size.split ?? 50, secondary: 100 - (ws.cur.layout.size.split ?? 50) } : { primary: 100, secondary: 0 }}
            onLayoutChanged={(sizes, { isUserInteraction }) => {
              if (isUserInteraction && split && !diff) ws.patch((current) => ({ ...current, size: { ...current.size, split: sizes.primary } }));
            }}>
          <Panel id="primary" minSize="20%" className="dv-primary-editor">
          {!spec.code.trim() && active === "main.py" && !diff ? (
            ["entry_long", "exit_long", "entry_short", "exit_short", "score"].some((r) => String(spec[r] ?? "").trim()) ? <div className="dv-blank">
              <b>This strategy runs on its rules</b>
              <div><button className="btn primary" onClick={() => void studio<{ code: string }>("POST", "/to-python", { spec }).then((r) => edit({ code: r.code }), (e: Error) => toast.error(e.message))}>Convert rules to Python</button>
                <button className="btn" onClick={() => revealRail("templates")}>Start from a starter</button></div>
            </div> : <div className="dv-first"><Starters list={[EMPTY_CODE, ...(pyTemplates.data ?? [])]} mine={[]} onPick={(t) => edit({ ...(t.spec as Partial<Spec>) })} onDelete={() => undefined} /></div>
          ) : null}
          {diff ? (
            <DiffEditor language="python" original={diff.files[active] ?? ""} modified={diff.to ? diff.to.files[active] ?? "" : source} theme="studio" height="100%"
              options={{ readOnly: true, renderSideBySide: true, minimap: { enabled: false }, fontSize: 13, lineHeight: 20, scrollBeyondLastLine: false, automaticLayout: true, fontFamily: "'JetBrains Mono', var(--font-mono), ui-monospace, monospace" }} />
          ) : (
            <CodeEditor path={active} value={source} onChange={(t) => setFile(active, t)} problems={problems} onSave={saveAndRun} onRun={runCode} reveal={reveal} onCursor={(line, column) => setCursor({ line, column })}
              font={font} when={{ debugPaused: !!dbg, panelOpen, cellsFile: hasCells, testFile: /(^|\/)test_[^/]*\.py$/.test(active) }} actions={actions} breakpoints={bps[active] ?? []} bookmarks={[...(bms[active] ?? []), ...Object.values(nbm).filter((b) => b.file === active).map((b) => b.line)]} logpoints={logpoints.filter((p) => p.file === active)} coverage={coverage ? prev?.coverage?.[active] ?? null : null} ran={(prev?.order_lines ?? []).filter((o) => o.file === active)} inline={inlineValues} onGutter={toggleBp} onComment={openThread} commentLines={cmts.filter((c) => c.file === active && !c.date && !c.resolved).map((c) => c.line)} readOnly={readOnly} snippets={snippets}
              onSelection={(t) => { selection.current = t; }} insertRef={insertAt}
              project={{ file: active, files, params: Object.keys(spec.params), symbols: [symbol], goto, replace: replaceFiles, paramSpecs: spec.params, problems,
                refactor, addParam: (name, value) => edit({ params: { ...spec.params, [name]: { value, min: +(value / 2).toPrecision(3), max: +(value * 2).toPrecision(3), step: Math.max(1, Math.round(value / 10)) } } }),
                lens: (command, args) => { if (command === "cell") runCell(Number(args.line), args.only !== false, args.below === true); else if (command === "debug") debug({ date: String(args.date ?? "") }); else if (command === "inspect_condition") { setTab("output"); toast(`${String(args.expression)} on ${String(args.symbol)}`); } else if (command === "run_symbol") { openTab("preview"); onPreview(); } else runCode("full"); } }} />
          )}
          </Panel>
          <Separator className={`dv-gutter ${splitDown ? "dv-gutter-vertical" : ""}`} disabled={!split || Boolean(diff)} />
          <Panel id="secondary" minSize={split && !diff ? "20%" : 0}>
            {split && !diff ? <div className="dv-split">
              <div className="dv-splithead"><select className="input" aria-label="File in the second group" value={split} onChange={(e) => setSplit(e.target.value)}>{Object.keys(files).map((f) => <option key={f}>{f}</option>)}</select>
                <button className="btn sm ghost" aria-pressed={splitDown} onClick={() => setSplitDown(!splitDown)}>{splitDown ? "Split right" : "Split down"}</button>
                <button className="icon-btn" aria-label="Close split" onClick={() => setSplit(null)}><X size={12} /></button></div>
              <CodeEditor path={`split/${split}`} value={files[split] ?? ""} onChange={(t) => setFile(split, t)} problems={[]} onSave={onSave} onRun={runCode} readOnly={readOnly}
                project={{ file: split, files, params: Object.keys(spec.params), symbols: [symbol], goto, replace: replaceFiles }} />
            </div> : null}
          </Panel>
          </Group>
          </div>
        </div>
        {thread ? (
          <div className="dv-thread" role="dialog" aria-label={thread.date ? `Comments on ${thread.symbol ?? ""} bar ${thread.date}` : `Comments on ${thread.file}:${thread.line}`}>
            <header><b>{thread.date ? `${thread.symbol ? thread.symbol + ", " : ""}${thread.date}` : `${thread.file}:${thread.line}`}</b>
              {(() => { const head = cmts.find((c) => inThread(c, thread)); return head ? <button className="btn sm ghost" onClick={() => resolveThread(head.thread_id, !head.resolved)}>{head.resolved ? "Reopen" : "Resolve"}</button> : null; })()}
              <button className="icon-btn" aria-label="Close thread" onClick={() => setThread(null)}><X size={12} /></button></header>
            {cmts.filter((c) => inThread(c, thread)).map((c) => (
              <p key={c.id}><i>{c.author}</i>{c.text}<button className="icon-btn" aria-label="Delete comment" onClick={() => dropCmt(c.id)}><Trash2 size={12} /></button></p>
            ))}
            <form onSubmit={(e) => { e.preventDefault(); postCmt(); }}><input className="input" autoFocus aria-label="Reply" placeholder="Comment" value={cmtText} onChange={(e) => setCmtText(e.target.value)} /><button className="btn sm primary" disabled={!cmtText.trim()}>Post</button></form>
          </div>
        ) : null}
      </Panel>
  );
  const testerPanel = (
      <Panel id="tester" minSize={0}>
          <div className="dv-panel" inert={!panelOpen} aria-hidden={!panelOpen}>
            <div className="dv-phead">
              <div className="dv-ptabs" ref={ptabs} role="tablist" aria-label="Bottom panel" onDragOver={(e) => { if (e.dataTransfer.types.includes("text/x-studio-view")) e.preventDefault(); }} onDrop={(e) => { const t = e.dataTransfer.getData("text/x-studio-view") as Tab; if (t) { e.preventDefault(); toPanel(t); } }}>
              {shownTabs.map(([k, l, n], i) => <button key={k} data-tab={k} hidden={i >= fit} role="tab" aria-selected={tab === k} draggable onDragStart={(e) => e.dataTransfer.setData("text/x-studio-view", k)} onClick={() => setTab(k)}>{l}{n ? <span className="num">{n}</span> : null}</button>)}
              </div>
              {fit < shownTabs.length ? <select className="input sm dv-pmore" aria-label="More panel tabs" value={shownTabs.slice(fit).some(([k]) => k === tab) ? tab : ""} onChange={(e) => e.target.value && setTab(e.target.value as Tab)}>
                <option value="">More</option>{shownTabs.slice(fit).map(([k, l, n]) => <option key={k} value={k}>{l}{n ? ` (${n})` : ""}</option>)}
              </select> : null}
              <button className="icon-btn" aria-label={panelMax ? "Restore panel" : "Maximise panel"} title={panelMax ? "Restore panel" : "Maximise panel"} onClick={() => setPanelMax((m) => !m)}>{panelMax ? <Minimize2 size={14} /> : <Maximize2 size={14} />}</button>
              <button className="icon-btn" aria-label="Hide panel" title="Hide panel ⌘J" onClick={() => setPanelOpen(false)}><X size={13} /></button>
            </div>
            <div className="dv-pbody" onScroll={(e) => { if (tab === "output") setLogTop(e.currentTarget.scrollTop); }}>
              <PaneBoundary name="Panel">{panelBody(movedTab(tab) ? shownTabs[0]?.[0] ?? "tester" : tab, false)}</PaneBoundary>
            </div>
          </div>
      </Panel>
  );
  const chartPane = (
      <aside className="dv-side" inert={!chartOpen}>
        {chartSeen.current ? <div className="dv-chartpane" hidden={!chartOpen}><PaneBoundary name="Chart"><DevChart onSymbol={dbg ? undefined : onSymbol} onMark={markToCode} onNote={openBarThread} notes={[...new Set(cmts.filter((c) => c.date && !c.resolved && (!c.symbol || c.symbol === (dbg?.symbol ?? symbol).toUpperCase())).map((c) => c.date!))]} symbol={dbg?.symbol ?? symbol} drawKey={strategyId ?? "new"} prev={prev} pausedAt={dbg?.date ?? null} orders={dbg?.orders} playing={playing} speed={speed} onPlay={setPlaying} onSpeed={setSpeed} onGo={replayGo} max={maxChart} onMax={() => setMaxChart((x) => !x)} onAddIndicator={addIndicator} onExit={() => { setPlaying(false); setDbg(null); }} /></PaneBoundary></div> : null}
      </aside>
  );
  const rightPanel = (
      <Panel id="right" minSize={0}>{under ? (
        <Group className="dv-main" orientation="vertical" id="dv-vr" key="under" groupRef={vRef} defaultLayout={vKeys(targets(layout).v)} onLayoutChanged={onV}>
          <Panel id="chart" minSize={0}>{chartPane}</Panel>
          <Separator className="dv-gutter" disabled={!panelOpen || !chartOpen} />
          {testerPanel}
        </Group>
      ) : chartPane}</Panel>
  );
  const centerPanel = (
      <Panel id="center" minSize={chartFirst ? "30%" : "430px"}>
      <Group className="dv-main" orientation={pside ? "horizontal" : "vertical"} id={full || under ? "dv-v1" : `dv-v${pside ?? ""}`} key={full || under ? "one" : pside ?? "split"} groupRef={full || under ? undefined : vRef} defaultLayout={full || under ? { editor: 100 } : targets(layout).v} onLayoutChanged={full || under ? undefined : onV}>
      {pside === "left" ? <>{testerPanel}<Separator className="dv-gutter" disabled={!panelOpen} /></> : null}
      {editorPanel}
      {full || under || pside === "left" ? null : <><Separator className="dv-gutter" disabled={!panelOpen} />{testerPanel}</>}
      </Group>
      </Panel>
  );
  const hGroup = (
      <Group orientation="horizontal" id={chartLeft ? "dv-hl" : "dv-h"} key={chartLeft ? "left" : "right"} groupRef={hRef} defaultLayout={targets(layout).h} onLayoutChanged={onH}>
      {railPanel}
      <Separator className="dv-gutter" disabled={!railOpen} />
      {chartLeft ? <>{rightPanel}<Separator className="dv-gutter" disabled={!rightOpen} />{centerPanel}</> : <>{centerPanel}<Separator className="dv-gutter" disabled={!rightOpen} />{rightPanel}</>}
      </Group>
  );

  return (
    <div className="dv" data-activity={iconsOpen} data-zen={zen || undefined} data-max={maxChart && chartOpen ? "chart" : panelMax && panelOpen ? "panel" : undefined}>
      <HeadBar>{bar}</HeadBar>
      <nav className="dv-icons" aria-label="Activity bar" hidden={!iconsOpen || zen}>
        {/* Four entry points; Outline sits beside Files in the side bar header, Starters opens from ⌘⇧S and the empty editor. */}
        {RAILS.filter(([k]) => k !== "outline" && k !== "templates").map(([k, icon, l]) => {
          const on = railOpen && (rail === k || (k === "files" && rail === "outline"));
          return <button key={k} className="icon-btn" title={l} aria-label={l} aria-pressed={on} onClick={() => { if (on) setRailOpen(false); else revealRail(k); }}>{icon}</button>;
        })}
        <span className="dv-icons-gap" />
        {/* Bottom group opens the bottom panel (JetBrains: lower stripe icons open horizontal tool windows). */}
        {([["tester", <Gauge key="g" size={18} />, "Results"], ["problems", <CircleAlert key="p" size={18} />, "Problems"], ["debug", <Bug key="d" size={18} />, "Debug"], ["console", <SquareTerminal key="c" size={18} />, "Console"]] as const).map(([k, icon, l]) => {
          const side = moved.includes(k), on = side ? railOpen && sideTab === k : panelOpen && (k === "tester" ? RESULTS.includes(tab) : tab === k);
          return <button key={k} className="icon-btn" title={l} aria-label={l} aria-pressed={on} data-n={k === "problems" && errors ? errors : undefined} onClick={() => { if (side) { if (on) setRailOpen(false); else { setSideTab(k); setRailOpen(true); } } else if (on) setPanelOpen(false); else openTab(k); }}>{icon}</button>;
        })}
        {settings ? <button className="icon-btn" title="Settings (⌘,)" aria-label="Settings" aria-pressed={settingsAt !== null} onClick={() => setSettingsAt("")}><Settings size={18} /></button> : null}
      </nav>
      <div className="dv-body" ref={bodyRef}>
      {full ? (
        <Group orientation="vertical" id="dv-vf" key="full" groupRef={vRef} defaultLayout={vKeys(targets(layout).v)} onLayoutChanged={onV}>
          <Panel id="top" minSize="15%">{hGroup}</Panel>
          <Separator className="dv-gutter" disabled={!panelOpen} />
          {testerPanel}
        </Group>
      ) : hGroup}
      </div>

      <footer className="dv-status">
        <GitLine id={strategyId} version={version} />
        {strategyId ? <Link href={`/studio/agents?strategy=${strategyId}`}>Agents</Link> : null}
        <button className="dv-sbtn" title="Problems" data-bad={errors ? "" : undefined} onClick={() => openTab("problems")}><CircleX size={13} aria-hidden />{errors}<TriangleAlert size={13} aria-hidden />{warnings}<span className="dv-sr">errors and warnings</span></button>
        <span className={`dv-save dv-save-${saved}`}>{{ saved: "Saved", draft: "Draft", saving: "Saving…", conflict: "Conflict: reload", new: "Not saved" }[saved]}</span>
        {prev?.settings_overrides && Object.keys(prev.settings_overrides).length ? <span className="dv-over" title={Object.entries(prev.settings_overrides).map(([k, v]) => `${k} = ${String(v)}`).join("\n")}>Code sets {Object.keys(prev.settings_overrides).join(", ")}</span> : null}
        <span style={{ flex: 1 }} />
        {quick && ["queued", "running"].includes(quick.status) ? <span className="dv-runchip">{quick.progress?.partial ? `${quick.progress.partial.bars?.toLocaleString() ?? "…"} bars, ${quick.progress.partial.symbols ?? "…"} symbols, ${quick.progress.partial.elapsed_seconds?.toFixed(0) ?? "0"} s` : `${quick.progress?.percent ?? 0}%`}</span> : null}
        <span>Ln {cursor.line}, Col {cursor.column}</span>
        {strategyId ? <span className="dv-paper"><button className="dv-sbtn" aria-expanded={paperOpen} onClick={() => setPaperOpen((o) => !o)} data-on={paperRun ? "" : undefined}>
          {paperRun ? `Paper v${paperRun.version}${paper?.last?.total_return != null ? ` ${(paper.last.total_return * 100).toFixed(1)}%` : ""}` : "Paper off"}</button>
          {paperOpen ? <div className="dv-paper-pop" role="dialog" aria-label="Paper">
            {paper?.freshness.tone === "red" ? <p className="dv-empty">Data is {paper.freshness.age_days} days old; paper waits for fresh data.</p> : null}
            {paperRun ? <>
              <p>v{paperRun.version} on paper since {paperRun.from}{paperRun.backdated ? " (backdated)" : ""}</p>
              <button className="btn sm" onClick={() => { if (window.confirm(`Stop v${paperRun.version} on paper and close its paper positions?`)) paperAct("/paper/stop", { version: paperRun.version }, "Paper stopped"); }}>Stop and flatten</button>
              <DatePick label="Debug a paper day" empty={null} placeholder="Debug a paper day" value="" min={paperRun.from} onChange={(date) => { if (date) { setPaperOpen(false); setPanelOpen(true); setTab("debug"); debug({ date }); } }} />
            </> : <button className="btn sm primary" disabled={!version} onClick={() => paperAct("/freeze", { version }, `v${version} frozen to paper`)}>Freeze v{version ?? ""} to paper</button>}
            <Link className="btn sm ghost" href="/studio/live">Open Live</Link>
          </div> : null}
        </span> : null}
        <span title={[prev?.warmup ? `Warm-up ${prev.warmup.bars} bars${prev.warmup.first_eligible_date ? `, trades from ${prev.warmup.first_eligible_date}` : ""}` : "", lastPreview ? `Preview ran at ${lastPreview}` : "", prev?.usage ? `${prev.usage.seconds} s of ${prev.usage.seconds_limit} s, ${Math.round(prev.usage.memory_mb)} MB of ${(prev.usage.memory_limit_mb / 1024).toFixed(0)} GB` : ""].filter(Boolean).join("\n") || undefined}>{!prev ? "No preview" : prev.status !== "ok" ? "Preview failed" : prev.bars?.length ? `Data to ${prev.bars.at(-1)!.date}` : symbol}</span><NotifyBell />
      </footer>

      {against ? <Against file={active} text={files[active] ?? ""} clip={against.clip} close={() => setAgainst(null)} /> : null}{readsOpen ? <ReadsSheet payload={{ spec, strategy_id: strategyId }} close={() => setReadsOpen(false)} /> : null}
      <dialog ref={qcRef} className="sh-import" aria-label="Open a QuantConnect algorithm" onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
        <b style={{ fontSize: 15 }}>Open a QuantConnect algorithm</b>
        <textarea className="input" id="dv-qc" placeholder={"class MyAlgo(QCAlgorithm):\n    def initialize(self):\n        …"} spellCheck={false} onChange={() => setQc(null)} />
        {qc ? (
          <div className="dv-qc">
            <p><b className="st-up">{qc.converted.length} converted</b> <b className={qc.unconverted.length ? "warning" : "st-up"}>{qc.unconverted.length} not converted</b>{qc.symbols.length ? `, ${qc.symbols.join(", ")}` : ""}</p>
            {qc.unconverted.map((u, i) => <div key={i} className="sh-find"><b className="warning">line {u.line}</b><span><code>{u.source.trim()}</code> {u.reason}</span></div>)}
          </div>
        ) : null}
        <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
          <button className="btn" onClick={() => qcRef.current?.close()}>Cancel</button>
          <button className="btn" onClick={() => { const src = (document.getElementById("dv-qc") as HTMLTextAreaElement).value; if (src.trim()) void studio<QC>("POST", "/build/import-quantconnect", { source: src }).then(setQc, (e: Error) => toast.error(e.message)); }}>Convert</button>
          <button className="btn primary" disabled={!qc?.code} onClick={() => { if (qc) { edit({ code: qc.code }); goto("main.py", 1); qcRef.current?.close(); } }}>Open in main.py</button>
        </div>
      </dialog>
    </div>
  );
}

