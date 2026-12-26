"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { Search, Upload } from "@/kit/icons";
import { useDo, useMeta, useOpen, useProjects } from "../api";
import { ago } from "../format";
import { hrefOf } from "../pages";
import { Busy } from "../parts";

const KINDS = [["college", "College project"], ["thesis", "Thesis"], ["article", "Paper"], ["quick", "Quick question"]] as const;

/** The first screen: a file, a question, or a finished one to look at. No form before it. */
export function Start() {
  const act = useDo(), meta = useMeta(), list = useProjects(), router = useRouter(), input = useRef<HTMLInputElement>(null), open = useOpen((s) => s.open);
  const [busy, setBusy] = useState(""), [q, setQ] = useState(""), [kind, setKind] = useState<string>("college"), [over, setOver] = useState(false);
  const begin = async (f: File) => {
    setBusy("Reading the file");
    const p = await act.create(f.name.replace(/\.[^.]+$/, ""), kind);
    const t = p ? await act.upload(p.id, f) : null;
    setBusy("");
    if (t) router.push("/research/data"); else if (p) router.push("/research");
  };
  const words = q.toLowerCase().split(/\s+/).filter((w) => w.length > 2), hits = words.length ? (meta.data?.studies ?? []).map((s) => ({ s, n: words.filter((w) => `${s.question} ${s.method} ${s.words} ${s.about}`.toLowerCase().includes(w)).length })).filter((x) => x.n).sort((a, b) => b.n - a.n).slice(0, 6) : [];
  return (
    <div className="rs-scroll"><div className="rs-page rs-start">
      <h1>What do you have?</h1>
      <div className="rs-kinds" role="group" aria-label="What is it for">{KINDS.map(([k, n]) => <button key={k} type="button" className="pill" aria-pressed={kind === k} onClick={() => setKind(k)}>{n}</button>)}</div>
      <button type="button" className="rs-drop" data-over={over || undefined} disabled={Boolean(busy)} onClick={() => input.current?.click()} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); const f = e.dataTransfer.files[0]; if (f) void begin(f); }}>
        {busy ? <Busy said={busy} /> : <><Upload size={22} /><b>I have data</b><span>Drop an Excel, CSV, Google Forms, SPSS or Stata file</span></>}</button>
      <input ref={input} type="file" hidden onChange={(e) => { const f = e.target.files?.[0]; if (f) void begin(f); e.target.value = ""; }} />
      <div className="rs-two one">
        <div className="rs-choice"><label><Search size={16} /><input value={q} placeholder="I have a question" aria-label="Your question" onChange={(e) => setQ(e.target.value)} /></label>
          {hits.length ? <ul>{hits.map(({ s }) => <li key={s.id}><button type="button" onClick={() => void act.create(q.trim() || s.question, kind).then((p) => p && router.push(hrefOf(s.page, `/${s.id}`)))}><b>{s.question}</b><span>{s.method}</span></button></li>)}</ul> : null}</div>
      </div>
      <section className="rs-group rs-done"><h2>Finished ones to take apart</h2><ul>{meta.data?.examples.map((e) => <li key={e.id}><button type="button" disabled={Boolean(busy)} onClick={() => { setBusy("Making it"); void act.example(e.id).then((p) => { setBusy(""); if (p) router.push("/research"); }); }}><b>{e.name}</b><span>{e.about}</span><em>{e.data}</em></button></li>)}</ul></section>
      {list.data?.length ? <section className="rs-group"><h2>Your projects</h2><ul>{list.data.map((p) => <li key={p.id}><button type="button" onClick={() => { open(p.id); router.push("/research"); }}><b>{p.name}</b><span>{p.runs} results{p.words ? `, ${p.words.toLocaleString("en-US")} words` : ""}</span><em>{ago(p.updated)}</em></button></li>)}</ul></section> : null}
    </div></div>
  );
}
