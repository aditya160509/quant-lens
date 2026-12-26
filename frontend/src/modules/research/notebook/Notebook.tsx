"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { ArrowDown, ArrowUp, Download, MoreHorizontal, Play, Plus, Star, Trash2, Upload } from "@/kit/icons";
import { MenuItem } from "@/workspace/ui";
import { BASE, call, useCurrentTable, useDo, useMeta, useTable, type Answer, type Project } from "../api";
import { Busy, Menu } from "../parts";
import { AnswerView } from "../study/AnswerView";
import { Code } from "./Code";

type Out = { kind: "text" | "html" | "error"; text?: string; html?: string; line?: number | null } | { kind: "image"; png: string } | { kind: "answer"; run?: string; answer: Answer } | { kind: "line"; line: string; did?: string; error?: string };
type Cell = { id: string; kind: "py" | "sql" | "text" | "do"; code: string; out?: Out[]; star?: boolean };
type Saved = { cells: Cell[] };
const cell = (kind: Cell["kind"] = "py", code = ""): Cell => ({ id: crypto.randomUUID().slice(0, 8), kind, code });
const FIRST = (): Cell[] => [cell("py", "df.describe()"), cell("py", "")];

/** The worker behind one notebook: ask it something and wait for the answer. */
function useWorker() {
  const w = useRef<Worker | null>(null), n = useRef(0), wait = useRef(new Map<number, [(v: unknown) => void, (e: Error) => void]>()), [step, setStep] = useState("");
  const stop = useCallback(() => { w.current?.terminate(); w.current = null; for (const [, no] of wait.current.values()) no(new Error("Stopped")); wait.current.clear(); setStep(""); }, []);
  useEffect(() => stop, [stop]);
  const ask = useCallback(<T,>(m: object) => new Promise<T>((yes, no) => {
    if (!w.current) {
      w.current = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
      w.current.onmessage = (e: MessageEvent<{ id?: number; ok?: boolean; value?: unknown; error?: string; step?: string }>) => { if (e.data.step) { setStep(e.data.step); return; } const p = wait.current.get(e.data.id ?? -1); if (!p) return; wait.current.delete(e.data.id!); if (e.data.ok) p[0](e.data.value); else p[1](new Error(e.data.error)); };
      w.current.onerror = () => { for (const [, f] of wait.current.values()) f(new Error("Python could not start in this browser")); wait.current.clear(); w.current = null; };
    }
    const id = ++n.current; wait.current.set(id, [yes as (v: unknown) => void, no]); w.current.postMessage({ id, ...m });
  }), []);
  return { ask, stop, step, setStep };
}

