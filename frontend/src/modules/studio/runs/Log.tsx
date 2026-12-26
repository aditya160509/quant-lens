"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useDeferredValue, useState } from "react";
import { studio } from "../api";
import { write } from "./shared";

type Row = { at: number; actor: string; action: string; strategy_id: string | null; name: string | null; detail: Record<string, unknown> };
const words = (a: string) => a.replace(/^st01$/, "backtest").replace(/^st02$/, "sweep").replace(/^st03$/, "validation").replace(/^st05$/, "paper").replace(/_/g, " ").replace(/^./, (x) => x.toUpperCase()), more = (d: Row["detail"]) => Object.entries(d ?? {}).filter(([k, v]) => v !== null && v !== "" && !/hash|job_id/.test(k)).map(([k, v]) => `${k.replace(/_/g, " ")} ${typeof v === "object" ? JSON.stringify(v) : v}`).join(", ");
/** Who and what changed each thing. */
export function Log() {
  const [q, setQ] = useState(""), [actor, setActor] = useState(""), [action, setAction] = useState(""), find = useDeferredValue(q), d = useQuery({ queryKey: ["studio", "log", find, actor, action], placeholderData: keepPreviousData, queryFn: () => studio<{ rows: Row[]; actors: string[]; actions: string[] }>("GET", `/log?${new URLSearchParams({ q: find, actor, action })}`) }).data; if (!d) return null;
  const file = () => { const cell = (v: unknown) => `"${String(v ?? "").replace(/^([=+\-@])/, "'$1").replace(/"/g, '""')}"`, a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([["When,Who,What,Strategy,Detail", ...d.rows.map((r) => [new Date(r.at * 1000).toISOString(), r.actor, words(r.action), r.name, more(r.detail)].map(cell).join(","))].join("\n")], { type: "text/csv" })); a.download = "log.csv"; a.click(); URL.revokeObjectURL(a.href); };
  return <><div className="rn-bar"><input className="input" type="search" placeholder="Search" aria-label="Search the log" value={q} onChange={(e) => setQ(e.target.value)} /><select className="input" aria-label="Who" value={actor} onChange={(e) => setActor(e.target.value)}><option value="">Everyone</option>{d.actors.map((a) => <option key={a} value={a}>{words(a)}</option>)}</select><select className="input" aria-label="What" value={action} onChange={(e) => setAction(e.target.value)}><option value="">Everything</option>{d.actions.map((a) => <option key={a} value={a}>{words(a)}</option>)}</select><i /><button type="button" className="btn ghost" onClick={file}>Export</button></div>
    <div className="rn-scroll"><table className="rn-table"><thead><tr>{["When", "Who", "What", "Strategy", "Detail"].map((h) => <th key={h} scope="col" className="rn-th">{h}</th>)}</tr></thead><tbody>{d.rows.map((r, i) => <tr key={i}><td>{write("at", r.at)}</td><td>{words(r.actor)}</td><td>{words(r.action)}</td><td>{r.name && r.strategy_id ? <Link href={`/studio/build/${r.strategy_id}`}>{r.name}</Link> : "–"}</td><td title={more(r.detail)}>{more(r.detail)}</td></tr>)}</tbody></table>{!d.rows.length ? <p className="rn-none">Nothing matches</p> : null}</div></>;
}
