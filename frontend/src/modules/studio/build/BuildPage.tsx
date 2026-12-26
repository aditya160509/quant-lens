"use client";

import { Command as CommandIcon, BookmarkPlus, Code2, Download, GitBranch, GitCompare, GitMerge, Link2, MoreHorizontal, Save, Search, Settings2, Upload } from "@/kit/icons";
import { useRouter } from "next/navigation";
import { useDesk } from "@/modules/charts/desk";
import { useCallback, useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";
import toast from "react-hot-toast";
import { defaultsFor } from "@/modules/research/StudyForm";
import { useStudies } from "@/modules/research/store";
import type { FeatureSpec } from "@/modules/research/types";
import { MenuItem, PopMenu, Segmented, type MenuAt } from "@/workspace/ui";
import { copyText, studio, useTemplates, type Compiled } from "../api";
import { STUDIO_BASE } from "../base";
import { Pop } from "../chart/Pop";
import { TrialChip } from "../RunHeader";
import { specDiff } from "./blocks";
import { BranchDialog } from "./Branches";
import { ChartPopout } from "./ChartPopout";
import { Checks, checksFor } from "./Checks";
import type { Problem } from "./CodeEditor";
import { DevIDE } from "./DevIDE";
import type { DevPreview, Logpoint, QuickRun, Saved } from "./devTypes";
import { Finder } from "./Finder";
import { Palette, type Command } from "./Palette";
import { RuleBoard, type Highlight, type Mode, type Reference } from "./RuleBoard";
import { SettingsDialog } from "./Settings";
import { SimpleView } from "./SimpleView";
import { Starters, type Starter } from "./Starters";
import { BLANK, fail, readDefaults, ROLES, type Defaults, type Loaded, type Spec } from "./strategySpec";
import { VersionDiff } from "./VersionDiff";
import { useChosen, WhyKept } from "./WhyKept";
import "../studio.css";

/** Build: write the rule, see it compile as you type, save immutable versions, run. */
const noSub = () => () => undefined;
/** ?popout=chart opens only the chart, fed by the Build window (ChartPopout). */
export default function BuildPage(props: { features: FeatureSpec[]; id?: string }) {
  const popout = useSyncExternalStore(noSub, () => new URLSearchParams(window.location.search).get("popout") === "chart", () => false);
  return popout ? <ChartPopout /> : <BuildEditor {...props} />;
}

function BuildEditor({ features, id }: { features: FeatureSpec[]; id?: string }) {
  // Settings sync: the server copy (saved from any browser) replaces this browser's on load.
  useEffect(() => { void studio<{ value: Partial<Defaults> | null }>("GET", "/build/prefs/settings").then((r) => { if (r.value) try { localStorage.setItem("studio:build:defaults", JSON.stringify(r.value)); } catch { /* blocked */ } }, () => undefined); }, []);
  const router = useRouter();
  const templates = useTemplates();
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const chosen = useChosen(loaded?.id);
  const [spec, setSpec] = useState<Spec>(BLANK);
  const [compiled, setCompiled] = useState<Compiled | null>(null);
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState<"idle" | "saving" | "conflict">("idle");
  const [readOnly, setReadOnly] = useState<null | { kind: "lease"; since: number } | { kind: "share"; token: string }>(null);
  const [more, setMore] = useState<MenuAt | null>(null);
  const session = useRef(typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : String(Math.random()));
  const zipInput = useRef<HTMLInputElement>(null);
  const [mode, setMode] = useState<Mode>(() => (typeof window === "undefined" ? "formula" : readDefaults().mode ?? "blocks"));
  const [dialog, setDialog] = useState<"branches" | "find" | null>(null);
  const [ui, setUiState] = useState<"simple" | "dev">(() => {
    if (typeof window === "undefined") return "simple";
    const q = new URLSearchParams(window.location.search).get("ui");
    if (q === "dev" || q === "simple") return q;
    try { return (localStorage.getItem("studio:build:ui") ?? readDefaults().ui) === "dev" ? "dev" : "simple"; } catch { return "simple"; }
  });
  // ?symbol= opens the preview on a name (Backtest → "on the chart" links here).
  const [symbol, setSymbol] = useState(() => (typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("symbol")?.toUpperCase()) || "SPY");
  const [years, setYears] = useState(5);
  const [auto, setAuto] = useState(() => (typeof window === "undefined" ? true : readDefaults().auto !== false));
  const [previewed, setPreviewed] = useState<string | null>(null);
  const [nudge, setNudge] = useState(0);
  const [recover, setRecover] = useState<{ spec: Spec; at: number } | null>(null);
  const [pausedAt, setPausedAt] = useState<string | null>(null);
  const [quick, setQuick] = useState<QuickRun | null>(null);
  const [logpoints, setLogpoints] = useState<Logpoint[]>([]);
  const [coverage, setCoverage] = useState(false);
  const runPending = useRef(false);
  // Run-status polling stops when the page unmounts.
  const alive = useRef(true), job = useRef<string | null>(null);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const [starting, setStarting] = useState(false);
  const quickRun = async (level: "quick" | "full", settings: Record<string, unknown> = {}) => {
    if (runPending.current) return;
    runPending.current = true;
    setStarting(true);
    try {
      // A full run of an unchanged, saved strategy reuses its version instead of adding one to the trial ledger.
      const sid = level === "full" ? (loaded && !dirty ? loaded.id : await save(undefined, false)) : loaded?.id;
      if (level === "full" && !sid) { runPending.current = false; return; }
      // Run-config input overrides ("fast=10 slow=50") change quick runs only; full runs stay on the saved version for the trial ledger.
      const { params: over, ...rest } = settings;
      const pairs = String(over ?? "").split(/[\s,]+/).map((x) => x.split("=")).filter(([k, v]) => k && spec.params[k] && v !== undefined && v !== "" && Number.isFinite(Number(v)));
      const runSpec = pairs.length ? { ...spec, params: { ...spec.params, ...Object.fromEntries(pairs.map(([k, v]) => [k!, { ...spec.params[k!]!, value: Number(v) }])) } } : spec;
      const j = await studio<QuickRun>("POST", "/build/run", level === "full" ? { level, strategy_id: sid, settings: rest } : { level, spec: runSpec, settings: rest, ...(sid ? { strategy_id: sid } : {}) });
      setQuick({ ...j, level, status: "queued" });
      job.current = j.job_id;
      const poll = async () => {
        // Stop when the page is gone or a newer run owns the display.
        if (!alive.current || job.current !== j.job_id) { if (job.current === j.job_id) runPending.current = false; return; }
        const st = await studio<QuickRun>("GET", `/build/run/${j.job_id}`).catch(() => null);
        if (!st) {
          runPending.current = false;
          setQuick((q) => q?.job_id === j.job_id && q.status !== "cancelled" ? { ...q, status: "failed", error: "Could not retrieve backtest status." } : q);
          return;
        }
        setQuick((q) => (q?.job_id === j.job_id ? { ...st, level } : q));
        if (["queued", "running"].includes(st.status)) setTimeout(() => void poll(), document.hidden ? 3000 : 700);
        else {
          runPending.current = false;
          if (level === "full" && sid) {
            void studio<Loaded>("GET", `/strategies/${sid}`).then(
              (updated) => setLoaded((current) => current?.id === sid ? updated : current),
              () => undefined,
            );
          }
        }
      };
      setTimeout(() => void poll(), 400);
    } catch (e) { runPending.current = false; fail(e); }
    finally { setStarting(false); }
  };
  const cancelRun = () => { if (quick) void studio("POST", `/jobs/${quick.job_id}/cancel`).then(() => setQuick((q) => (q ? { ...q, status: "cancelled" } : q)), fail); };
  const [font, setFont] = useState(() => { try { return Number(localStorage.getItem("studio:dev:font")) || 13; } catch { return 13; } });
  type Preview = Omit<DevPreview, "trades"> & { bars: { date: string; close: number }[]; trades: { entry_date: string; exit_date: string; side: string; return: number }[]; total_return?: number; repaint?: { cuts: number; changed: number; dates: string[] }; symbols?: string[]; bars_by_symbol?: Record<string, { date: string; close: number }[]> };
  const [prev, setPrev] = useState<Preview | null>(null);
  const [diff, setDiff] = useState<{ version: number; rows: [string, string, string][] } | null>(null);
  const [catalogue, setCatalogue] = useState<string[]>([]);
  const [reference, setReference] = useState<Reference[]>([]);
  const [highlight, setHighlight] = useState<Highlight | null>(null);
  useEffect(() => { void studio<{ formula: { fields: Reference[]; operators: Reference[]; research: Reference[] } }>("GET", "/manifest").then((m) => { setCatalogue([...m.formula.fields.map((f) => f.name), ...m.formula.operators.map((o) => o.example ?? o.name), ...m.formula.research.map((r) => r.example!)]); setReference([...m.formula.operators, ...m.formula.fields, ...m.formula.research]); }, () => undefined); }, []);
  const history = useRef<{ past: Spec[]; future: Spec[]; at: number }>({ past: [], future: [], at: 0 });
  const specRef = useRef<Spec | null>(null);
  const editRev = useRef(0), saveInFlight = useRef(false);
  const [palette, setPalette] = useState(false);
  const [seed, setSeed] = useState<{ q: string }>();
  const [devItems, setDevItems] = useState<{ id: string; group: string; label: string; hidden: boolean }[]>([]);
  useEffect(() => {
    const items = (e: Event) => setDevItems((e as CustomEvent).detail);
    const open = (e: Event) => { setSeed({ q: (e as CustomEvent<string>).detail }); setPalette(true); };
    let last = 0; // double Shift opens Search Everywhere
    const key = (e: KeyboardEvent) => { if (e.key !== "Shift" || e.isComposing) { last = 0; return; } if (e.repeat) return; const t = Date.now(); if (t - last < 400) { last = 0; open(new CustomEvent("x", { detail: "" })); } else last = t; };
    window.addEventListener("studio:devitems", items); window.addEventListener("studio:palette", open); window.addEventListener("keydown", key);
    return () => { window.removeEventListener("studio:devitems", items); window.removeEventListener("studio:palette", open); window.removeEventListener("keydown", key); };
  }, []);
  const focus = useRef<{ role: string; start: number; end: number } | null>(null);

  const load = useCallback((sid: string, version?: number) => studio<Loaded>("GET", `/strategies/${sid}${version ? `?version=${version}` : ""}`).then((s) => {
    const next = { ...BLANK, ...(version ? s.spec : s.draft ?? s.spec) };
    setLoaded(s); setSpec(next); if (next.code.trim() && !new URLSearchParams(window.location.search).get("ui")) setUi("dev"); setDirty(!version && !!s.draft); history.current = { past: [], future: [], at: 0 };
  }, fail), []);
  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("share");
    if (token) {
      void studio<{ name: string; files: Record<string, string> }>("GET", `/share/${token}`).then((r) => { const { "main.py": code = "", ...files } = r.files; setSpec({ ...BLANK, name: r.name, code, files }); setReadOnly({ kind: "share", token }); setUi("dev"); }, fail);
      return;
    }
    if (id) void load(id); else { const d = readDefaults(); setLoaded(null); setSpec({ ...BLANK, exits: { ...BLANK.exits, ...d.exits }, sizing: { ...BLANK.sizing, ...d.sizing } }); }
  }, [id, load]); // eslint-disable-line react-hooks/exhaustive-deps

  // One editing session per strategy (B-14, B-132): renew a 60 s lease every 30 s; a second tab opens read-only.
  const takeLease = useCallback((takeOver = false) => {
    if (!loaded) return;
    void studio<{ since: number }>("POST", `/strategies/${loaded.id}/lease`, { session: session.current, take_over: takeOver })
      .then(() => setReadOnly((r) => (r?.kind === "lease" ? null : r)), (e: Error & { status?: number; detail?: { since?: number } }) => { if (e.status === 409) setReadOnly({ kind: "lease", since: e.detail?.since ?? Date.now() / 1000 }); });
  }, [loaded]);
  useEffect(() => {
    if (!loaded) return;
    takeLease();
    const t = setInterval(() => takeLease(), 30_000);
    const sid = loaded.id, s = session.current;
    const release = () => void fetch(`${STUDIO_BASE}/strategies/${sid}/lease?session=${s}`, { method: "DELETE", keepalive: true }).catch(() => undefined);
    // Renew as soon as a throttled or sleeping tab is visible again; release when the page is closed.
    const onVis = () => { if (!document.hidden) takeLease(); };
    document.addEventListener("visibilitychange", onVis); window.addEventListener("pagehide", release);
    return () => { clearInterval(t); document.removeEventListener("visibilitychange", onVis); window.removeEventListener("pagehide", release); release(); };
  }, [loaded?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const mq = window.matchMedia("(max-width: 760px)");
    const on = () => { if (mq.matches) setUiState("simple"); };
    on(); mq.addEventListener("change", on); return () => mq.removeEventListener("change", on);
  }, []);
  function setUi(next: "simple" | "dev") {
    setUiState(next);
    try { localStorage.setItem("studio:build:ui", next); } catch { /* storage blocked */ }
    const u = new URL(window.location.href); u.searchParams.set("ui", next); window.history.replaceState(window.history.state, "", u);
  }
  function switchUi(next: "simple" | "dev") {
    setUi(next);
    if (next === "dev" && !spec.code.trim()) void studio<{ code: string }>("POST", "/to-python", { spec }).then((r) => edit({ code: r.code }), fail);
  }
  const switchMode = (m: "blocks" | "formula" | "english") => setMode(m);
  // Format main.py and every other .py file, then save.
  const formatSave = () => {
    const fmt = (code: string) => studio<{ code: string }>("POST", "/format-python", { code }).then((r) => r.code, () => code);
    const own = (spec.files ?? {}) as Record<string, string>;
    const py = Object.entries(own).filter(([f]) => f.endsWith(".py"));
    const at = editRev.current;
    void Promise.all([fmt(spec.code), ...py.map(([, c]) => fmt(c))]).then(([code, ...rest]) => {
      // Typing continued while formatting: keep those edits and save them unformatted.
      if (editRev.current !== at) return save();
      const files = { ...own, ...Object.fromEntries(py.map(([f], i) => [f, rest[i]!])) };
      const next = { ...spec, code: code!, files };
      if (code !== spec.code || py.some(([f, c]) => files[f] !== c)) edit({ code: code!, files });
      return save(next);
    }, fail);
  };
  // Undo history is recorded here, not inside the state updater (updaters must be pure); edits within 500 ms form one undo step.
  specRef.current = spec;
  const edit = (next: Partial<Spec>) => {
    if (readOnly) return void toast("Read-only", { id: "ro" });
    const h = history.current, now = Date.now(), cur = specRef.current!;
    if (now - h.at > 500) h.past = [...h.past.slice(-49), cur];
    h.at = now; h.future = []; editRev.current++;
    if (cur.tree && "code" in next && !("tree" in next)) next = { ...next, tree: null }; // code edited by hand no longer comes from the tree
    specRef.current = { ...cur, ...next };
    setDirty(true); setSpec((c) => ({ ...c, ...next }));
  };

  // Live compile, 250 ms after typing stops.
  // A newer edit aborts the older request, so a slow response never replaces a newer result.
  useEffect(() => {
    const ac = new AbortController();
    const t = setTimeout(() => studio<Compiled>("POST", "/compile", { spec }, ac.signal).then((c) => { if (!ac.signal.aborted) setCompiled(c); }, (e) => { if (!ac.signal.aborted) setCompiled({ ok: false, findings: [{ severity: "error", role: "spec", line: 1, start: 0, end: 0, token: "", message: e instanceof Error ? e.message.replace(/^.*Value error, /, "") : "Invalid" }], hash: "", description: "" }); }), 250);
    return () => { clearTimeout(t); ac.abort(); };
  }, [spec]);

  // Preview on one name once the compiled rule changes (B-5).
  useEffect(() => {
    if (!compiled?.ok || !symbol.trim() || (!auto && !nudge)) return;
    const hash = compiled.hash;
    const body = { spec, symbol: symbol.trim().toUpperCase(), years, logpoints, coverage };
    const request = new AbortController();
    let checked = false;
    const t = setTimeout(() => void studio<Preview>("POST", "/preview", { ...body, repaint: false }, request.signal).then((r) => { if (!request.signal.aborted && !checked) { setPrev(r); setPreviewed(hash); } }, (e) => { if (!request.signal.aborted && !checked) setPrev({ status: "skipped", reason: e instanceof Error ? e.message : "failed", bars: [], trades: [] }); }), 120);
    // The look-ahead replay is the slow part, so it runs once typing has stopped (B-5).
    const full = setTimeout(() => void studio<Preview>("POST", "/preview", body, request.signal).then((r) => { if (!request.signal.aborted) { checked = true; setPrev(r); setPreviewed(hash); } }, () => undefined).finally(() => { if (!request.signal.aborted) setNudge(0); }), 1200);
    return () => { clearTimeout(t); clearTimeout(full); request.abort(); };
  }, [compiled?.hash, symbol, years, compiled?.ok, auto, nudge, logpoints, coverage]); // eslint-disable-line react-hooks/exhaustive-deps -- keyed on the rule hash, so name and notes edits do not re-run the preview
  const stale = !!prev && !!previewed && !!compiled?.hash && previewed !== compiled.hash;

  // Browser copy of unsaved edits, offered back when the page reopens with something different (B-27).
  const backupKey = `studio:draft:${loaded?.id ?? id ?? "new"}`;
  useEffect(() => {
    if (!dirty) return;
    const t = setTimeout(() => {
      const raw = JSON.stringify({ spec, at: Date.now() });
      // Bounded: drafts over 1 MB are not mirrored, only the 20 newest drafts are kept, and a full store says so once.
      if (raw.length > 1_000_000) return void toast("This draft is too large for the browser backup; the server draft still saves", { id: "backup" });
      try {
        const fresh = localStorage.getItem(backupKey) === null;
        localStorage.setItem(backupKey, raw);
        if (!fresh) return;
        const old = Object.keys(localStorage).filter((k) => k.startsWith("studio:draft:")).map((k) => { try { return [k, (JSON.parse(localStorage.getItem(k)!) as { at?: number }).at ?? 0] as const; } catch { return [k, 0] as const; } });
        for (const [k] of old.sort((a, b) => b[1] - a[1]).slice(20)) localStorage.removeItem(k);
      } catch { toast.error("Browser storage is full; the local draft backup is off", { id: "backup" }); }
    }, 500);
    return () => clearTimeout(t);
  }, [spec, dirty, backupKey]);
  // Leaving with unsaved edits asks first (the local backup stays as a second safety net).
  useEffect(() => {
    if (!dirty || readOnly) return;
    const warn = (e: BeforeUnloadEvent) => { e.preventDefault(); };
    window.addEventListener("beforeunload", warn); return () => window.removeEventListener("beforeunload", warn);
  }, [dirty, readOnly]);
  useEffect(() => {
    if (!loaded) return;
    try {
      const raw = localStorage.getItem(`studio:draft:${loaded.id}`); if (!raw) return;
      const b = JSON.parse(raw) as { spec: Spec; at: number };
      if (JSON.stringify({ ...BLANK, ...b.spec }) !== JSON.stringify({ ...BLANK, ...(loaded.draft ?? loaded.spec) })) setRecover(b); else localStorage.removeItem(`studio:draft:${loaded.id}`);
    } catch { /* blocked */ }
  }, [loaded?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  // A new strategy has no server copy, so its browser draft comes back as it was (B-6).
  useEffect(() => {
    if (id || new URLSearchParams(location.search).has("share")) return;
    try { const raw = localStorage.getItem("studio:draft:new"); if (raw) edit((JSON.parse(raw) as { spec: Spec }).spec); } catch { /* blocked */ }
  }, [id]); // eslint-disable-line react-hooks/exhaustive-deps

  // Autosave the draft every 2 s while there are unsaved edits (B-6).
  useEffect(() => {
    if (!dirty || !loaded || readOnly || saving === "saving") return;
    const ac = new AbortController();
    const t = setTimeout(() => void studio("PUT", `/strategies/${loaded.id}/draft`, { spec }, ac.signal).catch(() => undefined), 2000);
    return () => { clearTimeout(t); ac.abort(); };
  }, [spec, dirty, loaded, readOnly, saving]);

  const save = useCallback(async (over?: Spec, navigate = true): Promise<string | null> => {
    if (readOnly) { toast("Read-only", { id: "ro" }); return null; }
    if (saveInFlight.current) return null;
    saveInFlight.current = true;
    const at = editRev.current;
    const body = { spec: over ?? spec, ...(loaded ? { base_version: loaded.latest } : {}) };
    setSaving("saving");
    try {
      const s = loaded ? await studio<Loaded>("PUT", `/strategies/${loaded.id}`, body) : await studio<Loaded>("POST", "/strategies", body);
      // Edits typed while the save was in flight stay marked unsaved.
      setLoaded(s); if (editRev.current === at) setDirty(false); setSaving("idle"); toast.success(`Saved version ${s.latest}`);
      try { localStorage.removeItem(`studio:draft:${s.id}`); localStorage.removeItem("studio:draft:new"); } catch { /* blocked */ }
      if (!loaded && navigate) router.replace(`/studio/build/${s.id}?ui=${ui}`);
      return s.id;
    } catch (e) { setSaving((e as { status?: number })?.status === 409 ? "conflict" : "idle"); fail(e); return null; }
    finally { saveInFlight.current = false; }
  }, [loaded, spec, router, ui, readOnly]);

  // Save, then open a Studio feature page (Backtest, Optimise, Validate) on this strategy and start it.
  const openFeature = useCallback(async (fid = "st01", slug = "backtest") => {
    const sid = await save(); if (!sid) return;
    try { localStorage.setItem("studio:strategy", sid); } catch { /* storage blocked */ }
    const f = features.find((x) => x.id === fid);
    if (f) useStudies.getState().setForm(fid, (cur) => ({ ...cur, strategy_id: sid }), defaultsFor(f));
    router.push(`/studio/${slug}?go=1`);
  }, [save, features, router]);
  const run = useCallback(() => openFeature(), [openFeature]);

  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (!(e.metaKey || e.ctrlKey) || e.isComposing) return;
      if (e.key.toLowerCase() === "p" && e.shiftKey) { e.preventDefault(); setPalette((o) => !o); }
      else if (e.key.toLowerCase() === "s" && !e.shiftKey) { e.preventDefault(); void save(); }
      else if (e.key.toLowerCase() === "z" && !(e.target as HTMLElement).matches("input, textarea")) {
        e.preventDefault(); const h = history.current, from = e.shiftKey ? h.future : h.past, to = e.shiftKey ? h.past : h.future;
        const prev = from.pop(); if (prev) { to.push(specRef.current!); h.at = 0; editRev.current++; specRef.current = prev; setSpec(prev); setDirty(true); }
      }
    };
    window.addEventListener("keydown", on); return () => window.removeEventListener("keydown", on);
  }, [save]);

  /** Lift the number under the cursor (or selected) in a rule to a named parameter with a sweep range around it. */
  const lift = (name?: string) => {
    const f = focus.current;
    if (!f) return toast.error("Put the cursor on a number in a rule first");
    const text = spec[f.role] as string;
    let a = f.start, b = f.end;
    if (a === b) { while (a > 0 && /[\d.]/.test(text[a - 1])) a--; while (b < text.length && /[\d.]/.test(text[b])) b++; }
    const raw = text.slice(a, b).trim(), v = Number(raw);
    if (!raw || !Number.isFinite(v)) return toast.error("No number at the cursor");
    if (!name || !/^[a-z_][a-z0-9_]*$/i.test(name)) return toast.error("Name: letters, digits and _");
    const step = Number.isInteger(v) ? Math.max(1, Math.round(v / 10)) : +(v / 10).toPrecision(2);
    edit({ [f.role]: text.slice(0, a) + name + text.slice(b), params: { ...spec.params, [name]: { value: v, min: +(v / 2).toPrecision(4), max: +(v * 2).toPrecision(4), step } } });
    toast.success(`${raw} is now ${name}`);
  };
  const [mine, setMine] = useState<Starter[]>(() => { try { return JSON.parse(localStorage.getItem("studio:build:mytemplates") ?? "[]"); } catch { return []; } });
  const saveMine = (next: typeof mine) => { setMine(next); try { localStorage.setItem("studio:build:mytemplates", JSON.stringify(next)); } catch { /* private window */ } };
  const applyTemplate = (t: { spec: Record<string, unknown> }) => { edit({ ...BLANK, ...(t.spec as Partial<Spec>) }); if (mode === "english") setMode("blocks"); };

  const blank = !loaded && !spec.code.trim() && ROLES.every(([r]) => !(spec[r] as string).trim());
  const all: Command[] = [
    ...(ui === "dev" ? devItems.map((d) => ({ ...d, run: () => window.dispatchEvent(new CustomEvent("studio:dev", { detail: d.id })) })) : []),
    ...(ui === "dev" ? [{ id: "line", group: "Go", label: "Go to line", ask: "Line number", run: (n?: string) => window.dispatchEvent(new CustomEvent("studio:dev", { detail: `line:${n}` })) }] : []),
    { id: "lift", group: "Edit", label: "Lift number to parameter", ask: "Parameter name for the number at the cursor", run: (n) => lift(n) },
    { id: "param", group: "Edit", label: "Add parameter", ask: "Parameter name", run: (n) => { if (n && /^[a-z_][a-z0-9_]*$/i.test(n)) edit({ params: { ...spec.params, [n]: { value: 0 } } }); } },
    ...(["blocks", "formula", "english"] as const).map((m) => ({ id: `mode-${m}`, group: "Mode", label: { blocks: "Blocks", formula: "Formula", english: "Plain English" }[m], run: () => { switchUi("simple"); switchMode(m); } })),
    { id: "find", group: "Edit", label: "Find rules", run: () => setDialog("find") },
    { id: "ui-dev", group: "Mode", label: "Dev: Python IDE", run: () => switchUi("dev") },
    ...(ui === "dev" ? [{ id: "goto", group: "Debug", label: "Replay: go to date", ask: "Date (YYYY-MM-DD)", run: (d: string) => { if (/^\d{4}-\d{2}-\d{2}$/.test(d.trim())) window.dispatchEvent(new CustomEvent("studio:dev", { detail: `goto:${d.trim()}` })); } }] : []),
    ...(ui === "dev" ? ([["studio.quickrun", "Run", "Quick run (top 50, 5 years)", "⌘↵"], ["studio.fullrun", "Run", "Full run (recorded)", "⌘⇧↵"], ["studio.profile", "Run", "Profile the preview", ""], ["studio.tearsheet", "View", "Tearsheet", ""], ["studio.runs", "View", "Compare runs", ""], ["studio.robust", "Run", "Robustness: Monte Carlo on trades", ""], ["studio.chart", "View", "Chart with replay", ""], ["studio.cancel", "Run", "Cancel run", "Esc"],
      ["studio.debug", "Debug", "Start debugging", "F5"], ["studio.bp", "Debug", "Toggle breakpoint", "F9"], ["studio.step", "Debug", "Step one bar", "F10"], ["studio.stepback", "Debug", "Step back one bar", "⇧F10"],
      ["studio.layouts", "View", "Customise layouts", "⌘⇧\\"], ["studio.chartfirst", "View", "Chart first", ""], ["studio.panel", "View", "Toggle panel", "⌘J"], ["studio.rail", "View", "Toggle side bar", "⌘B"], ["studio.split", "View", "Split editor", "⌘\\"], ["studio.files", "View", "Go to file", "⌘P"], ["studio.search", "View", "Search project", "⌘⇧F"], ["studio.docs", "View", "Docs", "F1"],
      ["studio.back", "Go", "Back", "Ctrl -"], ["studio.fwd", "Go", "Forward", "Ctrl ⇧-"], ["studio.symproj", "Go", "Go to symbol in project", "⌘T"], ["studio.outline", "Go", "Go to symbol in file", "⌘⇧O"],
      ["studio.newfile", "Editor", "New file", ""], ["studio.snippet", "Editor", "Save selection as snippet", ""], ["studio.snippets", "Editor", "Insert snippet", "⌘⇧S"]] as const)
      .map(([cid, group, label, hint]) => ({ id: cid, group, label, hint: hint || undefined, run: () => window.dispatchEvent(new CustomEvent("studio:dev", { detail: cid })) })) : []),
    { id: "save", group: "Strategy", label: "Save version", hint: "⌘S", run: () => void save() },
    ...(ui === "simple" ? [{ id: "run", group: "Strategy", label: "Open in Backtest", run: () => void run() }] : []),
    { id: "new", group: "Strategy", label: "New blank strategy", run: () => router.push("/studio/build") },
    ...(templates.data ?? []).map((t) => ({ id: `t-${t.name}`, group: "Template", label: `${t.name}: ${t.rule}`, run: () => applyTemplate(t) })),
  ];  const commands = all.filter((c, i) => !c.id.startsWith("studio.") || !all.some((x, k) => k !== i && !x.id.startsWith("studio.") && x.label.toLowerCase() === c.label.toLowerCase()));

  const name = symbol.trim().toUpperCase();
  const canRun = !!spec.code.trim() || ROLES.some(([role]) => !!String(spec[role] ?? "").trim());
  const previewing = !prev && !!compiled?.ok && auto && canRun;
  const checks = checksFor(compiled, prev, name, years);
  const savedState: Saved = saving === "saving" ? "saving" : saving === "conflict" ? "conflict" : !loaded ? "new" : dirty ? "draft" : "saved";
  const compileProblems: Problem[] = (compiled?.findings ?? []).filter((f) => f.role === "code").map((f) => ({ severity: f.severity, file: "main.py", line: Math.max(1, f.line), column: f.start + 1, end_column: Math.max(f.end, f.start + 1) + 1, code: "compile", message: f.message }));

  // What the More menu does to the whole strategy.
  const projectActions: [ReactNode, string, boolean, () => void][] = [
    [<Link2 key="l" size={13} />, "Copy read-only link", !loaded || !!readOnly, () => { if (loaded) void studio<{ token: string }>("POST", `/strategies/${loaded.id}/share`).then((r) => { const u = `${location.origin}/studio/build?share=${r.token}`; void copyText(u, "Read-only link copied"); }, fail); }],
    [<GitBranch key="b" size={13} />, `Branch from v${loaded?.version ?? 1}`, !loaded || !!readOnly, () => { if (loaded) void studio<{ id: string }>("POST", `/strategies/${loaded.id}/versions/${loaded.version}/branch`).then((b) => router.push(`/studio/build/${b.id}`), fail); }],
    [<Download key="d" size={13} />, "Export project (.zip)", !loaded, () => { if (loaded) window.location.assign(`${STUDIO_BASE}/strategies/${loaded.id}/export.zip`); }],
    [<Upload key="u" size={13} />, "Import project (.zip)", !!readOnly, () => zipInput.current?.click()],
    [<GitMerge key="m" size={13} />, "Compare and merge…", !loaded || !!readOnly, () => setDialog("branches")],
    [<BookmarkPlus key="t" size={13} />, "Save as my template", blank || !!readOnly, () => { const name = spec.name || "Untitled"; saveMine([{ name, rule: String(spec.entry ?? ""), spec: { ...spec } }, ...mine.filter((t) => t.name !== name)].slice(0, 24)); toast.success(`Saved "${name}" as a template`); }],
  ];
  const compareWith = (v: number) => { if (loaded) void studio<Loaded>("GET", `/strategies/${loaded.id}?version=${v}`).then((o) => setDiff({ version: v, rows: specDiff(o.spec, spec) }), fail); };
  const tools = (
    <>
      <input className="bd-name" aria-label="Strategy name" value={spec.name} onChange={(e) => edit({ name: e.target.value })} />
      {loaded ? <Pop label="Versions" text={<>v{loaded.version}{dirty ? <i className="bd-draft" title="Unsaved edits" /> : null}</>}>
        <div className="hd">Versions</div>
        {[...loaded.versions].reverse().map((v) => <div key={v.version} className="bd-ver"><button type="button" role="menuitemradio" aria-checked={v.version === loaded.version} onClick={() => void load(loaded.id, v.version)}>v{v.version}<span>{new Date(v.created * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "2-digit" })}</span><WhyKept note={chosen[v.version]} /></button>
          <button type="button" className="icon-btn" aria-label={`Compare with v${v.version}`} title="Compare with this draft" onClick={() => compareWith(v.version)}><GitCompare size={13} /></button></div>)}
      </Pop> : null}
      {loaded?.trials.raw ? <TrialChip ledger={loaded.trials} strategyId={loaded.id} /> : null}
      <span className="ch-gap" />
      <span className="bd-ui"><Segmented<"simple" | "dev"> label="Interface" value={ui} onChange={switchUi} options={[{ value: "simple", label: "Simple" }, { value: "dev", label: "Dev" }]} /></span>
      <button type="button" className="btn icon" title="Save (⌘S)" aria-label="Save" onClick={() => void save()}><Save size={14} /></button>
      <button type="button" className="btn icon" aria-label="More" title="More" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMore({ x: r.right - 220, y: r.bottom + 4 }); }}><MoreHorizontal size={15} /></button>
      <PopMenu at={more} onClose={() => setMore(null)} width={220}>
        {projectActions.map(([icon, label, off, go]) => <MenuItem key={label} icon={icon} disabled={off} onClick={() => { setMore(null); go(); }}>{label}</MenuItem>)}
        <div className="sep" role="separator" />
        <MenuItem icon={<Code2 size={13} />} onClick={() => { setMore(null); if (useDesk.getState().ws) useDesk.setState({ dock: "editor" }); else router.push("/studio/chart?pine"); }}>Pine script</MenuItem>
        <MenuItem icon={<Search size={13} />} disabled={!!readOnly} onClick={() => { setMore(null); setDialog("find"); }}>Find rules…</MenuItem>
        <MenuItem icon={<CommandIcon size={13} />} hint="⇧⌘P" onClick={() => { setMore(null); setPalette(true); }}>Commands</MenuItem>
        <MenuItem icon={<Settings2 size={13} />} hint="⌘," onClick={() => { setMore(null); window.dispatchEvent(new CustomEvent(ui === "dev" ? "studio:dev" : "studio:settings", { detail: ui === "dev" ? "studio.settings" : "" })); }}>Settings…</MenuItem>
      </PopMenu>
      <input ref={zipInput} type="file" accept=".zip,application/zip" hidden onChange={(e) => {
        const f = e.target.files?.[0]; e.target.value = ""; if (!f) return;
        void fetch(`${STUDIO_BASE}/strategies/import-zip?name=${encodeURIComponent(f.name.replace(/\.zip$/i, ""))}`, { method: "POST", headers: { "Content-Type": "application/zip" }, body: f })
          .then(async (r) => { const j = await r.json(); if (!r.ok) throw new Error(j.detail?.message ?? j.detail ?? "Import failed"); router.push(`/studio/build/${j.id}?ui=dev`); }).catch(fail);
      }} />
    </>
  );
  const settings = (pages: [string, ReactNode][], start: string | undefined, close: () => void) => <SettingsDialog spec={spec} onClose={() => { setAuto(readDefaults().auto !== false); close(); }} start={start} sections={pages} font={font} onFont={(v) => { setFont(v); try { localStorage.setItem("studio:dev:font", String(v)); } catch { /* blocked */ } }} />;

  return (
    <div className="bd" data-ui={ui}>
      <Palette open={palette} onClose={() => setPalette(false)} commands={commands} seed={seed} />
      {dialog === "branches" && loaded ? <BranchDialog id={loaded.id} name={spec.name} spec={spec} onClose={() => setDialog(null)} onMerged={(t) => router.push(`/studio/build/${t}`)} /> : null}
      {dialog === "find" ? <Finder spec={spec} strategyId={loaded?.id} symbols="" onClose={() => setDialog(null)} onUse={(r) => { edit({ entry_long: r.entry, exit_long: r.exit, exits: { ...BLANK.exits, ...r.exits }, entry_short: "", exit_short: "", groups: {}, code: "", tree: null }); switchUi("simple"); setMode("formula"); }} /> : null}
      {recover ? (
        <div className="bd-ro" role="status"><b>Unsaved edits</b><span>from this browser, {new Date(recover.at).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })}</span>
          <button className="btn sm primary" onClick={() => { edit(recover.spec); setRecover(null); }}>Restore</button>
          <button className="btn sm" onClick={() => { try { localStorage.removeItem(backupKey); } catch { /* blocked */ } setRecover(null); }}>Discard</button></div>
      ) : null}
      {readOnly ? (
        <div className="bd-ro" role="status">
          {readOnly.kind === "lease" ? <><b>Read-only</b><span>open for editing in another tab since {new Date(readOnly.since * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span><button className="btn sm primary" onClick={() => takeLease(true)}>Take over</button></>
            : <><b>Shared, read-only</b><span>{spec.name}</span><button className="btn sm primary" onClick={() => void studio<{ id: string }>("POST", `/share/${readOnly.token}/fork`).then((s) => { window.location.assign(`/studio/build/${s.id}?ui=dev`); }, fail)}>Fork to edit</button></>}
        </div>
      ) : null}
      {diff ? <VersionDiff diff={diff} loaded={loaded} onClose={() => setDiff(null)} /> : null}
      {ui === "dev" ? <DevIDE years={years} previewing={previewing} tools={tools} settings={settings} canRun={canRun} starting={starting} onPreview={() => setNudge((n) => n + 1)} spec={spec} edit={edit} symbol={symbol} onSymbol={setSymbol} prev={prev} checks={<Checks checks={checks} compiled={compiled} />} failing={checks.filter((c) => c.ok === false).length} onSave={formatSave} compileProblems={compileProblems}
        strategyId={loaded?.id} versions={loaded?.versions ?? []} runs={loaded?.runs_by_version ?? {}} saved={savedState} readOnly={!!readOnly} version={loaded?.version} stale={stale} font={font} savedFiles={loaded ? { "main.py": (loaded.spec as Spec).code ?? "", ...(((loaded.spec as Spec).files as Record<string, string>) ?? {}) } : undefined} quick={quick} onQuickRun={(l, st) => void quickRun(l, st)} logpoints={logpoints} onLogpoints={setLogpoints} coverage={coverage} onCoverage={setCoverage} onCancel={cancelRun} onOpenFeature={(fid, slug) => void openFeature(fid, slug)} onReload={() => loaded && void load(loaded.id)} />
        : <SimpleView previewing={previewing} spec={spec} tools={tools} settings={settings} checks={checks} compiled={compiled} symbol={symbol} onSymbol={setSymbol} years={years} onYears={setYears} prev={prev} stale={stale} strategyId={loaded?.id} saved={loaded?.runs_by_version[loaded.version]} version={loaded?.version} quick={quick} starting={starting} canRun={canRun && compiled?.ok !== false}
            onRun={(l, st) => void quickRun(l, st)} onCancel={cancelRun} onPreview={() => setNudge((n) => n + 1)} onBacktest={() => void run()} highlight={highlight} paused={pausedAt} onPause={setPausedAt}
            start={blank && templates.data ? <Starters list={templates.data} mine={mine} onPick={applyTemplate} onDelete={(t) => saveMine(mine.filter((x) => x.name !== t.name))} /> : null}
            board={(hidden) => <RuleBoard hidden={hidden} spec={spec} edit={edit} mode={mode} setMode={setMode} compiled={compiled} symbol={symbol} years={years} paused={pausedAt} catalogue={catalogue} reference={reference} highlight={highlight} onHighlight={setHighlight} focus={focus} loaded={loaded} onLift={() => { setSeed({ q: "parameter" }); setPalette(true); }} onFind={() => setDialog("find")} onDev={() => switchUi("dev")} />} />}
    </div>
  );
}
