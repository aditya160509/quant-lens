"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import toast from "react-hot-toast";
import { ArrowLeft, FileText, MoreHorizontal, RefreshCcw, Search } from "@/kit/icons";
import { MenuRow, Tabs } from "@/workspace/ui";
import { call, useCurrentTable, useDo, useMeta, useOpen, useRun, useTable, type Aim, type PageId, type Project, type Run, type Study, type Table } from "../api";
import { ago, show } from "../format";
import { hrefOf, PAGES } from "../pages";
import { Busy, EditText, Menu, Nothing } from "../parts";
import { AnswerView } from "./AnswerView";
import { Finder } from "./Finder";
import { Form, missing, type Options } from "./Form";
import { formKey, useForms } from "./forms";
import { PlanView, Stress } from "./Judge";

type Tab = "result" | "plan" | "stress" | "about";

/** One kind of study: its questions to choose from, or the one that is open. */
export function StudyPage({ page, study, project }: { page: PageId; study?: string; project: Project }) {
  const meta = useMeta(), one = meta.data?.studies.find((s) => s.id === study), tid = useCurrentTable(project), table = useTable(tid);
  if (meta.isLoading) return <Busy />;
  if (one) return <OpenStudy key={`${project.id}:${one.id}`} study={one} project={project} table={table.data} />;
  return <Gallery page={page} studies={meta.data?.studies.filter((s) => s.page === page) ?? []} project={project} table={table.data} />;
}

/** Opens a study with its settings filled in. */
export function useGo(project: Project) {
  const router = useRouter(), meta = useMeta();
  return useCallback((study: string, settings: Options = {}) => {
    const s = meta.data?.studies.find((x) => x.id === study);
    if (!s) return;
    const key = formKey(project.id, study);
    if (Object.keys(settings).length) { useForms.getState().set(key, settings); useForms.getState().show(key, null); }
    router.push(hrefOf(s.page, `/${study}`));
  }, [meta.data, project.id, router]);
}

function Gallery({ page, studies, project, table }: { page: PageId; studies: Study[]; project: Project; table?: Table }) {
  const [q, setQ] = useState(""), go = useGo(project), meta = useMeta(), info = PAGES.find((p) => p.id === page)!;
  const hits = studies.filter((s) => `${s.question} ${s.method} ${s.words} ${s.group}`.toLowerCase().includes(q.toLowerCase())), groups = [...new Set(hits.map((s) => s.group))];
  const done = useMemo(() => new Map(project.runs.map((r) => [r.study, r])), [project.runs]);
  const aims = (table?.aims ?? []).filter((a) => studies.some((s) => s.id === a.study));
  if (!studies.length) return <Nothing said={`${info.label} is being built.`} />;
  return (
    <div className="rs-scroll"><div className="rs-page">
      <header className="rs-head"><h1>{info.ask}</h1>
        <label className="search-in rs-find"><Search size={13} /><input value={q} placeholder="Find a study" aria-label="Find a study" onChange={(e) => setQ(e.target.value)} /></label></header>
      {!q && page === "survey" && table ? <Finder table={table} goals={meta.data?.goals ?? []} onGo={go} /> : null}
      {!q && aims.length ? <section className="rs-aims"><h2>Your data can answer</h2><ul>{aims.map((a: Aim) => <li key={a.said}><button type="button" onClick={() => go(a.study, a.settings)}>{a.said}</button></li>)}</ul></section> : null}
      {groups.map((g) => (
        <section key={g} className="rs-group"><h2>{g}</h2><ul>{hits.filter((s) => s.group === g).map((s) => { const r = done.get(s.id); return (
          <li key={s.id}><Link href={hrefOf(page, `/${s.id}`)}><b>{s.question}</b><span>{s.method}</span>{r ? <em>{ago(r.created)}</em> : null}</Link></li>); })}</ul></section>))}
      {hits.length ? null : <Nothing said={`Nothing here is called ${q}.`} />}
    </div></div>
  );
}

