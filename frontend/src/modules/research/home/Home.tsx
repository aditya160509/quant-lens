"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import toast from "react-hot-toast";
import { ArrowRight, Check, Copy, Download, MoreHorizontal, Trash2, X } from "@/kit/icons";
import { DatePick } from "@/kit/DatePick";
import { Dot, MenuItem, Tabs } from "@/workspace/ui";
import { call, save, useDo, useOpen, type Project, type RunRow } from "../api";
import { ago, show } from "../format";
import { hrefOf } from "../pages";
import { EditText, Menu, Nothing } from "../parts";
import { copy } from "../study/AnswerView";
import { Figure } from "../study/Figure";
import { formKey, useForms } from "../study/forms";
import { useGo } from "../study/StudyPage";

type Tab = "results" | "steps" | "diary" | "comments" | "share";

/** Inside a project: what to do now, what has been found, what others said. */
export function Home({ project: p }: { project: Project }) {
  const act = useDo(), router = useRouter(), go = useGo(p), [tab, setTab] = useState<Tab>("results");
  const next = () => {
    const n = p.next;
    if (n.go === "again") void act.allAgain(p.id).then((r) => r && toast.success(`${r.runs.length} results are up to date${r.failed.length ? `, ${r.failed.length} could not be run` : ""}`));
    else if (n.go === "share") setTab("share");
    else if (n.go === "study" && n.do) go(n.do, n.settings);
    else if (n.go === "survey" || n.go === "regression" || n.go === "timeseries") router.push(hrefOf(n.go, n.do ? `/${n.do}` : ""));
    else router.push(hrefOf(n.go as "data"));
  };
  const talk = p.comments.filter((c) => !c.done).length;
  return (
    <div className="rs-scroll"><div className="rs-page">
      <header className="rs-head"><EditText className="rs-title" label="Name of the project" value={p.name} onSave={(name) => name && void act.change(p.id, { name })} />
        <Menu className="btn icon ghost" title="More" width={240} label={<MoreHorizontal size={16} />}>
          <MenuItem icon={<Download size={14} />} onClick={() => void save(`/projects/${p.id}/zip`)}>Everything as plain files</MenuItem><hr />
          <MenuItem danger icon={<Trash2 size={14} />} onClick={() => { if (window.confirm(`Delete ${p.name}, with its data, results and paper? This cannot be undone.`)) void act.remove(p.id); }}>Delete the project</MenuItem></Menu></header>
      {typeof p.state.task === "string" && p.state.task ? <p className="rs-task">{p.state.task}</p> : null}
      <button type="button" className="rs-next" onClick={next}><div><b>{p.next.said}</b><span>{p.next.why}</span></div><ArrowRight size={18} /></button>
      <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ id: "results", label: "Results" }, { id: "steps", label: "Steps" }, { id: "diary", label: "Diary" }, { id: "comments", label: talk ? `Comments, ${talk} open` : "Comments" }, { id: "share", label: "Share" }]} />
      {tab === "results" ? <Results project={p} /> : tab === "steps" ? <Steps project={p} /> : tab === "diary" ? <Diary project={p} /> : tab === "comments" ? <Comments project={p} /> : <Share project={p} />}
    </div></div>
  );
}

/** Shows a run with its own settings and its own table. */
export function openRun(project: string, r: RunRow) { if (r.table) useOpen.getState().pick(project, r.table); const k = formKey(project, r.study); useForms.getState().set(k, r.options); useForms.getState().show(k, r.id); }

type Tries = { said: string; n: number; notes: string[]; z: number[]; fits: Record<string, string>; rows: ({ id: string; title: string; versions: number; p: number } & Record<string, string | number>)[]; false: { belief: string; chance: number }[] };

