"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { Check, Download, FileText, MoreHorizontal, Plus, Search, Table2, Trash2, Upload, X } from "@/kit/icons";
import { Dot, MenuItem, Segmented, Tabs } from "@/workspace/ui";
import { call, save, useDo, type Project } from "../api";
import { Busy, EditText, Menu, Nothing } from "../parts";
import { copy } from "../study/AnswerView";
import type { Mark } from "./Reader";

const Reader = dynamic(() => import("./Reader").then((m) => m.Reader), { ssr: false, loading: () => <Busy /> });

type Csl = { title?: string; author?: { family?: string; given?: string; literal?: string }[]; "container-title"?: string; DOI?: string; URL?: string; volume?: string; issue?: string; page?: string; issued?: { "date-parts": number[][] }; type?: string };
type Mine = Partial<Record<"why" | "note" | "question" | "data" | "years" | "method" | "result" | "size" | "view" | "state", string>> & { tags?: string[]; marks?: Mark[] };
type About = { alex?: string; abstract?: string; free?: string | null; cited?: number; withdrawn?: boolean };
export type Ref = { id: string; key: string; csl: Csl; short: string; year: number | null; mine: Mine; about: About; pdf: boolean; created: number };
type Found = About & { csl: Csl };
const STATES = [["to read", "To read"], ["reading", "Reading"], ["read", "Read"]] as const;
const COLUMNS = [["question", "Question"], ["data", "Data"], ["years", "Years"], ["method", "Method"], ["result", "Result"], ["size", "Size"], ["view", "My view"]] as const;
const names = (c: Csl) => (c.author ?? []).map((a) => a.family ?? a.literal ?? "").slice(0, 4).join(", ") + ((c.author?.length ?? 0) > 4 ? " and others" : ""), yearOf = (c: Csl) => c.issued?.["date-parts"]?.[0]?.[0] ?? "";