function OpenStudy({ study, project, table }: { study: Study; project: Project; table?: Table }) {
  const key = formKey(project.id, study.id), versions = useMemo(() => project.runs.filter((r) => r.study === study.id), [project.runs, study.id]), options = useForms((s) => s.forms[key]) ?? versions[0]?.options ?? NONE, shown = useForms((s) => s.runs[key]);
  const act = useDo(), go = useGo(project), meta = useMeta(), router = useRouter(), pick = useOpen((s) => s.pick);
  const run = useRun(shown ?? versions[0]?.id), [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null), [tab, setTab] = useState<Tab>("result");
  const need = missing(study, options), blocked = study.needs_data && !table ? "Add your data first" : need;
  const last = useRef(0);

  const start = useCallback(async (o: Options) => {
    const mine = ++last.current;
    setBusy(true); setError(null);
    try { const r = await act.run(project.id, study.id, study.needs_data || table ? table?.id ?? null : null, o); if (mine === last.current) useForms.getState().show(key, r.id); }
    catch (e) { if (mine === last.current) setError(e instanceof Error ? e.message : "It did not run"); }
    finally { if (mine === last.current) setBusy(false); }
  }, [act, project.id, study, table, key]); // eslint-disable-line react-hooks/exhaustive-deps

  // Quick studies answer as soon as a setting changes; one that took long waits for the button.
  const slow = (run.data?.seconds ?? 0) > 1.5, sig = JSON.stringify([options, table?.print]), ran = useRef("");
  const same = run.data && JSON.stringify(clean(run.data.options)) === JSON.stringify(clean(options)) && !run.data.stale;
  useEffect(() => {
    if (blocked || same || slow || busy || run.isLoading || ran.current === sig || !Object.keys(options).length) return;
    const t = setTimeout(() => { ran.current = sig; void start(options); }, 350);
    return () => clearTimeout(t);
  }, [sig, blocked, same, slow, busy, run.isLoading]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if ((e.metaKey || e.ctrlKey) && e.key === "Enter" && !blocked) { e.preventDefault(); void start(options); } };
    window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k);
  }, [blocked, options, start]);

  // A run brings its settings and its table with it; so does the last one, when nothing has been set here yet.
  const held = useForms((s) => s.forms[key]), lastTable = versions[0]?.table;
  useEffect(() => { if (!held && lastTable && lastTable !== table?.id && project.tables.some((t) => t.id === lastTable)) pick(project.id, lastTable); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const open = (r: Run | { id: string; options: Options; table: string | null }) => { if (r.table) pick(project.id, r.table); useForms.getState().set(key, r.options); useForms.getState().show(key, r.id); ran.current = ""; setError(null); };
  const toPaper = async (r: Run) => {
    try {
      const paper = await call<{ doc: { type: string; content: unknown[] }; setup: object; updated: number }>("GET", `/projects/${project.id}/paper`), a = r.answer;
      const nodes = [{ type: "heading", attrs: { level: 2 }, content: [{ type: "text", text: r.title || (r.study === "side_by_side" ? "Results side by side" : study.question) }] }, ...a.tables.slice(0, 2).filter((t, i) => i === 0 || t.id === "test").map((t) => ({ type: "exhibit", attrs: { run: r.id, part: `table:${t.id}`, caption: "" } })), ...a.charts.slice(0, 1).map((c) => ({ type: "exhibit", attrs: { run: r.id, part: `chart:${c.id}`, caption: "" } })), { type: "paragraph", content: [{ type: "text", text: a.write }] }];
      const at = place(paper.doc.content as Block[]);
      await call("PUT", `/projects/${project.id}/paper`, { doc: { type: "doc", content: [...paper.doc.content.slice(0, at), ...nodes, ...paper.doc.content.slice(at)] }, setup: paper.setup, seen: paper.updated });
      void act.fresh("project", "paper");
      toast.success(<span>In the paper. <button type="button" className="link" onClick={() => router.push("/research/paper")}>Open it</button></span>);
    } catch (e) { act.tell(e); }
  };

  const r = run.data, [beside, setBeside] = useState<Run | null>(null);
  return (
    <div className="rs-study">
      <aside className="rs-side" aria-label="Settings">
        <Link href={hrefOf(study.page)} className="link rs-back"><ArrowLeft size={13} />{PAGES.find((p) => p.id === study.page)?.label}</Link>
        <h1>{study.question}</h1><p className="rs-method">{study.method}</p>
        {study.needs_data && project.tables.length > 1 ? <label className="field"><span>Data</span><select className="input" value={table?.id ?? ""} onChange={(e) => pick(project.id, e.target.value)}>{project.tables.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</select></label> : null}
        {study.needs_data && !project.tables.length ? <Link className="btn primary" href="/research/data">Add your data</Link>
          : <Form study={study} table={table} value={options} onChange={(o) => useForms.getState().set(key, o)} />}
        <button type="button" className="btn primary rs-run" disabled={Boolean(blocked) || busy} onClick={() => void start(options)}>{busy ? "Working" : blocked ?? (same ? "Run again" : "Run")}</button>
        {versions.length > 1 ? <section className="rs-versions"><h2>{versions.length} versions</h2>{r?.answer.tables[0]?.kind === "coef" ? <button type="button" className="rs-side-by" onClick={() => void act.side(project.id, versions.slice(0, 6).reverse().map((v) => v.id)).then((x) => x && setBeside(x))}>Put them side by side</button> : null}<ul>{versions.slice(0, 30).map((v) => <li key={v.id}><button type="button" aria-current={v.id === r?.id} onClick={() => open(v)}><span>{v.title || differs(v.options, versions[0]?.options, table) || "First"}</span><em>{v.p === null ? ago(v.created) : `p ${show(v.p, "p")}`}</em></button></li>)}</ul></section> : null}
      </aside>
      <div className="rs-scroll">
        {beside ? <div className="rs-page"><header className="rs-bar"><button type="button" className="btn" onClick={() => setBeside(null)}><ArrowLeft size={14} />Back to one result</button><span className="rs-gap" /><button type="button" className="btn primary" onClick={() => void toPaper(beside)}><FileText size={14} />Add to paper</button></header><AnswerView run={beside.id} answer={beside.answer} /></div> : null}
        {error ? <div className="rs-error" role="alert"><p>{error}</p></div> : null}
        {r && !error && !beside ? (
          <div className="rs-page" data-busy={busy || undefined}>
            <header className="rs-bar">
              <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ id: "result", label: "Result" }, { id: "plan", label: "Plan" }, { id: "stress", label: "Stress" }, { id: "about", label: "Method" }]} />
              <EditText className="rs-name" label="Name of this result" placeholder="Name this result" value={r.title} onSave={(title) => void act.mark(r.id, { title })} />
              {r.stale ? <button type="button" className="btn" onClick={() => void act.again(r.id).then((x) => x?.moved?.length ? toast(`${x.moved.length} numbers moved: ${x.moved.slice(0, 3).map((m) => `${m.label} ${show(m.was, m.as)} to ${show(m.now, m.as)}`).join(", ")}`, { duration: 9000 }) : x ? toast.success("Nothing moved") : null)}><RefreshCcw size={14} />The data has changed</button> : null}
              <button type="button" className="btn primary" onClick={() => void toPaper(r)}><FileText size={14} />Add to paper</button>
              <Menu className="btn icon ghost" title="More" width={230} label={<MoreHorizontal size={16} />}>
                <MenuRow label="Counts as" items={([["", "A try"], ["main", "Main"], ["check", "Check"], ["mistake", "Mistake"]] as const).map(([k, t]) => [t, () => void act.mark(r.id, { mark: k }), r.mark === k])} />
              </Menu>
            </header>
            {tab === "result" ? <><AnswerView run={r.id} answer={r.answer} meta={meta.data} onGo={go} />
              <EditText className="rs-own" multiline label="Your note" placeholder="Add a note to this result" value={r.note} onSave={(note) => void act.mark(r.id, { note })} /></>
              : tab === "plan" ? <PlanView study={study} project={project} table={table} run={r} /> : tab === "stress" ? <Stress run={r} /> : <About study={study} run={r} alarm={meta.data?.alarms[study.id]} />}
          </div>)
          : !error && !beside ? (run.isLoading || busy ? <Busy said="Working" /> : <><Intro study={study} /><div className="rs-page rs-intro"><PlanView study={study} project={project} table={table} /></div></>) : null}
      </div>
    </div>
  );
}

