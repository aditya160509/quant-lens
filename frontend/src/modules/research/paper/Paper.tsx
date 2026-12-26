"use client";

import { useQuery } from "@tanstack/react-query";
import { TableKit } from "@tiptap/extension-table";
import Placeholder from "@tiptap/extension-placeholder";
import { EditorContent, useEditor, useEditorState, type Editor, type JSONContent } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { BarChart3, ChevronRight, Download, Hash, History, ListChecks, Plus, Redo2, Table2, Undo2 } from "@/kit/icons";
import { MenuItem, Tabs } from "@/workspace/ui";
import { BASE, call, save, useCurrentTable, useDo, useMeta, useTable, type Project, type RunRow } from "../api";
import { ago, show } from "../format";
import { hrefOf } from "../pages";
import { Busy, Menu, Nothing } from "../parts";
import { openRun } from "../home/Home";
import { NODES, PaperDesk, partKey, type Desk } from "./nodes";

type Setup = Record<string, string | number | boolean | null>;
type Doc = { doc: JSONContent; setup: Setup; updated: number };
type Side = "pages" | "results" | "setup" | "check";

export function Paper({ project }: { project: Project }) {
  const paper = useQuery({ queryKey: ["research", "paper", project.id], queryFn: () => call<Doc>("GET", `/projects/${project.id}/paper`), staleTime: 0, refetchOnWindowFocus: false });
  if (paper.isLoading) return <Busy />;
  if (!paper.data) return <Nothing said="The paper could not be opened."><button type="button" className="btn" onClick={() => void paper.refetch()}>Try again</button></Nothing>;
  return <Desk0 key={`${project.id}:${paper.dataUpdatedAt}`} project={project} start={paper.data} reload={() => void paper.refetch()} />;
}

/** Tables and charts numbered as the printed paper numbers them. */
function number(doc: JSONContent, chapters: boolean, college: boolean) {
  const out = new Map<string, string>(); let ch = 0, t = 0, f = 0;
  const walk = (n: JSONContent) => {
    if (n.type === "heading" && chapters && n.attrs?.level === 1) { ch++; t = f = 0; }
    if (n.type === "table") t++;
    if (n.type === "exhibit") { const chart = String(n.attrs?.part).startsWith("chart"), no = chart ? ++f : ++t, k = partKey(n.attrs?.run as string, n.attrs?.part as string); if (!out.has(k)) out.set(k, `${chart ? (college ? "Chart" : "Figure") : "Table"} ${chapters && ch ? `${ch}.` : ""}${no}`); }
    n.content?.forEach(walk);
  };
  walk(doc);
  return out;
}