/** Papers on the left, the open one in the middle, what the reader made of it on the right. Or all of them as one table. */
export function Library({ project }: { project: Project }) {
  const act = useDo(), key = ["research", "library", project.id], list = useQuery({ queryKey: key, queryFn: () => call<{ refs: Ref[] }>("GET", `/projects/${project.id}/refs`).then((r) => r.refs), staleTime: 30_000 });
  const [open, setOpen] = useState<string | null>(null), [view, setView] = useState<"papers" | "table">("papers"), [q, setQ] = useState(""), [adding, setAdding] = useState(false), [near, setNear] = useState<{ title: string; path: string } | null>(null), [checked, setChecked] = useState<{ id: string; said: string[]; fix: Partial<Csl> }[] | null>(null), [busy, setBusy] = useState("");
  const input = useRef<HTMLInputElement>(null), refs = useMemo(() => list.data ?? [], [list.data]), one = refs.find((r) => r.id === open);
  const deep = useQuery({ queryKey: ["research", "libsearch", project.id, q], enabled: q.trim().length > 2, queryFn: () => call<{ found: { id: string; hits: { where: string; page: number | null; text: string }[] }[] }>("GET", `/projects/${project.id}/refs/search?q=${encodeURIComponent(q)}`).then((r) => new Map(r.found.map((f) => [f.id, f.hits]))), placeholderData: (o) => o });
  const again = () => Promise.all([act.fresh("library", "refs", "project")]);
  const files = async (all: FileList | File[]) => {
    for (const f of [...all]) { setBusy(`Reading ${f.name}`); const form = new FormData(); form.append("file", f); try { const r = await call<{ ref?: Ref; added?: number }>("POST", `/projects/${project.id}/refs/file`, form); if (r.ref) setOpen(r.ref.id); else toast.success(`${r.added} papers added`); } catch (e) { act.tell(e); } }
    setBusy(""); void again();
  };
  const change = async (id: string, body: { mine?: Mine; csl?: Partial<Csl> }) => { act.client.setQueryData<Ref[]>(key, (o) => o?.map((r) => (r.id === id ? { ...r, mine: { ...r.mine, ...body.mine }, csl: { ...r.csl, ...body.csl } } : r))); try { await call("PATCH", `/refs/${id}`, body); if (body.csl) void again(); } catch (e) { act.tell(e); void again(); } };
  const keep = async (f: Found, why = "") => { try { const r = await call<Ref>("POST", `/projects/${project.id}/refs`, { csl: f.csl, about: { alex: f.alex, abstract: f.abstract, free: f.free, cited: f.cited, withdrawn: f.withdrawn }, why }); await again(); toast.success(`Added ${r.short}`); return r; } catch (e) { act.tell(e); return null; } };
  const check = async () => { setBusy("Checking each reference"); try { const r = await call<{ refs: { id: string; said: string[]; fix: Partial<Csl> }[] }>("POST", `/projects/${project.id}/refs/check`); setChecked(r.refs); const bad = r.refs.filter((x) => x.said.length).length; toast[bad ? "error" : "success"](bad ? `${bad} of ${r.refs.length} need a look` : "Every reference is on record"); void again(); } catch (e) { act.tell(e); } setBusy(""); };
  const shown = q.trim().length > 2 ? refs.filter((r) => deep.data?.has(r.id) || `${r.short} ${r.csl.title}`.toLowerCase().includes(q.toLowerCase())) : refs, wrong = new Map(checked?.filter((c) => c.said.length).map((c) => [c.id, c]));

  if (list.isLoading) return <Busy />;
  return (
    <div className="rs-desk" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); if (e.dataTransfer.files.length) void files(e.dataTransfer.files); }}>
      <header className="rs-bar rs-pad-x">
        <Segmented<"papers" | "table"> label="View" value={view} onChange={setView} options={[{ value: "papers", label: "Papers" }, { value: "table", label: "Literature table" }]} />
        <label className="search-in rs-find"><Search size={13} /><input value={q} placeholder="Which paper said that?" aria-label="Search every PDF, mark and note" onChange={(e) => setQ(e.target.value)} /></label>
        {busy ? <Busy said={busy} /> : null}<span className="rs-gap" />
        <button type="button" className="btn primary" onClick={() => { setNear(null); setAdding(true); }}><Plus size={14} />Add</button>
        <Menu className="btn icon ghost" title="More" width={240} label={<MoreHorizontal size={16} />}><MenuItem icon={<Check size={14} />} disabled={!refs.length} onClick={() => void check()}>Check every reference</MenuItem><MenuItem icon={<Search size={14} />} disabled={!refs.length} onClick={() => { setNear({ title: "New in the last 30 days", path: `/projects/${project.id}/refs/fresh` }); setAdding(true); }}>What is new on this</MenuItem><hr />
          <MenuItem icon={<Upload size={14} />} onClick={() => input.current?.click()}>Bring in Zotero, Mendeley or PDFs</MenuItem><MenuItem icon={<Download size={14} />} disabled={!refs.length} onClick={() => void save(`/projects/${project.id}/refs.bib`)}>Save as BibTeX</MenuItem></Menu>
        <input ref={input} type="file" hidden multiple accept=".pdf,.bib,.ris,.json,.txt" onChange={(e) => { if (e.target.files) void files(e.target.files); e.target.value = ""; }} />
      </header>
      {adding ? <Find near={near} have={refs} onKeep={keep} onNear={setNear} onClose={() => setAdding(false)} onFiles={() => input.current?.click()} />
        : !refs.length ? <Nothing said="Drop PDFs or a Zotero file here, or add a paper by its title."><button type="button" className="btn" onClick={() => setAdding(true)}>Add a paper</button></Nothing>
          : view === "table" ? <LitTable refs={shown} change={change} onOpen={(id) => { setOpen(id); setView("papers"); }} />
            : <div className="rs-lib" data-open={one ? true : undefined}>
              <ul className="rs-papers">{shown.map((r) => <li key={r.id}><button type="button" aria-current={r.id === open} onClick={() => setOpen(r.id)}><b>{r.short}</b><span>{r.csl.title}</span>
                {wrong.has(r.id) ? <em className="rs-warn">{wrong.get(r.id)?.said[0]}</em> : r.about.withdrawn ? <em className="rs-warn">Withdrawn</em> : deep.data?.get(r.id)?.[0] && q.trim().length > 2 ? <em>{deep.data.get(r.id)?.[0]?.where}: {deep.data.get(r.id)?.[0]?.text}</em> : r.mine.why ? <em>{r.mine.why}</em> : null}</button></li>)}
                {shown.length ? null : <li className="rs-faint rs-pad">No paper has those words</li>}</ul>
              {one ? <Open key={one.id} paper={one} project={project} change={change} wrong={wrong.get(one.id)} hits={q.trim().length > 2 ? deep.data?.get(one.id) : undefined} onFiles={(f) => { const form = new FormData(); form.append("file", f); setBusy("Reading the PDF"); void call("POST", `/projects/${project.id}/refs/file?to=${one.id}`, form).then(again, act.tell).then(() => setBusy("")); }}
                onNear={(way, title) => { setNear({ title, path: `/papers/${one.about.alex}/${way}` }); setAdding(true); }} onDrop={() => { if (window.confirm(`Take out ${one.short}, with its marks and notes?`)) void call("DELETE", `/refs/${one.id}`).then(() => { setOpen(null); void again(); }, act.tell); }} again={again} />
                : <Nothing said="Choose a paper" />}
            </div>}
    </div>
  );
}