function Results({ project: p }: { project: Project }) {
  const act = useDo(), old = p.runs.filter((r) => r.stale).length, tries = useQuery({ queryKey: ["research", "tries", p.id, p.runs.length, p.updated], queryFn: () => call<Tries>("GET", `/projects/${p.id}/tries`), staleTime: Infinity, placeholderData: (o) => o });
  if (!p.runs.length) return <Nothing said="No results yet." />;
  return <>
    {old ? <div className="rs-old"><span>{old} made before the data changed</span><button type="button" className="btn sm" onClick={() => void act.allAgain(p.id)}>Run them again</button></div> : null}
    {tries.data && tries.data.n > 1 ? <Pile data={tries.data} project={p} /> : null}
    <ul className="rs-runs">{p.runs.map((r) => <li key={r.id}><Link href={hrefOf(r.page, `/${r.study}`)} onClick={() => openRun(p.id, r)}>
      <div><b>{r.title || r.name}</b><p>{r.said}</p></div><span>{r.p === null ? "" : `p ${show(r.p, "p")}`}</span><em>{r.stale ? <><Dot tone="warn" /> Old data</> : r.mark && r.mark !== "main" ? r.mark : ago(r.created)}</em></Link></li>)}</ul>
  </>;
}

const FIT_NAMES: Record<string, string> = { holm: "Holm", bonf: "Bonferroni", bh: "Benjamini-Hochberg", by: "Benjamini-Yekutieli", storey: "Storey" };

/** All tests of the project as one pile: which stand once all are allowed for, and whether the pile looks honest. */
function Pile({ data: d, project: p }: { data: Tries; project: Project }) {
  const [fit, setFit] = useState("holm");
  return <details className="rs-tries"><summary>{d.said}</summary>
    {d.notes.length ? <ul className="rs-pile">{d.notes.map((n) => <li key={n}>{n}</li>)}</ul> : null}
    {d.z.length ? <Figure chart={{ id: "pile", title: "", kind: "hist", values: d.z, xlabel: "How strong each result is (z). Past 1.96 is p below .05", mark: 1.96 }} /> : null}
    <div className="rs-row"><label className="field"><span>Allow for all tries by</span><select className="input" value={fit} onChange={(e) => setFit(e.target.value)}>{Object.keys(d.fits).map((k) => <option key={k} value={k}>{FIT_NAMES[k]}</option>)}</select></label><p className="rs-faint">{d.fits[fit]?.split(": ").slice(1).join(": ")}</p></div>
    <table className="tbl"><thead><tr><th>Idea</th><th className="r">Versions</th><th className="r">p</th><th className="r">p, all allowed for</th></tr></thead><tbody>{d.rows.map((r) => <tr key={r.id}><td className="strong">{r.title || p.runs.find((x) => x.id === r.id)?.name}</td><td className="r">{r.versions}</td><td className="r">{show(r.p, "p")}</td><td className="r">{show(r[fit], "p")}</td></tr>)}</tbody></table>
    <p className="rs-note">{d.false.map((f) => `${f.belief}: ${show(f.chance, "pct0")} of clear results are false`).join(". ")}. A result marked as a check or a mistake does not count.</p></details>;
}

function Diary({ project: p }: { project: Project }) {
  const act = useDo(), own = (p.state.diary as { at: number; text: string }[] | undefined) ?? [], [text, setText] = useState("");
  const all = [...p.diary.map((d) => ({ at: d.at, text: d.said, own: false })), ...own.map((d) => ({ ...d, own: true }))].sort((a, b) => b.at - a.at), day = (t: number) => new Date(t * 1000).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" });
  return <>
    <form className="rs-say" onSubmit={(e) => { e.preventDefault(); if (text.trim()) void act.change(p.id, { state: { diary: [...own, { at: Date.now() / 1000, text: text.trim() }] } }).then(() => setText("")); }}><input className="input" value={text} placeholder="Your own line for today" aria-label="Your own line for today" onChange={(e) => setText(e.target.value)} /><button className="btn" disabled={!text.trim()}>Add</button></form>
    {[...new Set(all.map((d) => day(d.at)))].map((d) => <section key={d} className="rs-day"><h2>{d}</h2><ul>{all.filter((x) => day(x.at) === d).map((x, i) => <li key={i} data-own={x.own || undefined}><time>{new Date(x.at * 1000).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })}</time><p>{x.text}</p></li>)}</ul></section>)}
  </>;
}

