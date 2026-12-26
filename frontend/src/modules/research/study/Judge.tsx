"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { Lock } from "@/kit/icons";
import { call, save, useDo, type Answer, type Project, type Run, type Study, type Table } from "../api";
import { show } from "../format";
import { Busy } from "../parts";
import { AnswerView } from "./AnswerView";

/** The same question in other sensible ways, and with the answers shuffled. */
export function Stress({ run }: { run: Run }) {
  const got = useQuery({ queryKey: ["research", "stress", run.id, run.created, run.stale], queryFn: () => call<Answer>("POST", `/runs/${run.id}/stress`), staleTime: Infinity, retry: false });
  if (got.isLoading) return <div><Busy said="Trying it in other ways" /></div>;
  if (!got.data) return <p className="rs-faint" role="alert">{got.error?.message}</p>;
  return <><AnswerView answer={got.data} /><Sealed run={run} /></>;
}

type Seal = { rows: number; difference: number; link: number; signed: boolean; opened: { at: number; question: string; claim: string; said: string; rows: { label: string; as: string; was: number | string | null; now: number | string | null }[] } | null };

/** The rows put away on the Data page, opened once for one signed claim. */
function Sealed({ run }: { run: Run }) {
  const act = useDo(), key = ["research", "sealed", run.id], got = useQuery({ queryKey: key, queryFn: () => call<Seal>("GET", `/runs/${run.id}/sealed`) }), s = got.data, [sure, setSure] = useState(false);
  if (!s?.rows) return run.table ? <p className="rs-note">To test this once on data nobody has seen, seal a part of the table first: <Link className="link" href="/research/data">Data, Clean, Seal a part</Link>.</p> : null;
  const open = () => void call<Seal>("POST", `/runs/${run.id}/sealed`).then((r) => { act.client.setQueryData(key, r); void act.fresh("project"); }, act.tell);
  return <section className="rs-seal"><h3><Lock size={13} /> The sealed part, {s.rows.toLocaleString("en-US")} rows</h3>
    {s.opened ? <><p>Opened on {new Date(s.opened.at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })} for: {s.opened.question}</p><p className="rs-said">{s.opened.said}</p>
      <table className="tbl"><thead><tr><th /><th className="r">Before</th><th className="r">Sealed part</th></tr></thead><tbody>{s.opened.rows.map((r) => <tr key={r.label}><td>{r.label}</td><td className="r">{show(r.was, r.as)}</td><td className="r">{show(r.now, r.as)}</td></tr>)}</tbody></table><blockquote>{s.opened.claim}</blockquote></>
      : <><p>It can show two groups that differ by {show(s.difference, "d2")} standard deviations, or a link of {show(s.link, "d2")}. Smaller effects would mostly be missed.</p>
        {!s.signed ? <p className="rs-faint">Sign the plan first.</p> : sure ? <div className="rs-row"><button type="button" className="btn primary" onClick={open}>Open it now, for this claim only</button><button type="button" className="btn ghost" onClick={() => setSure(false)}>Not yet</button></div> : <button type="button" className="btn" onClick={() => setSure(true)}>Open the seal</button>}</>}
  </section>;
}

type Plan = { claim?: string; who?: string; wrong?: string; smallest?: string; signed?: { at: number; text: string; looks: number } };
const ASK = [["claim", "What do you expect, in one sentence?"], ["who", "For whom, and with what held the same?"], ["wrong", "What result would show that you are wrong?"], ["smallest", "What is the smallest effect that would matter?"]] as const;
const MAIN = ["diff", "b", "r", "indirect", "interaction", "d", "eta", "v"];

/** The claim before the answer. Signing keeps it as it was, with the number of looks taken before. */
export function PlanView({ study, project, table, run }: { study: Study; project: Project; table?: Table; run?: Run }) {
  const act = useDo(), plans = (project.state.plans as Record<string, Plan> | undefined) ?? {}, plan = plans[study.id] ?? {}, [draft, setDraft] = useState<Plan>(plan);
  const sees = useQuery({ queryKey: ["research", "sees", table?.id, table?.print], enabled: Boolean(table), queryFn: () => call<{ rows: number; difference: number; link: number; share: number }>("GET", `/tables/${table?.id}/sees`), staleTime: Infinity });
  const text = (p: Plan) => ASK.map(([k]) => p[k] ?? "").join("\n"), put = (p: Plan) => { setDraft(p); void act.change(project.id, { state: { plans: { ...plans, [study.id]: p } } }); };
  const looks = project.runs.filter((r) => r.study === study.id).length, moved = plan.signed && plan.signed.text !== text(plan), small = Number(plan.smallest), fact = MAIN.map((k) => run?.answer.facts[k]).find(Boolean);
  return (
    <div className="rs-answer rs-plan">
      <div className="rs-form">{ASK.map(([k, n]) => <label key={k} className="field"><span>{n}</span><textarea className="input" rows={k === "smallest" ? 1 : 2} value={draft[k] ?? ""} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} onBlur={() => { if (draft[k] !== plan[k]) put({ ...plan, ...draft }); }} /></label>)}</div>
      {sees.data && study.needs_data ? <section><h3>What {sees.data.rows.toLocaleString("en-US")} rows can show</h3><p>Two equal groups must differ by {show(sees.data.difference, "d2")} standard deviations, or two numbers be linked by {show(sees.data.link, "d2")}, to be found four times in five. Smaller effects would mostly be missed.</p></section> : null}
      {typeof fact?.value === "number" && small > 0 ? <section><h3>Against what would matter</h3><p>{fact.label} is {show(fact.value, fact.as)}. You said {plan.smallest} would matter, so it {Math.abs(fact.value) >= small ? "is large enough to matter" : "is too small to matter, even if it is real"}.</p></section> : null}
      <section>{plan.signed ? <><h3><Lock size={13} /> Signed on {new Date(plan.signed.at * 1000).toLocaleString("en-GB", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" })}</h3><p>{plan.signed.looks ? `This was after ${plan.signed.looks} ${plan.signed.looks === 1 ? "look" : "looks"} at the result, so it is not a plan made beforehand.` : "This was before any result was seen."}</p>{moved ? <><p>It has been changed since. As signed:</p><pre className="rs-code">{plan.signed.text}</pre></> : null}</>
        : <><button type="button" className="btn" disabled={!plan.claim} onClick={() => put({ ...plan, ...draft, signed: { at: Date.now() / 1000, text: text({ ...plan, ...draft }), looks } })}><Lock size={13} />Sign the plan</button><p className="rs-faint">It can be changed later, and what was signed stays beside it.</p></>}
        {plan.claim && run ? <div className="rs-row"><button type="button" className="btn sm" onClick={() => void save(`/projects/${project.id}/plan.docx?study=${study.id}&style=osf`)}>In the layout of OSF</button><button type="button" className="btn sm" onClick={() => void save(`/projects/${project.id}/plan.docx?study=${study.id}&style=aea`)}>In the layout of the AEA registry</button></div> : null}</section>
    </div>
  );
}