function Find({ near, have, onKeep, onNear, onClose, onFiles }: { near: { title: string; path: string } | null; have: Ref[]; onKeep: (f: Found, why?: string) => Promise<Ref | null>; onNear: (n: null) => void; onClose: () => void; onFiles: () => void }) {
  const [text, setText] = useState(""), [ask, setAsk] = useState("");
  const path = near?.path ?? (ask ? `/papers?q=${encodeURIComponent(ask)}` : ""), got = useQuery({ queryKey: ["research", "found", path], enabled: Boolean(path), queryFn: () => call<{ found: Found[] }>("GET", path).then((r) => r.found), staleTime: 600_000, retry: false });
  const kept = new Set(have.flatMap((r) => [r.about.alex, r.csl.DOI?.toLowerCase()]).filter(Boolean));
  return <div className="rs-scroll"><div className="rs-page">
    <form className="rs-say" onSubmit={(e) => { e.preventDefault(); onNear(null); setAsk(text.trim()); }}><input className="input" autoFocus value={text} placeholder="Title, DOI or link" aria-label="Title, DOI or link" onChange={(e) => setText(e.target.value)} /><button className="btn primary" disabled={text.trim().length < 3}>Find</button><button type="button" className="btn" onClick={onFiles}><Upload size={14} />PDF or Zotero file</button><button type="button" className="btn icon ghost" aria-label="Close" style={{ width: 32 }} onClick={onClose}><X size={14} /></button></form>
    {near ? <h2>{near.title}</h2> : null}
    {got.isFetching ? <div><Busy said="Looking" /></div> : got.error ? <p className="rs-faint" role="alert">{got.error.message}</p> : got.data ? <ul className="rs-found">{got.data.map((f, i) => <li key={f.alex ?? i}><div><b>{f.csl.title}</b><span>{[names(f.csl), yearOf(f.csl), f.csl["container-title"]].filter(Boolean).join(", ")}</span><em>{f.withdrawn ? "Withdrawn. " : ""}Cited {f.cited?.toLocaleString("en-US")} times{f.free ? ", free copy" : ""}</em></div>
      {kept.has(f.alex) || kept.has(f.csl.DOI?.toLowerCase()) ? <span className="rs-faint">In the library</span> : <button type="button" className="btn sm" onClick={() => void onKeep(f)}><Plus size={13} />Add</button>}</li>)}{got.data.length ? null : <li className="rs-faint">Nothing found</li>}</ul>
      : null}
  </div></div>;
}

type Side = "notes" | "table" | "details";

