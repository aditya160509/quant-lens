"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { call, useDo, useOpen, type Project } from "../api";
import { Busy, Nothing } from "../parts";

/** Joining a class: a name, and nothing else. */
export function Join({ code, project }: { code: string; project?: Project }) {
  const got = useQuery({ queryKey: ["research", "join", code], queryFn: () => call<{ name: string; task: string; exercise: number }>("GET", `/join/${encodeURIComponent(code)}`), retry: false }), act = useDo(), router = useRouter(), [who, setWho] = useState(""), [busy, setBusy] = useState(false);
  if (got.isLoading) return <Busy />;
  if (!got.data) return <Nothing said={got.error?.message ?? "No class has this code"}><button type="button" className="btn" onClick={() => router.replace("/research")}>Go to Research</button></Nothing>;
  const go = async (id: string | null) => { setBusy(true); try { const p = await call<{ id: string }>("POST", `/join/${encodeURIComponent(code)}`, { who, project: id }); useOpen.getState().open(p.id); await act.fresh("project", "projects"); router.replace("/research"); } catch (e) { act.tell(e); setBusy(false); } };
  return <div className="rs-scroll"><form className="rs-page rs-start" onSubmit={(e) => { e.preventDefault(); void go(null); }}><h1>{got.data.name}</h1>{got.data.task ? <p className="rs-task">{got.data.task}</p> : null}
    <label className="field"><span>Your name</span><input className="input" autoFocus value={who} onChange={(e) => setWho(e.target.value)} /></label>
    <div className="rs-row"><button className="btn primary" disabled={busy || !who.trim()}>{got.data.exercise ? "Start the exercise" : "Join with a new project"}</button>{!got.data.exercise && project ? <button type="button" className="btn" disabled={busy || !who.trim()} onClick={() => void go(project.id)}>Join with {project.name}</button> : null}</div></form></div>;
}
