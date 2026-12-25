"use client";

import { useEffect, useRef, useState } from "react";
import { Upload } from "@/kit/icons";
import { call, EMPTY, useActive, useCards, useDo, usePanel, useTemplates, type Holding, type Trade } from "../api";
import { day, dollars, pct } from "../views/parts";
import { Dialog } from "./Dialog";
import { TickerField } from "./TickerField";

type Line = Holding & { name: string; price?: number; value?: number | null };
type Column = { at: number; title: string; is: string; sample: string[] };
type Look = { columns?: Column[]; shape?: string; known?: boolean; why?: string; account?: string; kind: "holdings" | "trades" | "series" | "unknown"; reading?: string; rows: (Line & Trade)[]; cash: number; problems: { line: number; text: string; why: string; unknown?: boolean }[]; holdings?: Line[]; splits?: { ref: string; name: string; split: number; trades: number }[]; from?: string; to?: string; dates?: string[]; returns?: number[] };
/** What a column can be. */
const IS: [string, string][] = [["", "Leave out"], ["ref", "Ticker"], ["shares", "Shares"], ["value", "Value"], ["weight", "Weight"], ["cost", "Paid a share"], ["cost_total", "Paid in all"], ["target", "Target"], ["group", "Group"], ["account", "Account"], ["date", "Date"], ["kind", "Buy or sell"], ["price", "Price"], ["amount", "Amount"], ["fee", "Fee"], ["return", "Return"], ["level", "Price level"]];
const READ: [string, string][] = [["shares", "Shares"], ["value", "Money"], ["weight", "Weights"]];

export function Import() {
  const { panel, open } = usePanel();
  if (panel?.kind !== "import") return null;
  return <Form key={panel.file?.name ?? ""} into={panel.into} dropped={panel.file} onClose={() => open(null)} />;
}