function Comments({ project: p }: { project: Project }) {
  const act = useDo(), [text, setText] = useState("");
  return <>
    <form className="rs-say" onSubmit={(e) => { e.preventDefault(); if (text.trim()) void act.comment(p.id, text.trim()).then(() => setText("")); }}><input className="input" value={text} placeholder="Write a comment" aria-label="Write a comment" onChange={(e) => setText(e.target.value)} /><button className="btn" disabled={!text.trim()}>Send</button></form>
    <ul className="rs-talk">{[...p.comments].reverse().map((c) => <li key={c.id} data-done={c.done || undefined}><div><b>{c.who}</b><time>{ago(c.at)}</time>{c.place ? <span>{p.runs.find((r) => r.id === c.place)?.name ?? c.place}</span> : null}<p>{c.text}</p></div><button type="button" className="btn sm ghost" onClick={() => void act.settle(c.id, !c.done)}>{c.done ? "Open again" : <><Check size={13} />Done</>}</button></li>)}</ul>
    {p.comments.length ? null : <Nothing said="No comments yet. They come here from the people you share with." />}
  </>;
}

function Share({ project: p }: { project: Project }) {
  const act = useDo(), [role, setRole] = useState("comment"), [name, setName] = useState(""), url = (t: string) => `${location.origin}/share/research/${t}`;
  const mine = useOpen((s) => s.project);
  return <section className="rs-share">
    <p>They open the link, read the paper, see how each number was made and write comments. No account, and the data itself is not shown.</p>
    <form className="rs-say" onSubmit={(e) => { e.preventDefault(); void act.link(mine ?? p.id, role, name).then((l) => { if (l) { copy(url(l.token), "Link copied"); setName(""); } }); }}>
      <input className="input" value={name} placeholder="Who is it for" aria-label="Who is it for" onChange={(e) => setName(e.target.value)} /><select className="input" aria-label="They can" value={role} onChange={(e) => setRole(e.target.value)}><option value="comment">Can comment</option><option value="read">Can read</option></select><button className="btn primary">Make a link</button></form>
    <ul className="rs-urls">{p.links.filter((l) => !l.name.startsWith("class ")).map((l) => <li key={l.token}><div><b>{l.name || "Anyone with the link"}</b><span>{l.role === "comment" ? "Can comment" : "Can read"}, {l.seen ? `opened ${ago(l.seen)}` : "not opened yet"}</span></div><button type="button" className="btn sm" onClick={() => copy(url(l.token), "Link copied")}><Copy size={13} />Copy</button><button type="button" className="btn icon sm ghost" aria-label="Close this link" onClick={() => void act.unlink(l.token)}><X size={13} /></button></li>)}</ul>
    <Class project={p} />
  </section>;
}

type StepRow = { text: string; share: number; done?: boolean };
const STEPS: Record<string, StepRow[]> = {
  college: [{ text: "Agree on the title and objectives", share: 1 }, { text: "Read and fill the literature table", share: 2 }, { text: "Write the questionnaire and try it on five people", share: 1 }, { text: "Collect answers", share: 3 }, { text: "Clean the data", share: 0.5 }, { text: "Run the tests for each objective", share: 1 }, { text: "Write the chapters", share: 2 }, { text: "Corrections from the guide", share: 1 }, { text: "Print and prepare for the viva", share: 0.5 }],
  thesis: [{ text: "Settle the question", share: 1 }, { text: "Read what is known", share: 3 }, { text: "Get and clean the data", share: 2 }, { text: "Main results", share: 2 }, { text: "Try them in other ways", share: 1 }, { text: "Write", share: 3 }, { text: "Corrections from the supervisor", share: 1.5 }, { text: "Check references and hand in", share: 0.5 }],
};