export function Notebook({ project }: { project: Project }) {
  const act = useDo(), meta = useMeta(), tid = useCurrentTable(project), table = useTable(tid), { ask, stop, step, setStep } = useWorker();
  const [cells, setCells] = useState<Cell[]>(() => (project.state.notebook as Saved | undefined)?.cells ?? FIRST()), [busy, setBusy] = useState<Set<string>>(new Set()), [names, setNames] = useState<Record<string, [string[], string[]]>>({}), [focus, setFocus] = useState<string | null>(null), [on, setOn] = useState(false);
  const live = useRef(cells), begun = useRef<Promise<unknown> | null>(null), input = useRef<HTMLInputElement>(null), timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined), dirty = useRef(false);
  const keep = useCallback(() => { if (!dirty.current) return; dirty.current = false; const small = live.current.map((c) => ({ ...c, out: c.out?.filter((o) => JSON.stringify(o).length < 160_000) })); void act.change(project.id, { state: { notebook: { cells: JSON.stringify(small).length < 380_000 ? small : small.map((c) => ({ ...c, out: undefined })) } } }); }, [project.id]); // eslint-disable-line react-hooks/exhaustive-deps
  const put = useCallback((f: (c: Cell[]) => Cell[]) => { live.current = f(live.current); setCells(live.current); dirty.current = true; clearTimeout(timer.current); timer.current = setTimeout(keep, 1200); }, [keep]);
  useEffect(() => () => { clearTimeout(timer.current); keep(); }, [keep]);

  const start = useCallback(() => {
    begun.current ??= ask({ do: "start", base: new URL(BASE, location.href).toString(), project: project.id, table: tid, tables: project.tables.map((t) => ({ id: t.id, name: t.name, dates: t.id === tid ? table.data?.columns.filter((c) => c.kind === "date").map((c) => c.key) ?? [] : [] })), studies: JSON.stringify(meta.data?.studies.map((s) => ({ study: s.id, question: s.question, settings: s.inputs.map((i) => i.key).join(", ") })) ?? []) })
      .then(() => { setOn(true); setStep(""); }, (e: Error) => { begun.current = null; setStep(""); throw e; });
    return begun.current;
  }, [ask, project, tid, table.data, meta.data, setStep]);

  /** Runs a cell, then every cell that needs what it made, in order. No hidden order: a result always belongs to the text above it. */
  const run = useCallback(async (asked: string[]) => {
    setBusy(new Set(asked));
    try {
      // Stata and SPSS lines are read on the server, on a copy of the table, and depend on nothing else here.
      for (const c of live.current.filter((x) => x.kind === "do" && asked.includes(x.id))) {
        if (!tid) throw new Error("Add your data first");
        const got = await call<{ lines: { line: string; did?: string; error?: string; answer?: Answer }[] }>("POST", `/tables/${tid}/commands`, { text: c.code });
        put((cs) => cs.map((x) => (x.id === c.id ? { ...x, out: got.lines.flatMap((l): Out[] => [{ kind: "line", line: l.line, did: l.did, error: l.error }, ...(l.answer ? [{ kind: "answer" as const, answer: l.answer }] : [])]) } : x)));
      }
      const ids = asked.filter((id) => live.current.some((c) => c.id === id && c.kind !== "do"));
      if (!ids.length) return;
      await start();
      const all = live.current.filter((c) => c.kind === "py" || c.kind === "sql"), of = new Map<string, [string[], string[]]>();
      for (const c of all) of.set(c.id, c.kind === "sql" ? [[/^--\s*(\w+)/.exec(c.code)?.[1] ?? ""].filter(Boolean), [...c.code.matchAll(/\b(?:from|join)\s+(\w+)/gi)].map((m) => m[1]!)] : await ask<[string[], string[]]>({ do: "names", code: c.code }));
      setNames(Object.fromEntries(of));
      const twice = new Map<string, string>();
      for (const [id, [made]] of of) for (const n of made) if (twice.has(n) && ids.some((x) => x === id || x === twice.get(n))) { put((cs) => cs.map((c) => (c.id === (ids.includes(id) ? id : twice.get(n)) ? { ...c, out: [{ kind: "error", text: `${n} is made in two cells, so it is not clear which one counts. Give one of them another name, or start it with _` }] } : c))); return; } else twice.set(n, id);
      // What has to run: what was asked, what it needs that has not run, and all that follows from it.
      const need = new Set(ids), makes = (n: string) => all.find((c) => of.get(c.id)?.[0].includes(n))?.id;
      const up = (id: string) => { for (const n of of.get(id)?.[1] ?? []) { const m = makes(n); if (m && m !== id && !need.has(m) && !all.find((c) => c.id === m)?.out) { need.add(m); up(m); } } };
      ids.forEach(up);
      for (let grew = true; grew;) { grew = false; for (const c of all) if (!need.has(c.id) && (of.get(c.id)?.[1] ?? []).some((n) => { const m = makes(n); return m && need.has(m); }) && c.out) { need.add(c.id); grew = true; } }
      const order: string[] = [], seen = new Set<string>(), visit = (id: string) => { if (seen.has(id)) return; seen.add(id); for (const n of of.get(id)?.[1] ?? []) { const m = makes(n); if (m && need.has(m)) visit(m); } order.push(id); };
      all.filter((c) => need.has(c.id)).forEach((c) => visit(c.id));
      setBusy(new Set(order));
      for (const id of order) {
        const c = live.current.find((x) => x.id === id); if (!c) continue;
        const out = await ask<Out[]>({ do: "run", cell: id, code: c.code, kind: c.kind });
        put((cs) => cs.map((x) => (x.id === id ? { ...x, out } : x)));
        setBusy((b) => { const s = new Set(b); s.delete(id); return s; });
        if (out.some((o) => o.kind === "answer")) void act.fresh("project");
      }
    } catch (e) { if ((e as Error).message !== "Stopped") toast.error((e as Error).message); } finally { setBusy(new Set()); }
  }, [ask, start, put, tid]); // eslint-disable-line react-hooks/exhaustive-deps
  const after = (id: string | null, c: Cell) => { put((cs) => { const i = id ? cs.findIndex((x) => x.id === id) + 1 : cs.length; return [...cs.slice(0, i), c, ...cs.slice(i)]; }); setFocus(c.id); };
  const move = (id: string, by: number) => put((cs) => { const i = cs.findIndex((x) => x.id === id), j = i + by; if (j < 0 || j >= cs.length) return cs; const n = [...cs]; [n[i], n[j]] = [n[j]!, n[i]!]; return n; });
  const words = useMemo(() => [...new Set(["df", "pd", "np", "atlas", ...(table.data?.columns.map((c) => c.key) ?? []), ...Object.values(names).flatMap(([m]) => m), "describe", "groupby", "mean", "value_counts", "plot", "head", "merge", "sort_values"])], [table.data, names]);

  /** Only the starred cells and what they need, in an order that runs from top to bottom. */
  const clean = () => {
    const code = cells.filter((c) => c.kind === "py" || c.kind === "sql"), star = code.filter((c) => c.star), need = new Set((star.length ? star : code).map((c) => c.id)), makes = (n: string) => code.find((c) => names[c.id]?.[0].includes(n))?.id;
    const order: string[] = [], seen = new Set<string>(), visit = (id: string) => { if (seen.has(id)) return; seen.add(id); for (const n of names[id]?.[1] ?? []) { const m = makes(n); if (m) visit(m); } order.push(id); };
    code.filter((c) => need.has(c.id)).forEach((c) => visit(c.id));
    return order.map((id) => cells.find((c) => c.id === id)!).filter((c) => c.code.trim());
  };
  const file = (name: string, text: string) => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([text])); a.download = name; a.click(); };
  const book = (list: Cell[]) => JSON.stringify({ cells: list.map((c) => ({ cell_type: c.kind === "text" ? "markdown" : "code", metadata: {}, source: c.kind === "sql" ? `%%sql\n${c.code}` : c.code, ...(c.kind === "text" ? {} : { execution_count: null, outputs: [] }) })), metadata: { kernelspec: { name: "python3", display_name: "Python 3", language: "python" } }, nbformat: 4, nbformat_minor: 5 }, null, 1);
  const bring = async (f: File) => { if (/\.(do|sps)$/i.test(f.name)) { after(null, cell("do", await f.text())); return; } try { const j = JSON.parse(await f.text()) as { cells: { cell_type: string; source: string | string[] }[] }; const got = j.cells.map((c) => { const s = Array.isArray(c.source) ? c.source.join("") : c.source; return cell(c.cell_type === "markdown" ? "text" : s.startsWith("%%sql") ? "sql" : "py", s.replace(/^%%sql\n/, "")); }); put(() => got); toast.success(`${got.length} cells opened`); } catch { toast.error("This is not a Jupyter notebook"); } };

  return (
    <div className="rs-desk">
      <header className="rs-bar rs-pad-x">
        <button type="button" className="btn primary" disabled={busy.size > 0} onClick={() => void run(cells.filter((c) => c.kind !== "text" && c.code.trim()).map((c) => c.id))}><Play size={13} />Run all</button>
        {busy.size ? <button type="button" className="btn" onClick={() => { stop(); begun.current = null; setOn(false); setBusy(new Set()); }}>Stop</button> : null}
        {step || busy.size ? <Busy said={step || "Running"} /> : <span className="rs-faint">{on ? "Python is running in your browser" : "Python starts with the first run, in your browser"}</span>}
        <span className="rs-gap" />
        <Menu className="btn icon ghost" title="More" width={250} label={<MoreHorizontal size={16} />}>
          <MenuItem icon={<Download size={14} />} onClick={() => file("clean copy.py", clean().map((c) => (c.kind === "sql" ? `# SQL\n# ${c.code.replace(/\n/g, "\n# ")}` : c.code)).join("\n\n\n"))}>Clean copy as Python</MenuItem>
          <MenuItem icon={<Download size={14} />} onClick={() => file("clean copy.ipynb", book(clean()))}>Clean copy for Jupyter</MenuItem>
          <MenuItem icon={<Download size={14} />} onClick={() => file("notebook.ipynb", book(cells))}>All of it for Jupyter</MenuItem><hr />
          <MenuItem icon={<Upload size={14} />} onClick={() => input.current?.click()}>Open a notebook, .do or .sps file</MenuItem></Menu>
        <input ref={input} type="file" hidden accept=".ipynb,.do,.sps" onChange={(e) => { const f = e.target.files?.[0]; if (f) void bring(f); e.target.value = ""; }} />
      </header>
      <div className="rs-scroll"><div className="rs-page rs-book">
        {cells.map((c, i) => (
          <section key={c.id} className="rs-cell" data-busy={busy.has(c.id) || undefined}>
            <div className="rs-cell-e">{c.kind === "text" ? <textarea className="rs-cell-t" aria-label={`Text ${i + 1}`} placeholder="Notes" value={c.code} autoFocus={focus === c.id} onChange={(e) => put((cs) => cs.map((x) => (x.id === c.id ? { ...x, code: e.target.value } : x)))} />
              : <Code label={`Cell ${i + 1}`} kind={c.kind === "sql" ? "sql" : c.kind === "do" ? "do" : "py"} value={c.code} words={words} focus={focus === c.id} onChange={(code) => put((cs) => cs.map((x) => (x.id === c.id ? { ...x, code } : x)))} onRun={(next) => { void run([c.id]); if (next && i === cells.length - 1) after(c.id, cell()); }} />}
              <div className="rs-cell-b">{c.kind === "text" ? null : <button type="button" className="btn icon sm ghost" aria-label="Run this cell" title="Run (Ctrl Enter)" disabled={busy.size > 0 || !c.code.trim()} onClick={() => void run([c.id])}><Play size={13} /></button>}
                {c.kind === "text" ? null : <button type="button" className="btn icon sm ghost" aria-pressed={Boolean(c.star)} aria-label="Keep in the clean copy" title="Keep in the clean copy" onClick={() => put((cs) => cs.map((x) => (x.id === c.id ? { ...x, star: !x.star } : x)))}><Star size={13} weight={c.star ? "fill" : "regular"} /></button>}
                <Menu className="btn icon sm ghost" title="More for this cell" width={190} label={<MoreHorizontal size={14} />}><MenuItem icon={<ArrowUp size={14} />} disabled={!i} onClick={() => move(c.id, -1)}>Move up</MenuItem><MenuItem icon={<ArrowDown size={14} />} disabled={i === cells.length - 1} onClick={() => move(c.id, 1)}>Move down</MenuItem><MenuItem icon={<Plus size={14} />} onClick={() => after(c.id, cell())}>New cell below</MenuItem><hr /><MenuItem danger icon={<Trash2 size={14} />} onClick={() => { put((cs) => cs.filter((x) => x.id !== c.id)); if (on) void ask({ do: "forget", cell: c.id }); }}>Take out</MenuItem></Menu></div></div>
            {c.out?.length ? <div className="rs-out">{c.out.map((o, k) => <Output key={k} out={o} />)}</div> : null}
          </section>))}
        <div className="rs-row"><button type="button" className="btn sm" onClick={() => after(null, cell())}><Plus size={13} />Code</button><button type="button" className="btn sm ghost" onClick={() => after(null, cell("text"))}><Plus size={13} />Text</button><button type="button" className="btn sm ghost" onClick={() => after(null, cell("sql"))}><Plus size={13} />SQL</button><button type="button" className="btn sm ghost" onClick={() => after(null, cell("do"))}><Plus size={13} />Stata or SPSS</button>
          <button type="button" className="btn sm ghost" onClick={() => after(null, cell("py", "atlas.studies()"))}>What can atlas run?</button></div>
      </div></div>
    </div>
  );
}

