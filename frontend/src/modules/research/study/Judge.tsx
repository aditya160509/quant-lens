"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Lock } from "@/kit/icons";
import { call, useDo, type Answer, type Project, type Run, type Study, type Table } from "../api";
import { show } from "../format";
import { Busy } from "../parts";
import { AnswerView } from "./AnswerView";

/** The same question in other sensible ways, and with the answers shuffled. */
export function Stress({ run }: { run: Run }) {
  const got = useQuery({ queryKey: ["research", "stress", run.id, run.created, run.stale], queryFn: () => call<Answer>("POST", `/runs/${run.id}/stress`), staleTime: Infinity, retry: false });
  if (got.isLoading) return <div><Busy said="Trying it in other ways" /></div>;
  if (!got.data) return <p className="rs-faint" role="alert">{got.error?.message}</p>;
  return <AnswerView answer={got.data} />;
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
        : <><button type="button" className="btn" disabled={!plan.claim} onClick={() => put({ ...plan, ...draft, signed: { at: Date.now() / 1000, text: text({ ...plan, ...draft }), looks } })}><Lock size={13} />Sign the plan</button><p className="rs-faint">It can be changed later, and what was signed stays beside it.</p></>}</section>
    </div>
  );
}