/** The steps, each with a day worked back from the deadline. */
function Steps({ project: p }: { project: Project }) {
  const act = useDo(), plan = (p.state.steps as { due?: string; rows: StepRow[] } | undefined) ?? { rows: STEPS[p.kind] ?? STEPS.thesis! }, put = (s: typeof plan) => void act.change(p.id, { state: { steps: s } });
  const today = Date.now(), end = plan.due ? Date.parse(plan.due) : NaN, left = plan.rows.filter((r) => !r.done), all = left.reduce((s, r) => s + r.share, 0) || 1, [text, setText] = useState("");
  let at = today; const by = new Map(left.map((r) => { at += (Math.max(0, end - today) * r.share) / all; return [r, at] as const; }));
  const day = (t: number) => new Date(t).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  return <section className="rs-plan-steps">
    <div className="rs-row"><div className="field"><span>Hand in on</span><DatePick label="Hand in on" value={plan.due ?? ""} onChange={(due) => put({ ...plan, due })} empty="No date yet" /></div>{Number.isFinite(end) ? <p className="rs-faint">{end < today ? "This day has passed." : `${Math.ceil((end - today) / 86_400_000)} days left.`}</p> : null}</div>
    <ul>{plan.rows.map((r, i) => <li key={i} data-done={r.done || undefined}><label><input type="checkbox" checked={Boolean(r.done)} onChange={() => put({ ...plan, rows: plan.rows.map((x, k) => (k === i ? { ...x, done: !x.done } : x)) })} />{r.text}</label><span>{!r.done && by.has(r) && Number.isFinite(end) ? `by ${day(by.get(r)!)}` : ""}</span><button type="button" className="btn icon sm ghost" aria-label={`Take out ${r.text}`} onClick={() => put({ ...plan, rows: plan.rows.filter((_, k) => k !== i) })}><X size={12} /></button></li>)}</ul>
    <form className="rs-say" onSubmit={(e) => { e.preventDefault(); if (text.trim()) { put({ ...plan, rows: [...plan.rows, { text: text.trim(), share: 1 }] }); setText(""); } }}><input className="input" value={text} placeholder="Another step" aria-label="Another step" onChange={(e) => setText(e.target.value)} /><button className="btn" disabled={!text.trim()}>Add</button></form>
  </section>;
}

/** An exercise for a class, or one page with every student of a supervisor. */
function Class({ project: p }: { project: Project }) {
  const act = useDo(), [name, setName] = useState(""), [task, setTask] = useState(""), [kind, setKind] = useState("exercise"), joinUrl = (c: string) => `${location.origin}/research?join=${c}`, mine = p.state.group as { name: string; who: string } | undefined, handed = Boolean(p.state.handed);
  if (mine) return <section className="rs-class"><h2>{mine.name}</h2><p>You are in this class as {mine.who}. {handed ? "It is handed in. You can go on changing it." : "Your teacher sees your work as it grows."}</p><button type="button" className="btn" onClick={() => void act.change(p.id, { state: { handed: handed ? null : Date.now() / 1000 } })}>{handed ? "Take it back" : "Hand it in"}</button></section>;
  return <section className="rs-class"><h2>For a class, or everyone you guide</h2>
    {p.groups.map((g) => <div key={g.code} className="rs-group-row"><div><b>{g.name}</b><span>Code {g.code}{g.exercise ? ", with this project's data" : ""}</span></div><button type="button" className="btn sm" onClick={() => copy(joinUrl(g.code), "Link for your students copied")}><Copy size={13} />Link to join</button><Link className="btn sm primary" href={`/share/research/group/${g.secret}`} target="_blank">See everyone</Link></div>)}
    <form onSubmit={(e) => { e.preventDefault(); void call("POST", `/projects/${p.id}/groups`, { name, task, exercise: kind === "exercise" }).then(() => { setName(""); setTask(""); return act.fresh("project"); }, act.tell); }}>
      <input className="input" value={name} placeholder="Name of the class or group" aria-label="Name of the class or group" onChange={(e) => setName(e.target.value)} /><select className="input" aria-label="They start with" value={kind} onChange={(e) => setKind(e.target.value)}><option value="exercise">Each starts with a copy of this data</option><option value="own">Each brings their own project</option></select>
      <textarea className="input" rows={3} value={task} placeholder="What they should do" aria-label="What they should do" onChange={(e) => setTask(e.target.value)} /><button className="btn" disabled={!name.trim()}>Make it</button></form></section>;
}