const NONE: Options = {};
const clean = (o: Options) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== "" && !(Array.isArray(v) && !v.length)).sort(([a], [b]) => a.localeCompare(b)));
/** What a version has that the newest has not. */
function differs(o: Options, base: Options | undefined, table?: Table) {
  const name = (v: unknown) => (Array.isArray(v) ? v : [v]).map((x) => table?.columns.find((c) => c.key === x)?.label ?? String(x)).join(", ");
  return Object.entries(o).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(base?.[k])).map(([, v]) => name(v)).join("; ") || Object.values(o).slice(0, 2).map(name).join("; ");
}

type Block = { type: string; attrs?: { level?: number }; content?: { text?: string }[] };
/** The end of the chapter on results, else the end of the paper. */
function place(doc: Block[]) {
  const at = doc.findIndex((n) => n.type === "heading" && /analysis|results/i.test(n.content?.map((c) => c.text ?? "").join("") ?? ""));
  if (at < 0) return doc.length;
  const end = doc.findIndex((n, i) => i > at && n.type === "heading" && (n.attrs?.level ?? 1) <= (doc[at]?.attrs?.level ?? 1));
  return end < 0 ? doc.length : end;
}

function Intro({ study }: { study: Study }) {
  return <div className="rs-page rs-intro"><p className="rs-said">{study.about}</p>{study.mistakes.length ? <section><h3>Before you run it</h3><ul>{study.mistakes.map((m) => <li key={m}>{m}</li>)}</ul></section> : null}</div>;
}

