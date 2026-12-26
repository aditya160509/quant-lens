"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import toast from "react-hot-toast";
import { studio } from "../api";
import { PAGE, write } from "./shared";

type Waiting = { job_id: string; status: string; feature_id: string; name: string; progress: number | null; paused: boolean };
type Past = { job_id: string; status: string; feature: string; kind: string; name: string; error: string | null; at: number; seconds: number | null };
/** What runs now, what comes next and what has ended, with the time each took. */
export function Queue() {
  const qc = useQueryClient(), q = useQuery({ queryKey: ["studio", "queue"], refetchInterval: 1500, queryFn: () => studio<Waiting[]>("GET", "/queue") }).data ?? [], past = useQuery({ queryKey: ["studio", "queue", "past", q.length], refetchInterval: 15_000, queryFn: () => studio<{ rows: Past[] }>("GET", "/queue/past") }).data?.rows ?? [];
  const [tell, setTell] = useState(() => { try { return localStorage.getItem("runs:tell") === "1" && Notification.permission === "granted"; } catch { return false; } }), before = useRef<Waiting[]>([]);
  useEffect(() => { const gone = before.current.filter((x) => !q.some((y) => y.job_id === x.job_id)); before.current = q; if (tell) for (const x of gone) try { new Notification("Run finished", { body: x.name }); } catch { /* not on this browser */ } }, [q, tell]);
  const act = (path: string, said = "") => void studio("POST", path).then(() => { if (said) toast.success(said); return qc.invalidateQueries({ queryKey: ["studio", "queue"] }); }, (e: Error) => toast.error(e.message)), turn = () => { const set = (v: boolean) => { setTell(v); try { localStorage.setItem("runs:tell", v ? "1" : "0"); } catch { /* blocked */ } }; if (tell) set(false); else void Notification.requestPermission().then((p) => (p === "granted" ? set(true) : toast.error("The browser does not allow notifications here"))); };
  return <div className="rn-scroll rn-queue"><section><header><h2>Now and next</h2>{typeof Notification === "undefined" ? null : <label><input type="checkbox" checked={tell} onChange={turn} />Tell me when one ends</label>}</header>
    {q.map((x, i) => <div key={x.job_id} className="rn-job"><div><b>{x.name}</b><span>{x.status === "running" ? (x.paused ? "Paused" : "Running") : `Waiting, number ${i + 1 - q.filter((y) => y.status === "running").length}`}</span></div>{x.status === "running" ? <progress max={100} value={x.progress ?? undefined} aria-label={x.name} /> : null}{x.status === "running" && x.feature_id === "st02" ? <button type="button" className="btn sm" onClick={() => act(`/jobs/${x.job_id}/${x.paused ? "resume" : "pause"}`)}>{x.paused ? "Resume" : "Pause"}</button> : null}{x.status === "queued" && i > q.filter((y) => y.status === "running").length ? <button type="button" className="btn sm" onClick={() => act(`/queue/${x.job_id}/first`)}>Next</button> : null}<button type="button" className="btn sm ghost" onClick={() => act(`/jobs/${x.job_id}/cancel`)}>Cancel</button></div>)}{!q.length ? <p className="rn-none">Nothing is running</p> : null}</section>
    {past.length ? <section><header><h2>Ended</h2></header>{past.map((x) => <div key={x.job_id} className="rn-job"><div><b>{x.name}</b><span data-tone={x.status === "failed" ? "down" : undefined}>{x.kind}{x.status === "completed" ? "" : x.status === "failed" ? `. ${x.error ?? "Failed"}` : ". Cancelled"}</span></div><small>{write("seconds", x.seconds)}</small><small>{write("at", x.at)}</small>{x.status === "completed" ? <Link className="btn sm ghost" href={`/studio/${PAGE[x.feature]}?run=${x.job_id}`}>Open</Link> : <button type="button" className="btn sm ghost" onClick={() => act(`/queue/${x.job_id}/retry`, "In the queue")}>Retry</button>}</div>)}</section> : null}</div>;
}
