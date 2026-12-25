"use client";

import { useEffect, useRef, useState } from "react";
import { Upload } from "@/kit/icons";
import { call, EMPTY, useCards, useDo, usePanel, useTemplates, type Holding, type Trade } from "../api";
import { day, dollars, pct } from "../views/parts";
import { Dialog } from "./Dialog";

type Line = Holding & { name: string; price?: number; value?: number | null };
type Look = { kind: "holdings" | "trades" | "series"; reading?: string; rows: (Line & Trade)[]; cash: number; problems: { line: number; text: string; why: string }[]; holdings?: Line[]; splits?: { ref: string; name: string; split: number; trades: number }[]; from?: string; to?: string; dates?: string[]; returns?: number[] };
const READ: [string, string][] = [["shares", "Shares"], ["value", "Money"], ["weight", "Weights"]];

export function Import() {
  const { panel, open } = usePanel();
  if (panel?.kind !== "import") return null;
  return <Form into={panel.into} onClose={() => open(null)} />;
}

/** Paste or drop holdings, a broker's trades or a return series. What was understood is shown before anything is saved. */
function Form({ into, onClose }: { into: string | null; onClose: () => void }) {
  const [text, setText] = useState(""), [file, setFile] = useState<File | null>(null), [reading, setReading] = useState<string | null>(null), [look, setLook] = useState<Look | null>(null), [error, setError] = useState<string | null>(null), [name, setName] = useState(""), [busy, setBusy] = useState(false), [over, setOver] = useState(false);
  const cards = useCards().data ?? [], target = cards.find((c) => c.id === into), act = useDo(), open = usePanel((s) => s.open), ready = useTemplates().data ?? [], pick = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!text.trim() && !file) { setLook(null); setError(null); return; }
    let gone = false;
    const t = setTimeout(() => {
      const form = new FormData(), q = reading ? `?reading=${reading}` : "";
      if (file) form.append("upload", file);
      (file ? call<Look>("POST", `/import/file${q}`, form) : call<Look>("POST", "/import/text", { text, reading })).then((d) => { if (!gone) { setLook(d); setError(null); } }, (e: Error) => { if (!gone) { setLook(null); setError(e.message); } });
    }, file ? 0 : 300);
    return () => { gone = true; clearTimeout(t); };
  }, [text, file, reading]);
  const take = (f?: File | null) => { if (f) { setFile(f); setText(""); setReading(null); if (!name) setName(f.name.replace(/\.[^.]+$/, "").slice(0, 60)); } };
  const isTrades = look?.kind === "trades", list = isTrades ? look.holdings ?? [] : (look?.rows as Line[] | undefined) ?? [], total = list.reduce((s, r) => s + (r.value ?? 0), 0) + (look?.cash ?? 0), byWeight = look?.reading === "weight";
  const clean = ({ ref, shares, weight, cost, target: aim, group, account }: Line): Holding => ({ ref, shares, weight, cost, target: aim ?? (byWeight ? weight : null), group: group ?? "", account: account ?? "" });
  const save = async (add: boolean) => {
    if (!look) return;
    setBusy(true);
    let ok: unknown;
    if (look.kind === "series") { const s = await act.series(name.trim() || "Own series", look.dates!, look.returns!); ok = s; if (s) { open({ kind: "edit", id: into, start: into ? undefined : { name: name.trim(), holdings: [{ ref: `x:${s.id}`, amount: 10_000, group: "", account: "" }] } }); setBusy(false); return; } }
    else if (add && into && isTrades) ok = await act.trades(into, look.rows);
    else ok = await act.create({ ...EMPTY, name: name.trim() || "My portfolio", cash: byWeight ? 0 : look.cash, holdings: isTrades ? [] : list.map(clean), trades: isTrades ? look.rows : [] });
    setBusy(false);
    if (ok) onClose();
  };
  const fits = look && (look.kind === "series" || list.length > 0 || look.cash > 0);
  return (
    <Dialog wide={Boolean(look)} title="Import" onClose={onClose} foot={<><button type="button" className="btn" onClick={onClose}>Cancel</button>
      {isTrades && target ? <button type="button" className="btn" disabled={busy || !fits} onClick={() => void save(true)}>Add to {target.name}</button> : null}
      <button type="button" className="btn primary" disabled={busy || !fits} onClick={() => void save(false)}>{look?.kind === "series" ? "Save series" : "Save as a new portfolio"}</button></>}>
      <div className="pf-drop" data-over={over || undefined} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}>
        {file ? <p>{file.name}<button type="button" className="btn sm ghost" onClick={() => { setFile(null); setLook(null); }}>Remove</button></p>
          : <textarea className="input" autoFocus rows={look ? 4 : 9} spellCheck={false} aria-label="Holdings or trades" placeholder={"AAPL 10\nSPY 25\nAGG 40"} value={text} onChange={(e) => { setText(e.target.value); setReading(null); }} />}
        <button type="button" className="btn sm" onClick={() => pick.current?.click()}><Upload size={13} />Choose a file</button><span>Holdings or trades, as CSV or Excel</span>
        <input ref={pick} type="file" hidden accept=".csv,.tsv,.txt,.xlsx" onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} /></div>
      {error ? <p className="pf-why" role="alert">{error}</p> : null}
      {look ? <>
        <div className="pf-form"><label className="field"><span>Name</span><input className="input" maxLength={80} placeholder={look.kind === "series" ? "Own series" : "My portfolio"} value={name} onChange={(e) => setName(e.target.value)} /></label>
          {look.kind === "holdings" ? <label className="field"><span>The numbers are</span><select className="input" value={look.reading} onChange={(e) => setReading(e.target.value)}>{READ.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></label> : null}</div>
        {look.kind === "series" ? <p className="pf-say">{`${look.dates!.length.toLocaleString("en-US")} days, ${day(look.dates![0])} to ${day(look.dates!.at(-1))}.`}</p> : <>
          <p className="pf-say">{isTrades ? `${look.rows.length} trades from ${day(look.from)} to ${day(look.to)}. They leave:` : byWeight ? `${list.length} holdings${look.cash > 0.0005 ? ` and ${pct(look.cash, 0)} cash` : ""}.` : `${list.length} holdings worth ${dollars(total)}${look.cash ? `, ${dollars(look.cash)} of it cash` : ""}.`}</p>
          <div className="rs-scroll pf-tall"><table className="ch-rows"><thead><tr><th scope="col">Holding</th><th scope="col">{byWeight ? "Weight" : "Shares"}</th>{byWeight ? null : <>{isTrades ? null : <><th scope="col">Price</th><th scope="col">Value</th></>}<th scope="col">Paid a share</th></>}</tr></thead>
            <tbody>{list.map((r, i) => <tr key={`${r.ref}${i}`}><th scope="row">{r.name}</th><td>{byWeight ? pct(r.weight, 1) : Number((r.shares ?? 0).toFixed(4)).toLocaleString("en-US")}</td>{byWeight ? null : <>{isTrades ? null : <><td>{r.price ? r.price.toFixed(2) : ""}</td><td>{dollars(r.value)}</td></>}<td>{r.cost ? r.cost.toFixed(2) : ""}</td></>}</tr>)}</tbody></table></div>
          {look.splits?.length ? <p className="pf-say">{`${look.splits.map((s) => `${s.name} has split since: ${s.split >= 1 ? `each share then is ${Number(s.split.toFixed(3))} now` : `${Number((1 / s.split).toFixed(1))} shares then are one now`}`).join(". ")}. You can change this under Edit, Trades.`}</p> : null}</>}
        {look.problems.length ? <div className="pf-left"><h3>Left out</h3><ul>{look.problems.slice(0, 30).map((p) => <li key={`${p.line}${p.text}`}><b>Line {p.line}</b><span>{p.text}</span><span>{p.why}</span></li>)}</ul>{look.problems.length > 30 ? <p className="pf-say">And {look.problems.length - 30} more.</p> : null}</div> : null}
      </> : !file && !text && ready.length ? <div className="pf-ready"><h3>Or start from a ready one</h3><div>{ready.map((t) => <button key={t.name} type="button" className="btn sm" onClick={() => void act.create({ ...EMPTY, name: t.name, holdings: t.holdings }).then((p) => { if (p) onClose(); })}>{t.name}</button>)}</div></div> : null}
    </Dialog>
  );
}