function About({ study, run, alarm }: { study: Study; run: Run; alarm?: { rate?: number; draws: number; note: string; found?: number; of?: number; when?: string } }) {
  return <div className="rs-answer"><p className="rs-said">{study.about}</p><div className="rs-words">
    {study.mistakes.length ? <section><h3>Common mistakes</h3><ul>{study.mistakes.map((m) => <li key={m}>{m}</li>)}</ul></section> : null}
    <section><h3>How this was made</h3><p>{run.table_name ? `From ${run.table_name}. ` : ""}Run {ago(run.created)} in {run.seconds < 0.1 ? "under a tenth of a second" : `${run.seconds.toFixed(1)} seconds`}.</p></section>
    {alarm?.rate !== undefined ? <section><h3>Does it cry wolf?</h3><p>On {alarm.draws.toLocaleString("en-US")} made-up sets of data with nothing in them, it said there was something {show(alarm.rate, "pct")} of the time. 5% is what it promises. Tried with {alarm.note}.</p></section> : null}
    {alarm?.found !== undefined ? <section><h3>Does it find what is there?</h3><p>With {alarm.when}, it found the effect in {show(alarm.found, "pct0")} of {alarm.of} tries. {alarm.found < 0.6 ? "So finding nothing says little with so few." : "Fewer rows or a smaller effect find less."}</p></section> : null}
    {run.answer.sources.length ? <section><h3>Sources</h3><ul>{run.answer.sources.map((s) => <li key={s}>{s}</li>)}</ul></section> : null}</div></div>;
}