function Output({ out: o }: { out: Out }) {
  if (o.kind === "answer") return <AnswerView run={o.run} answer={o.answer} />;
// oxlint-disable-next-line next/no-img-element -- made by our own server or cell, at the size it is shown
  if (o.kind === "image") return <img alt="Chart made by this cell" src={`data:image/png;base64,${o.png}`} />;
  if (o.kind === "line") return <p className={o.error ? "rs-out-e" : "rs-out-l"}><code>{o.line}</code>{o.error ?? o.did}</p>;
  if (o.kind === "error") return <p className="rs-out-e" role="alert">{o.text}{o.line ? `, line ${o.line}` : ""}</p>;
  // Only a table's own tags are let through.
  if (o.kind === "html") return <div className="rs-table" dangerouslySetInnerHTML={{ __html: plain(o.html ?? "") }} />;
  return <pre>{o.text}</pre>;
}

const TAGS = new Set(["TABLE", "THEAD", "TBODY", "TR", "TH", "TD", "P", "DIV", "SPAN", "B", "I", "EM", "STRONG", "BR", "CAPTION", "TFOOT", "SUP", "SUB"]);
/** Only a table's own tags, and of their attributes only how many cells they span. A notebook from someone else cannot run anything here. */
function plain(html: string) {
  const d = new DOMParser().parseFromString(html, "text/html");
  for (const e of [...d.body.querySelectorAll("*")]) {
    if (!TAGS.has(e.tagName)) { e.remove(); continue; }
    for (const a of [...e.attributes]) if (!["colspan", "rowspan"].includes(a.name)) e.removeAttribute(a.name);
    if (e.tagName === "TABLE") e.className = "tbl";
  }
  return d.body.innerHTML;
}
