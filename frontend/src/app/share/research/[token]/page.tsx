"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import toast from "react-hot-toast";
import { Dot, Tabs } from "@/workspace/ui";
import { BASE, call, type Comment, type Run } from "@/modules/research/api";
import { ago, show } from "@/modules/research/format";
import "@/workspace/workspace.css";
import "@/modules/research/research.css";

type Opened = { name: string; role: string; runs: Run[]; data: { name: string; rows: number; steps: string[] }[]; notes: string[]; comments: Comment[]; changed: { what: string; said: string; at: number }[] };
type Tab = "results" | "comments" | "changed";

/** What a guide sees from a link: the paper, how each number was made, and a place to answer. No account and no data. */
export default function OpenedResearch() {
  const { token } = useParams<{ token: string }>(), client = useQueryClient(), key = ["research-open", token];
  const got = useQuery({ queryKey: key, queryFn: () => call<Opened>("GET", `/open/${token}`), retry: false, refetchOnWindowFocus: false });
  const pages = useQuery({ queryKey: ["research-open-pages", token], enabled: Boolean(got.data), queryFn: () => call<{ mark: string; pages: number }>("GET", `/open/${token}/pages`), retry: false, refetchOnWindowFocus: false });
  const [tab, setTab] = useState<Tab>("results"), [text, setText] = useState(""), [who, setWho] = useState(""), [place, setPlace] = useState("");
  const d = got.data;
  if (!d) return <div className="ws-tokens is-light rs-open"><div className="rs-nothing"><p>{got.isLoading ? "Opening" : got.error?.message ?? "This link is closed"}</p></div></div>;
  const send = async () => {
    try { await call("POST", `/open/${token}/comments`, { text, who, place }); setText(""); setPlace(""); toast.success("Sent"); void client.invalidateQueries({ queryKey: key }); } catch (e) { toast.error(e instanceof Error ? e.message : "It was not sent"); }
  };
  return (
    <div className="ws-tokens is-light rs-open">
      <header><h1>{d.name}</h1><span className="rs-gap" /><a className="btn sm" href={`${BASE}/open/${token}/paper.pdf`}>Save the PDF</a><Link href="/" className="rs-faint">ATLAS</Link></header>
      <main>{pages.data ? <div className="rs-pages">{Array.from({ length: pages.data.pages }, (_, i) => (
        // oxlint-disable-next-line next/no-img-element, react/no-array-index-key -- printed pages, in their order, drawn by our own server
        <img key={i} alt={`Page ${i + 1}`} loading="lazy" src={`${BASE}/open/${token}/pages/${pages.data.mark}/${i}.png`} />))}</div> : <p className="rs-faint">{pages.error?.message ?? "Setting the pages"}</p>}</main>
      <aside>
        <Tabs<Tab> value={tab} onChange={setTab} tabs={[{ id: "results", label: "How it was made" }, { id: "comments", label: "Comments" }, { id: "changed", label: "Since last time" }]} />
        {tab === "results" ? <>
          {d.notes.length ? <ul className="rs-faults">{d.notes.map((n) => <li key={n} data-level={2}><p>{n}</p></li>)}</ul> : null}
          <div>{d.data.map((t) => <details key={t.name}><summary>{t.name}, {t.rows.toLocaleString("en-US")} rows</summary>{t.steps.length ? t.steps.map((s, i) => <p key={i}>{s}</p>) : <p>Used as it came.</p>}</details>)}
            {d.runs.map((r) => <details key={r.id}><summary>{r.title || r.name}</summary><p>{r.answer.said}</p>{r.answer.checks.map((c) => <p key={c.name}><Dot tone={c.ok === false ? "warn" : c.ok ? "up" : null} /> {c.name}. {c.said}</p>)}
              <p className="rs-faint">{Object.values(r.answer.facts).slice(0, 5).map((f) => `${f.label} ${show(f.value, f.as)}`).join(", ")}</p>{d.role === "comment" ? <button type="button" className="link" onClick={() => { setPlace(r.id); setTab("comments"); }}>Comment on this</button> : null}</details>)}</div></>
          : tab === "comments" ? <>
            {d.role === "comment" ? <form onSubmit={(e) => { e.preventDefault(); void send(); }}>{place ? <p className="rs-faint">On {d.runs.find((r) => r.id === place)?.name}. <button type="button" className="link" onClick={() => setPlace("")}>On the whole paper instead</button></p> : null}
              <textarea className="input" rows={4} aria-label="Your comment" placeholder="Your comment" value={text} onChange={(e) => setText(e.target.value)} /><input className="input" aria-label="Your name" placeholder="Your name" value={who} onChange={(e) => setWho(e.target.value)} /><button className="btn primary" disabled={!text.trim()} style={{ justifySelf: "start" }}>Send</button></form> : null}
            <ul className="rs-talk">{[...d.comments].reverse().map((c) => <li key={c.id} data-done={c.done || undefined}><div><b>{c.who}</b><time>{ago(c.at)}</time>{c.place ? <span>{d.runs.find((r) => r.id === c.place)?.name}</span> : null}<p>{c.text}</p></div></li>)}</ul></>
            : <ul>{d.changed.length ? d.changed.map((c, i) => <li key={i} style={{ padding: "6px 0" }}>{c.said}<br /><span className="rs-faint">{ago(c.at)}</span></li>) : <li className="rs-faint">Nothing has changed since you last looked.</li>}</ul>}
      </aside>
    </div>
  );
}