/** Paste or drop holdings, a broker's trades or a return series. What was understood is shown before anything is saved. */
function Form({ into, dropped, onClose }: { into: string | null; dropped?: File; onClose: () => void }) {
  const [cols, setCols] = useState<Record<string, number> | null>(null), [names, setNames] = useState<Record<string, string>>({}), [account, setAccount] = useState<string | null>(null), [asking, setAsking] = useState(false);
  const [text, setText] = useState(""), [file, setFile] = useState<File | null>(dropped ?? null), [reading, setReading] = useState<string | null>(null), [look, setLook] = useState<Look | null>(null), [error, setError] = useState<string | null>(null), [name, setName] = useState(""), [busy, setBusy] = useState(false), [over, setOver] = useState(false);
  const cards = useCards().data ?? [], target = cards.find((c) => c.id === into), act = useDo(), open = usePanel((s) => s.open), ready = useTemplates().data ?? [], pick = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!text.trim() && !file) { setLook(null); setError(null); return; }
    let gone = false;
    const t = setTimeout(() => {
      const how = { ...(cols ? { columns: cols } : {}), ...(Object.keys(names).length ? { names } : {}), ...(account !== null ? { account } : {}) }, form = new FormData(), q = `?${new URLSearchParams({ ...(reading ? { reading } : {}), how: JSON.stringify(how) })}`;
      if (file) form.append("upload", file);
      (file ? call<Look>("POST", `/import/file${q}`, form) : call<Look>("POST", "/import/text", { text, reading, ...how })).then((d) => { if (!gone) { setLook(d); setError(null); } }, (e: Error) => { if (!gone) { setLook(null); setError(e.message); } });
    }, file ? 0 : 300);
    return () => { gone = true; clearTimeout(t); };
  }, [text, file, reading, cols, names, account]);
  const fresh = () => { setCols(null); setNames({}); setAccount(null); setAsking(false); };
  const take = (f?: File | null) => { if (f) { fresh(); setFile(f); setText(""); setReading(null); if (!name) setName(f.name.replace(/\.[^.]+$/, "").slice(0, 60)); } };
  const isTrades = look?.kind === "trades", list = isTrades ? look.holdings ?? [] : (look?.rows as Line[] | undefined) ?? [], total = list.reduce((s, r) => s + (r.value ?? 0), 0) + (look?.cash ?? 0), byWeight = look?.reading === "weight";
  const clean = ({ ref, shares, weight, cost, target: aim, group, account }: Line): Holding => ({ ref, shares, weight, cost, target: aim ?? (byWeight ? weight : null), group: group ?? "", account: account ?? "" });
  const save = async (add: boolean) => {
    if (!look) return;
    setBusy(true);
    await teach();
    let ok: unknown;
    if (look.kind === "series") { const s = await act.series(name.trim() || "Own series", look.dates!, look.returns!); ok = s; if (s) { open({ kind: "edit", id: into, start: into ? undefined : { name: name.trim(), holdings: [{ ref: `x:${s.id}`, amount: 10_000, group: "", account: "" }] } }); setBusy(false); return; } }
    else if (add && into && isTrades) ok = await act.trades(into, look.rows);
    else ok = await act.create({ ...EMPTY, name: name.trim() || "My portfolio", cash: byWeight ? 0 : look.cash, holdings: isTrades ? [] : list.map(clean), trades: isTrades ? look.rows : [] });
    setBusy(false);
    if (ok) onClose();
  };
  const mean = (at: number, is: string) => { const now = Object.fromEntries((look?.columns ?? []).filter((c) => c.is).map((c) => [c.is, c.at])); for (const k of Object.keys(now)) if (now[k] === at || k === is) delete now[k]; setCols(is ? { ...now, [is]: at } : now); };
  const teach = async () => { if (look?.shape && (cols || Object.keys(names).length || account !== null)) await call("POST", "/import/teach", { shape: look.shape, columns: cols, names, account }).catch(() => null); };
  const fits = look && look.kind !== "unknown" && (look.kind === "series" || list.length > 0 || look.cash > 0);
  return (
    <Dialog wide={Boolean(look)} title="Import" onClose={onClose} foot={<><button type="button" className="btn" onClick={onClose}>Cancel</button>
      {isTrades && target ? <button type="button" className="btn" disabled={busy || !fits} onClick={() => void save(true)}>Add to {target.name}</button> : null}
      <button type="button" className="btn primary" disabled={busy || !fits} onClick={() => void save(false)}>{look?.kind === "series" ? "Save series" : "Save as a new portfolio"}</button></>}>
      <div className="pf-drop" data-over={over || undefined} onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files[0]); }}>
        {file ? <p>{file.name}<button type="button" className="btn sm ghost" onClick={() => { setFile(null); setLook(null); }}>Remove</button></p>
          : <textarea className="input" autoFocus rows={look ? 4 : 9} spellCheck={false} aria-label="Holdings or trades" placeholder={"AAPL 10\nSPY 25\nAGG 40"} value={text} onChange={(e) => { setText(e.target.value); setReading(null); setCols(null); }} />}
        <button type="button" className="btn sm" onClick={() => pick.current?.click()}><Upload size={13} />Choose a file</button><span>Holdings or trades, as CSV or Excel</span>
        <input ref={pick} type="file" hidden accept=".csv,.tsv,.txt,.xlsx" onChange={(e) => { take(e.target.files?.[0]); e.target.value = ""; }} /></div>
      {error ? <p className="pf-why" role="alert">{error}</p> : null}
      {look?.columns && look.columns.length > 1 ? <section className="pf-cols" data-ask={look.kind === "unknown" || undefined}>
        {look.kind === "unknown" ? <p className="pf-say">{look.why}</p> : null}
        {look.kind === "unknown" || asking ? <div className="rs-scroll"><table className="ch-rows"><thead><tr>{look.columns.map((c) => <th key={c.at} scope="col" className="ch-set">{c.title || `Column ${c.at + 1}`}</th>)}</tr></thead><tbody>
          <tr>{look.columns.map((c) => <td key={c.at} className="ch-set"><select className="input sm" aria-label={`What ${c.title || `column ${c.at + 1}`} is`} value={c.is} onChange={(e) => mean(c.at, e.target.value)}>{IS.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></td>)}</tr>
          {[0, 1, 2].map((i) => <tr key={i}>{look.columns!.map((c) => <td key={c.at} className="ch-set">{c.sample[i] ?? ""}</td>)}</tr>)}</tbody></table></div>
          : <button type="button" className="btn sm ghost" onClick={() => setAsking(true)}>{`Read as ${look.columns.filter((c) => c.is).map((c) => IS.find(([k]) => k === c.is)?.[1].toLowerCase()).join(", ")}. Change`}</button>}</section> : null}
      {look && look.kind !== "unknown" ? <>
        <div className="pf-form"><label className="field"><span>Name</span><input className="input" maxLength={80} placeholder={look.kind === "series" ? "Own series" : "My portfolio"} value={name} onChange={(e) => setName(e.target.value)} /></label>
          {look.kind === "holdings" ? <label className="field"><span>The numbers are</span><select className="input" value={look.reading} onChange={(e) => setReading(e.target.value)}>{READ.map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></label> : null}
          {look.kind === "series" || look.columns?.some((c) => c.is === "account") ? null : <label className="field"><span>Account</span><input className="input" maxLength={60} value={account ?? look.account ?? ""} onChange={(e) => setAccount(e.target.value)} /></label>}</div>
        {look.kind === "series" ? <p className="pf-say">{`${look.dates!.length.toLocaleString("en-US")} days, ${day(look.dates![0])} to ${day(look.dates!.at(-1))}.`}</p> : <>
          <p className="pf-say">{isTrades ? `${look.rows.length} trades from ${day(look.from)} to ${day(look.to)}. They leave:` : byWeight ? `${list.length} holdings${look.cash > 0.0005 ? ` and ${pct(look.cash, 0)} cash` : ""}.` : `${list.length} holdings worth ${dollars(total)}${look.cash ? `, ${dollars(look.cash)} of it cash` : ""}.`}</p>
          <div className="rs-scroll pf-tall"><table className="ch-rows"><thead><tr><th scope="col">Holding</th><th scope="col">{byWeight ? "Weight" : "Shares"}</th>{byWeight ? null : <>{isTrades ? null : <><th scope="col">Price</th><th scope="col">Value</th></>}<th scope="col">Paid a share</th></>}</tr></thead>
            <tbody>{list.map((r, i) => <tr key={`${r.ref}${i}`}><th scope="row">{r.name}</th><td>{byWeight ? pct(r.weight, 1) : Number((r.shares ?? 0).toFixed(4)).toLocaleString("en-US")}</td>{byWeight ? null : <>{isTrades ? null : <><td>{r.price ? r.price.toFixed(2) : ""}</td><td>{dollars(r.value)}</td></>}<td>{r.cost ? r.cost.toFixed(2) : ""}</td></>}</tr>)}</tbody></table></div>
          {look.splits?.length ? <p className="pf-say">{`${look.splits.map((s) => `${s.name} has split since: ${s.split >= 1 ? `each share then is ${Number(s.split.toFixed(3))} now` : `${Number((1 / s.split).toFixed(1))} shares then are one now`}`).join(". ")}. You can change this under Edit, Trades.`}</p> : null}</>}
        {look.problems.length ? <div className="pf-left"><h3>Left out</h3><ul>{look.problems.slice(0, 30).map((p) => <li key={`${p.line}${p.text}`}><b>Line {p.line}</b><span>{p.text}</span><span>{p.why}</span>{p.unknown ? <TickerField label="Its ticker" onPick={(ref) => setNames({ ...names, [p.text]: ref })} /> : null}</li>)}</ul>{look.problems.length > 30 ? <p className="pf-say">And {look.problems.length - 30} more.</p> : null}</div> : null}
      </> : !file && !text && ready.length ? <div className="pf-ready"><h3>Or start from a ready one</h3><div>{ready.map((t) => <button key={t.name} type="button" className="btn sm" onClick={() => void act.create({ ...EMPTY, name: t.name, holdings: t.holdings }).then((p) => { if (p) onClose(); })}>{t.name}</button>)}</div></div> : null}
    </Dialog>
  );
}