function Open({ paper: p, project, change, wrong, hits, onFiles, onNear, onDrop, again }: { paper: Ref; project: Project; change: (id: string, b: { mine?: Mine; csl?: Partial<Csl> }) => Promise<void>; wrong?: { said: string[]; fix: Partial<Csl> }; hits?: { where: string; page: number | null; text: string }[]; onFiles: (f: File) => void; onNear: (way: string, title: string) => void; onDrop: () => void; again: () => Promise<unknown> }) {
  const act = useDo(), [side, setSide] = useState<Side>("notes"), [at, setAt] = useState({ page: 1, n: 0 }), [busy, setBusy] = useState(false), input = useRef<HTMLInputElement>(null), marks = p.mine.marks ?? [], set = (mine: Mine) => void change(p.id, { mine });
  return <>
    <div className="rs-read">{p.pdf ? <Reader id={p.id} marks={marks} at={at} onMark={(m) => { set({ marks: [...marks, m] }); setSide("notes"); }} />
      : <div className="rs-scroll"><div className="rs-page rs-abs"><h1>{p.csl.title}</h1><p className="rs-faint">{[names(p.csl), p.year, p.csl["container-title"]].filter(Boolean).join(", ")}</p>{p.about.abstract ? <p className="rs-abstract">{p.about.abstract}</p> : null}
        <div className="rs-row">{p.about.free ? <button type="button" className="btn primary" disabled={busy} onClick={() => { setBusy(true); void call("POST", `/refs/${p.id}/free`).then(again, act.tell).then(() => setBusy(false)); }}>{busy ? "Getting it" : "Get the free copy"}</button> : null}<button type="button" className="btn" onClick={() => input.current?.click()}><FileText size={14} />Put its PDF here</button>{p.csl.DOI ? <a className="btn ghost" href={`https://doi.org/${p.csl.DOI}`} target="_blank" rel="noreferrer">Its page</a> : null}</div>
        <input ref={input} type="file" hidden accept=".pdf" onChange={(e) => { const f = e.target.files?.[0]; if (f) onFiles(f); e.target.value = ""; }} /></div></div>}</div>
    <aside className="rs-right"><Tabs<Side> value={side} onChange={setSide} tabs={[{ id: "notes", label: "Notes" }, { id: "table", label: "In the table" }, { id: "details", label: "Details" }]} />
      <div className="rs-right-b">{side === "notes" ? <>
        {wrong ? <section><ul className="rs-faults">{wrong.said.map((s) => <li key={s} data-level={3}><p>{s}</p></li>)}</ul>{Object.keys(wrong.fix).length ? <button type="button" className="btn sm" onClick={() => void change(p.id, { csl: wrong.fix }).then(() => toast.success("Taken from the record"))}>Use what the record says</button> : null}</section> : null}
        <section><Segmented<string> label="Reading" value={p.mine.state ?? "to read"} onChange={(state) => set({ state })} options={STATES.map(([value, label]) => ({ value, label }))} /><EditText multiline label="Why did I keep this?" value={p.mine.why ?? ""} onSave={(why) => set({ why })} /></section>
        {hits?.length ? <section><h3>Found here</h3><ul className="rs-asks">{hits.map((h, i) => <li key={i}><button type="button" onClick={() => h.page && setAt({ page: h.page, n: Date.now() })}><span>{h.where}. {h.text}</span></button></li>)}</ul></section> : null}
        {marks.length ? <section><h3>Marks</h3><ul className="rs-marks">{[...marks].sort((a, b) => a.page - b.page).map((m) => <li key={m.id}><button type="button" className="rs-quote" onClick={() => setAt({ page: m.page, n: Date.now() })}>{m.text}</button><div><EditText multiline label="Note on this" placeholder="Add a note" value={m.note} onSave={(note) => set({ marks: marks.map((x) => (x.id === m.id ? { ...x, note } : x)) })} /><span>p. {m.page}</span><button type="button" className="btn icon sm ghost" aria-label="Take out this mark" onClick={() => set({ marks: marks.filter((x) => x.id !== m.id) })}><X size={12} /></button></div></li>)}</ul></section> : p.pdf ? <p className="rs-faint">Select words in the paper to mark them.</p> : null}
        <section><h3>What I think</h3><textarea className="input rs-think" defaultValue={p.mine.note ?? ""} aria-label="What I think" rows={8} onBlur={(e) => { if (e.target.value !== (p.mine.note ?? "")) set({ note: e.target.value }); }} /></section></>
        : side === "table" ? <div className="rs-form">{COLUMNS.map(([k, n]) => <label key={k} className="field"><span>{n}</span><textarea className="input" rows={k === "years" || k === "size" ? 1 : 2} defaultValue={p.mine[k] ?? ""} onBlur={(e) => { if (e.target.value !== (p.mine[k] ?? "")) set({ [k]: e.target.value }); }} /></label>)}</div>
          : <><section><dl className="rs-kv one">{([["Cite as", p.key], ["Journal", p.csl["container-title"]], ["Volume", p.csl.volume], ["Pages", p.csl.page], ["DOI", p.csl.DOI], ["Cited", p.about.cited?.toLocaleString("en-US")]] as const).filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            <EditText multiline label="Title" value={p.csl.title ?? ""} onSave={(title) => void change(p.id, { csl: { title } })} /></section>
            {p.about.alex ? <section><h3>Follow it</h3><div className="rs-row"><button type="button" className="btn sm" onClick={() => onNear("cited", `Cited by ${p.short}`)}>Whom it cites</button><button type="button" className="btn sm" onClick={() => onNear("citing", `Citing ${p.short}`)}>Who cites it</button><button type="button" className="btn sm" onClick={() => onNear("like", `Like ${p.short}`)}>Like it</button></div></section> : null}
            <section><div className="rs-row"><button type="button" className="btn sm" onClick={() => copy(`@${p.key}`)}>Copy the key</button><button type="button" className="btn sm ghost" onClick={onDrop}><Trash2 size={13} />Take out</button></div></section></>}</div></aside>
  </>;
}

/** What most people keep in Excel: a row for each paper, filled by the reader. */
function LitTable({ refs, change, onOpen }: { refs: Ref[]; change: (id: string, b: { mine: Mine }) => Promise<void>; onOpen: (id: string) => void }) {
  const text = [["Paper", ...COLUMNS.map(([, n]) => n)], ...refs.map((r) => [r.short, ...COLUMNS.map(([k]) => r.mine[k] ?? "")])];
  const html = `<table style="border-collapse:collapse;font-family:'Times New Roman';font-size:10pt">${text.map((r, i) => `<tr>${r.map((c) => `<${i ? "td" : "th"} style="border:1px solid #999;padding:4px;text-align:left;vertical-align:top">${c.replace(/&/g, "&amp;").replace(/</g, "&lt;")}</${i ? "td" : "th"}>`).join("")}</tr>`).join("")}</table>`;
  return <div className="rs-scroll rs-lit"><table className="tbl"><thead><tr><th>Paper<button type="button" className="btn icon sm ghost" title="Copy the table" aria-label="Copy the table" onClick={() => void navigator.clipboard.write([new ClipboardItem({ "text/html": new Blob([html], { type: "text/html" }), "text/plain": new Blob([text.map((r) => r.join("\t")).join("\n")], { type: "text/plain" }) })]).then(() => toast.success("Table copied, paste it into the paper, Word or Excel"))}><Table2 size={13} /></button></th>{COLUMNS.map(([k, n]) => <th key={k}>{n}</th>)}</tr></thead>
    <tbody>{refs.map((r) => <tr key={r.id}><td><button type="button" className="rs-lit-n" onClick={() => onOpen(r.id)}><b>{r.short}</b><span>{r.csl.title}</span>{r.mine.state === "read" ? null : <em><Dot tone={r.mine.state === "reading" ? "warn" : null} /> {r.mine.state ?? "to read"}</em>}</button></td>{COLUMNS.map(([k, n]) => <td key={k}><textarea aria-label={`${n}, ${r.short}`} defaultValue={r.mine[k] ?? ""} rows={2} onBlur={(e) => { if (e.target.value !== (r.mine[k] ?? "")) void change(r.id, { mine: { [k]: e.target.value } }); }} /></td>)}</tr>)}</tbody></table></div>;
}
