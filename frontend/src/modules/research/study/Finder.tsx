"use client";

import { useState } from "react";
import { ArrowRight } from "@/kit/icons";
import { call, useDo, useMeta, type Meta, type Table } from "../api";
import { ColumnSelect, ColumnsPick, type Options } from "./Form";

type Advice = { study: string; settings: Options; why: string; other: string; other_why: string; stronger: string; go: string };
const ASK: Record<string, [string, string | null]> = { describe: ["", "Which questions"], compare: ["What did you measure", "Which groups"], change: ["First measure", "Second measure"], link: ["First thing", "Second thing"], explain: ["What to explain", "What may explain it"], scale: ["", "Questions of one idea"], model: ["", null], rank: ["", "One column for each thing ranked"] };

/** Which test: from the aim and the columns, with the reason to give in the viva. */
export function Finder({ table, goals, onGo }: { table: Table; goals: Meta["goals"]; onGo: (study: string, settings: Options) => void }) {
  const [goal, setGoal] = useState(""), [main, setMain] = useState<string | null>(null), [others, setOthers] = useState<string[]>([]), [got, setGot] = useState<Advice | null>(null), [error, setError] = useState("");
  const meta = useMeta(), act = useDo(), ask = ASK[goal], name = (id: string) => meta.data?.studies.find((s) => s.id === id)?.method ?? id;
  const find = async (g = goal, m = main, o = others) => {
    setGot(null); setError("");
    if (!g || (ASK[g]?.[0] && !m) || (ASK[g]?.[1] && !o.length)) return;
    try { setGot(await call<Advice>("POST", `/tables/${table.id}/which`, { goal: g, main: m, others: o })); } catch (e) { if (e instanceof Error) setError(e.message); else act.tell(e); }
  };
  const groups = table.columns.filter((c) => c.kind === "group" || c.kind === "yesno" || (c.kind === "scale")), usable = table.columns.filter((c) => c.kind !== "id" && c.kind !== "text" && c.kind !== "date");
  return (
    <section className="rs-finder">
      <h2>Which test?</h2>
      <div className="rs-goals" role="group" aria-label="What do you want to do">{goals.map((g) => <button key={g.id} type="button" className="pill" aria-pressed={goal === g.id} onClick={() => { setGoal(g.id); setMain(null); setOthers([]); void find(g.id, null, []); }}>{g.said}</button>)}</div>
      {ask ? <div className="rs-ask">
        {ask[0] ? <label className="field"><span>{ask[0]}</span><ColumnSelect label={ask[0]} columns={usable} value={main ?? ""} onChange={(v) => { setMain(v); void find(goal, v, others); }} /></label> : null}
        {ask[1] ? <div className="field"><span>{ask[1]}</span><ColumnsPick label={ask[1]} columns={(goal === "compare" ? groups : usable).filter((c) => c.key !== main)} value={others} onChange={(v) => { setOthers(v); void find(goal, main, v); }} /></div> : null}
      </div> : null}
      {error ? <p className="rs-faint" role="alert">{error}</p> : null}
      {got ? <div className="rs-advice"><p><b>{name(got.study)}.</b> {got.why}</p><button type="button" className="btn primary" onClick={() => onGo(got.study, got.settings)}>Run it<ArrowRight size={14} /></button>
        {got.other ? <p className="rs-faint">Or <button type="button" className="link" onClick={() => onGo(got.other, got.settings)}>{name(got.other)}</button>. {got.other_why}</p> : null}
        {got.stronger ? <p className="rs-faint">{got.stronger} {got.go ? <button type="button" className="link" onClick={() => onGo(got.go, {})}>{meta.data?.studies.find((s) => s.id === got.go)?.question}</button> : null}</p> : null}</div> : null}
    </section>
  );
}
