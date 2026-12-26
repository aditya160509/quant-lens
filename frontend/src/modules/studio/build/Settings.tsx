"use client";

import { ArrowUp, Bookmark, Code2, FilePlus2, Keyboard, LayoutPanelLeft, Palette as PaletteIcon, PlayCircle, RotateCcw, Search, SlidersHorizontal, Trash2, X } from "@/kit/icons";
import { useEffect, useRef, useState, type ReactNode } from "react";
import toast from "react-hot-toast";
import { Segmented } from "@/workspace/ui";
import { paletteOrder } from "./BlockRows";
import { EDITOR_FONTS, REBINDABLE } from "./CodeEditor";
import { EXITS, FieldSection, Num, Row, Section } from "./fields";
import { FIXED, conflictWith, fromVsCode } from "./keymap";
import { useServerPref } from "./serverPref";
import { BLANK, PROFILE_KEYS, readDefaults, writeDefaults, type Defaults, type Profile, type Spec, type Values } from "./strategySpec";
import "./settings.css";

const NAV_ICONS: Record<string, ReactNode> = { General: <SlidersHorizontal size={16} />, Editor: <Code2 size={16} />, Appearance: <PaletteIcon size={16} />, Layout: <LayoutPanelLeft size={16} />, Run: <PlayCircle size={16} />, Keybindings: <Keyboard size={16} />, Profiles: <Bookmark size={16} />, "New strategy": <FilePlus2 size={16} /> };