/** A file dropped anywhere on the page opens in Import. */
export function DropAnywhere() {
  const open = usePanel((s) => s.open), panel = usePanel((s) => s.panel), id = useActive((s) => s.id), [over, setOver] = useState(false), depth = useRef(0);
  useEffect(() => {
    if (panel) return;
    const files = (e: DragEvent) => Boolean(e.dataTransfer?.types.includes("Files"));
    const enter = (e: DragEvent) => { if (files(e)) { depth.current++; setOver(true); } }, leave = (e: DragEvent) => { if (files(e) && --depth.current <= 0) { depth.current = 0; setOver(false); } };
    const hold = (e: DragEvent) => { if (files(e)) e.preventDefault(); }, drop = (e: DragEvent) => { if (!files(e)) return; e.preventDefault(); depth.current = 0; setOver(false); const f = e.dataTransfer!.files[0]; if (f) open({ kind: "import", into: id, file: f }); };
    const on: [string, (e: DragEvent) => void][] = [["dragenter", enter], ["dragleave", leave], ["dragover", hold], ["drop", drop]];
    on.forEach(([k, f]) => window.addEventListener(k, f as EventListener));
    return () => on.forEach(([k, f]) => window.removeEventListener(k, f as EventListener));
  }, [open, panel, id]);
  return over ? <div className="pf-dropping" role="status"><b>Drop to import</b></div> : null;
}
