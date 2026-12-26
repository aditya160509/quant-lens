"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import toast from "react-hot-toast";
import { Diff } from "@/kit/Diff";
import { studio } from "../api";
import { Numbers } from "./Talk";
import type { Changed, Thread } from "./shared";

/** What the agent changed, beside what it did to the backtest. Each block can be refused, each line can be commented on, and what is left becomes a new version. */
export function Work({ t, idle, note }: { t: Thread; idle: boolean; note: (at: string, text: string) => void }) {
  const qc = useQueryClient(), key = ["studio", "agents", "changes", t.id], d = useQuery({ queryKey: [...key, t.updated], queryFn: () => studio<Changed>("GET", `/agents/${t.id}/changes`), placeholderData: (p) => p }).data, [busy, setBusy] = useState(false), [line, setLine] = useState<{ path: string; n: number } | null>(null), [text, setText] = useState("");
  const again = () => void qc.invalidateQueries({ queryKey: ["studio", "agents"] }), drop = (path: string, block?: number) => void studio("POST", `/agents/${t.id}/drop`, { path, block }).then(again, (e: Error) => toast.error(e.message)), take = () => { setBusy(true); void studio<{ version: number }>("POST", `/agents/${t.id}/take`).then((r) => { toast.success(`Saved as version ${r.version}`); void qc.invalidateQueries({ queryKey: ["studio"] }); }, (e: Error) => toast.error(e.message)).finally(() => setBusy(false)); };
  if (!d?.files.length) return <p className="ag-none">{t.saved ? `Saved as version ${t.saved}` : "Nothing changed yet"}</p>;
  return <div className="ag-work"><header><b>{d.files.length === 1 ? d.files[0]!.path : `${d.files.length} files`}</b>{d.moved ? <span title="Both changes are joined when you save">The strategy has changed since</span> : null}<i /><button type="button" className="btn primary" disabled={!idle || busy} onClick={take}>Save as a version</button></header>{t.proof?.after ? <Numbers before={t.proof.before} after={t.proof.after} /> : null}
    {d.files.map((f) => <section key={f.path}><h4>{f.path}<button type="button" className="btn sm ghost" disabled={!idle} onClick={() => drop(f.path)}>Refuse all of it</button></h4><Diff old={f.old} now={f.new} blocks={f.blocks} split={false} context={2} onLine={(n, side) => side === "new" && setLine({ path: f.path, n })} tools={idle ? (i) => <button type="button" onClick={() => drop(f.path, i)}>Refuse</button> : undefined} notes={line?.path === f.path ? { [line.n]: <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) note(`${f.path} line ${line.n}`, text.trim()); setText(""); setLine(null); }}><input className="input" autoFocus placeholder="Say what is wrong here" aria-label="Comment" value={text} onChange={(e) => setText(e.target.value)} onKeyDown={(e) => e.key === "Escape" && setLine(null)} /></form> } : undefined} /></section>)}</div>;
}