/** The one settings window (T3 Code style): a page per area on the left, Build defaults, editor, keys and new-strategy defaults here, Dev adds appearance, layout, run and project pages. */
export function SettingsDialog({ spec, onClose, sections = [], start, font, onFont }: { spec: Spec; onClose: () => void; sections?: [string, ReactNode][]; start?: string; font?: number; onFont?: (v: number) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [d, setD] = useState<Partial<Defaults>>(readDefaults);
  const [kq, setKq] = useState("");
  const [q, setQ] = useState("");
  const [json, setJson] = useState<string | null>(null); // raw JSON view of the settings while editing
  const own = ["General", "Editor", "Keybindings", "New strategy", "Profiles"];
  const pages = [...own.slice(0, 2), ...sections.map(([n]) => n), ...own.slice(2)];
  const [page, setPage] = useState(start && pages.includes(start) ? start : pages[0]!);
  const body = useRef<HTMLDivElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  // Search: hide every setting whose label does not match.
  useEffect(() => { for (const el of body.current?.querySelectorAll<HTMLElement>(".bd-num, .rb-row, h3") ?? []) el.hidden = !!q && !el.textContent?.toLowerCase().includes(q.toLowerCase()); }, [q, json, page]);
  const [profiles, setProfiles] = useState<Profile[]>(() => { try { return JSON.parse(localStorage.getItem("studio:build:profiles") ?? "[]"); } catch { return []; } });
  useEffect(() => { try { localStorage.setItem("studio:build:profiles", JSON.stringify(profiles)); } catch { /* blocked */ } }, [profiles]);
  useServerPref("profiles", profiles, setProfiles);
  const save = () => { writeDefaults(d); toast.success("Settings saved"); ref.current?.close(); };
  const fromJson = (text: string) => { try { const v: unknown = JSON.parse(text); if (!v || typeof v !== "object" || Array.isArray(v)) throw new Error("Settings must be a JSON object"); setD(v as Partial<Defaults>); setJson(null); } catch (e) { toast.error((e as Error).message); } };
  // A profile is everything in this window under one name: defaults, shortcuts, theme, appearance, run configurations, layouts, font.
  const saveProfile = (name: string) => {
    const keys: Record<string, string> = {}; for (const k of PROFILE_KEYS) { try { const v = localStorage.getItem(k); if (v !== null) keys[k] = v; } catch { /* blocked */ } }
    setProfiles((p) => [...p.filter((x) => x.name !== name), { name, defaults: d, keys }]);
    toast.success(`Saved profile ${name}`);
  };
  const applyProfile = (p: Profile) => {
    writeDefaults(p.defaults);
    try { if (p.layouts) localStorage.setItem("studio:dev:workspaces", JSON.stringify(p.layouts)); for (const [k, v] of Object.entries(p.keys ?? {})) localStorage.setItem(k, v); } catch { /* blocked */ }
    window.location.reload();
  };
  const exits = { ...BLANK.exits, ...d.exits }, sizing = { ...BLANK.sizing, ...d.sizing };
  const show = (n: string) => !!q || page === n;
  return (
    <dialog ref={ref} className="sh-import bd-set" aria-label="Settings" onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <nav className="bd-set-nav" aria-label="Settings pages">
        <label className="bd-set-search"><Search size={15} /><input type="search" aria-label="Search settings" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} /><kbd>/</kbd></label>
        {pages.map((n) => <button key={n} type="button" aria-current={!q && page === n ? "page" : undefined} onClick={() => { setQ(""); setJson(null); setPage(n); }}>{NAV_ICONS[n] ?? <SlidersHorizontal size={16} />}{n}</button>)}
      </nav>
      <div className="bd-set-main">
      <div className="bd-set-hd"><h2 className="bd-set-crumb">{q ? "Search" : page}</h2>
        <button className="bd-set-link" aria-pressed={json !== null} onClick={() => setJson(json === null ? JSON.stringify(d, null, 2) : null)}>JSON</button>
        <button className="bd-set-link" onClick={() => setD({})}><RotateCcw size={14} />Restore defaults</button>
        <button type="button" className="icon-btn" aria-label="Close" title="Close" onClick={() => ref.current?.close()}><X size={15} /></button></div>
      {json !== null ? <><textarea className="input bd-json" aria-label="Settings JSON" spellCheck={false} value={json} onChange={(e) => setJson(e.target.value)} /><button className="btn sm" onClick={() => fromJson(json)}>Apply JSON</button></> : null}
      <div ref={body} hidden={json !== null} className="bd-set-body"><div className="bd-set-col">
      {show("General") ? <div className="bd-nums">
        <label className="bd-num"><span>Open in</span><Segmented<"simple" | "dev"> label="Default interface" value={d.ui ?? "simple"} onChange={(ui) => setD({ ...d, ui })} options={[{ value: "simple", label: "Simple" }, { value: "dev", label: "Dev" }]} /></label>
        <label className="bd-num"><span>Preview after each edit</span><input type="checkbox" checked={d.auto !== false} onChange={(e) => setD({ ...d, auto: e.target.checked })} /></label>
        <label className="bd-num"><span>Simple starts in</span><select className="input" value={d.mode ?? "formula"} onChange={(e) => setD({ ...d, mode: e.target.value as Defaults["mode"] })}><option value="blocks">Blocks</option><option value="formula">Formula</option><option value="english">Plain English</option></select></label>
        <div className="bd-num"><span>Condition order</span><ol className="bd-palette">{(d.palette?.length ? paletteOrder().sort((a, b) => d.palette!.indexOf(a[1]) - d.palette!.indexOf(b[1])) : paletteOrder()).map(([, l], i, all) => (
          <li key={l}>{l}<button type="button" className="icon-btn" aria-label={`Move ${l} up`} disabled={!i} onClick={() => { const n = all.map(([, x]) => x); [n[i - 1], n[i]] = [n[i], n[i - 1]]; setD({ ...d, palette: n }); }}><ArrowUp size={14} /></button></li>))}</ol></div>
      </div> : null}
      {show("Editor") ? <div className="bd-nums">
        <label className="bd-num"><span>Editor word wrap</span><input type="checkbox" checked={d.wrap === true} onChange={(e) => setD({ ...d, wrap: e.target.checked })} /></label>
        <label className="bd-num"><span>Inlay hints</span><input type="checkbox" checked={d.hints !== false} onChange={(e) => setD({ ...d, hints: e.target.checked })} /></label>
        <label className="bd-num"><span>Editor rulers</span><Segmented<number> label="Editor rulers" value={d.rulers ?? 0} onChange={(rulers) => setD({ ...d, rulers })} options={[0, 80, 100, 120].map((v) => ({ value: v, label: v ? String(v) : "None" }))} /></label>
        <label className="bd-num"><span>Editor minimap</span><input type="checkbox" checked={!!d.minimap} onChange={(e) => setD({ ...d, minimap: e.target.checked })} /></label>
        <label className="bd-num"><span>Editor ligatures</span><input type="checkbox" checked={!!d.ligatures} onChange={(e) => setD({ ...d, ligatures: e.target.checked })} /></label>
        {onFont ? <label className="bd-num"><span>Editor font size</span><Segmented<number> label="Editor font size" value={font ?? 13} onChange={onFont} options={[12, 13, 14, 15].map((v) => ({ value: v, label: String(v) }))} /></label> : null}
        <label className="bd-num"><span>Editor font</span><select className="input" value={d.family ?? "JetBrains Mono"} onChange={(e) => setD({ ...d, family: e.target.value })}>{EDITOR_FONTS.map((f) => <option key={f}>{f}</option>)}</select></label>
        <label className="bd-num"><span>Line numbers</span><Segmented<string> label="Line numbers" value={d.numbers ?? "on"} onChange={(numbers) => setD({ ...d, numbers })} options={[{ value: "on", label: "All" }, { value: "relative", label: "Relative" }, { value: "off", label: "None" }]} /></label>
        <label className="bd-num"><span>Cursor</span><Segmented<string> label="Cursor" value={d.cursor ?? "line"} onChange={(cursor) => setD({ ...d, cursor })} options={[{ value: "line", label: "Line" }, { value: "block", label: "Block" }, { value: "underline", label: "Underline" }]} /></label>
        <label className="bd-num"><span>Tab size</span><Segmented<number> label="Tab size" value={d.tab ?? 4} onChange={(tab) => setD({ ...d, tab })} options={[2, 4, 8].map((v) => ({ value: v, label: String(v) }))} /></label>
        <label className="bd-num"><span>Show spaces</span><input type="checkbox" checked={!!d.whitespace} onChange={(e) => setD({ ...d, whitespace: e.target.checked })} /></label>
        <label className="bd-num"><span>Run and Debug lenses above Strategy</span><input type="checkbox" checked={!!d.lens} onChange={(e) => setD({ ...d, lens: e.target.checked })} /></label>
      </div> : null}
      {show("Keybindings") ? <div className="bd-nums">
        <label className="bd-num"><span>Editor keys</span><Segmented<string> label="Editor keys" value={d.keymap ?? "usual"} onChange={(k) => setD({ ...d, keymap: k === "usual" ? undefined : (k as "vim" | "emacs") })} options={[{ value: "usual", label: "Usual" }, { value: "vim", label: "Vim" }, { value: "emacs", label: "Emacs" }]} /></label>
        <div className="bd-num"><span>From VS Code</span><button type="button" className="btn sm" onClick={() => { const i = document.createElement("input"); i.type = "file"; i.accept = ".json,.jsonc"; i.onchange = () => void i.files?.[0]?.text().then((t) => { try { const { keys, left } = fromVsCode(t); setD({ ...d, keys: { ...d.keys, ...keys } }); toast.success(`${Object.keys(keys).length} taken over${left ? `, ${left} have no match here` : ""}`); } catch { toast.error("This is not a keybindings.json"); } }); i.click(); }}>Choose keybindings.json</button></div>
        <div className="bd-num"><div className="bd-keys">
          <div className="km-bar"><input className="input" aria-label="Search shortcuts" type="search" placeholder="Search" value={kq} onChange={(e) => setKq(e.target.value)} /><button type="button" className="btn" onClick={() => setD({ ...d, keys: {} })}>Reset</button></div>
          {FIXED.filter(([, l, k]) => `${l} ${k}`.toLowerCase().includes(kq.toLowerCase())).map(([kid, l, k]) => <div key={kid} className="km-fixed"><span>{l}</span><kbd>{k}</kbd></div>)}
          {REBINDABLE.filter(([kid, l]) => `${l} ${d.keys?.[kid] ?? ""}`.toLowerCase().includes(kq.toLowerCase())).map(([kid, l]) => { const v = d.keys?.[kid] ?? "", c = conflictWith(kid, v, d.keys ?? {}), cl = c && (FIXED.find((f) => f[0] === c)?.[1] ?? REBINDABLE.find((r) => r[0] === c)?.[1]); return (
          <label key={kid}><span>{l}</span><input className="input" aria-label={`Shortcut for ${l}`} aria-invalid={!!c} placeholder="default" value={v} onChange={(e) => setD({ ...d, keys: { ...d.keys, [kid]: e.target.value } })} />{c && <em className="km-conflict">Used by {cl}</em>}</label>); })}</div></div>
      </div> : null}
      {show("New strategy") ? <div className="rb-body">
        <FieldSection title="Exits" add="Add an exit" fields={EXITS} values={exits} off={0} onChange={(v) => setD({ ...d, exits: v as Values })} />
        <Section title="Sizing">
          <Row label="Position size"><select className="input" aria-label="Position size" value={sizing.mode} onChange={(e) => setD({ ...d, sizing: { ...sizing, mode: e.target.value } })}>
            <option value="equal">Equal share</option><option value="pct_equity">% of equity</option><option value="risk">Risk per trade</option><option value="vol_target">Volatility target</option><option value="score">Weight by score</option><option value="kelly">Kelly, capped</option></select></Row>
          <Row label="Value"><Num label="Sizing value" value={sizing.value} onChange={(v) => setD({ ...d, sizing: { ...sizing, value: v ?? 0 } })} /></Row>
          <Row label="Max positions"><Num label="Max positions" value={sizing.max_positions} onChange={(v) => setD({ ...d, sizing: { ...sizing, max_positions: v ?? 0 } })} /></Row>
        </Section>
      </div> : null}
      {show("Profiles") ? <>
      <h3>Profiles</h3>
      <div className="bd-nums">
        {profiles.map((p) => <div key={p.name} className="bd-num"><span>{p.name}</span><span className="bd-row-acts">
          <button type="button" className="btn sm" onClick={() => applyProfile(p)}>Apply</button>
          <button type="button" className="icon-btn" aria-label={`Delete profile ${p.name}`} onClick={() => setProfiles((all) => all.filter((x) => x.name !== p.name))}><Trash2 size={14} /></button></span></div>)}
        <form className="bd-num" onSubmit={(e) => { e.preventDefault(); const i = e.currentTarget.elements.namedItem("profile") as HTMLInputElement, n = i.value.trim(); if (n) { saveProfile(n); i.value = ""; } }}>
          <input name="profile" className="input" placeholder="Name this setup" aria-label="Profile name" /><button className="btn sm primary">Save everything as profile</button></form>
      </div>
      </> : null}
      {q ? null : sections.map(([n, node]) => (page === n ? <div key={n} className="bd-set-extra">{node}</div> : null))}
      </div></div>
      <div className="bd-set-ft">
        {page === "New strategy" && !q ? <button className="btn" onClick={() => setD({ ...d, exits: spec.exits, sizing: spec.sizing })}>Use this strategy's</button> : null}
        <button className="btn" onClick={() => ref.current?.close()}>Cancel</button>
        <button className="btn primary" onClick={save}>Save</button>
      </div>
      </div>
    </dialog>
  );
}