function Desk0({ project, start, reload }: { project: Project; start: Doc; reload: () => void }) {
  const act = useDo(), router = useRouter(), [setup, setSetup] = useState(start.setup), [side, setSide] = useState<Side>("pages"), [state, setState] = useState<"saved" | "saving" | "failed">("saved"), [doc, setDoc] = useState(start.doc), [saved, setSaved] = useState(start.updated);
  const seen = useRef(start.updated), wait = useRef<ReturnType<typeof setTimeout> | undefined>(undefined), latest = useRef({ doc: start.doc, setup: start.setup }), dirty = useRef(false), busy = useRef<Promise<void> | null>(null), word = useRef<HTMLInputElement>(null);
  const refs = useQuery({ queryKey: ["research", "refs", project.id], queryFn: () => call<{ refs: { key: string; short: string }[] }>("GET", `/projects/${project.id}/refs`).then((r) => new Map(r.refs.map((x) => [x.key, x.short]))).catch(() => new Map<string, string>()), staleTime: 60_000 });

  const push = useCallback(async () => {
    if (busy.current) await busy.current;
    if (!dirty.current) return;
    dirty.current = false; setState("saving");
    busy.current = call<{ updated: number }>("PUT", `/projects/${project.id}/paper`, { ...latest.current, seen: seen.current }).then((r) => { seen.current = r.updated; setSaved(r.updated); setState("saved"); void act.fresh("projects"); }, (e: Error) => { dirty.current = true; setState("failed"); toast.error(e.message); }).finally(() => { busy.current = null; });
    await busy.current;
  }, [project.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const change = useCallback((next: Partial<{ doc: JSONContent; setup: Setup }>) => { latest.current = { ...latest.current, ...next }; dirty.current = true; setState("saving"); clearTimeout(wait.current); wait.current = setTimeout(() => void push(), 900); }, [push]);
  // Leaving the page or closing the window saves what is not saved yet.
  useEffect(() => { const out = () => { if (dirty.current) navigator.sendBeacon?.(`${BASE}/projects/${project.id}/paper/leave`, new Blob([JSON.stringify({ ...latest.current, seen: seen.current })], { type: "application/json" })); }; window.addEventListener("pagehide", out); return () => { window.removeEventListener("pagehide", out); clearTimeout(wait.current); void push(); }; }, [project.id, push]);

  const editor = useEditor({
    extensions: [StarterKit.configure({ heading: { levels: [1, 2, 3] }, link: { openOnClick: false } }), TableKit.configure({ table: { resizable: false } }), Placeholder.configure({ placeholder: ({ node }) => (node.type.name === "heading" ? "Heading" : "Write here") }), ...NODES],
    content: start.doc, immediatelyRender: false,
    onUpdate: ({ editor: e }) => { const d = e.getJSON(); setDoc(d); change({ doc: d }); },
    editorProps: { attributes: { class: "rs-doc", "aria-label": "The paper", spellcheck: "true" } },
  }, []);

  const college = setup.template === "college" || !setup.template, chapters = college || setup.template === "thesis";
  const labels = useMemo(() => number(doc, chapters, college), [doc, chapters, college]);
  const desk = useMemo<Desk>(() => ({ project, labels, refs: refs.data ?? new Map(), openRun: (id) => { const r = project.runs.find((x) => x.id === id); if (r) { openRun(project.id, r); router.push(hrefOf(r.page, `/${r.study}`)); } } }), [project, labels, refs.data, router]);
  const set = (k: string, v: string | number | boolean) => { const s = { ...setup, [k]: v }; setSetup(s); change({ setup: s }); };
  const file = async (kind: string) => { clearTimeout(wait.current); await push(); await save(`/projects/${project.id}/paper.${kind}?save=true`); };

  return (
    <PaperDesk value={desk}>
      <div className="rs-desk">
        <header className="rs-bar rs-pad-x">{editor ? <Tools editor={editor} project={project} refs={refs.data} /> : null}<span className="rs-gap" />
          <span className="rs-faint rs-saved" role="status">{state === "saved" ? "Saved" : state === "saving" ? "Saving" : "Not saved"}</span>
          <input ref={word} type="file" hidden accept=".docx" onChange={(e) => { const f = e.target.files?.[0]; if (f) { const form = new FormData(); form.append("file", f); clearTimeout(wait.current); void push().then(() => call("POST", `/projects/${project.id}/paper/word`, form)).then(() => { dirty.current = false; toast.success("Opened. The paper as it was is among the earlier versions"); reload(); }, act.tell); } e.target.value = ""; }} />
          <Versions project={project} reload={reload} onWord={() => word.current?.click()} />
          <Menu className="btn primary" width={200} label={<><Download size={14} />Save as</>}><MenuItem onClick={() => void file("pdf")}>PDF</MenuItem><MenuItem onClick={() => void file("docx")}>Word</MenuItem><MenuItem onClick={() => void file("tex")}>LaTeX, with its figures</MenuItem><hr /><MenuItem onClick={() => void file("pptx")}>Slides for the viva</MenuItem></Menu></header>
        <div className="rs-desk-b">
          <div className="rs-scroll rs-paper"><EditorContent editor={editor} /></div>
          <aside className="rs-right wide">
            <Tabs<Side> value={side} onChange={setSide} tabs={[{ id: "pages", label: "Pages" }, { id: "results", label: "Results" }, { id: "setup", label: "Layout" }, { id: "check", label: "Check" }]} />
            <div className="rs-right-b">{side === "pages" ? <Pages project={project.id} at={saved} /> : side === "results" ? <Results project={project} editor={editor} reload={reload} before={push} /> : side === "setup" ? <Layout setup={setup} set={set} /> : <CheckIt project={project} at={saved} editor={editor} open={desk.openRun} />}</div>
          </aside>
        </div>
      </div>
    </PaperDesk>
  );
}

function Tools({ editor, project, refs }: { editor: Editor; project: Project; refs?: Map<string, string> }) {
  const s = useEditorState({ editor, selector: ({ editor: e }) => ({ level: e.isActive("heading") ? (e.getAttributes("heading").level as number) : 0, bold: e.isActive("bold"), italic: e.isActive("italic"), under: e.isActive("underline"), list: e.isActive("bulletList"), nums: e.isActive("orderedList"), table: e.isActive("table"), undo: e.can().undo(), redo: e.can().redo() }) });
  const go = () => editor.chain().focus(), key = (on: boolean, label: string, run: () => void, body: React.ReactNode) => <button type="button" className="btn icon sm ghost" aria-pressed={on} aria-label={label} title={label} onMouseDown={(e) => e.preventDefault()} onClick={run}>{body}</button>;
  const add = (n: JSONContent) => go().insertContent(n).run();
  return <div className="rs-tools">
    <select className="input sm" aria-label="Style" value={s.level} onChange={(e) => { const l = Number(e.target.value); if (l) go().setHeading({ level: l as 1 }).run(); else go().setParagraph().run(); }}><option value={0}>Text</option><option value={1}>Chapter</option><option value={2}>Section</option><option value={3}>Part</option></select>
    {key(s.bold, "Bold", () => go().toggleBold().run(), <b>B</b>)}{key(s.italic, "Italic", () => go().toggleItalic().run(), <i>I</i>)}{key(s.under, "Underline", () => go().toggleUnderline().run(), <u>U</u>)}
    {key(s.list, "List", () => go().toggleBulletList().run(), <ListChecks size={14} />)}{key(s.nums, "Numbered list", () => go().toggleOrderedList().run(), <Hash size={14} />)}
    <Menu className="btn sm" width={250} label={<><Plus size={13} />Insert</>}>
      <MenuItem onClick={() => add({ type: "mathBlock", attrs: { tex: "" } })}>Equation</MenuItem><MenuItem onClick={() => add({ type: "math", attrs: { tex: "" } })}>Symbol in the line</MenuItem>
      <MenuItem icon={<Table2 size={14} />} onClick={() => go().insertTable({ rows: 3, cols: 3, withHeaderRow: true }).run()}>Table by hand</MenuItem>
      <MenuItem onClick={() => go().toggleBlockquote().run()}>Quotation</MenuItem><MenuItem onClick={() => add({ type: "pageBreak" })}>New page</MenuItem>
      {refs?.size ? <><hr /><div className="hd">Cite</div>{[...refs].slice(0, 40).map(([k, v]) => <MenuItem key={k} onClick={() => add({ type: "cite", attrs: { ids: [k], page: "" } })}>{v}</MenuItem>)}</> : null}
      {project.runs.length ? null : <p className="rs-faint rs-pad">Results come here once you have run a study</p>}</Menu>
    {s.table ? <Menu className="btn sm ghost" width={180} label="Table">{([["Row below", () => go().addRowAfter().run()], ["Column after", () => go().addColumnAfter().run()], ["Take out the row", () => go().deleteRow().run()], ["Take out the column", () => go().deleteColumn().run()], ["Take out the table", () => go().deleteTable().run()]] as const).map(([n, f]) => <MenuItem key={n} onClick={f}>{n}</MenuItem>)}</Menu> : null}
    <button type="button" className="btn icon sm ghost" aria-label="Undo" disabled={!s.undo} onClick={() => go().undo().run()}><Undo2 size={14} /></button><button type="button" className="btn icon sm ghost" aria-label="Redo" disabled={!s.redo} onClick={() => go().redo().run()}><Redo2 size={14} /></button>
  </div>;
}

/** The printed pages, set again after each save. The old ones stay until the new are ready. */
function Pages({ project, at }: { project: string; at: number }) {
  const got = useQuery({ queryKey: ["research", "pages", project, at], queryFn: () => call<{ mark: string; pages: number }>("GET", `/projects/${project}/paper/pages`), staleTime: Infinity, placeholderData: (old) => old, retry: false });
  if (got.isError) return <p className="rs-warn" role="alert">{got.error.message}</p>;
  if (!got.data) return <Busy said="Setting the pages" />;
    // oxlint-disable-next-line next/no-img-element -- made by our own server or cell, at the size it is shown
  return <div className="rs-pages">{Array.from({ length: got.data.pages }, (_, i) => <img key={i} alt={`Page ${i + 1}`} loading="lazy" src={`${BASE}/projects/${project}/paper/pages/${got.data.mark}/${i}.png`} />)}</div>;
}

function Results({ project, editor, reload, before }: { project: Project; editor: Editor | null; reload: () => void; before: () => Promise<void> }) {
  const [open, setOpen] = useState<string | null>(null), [chapter, setChapter] = useState(false);
  const add = (n: JSONContent) => { editor?.chain().focus().insertContent(n).run(); };
  if (chapter) return <Chapter project={project} close={() => setChapter(false)} done={reload} before={before} />;
  const row = (r: RunRow) => <li key={r.id} data-open={open === r.id || undefined}>
    <button type="button" className="rs-res" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}><ChevronRight size={12} /><span><b>{r.title || r.name}</b><em>{r.said}</em></span></button>
    {open === r.id ? <div className="rs-parts">
      {r.tables.map((t) => <button key={t.id} type="button" className="rs-part" onClick={() => add({ type: "exhibit", attrs: { run: r.id, part: `table:${t.id}`, caption: "" } })}><Table2 size={13} />{t.title}</button>)}
      {r.charts.map((c) => <button key={c.id} type="button" className="rs-part" onClick={() => add({ type: "exhibit", attrs: { run: r.id, part: `chart:${c.id}`, caption: "" } })}><BarChart3 size={13} />{c.title}</button>)}
      {Object.entries(r.facts).slice(0, 14).map(([k, f]) => <button key={k} type="button" className="rs-part" title="A number that follows its result" onClick={() => add({ type: "number", attrs: { run: r.id, fact: k, as: null } })}><Hash size={13} />{f.label}<em>{show(f.value, f.as)}</em></button>)}
      {r.tables.slice(0, 1).map((t) => <button key={`ref${t.id}`} type="button" className="rs-part" onClick={() => add({ type: "ref", attrs: { run: r.id, part: `table:${t.id}` } })}><ChevronRight size={13} />The words &quot;Table …&quot; for {t.title}</button>)}</div> : null}</li>;
  return <>
    {project.tables.length ? <button type="button" className="btn" onClick={() => setChapter(true)}>Write the analysis chapter</button> : null}
    {project.runs.length ? <ul className="rs-reslist">{project.runs.map(row)}</ul> : <p className="rs-faint">No results yet. They come here when you run a study.</p>}
  </>;
}

/** A table, chart and reading for each question, then each objective with its test, then the findings. */
function Chapter({ project, close, done, before }: { project: Project; close: () => void; done: () => void; before: () => Promise<void> }) {
  const table = useTable(useCurrentTable(project)).data, act = useDo(), meta = useMeta(), [busy, setBusy] = useState(false), [replace, setReplace] = useState(true);
  const ask = (table?.columns ?? []).filter((c) => c.kind === "group" || c.kind === "yesno" || (c.kind === "scale" && !c.from)), past = project.runs.filter((r) => r.table === table?.id && r.study !== "answers" && !r.mark);
  const asked = (r: RunRow) => (table?.aims ?? []).find((a) => a.study === r.study && Object.entries(a.settings).every(([k, v]) => JSON.stringify(v) === JSON.stringify(r.options[k])))?.said;
  const aims = [...past.map((r) => ({ said: r.title || asked(r) || r.name, study: r.study, settings: r.options })), ...(table?.aims ?? []).filter((a) => !past.some((r) => r.study === a.study))];
  const [qs, setQs] = useState<Set<string> | null>(null), [as, setAs] = useState<Set<number> | null>(null), q = qs ?? new Set(ask.map((c) => c.key)), a = as ?? new Set(aims.map((_, i) => i)), flip = <T,>(s: Set<T>, v: T) => { const n = new Set(s); if (!n.delete(v)) n.add(v); return n; };
  const go = async () => {
    setBusy(true);
    try { await before(); const r = await call<{ added: number; failed: string[] }>("POST", `/projects/${project.id}/chapter`, { table: table?.id, questions: ask.filter((c) => q.has(c.key)).map((c) => c.key), aims: aims.filter((_, i) => a.has(i)), replace }); toast.success(`${r.added} parts written`); r.failed.forEach((f) => toast(f, { duration: 9000 })); await act.fresh("project"); done(); }
    catch (e) { act.tell(e); } finally { setBusy(false); }
  };
  if (!table) return <Busy />;
  return <section className="rs-chapter"><h3>Questions</h3><ul>{ask.map((c) => <li key={c.key}><label><input type="checkbox" checked={q.has(c.key)} onChange={() => setQs(flip(q, c.key))} />{c.label}</label></li>)}</ul>
    <h3>Objectives</h3><ul>{aims.map((x, i) => <li key={i}><label><input type="checkbox" checked={a.has(i)} onChange={() => setAs(flip(a, i))} /><span>{x.said}<em>{meta.data?.studies.find((s) => s.id === x.study)?.method}</em></span></label></li>)}</ul>
    <label className="rs-flag"><span>Replace what is in that chapter now</span><button type="button" className="toggle" aria-pressed={replace} aria-label="Replace what is in that chapter now" onClick={() => setReplace(!replace)} /></label>
    <div className="rs-row"><button type="button" className="btn primary" disabled={busy || (!q.size && !a.size)} onClick={() => void go()}>{busy ? "Writing" : "Write it"}</button><button type="button" className="btn ghost" onClick={close}>Cancel</button></div></section>;
}

const FRONT = [["title", "Title"], ["author", "Your name"], ["roll", "Roll number"], ["guide", "Guide"], ["college", "College"], ["university", "University"], ["degree", "Degree"], ["year", "Year"]] as const;

function Layout({ setup, set }: { setup: Setup; set: (k: string, v: string | number | boolean) => void }) {
  const meta = useMeta(), [q, setQ] = useState(""), styles = useQuery({ queryKey: ["research", "styles", q], queryFn: () => call<{ styles: { id: string; name: string }[] }>("GET", `/styles?q=${encodeURIComponent(q)}`).then((r) => r.styles), enabled: q.length > 1, staleTime: Infinity });
  const text = (k: string, n: string, long = false) => <label key={k} className="field"><span>{n}</span>{long ? <textarea className="input" rows={5} value={String(setup[k] ?? "")} onChange={(e) => set(k, e.target.value)} /> : <input className="input" value={String(setup[k] ?? "")} onChange={(e) => set(k, e.target.value)} />}</label>;
  const pick = (k: string, n: string, start: string, list: [string, string][]) => <label className="field"><span>{n}</span><select className="input" value={String(setup[k] ?? start)} onChange={(e) => set(k, /^\d/.test(e.target.value) ? Number(e.target.value) : e.target.value)}>{list.map(([v, t]) => <option key={v} value={v}>{t}</option>)}</select></label>;
  const t = String(setup.template ?? "college"), full = t === "college" || t === "thesis";
  return <div className="rs-form">
    {pick("template", "Kind of paper", "college", (meta.data?.templates ?? []).map((x) => [x.id, x.name]))}
    {FRONT.filter(([k]) => full || ["title", "author", "college"].includes(k)).map(([k, n]) => text(k, k === "college" && !full ? "Where you work or study" : n))}
    {text("abstract", "Abstract", true)}{full ? text("thanks", "Acknowledgement", true) : null}
    <div className="field"><span>Citation style</span><input className="input" value={q} placeholder={String(setup.style ?? (full ? "apa" : "chicago-author-date"))} aria-label="Find a citation style" onChange={(e) => setQ(e.target.value)} />{styles.data ? <ul className="rs-asks">{styles.data.slice(0, 8).map((s) => <li key={s.id}><button type="button" onClick={() => { set("style", s.id); setQ(""); }}><span>{s.name}</span></button></li>)}</ul> : null}</div>
    <div className="rs-two-f">{pick("font", "Font", "Times New Roman", [["Times New Roman", "Times New Roman"], ["Arial", "Arial"], ["Computer Modern", "Computer Modern"]])}{pick("size", "Size", "12", [["10", "10"], ["11", "11"], ["12", "12"], ["13", "13"]])}
      {pick("spacing", "Lines", "1.5", [["1", "Single"], ["1.25", "1.25"], ["1.5", "1.5"], ["2", "Double"]])}{pick("left", "Left margin", "1.5", [["1", "1 inch"], ["1.25", "1.25 inch"], ["1.5", "1.5 inch"]])}
      {pick("paper", "Sheet", "a4", [["a4", "A4"], ["letter", "Letter"]])}{pick("under", "In brackets", "se", [["se", "Standard error"], ["t", "t-value"]])}</div>
    <div className="rs-flag"><span>Stars for significance</span><button type="button" className="toggle" aria-label="Stars for significance" aria-pressed={setup.stars !== false} onClick={() => set("stars", setup.stars === false)} /></div>
  </div>;
}

function CheckIt({ project: whole, at, editor, open }: { project: Project; at: number; editor: Editor | null; open: (run: string) => void }) {
  const project = whole.id, viva = useQuery({ queryKey: ["research", "viva", project, whole.updated], queryFn: () => call<{ questions: { q: string; a: string; run: string | null }[] }>("GET", `/projects/${project}/questions`).then((r) => r.questions), staleTime: 60_000 });
  const put = (what: "method" | "limits") => void call<Record<string, string[]>>("GET", `/projects/${project}/paragraphs`).then((r) => { const list = r[what] ?? []; if (!list.length) { toast("There is nothing to write yet"); return; } editor?.chain().focus().insertContent(what === "method" ? list.map((t) => ({ type: "paragraph", content: [{ type: "text", text: t }] })) : [{ type: "bulletList", content: list.map((t) => ({ type: "listItem", content: [{ type: "paragraph", content: [{ type: "text", text: t }] }] })) }]).run(); toast.success("Put in where the cursor was"); });
  const got = useQuery({ queryKey: ["research", "look", project, at], queryFn: () => call<{ notes: string[]; words: number; exhibits: { label: string; caption: string }[] }>("GET", `/projects/${project}/paper/look`), staleTime: Infinity, placeholderData: (old) => old });
  if (!got.data) return <Busy />;
  return <><p>{got.data.words.toLocaleString("en-US")} words, {got.data.exhibits.length} tables and charts.</p>{got.data.notes.length ? <ul className="rs-faults">{got.data.notes.map((n) => <li key={n} data-level={2}><p>{n}</p></li>)}</ul> : <p className="rs-faint">Nothing is wrong with the numbers, tables or citations.</p>}
    <section><h3>Written from what you did</h3><div className="rs-row"><button type="button" className="btn sm" onClick={() => put("method")}>Put in the method</button><button type="button" className="btn sm" onClick={() => put("limits")}>Put in the limits</button></div></section>
    {viva.data?.length ? <section><h3>What you may be asked</h3><div className="rs-viva">{viva.data.map((v, i) => <details key={i}><summary>{v.q}</summary><p>{v.a}</p>{v.run ? <button type="button" className="link" onClick={() => open(v.run!)}>Open the result</button> : null}</details>)}</div></section> : null}</>;
}

function Versions({ project, reload, onWord }: { project: Project; reload: () => void; onWord: () => void }) {
  const got = useQuery({ queryKey: ["research", "versions", project.id, project.updated], queryFn: () => call<{ versions: { id: number; words: number; at: number }[] }>("GET", `/projects/${project.id}/paper/versions`).then((r) => r.versions), staleTime: 30_000 });
  return <Menu className="btn icon ghost" title="Earlier versions" width={240} label={<History size={15} />}><MenuItem onClick={onWord}>Open a Word file here</MenuItem><hr /><div className="hd">Go back to</div>{got.data?.length ? got.data.slice(0, 40).map((v) => <MenuItem key={v.id} hint={`${v.words.toLocaleString("en-US")} words`} onClick={() => void call("POST", `/projects/${project.id}/paper/versions/${v.id}`).then(() => { toast.success("Back to that version. The one you left is kept too"); reload(); })}>{ago(v.at)}</MenuItem>) : <p className="rs-faint rs-pad">No earlier version yet</p>}</Menu>;
}
