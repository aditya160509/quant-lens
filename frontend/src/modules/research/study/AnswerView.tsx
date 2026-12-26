"use client";

import Link from "next/link";
import { useState } from "react";
import toast from "react-hot-toast";
import { Copy, Download, MoreHorizontal } from "@/kit/icons";
import { Dot, MenuItem, MenuRow, Segmented, Tooltip } from "@/workspace/ui";
import { BASE, save, type Answer, type AnswerTable, type Check, type Meta } from "../api";
import { coefText, columnForm, isCoef, show, stars } from "../format";
import { hrefOf } from "../pages";
import { Menu } from "../parts";
import { Figure } from "./Figure";
import { explain } from "./words";

export const copy = (text: string, said = "Copied") => void navigator.clipboard.writeText(text).then(() => toast.success(said), () => toast.error("The browser did not allow copying"));

/** The answer in the order a reader needs it: the finding, whether it can be trusted, the pictures, the tables, the words for the paper. */
export function AnswerView({ run, answer: a, meta, onGo }: { run?: string; answer: Answer; meta?: Meta; onGo?: (study: string, settings: Record<string, unknown>) => void }) {
  const [first, ...rest] = a.charts;
  return (
    <div className="rs-answer">
      <p className="rs-said">{a.said}</p>
      {a.checks.length ? <Checks list={a.checks} meta={meta} onGo={onGo} /> : null}
      <div className="rs-grid">
        {a.tables.slice(0, 1).map((t) => <TableCard key={t.id} table={t} run={run} wide={wide(t) || !first} />)}
        {first ? <ChartCard chart={first} run={run} wide={wide(a.tables[0]) || ["line", "specs", "model", "path"].includes(first.kind)} /> : null}
        {a.tables.slice(1).map((t) => <TableCard key={t.id} table={t} run={run} wide={wide(t)} />)}
        {rest.map((c) => <ChartCard key={c.id} chart={c} run={run} wide={["line", "specs", "model"].includes(c.kind)} />)}
      </div>
      <div className="rs-words">
        <section><h3>For the paper</h3><p>{a.write}</p><button type="button" className="btn sm" onClick={() => copy(a.write)}><Copy size={13} />Copy</button></section>
        {typeof a.more.nothing === "string" ? <section><h3>How to write that nothing was found</h3><p>{a.more.nothing}</p><button type="button" className="btn sm" onClick={() => copy(a.more.nothing as string)}><Copy size={13} />Copy</button></section> : null}
        {a.limits.length ? <section><h3>What it does not show</h3><ul>{a.limits.map((l) => <li key={l}>{l}</li>)}</ul></section> : null}
        {a.code || a.more.stata ? <Code answer={a} run={run} /> : null}
        {a.sources.length ? <section><h3>Sources</h3><ul>{a.sources.map((s) => <li key={s}>{s}</li>)}</ul></section> : null}
      </div>
    </div>
  );
}

const wide = (t?: AnswerTable) => Boolean(t && (t.cols.length > 5 || t.rows.some((r) => String(r[t.cols[0]?.key ?? ""] ?? "").length > 46)));

/** A term with what it means behind it. */
function Word({ text }: { text: string }) {
  const said = explain(text);
  return said ? <Tooltip label={<span style={{ display: "block", maxWidth: 260, lineHeight: 1.5 }}>{said}</span>}><span className="rs-term" tabIndex={0}>{text}</span></Tooltip> : <>{text}</>;
}

function Checks({ list, meta, onGo }: { list: Check[]; meta?: Meta; onGo?: (study: string, settings: Record<string, unknown>) => void }) {
  const sorted = [...list].sort((a, b) => Number(a.ok ?? 0.5) - Number(b.ok ?? 0.5)), good = sorted.filter((c) => c.ok === true), [all, setAll] = useState(false);
  const shown = all ? sorted : sorted.filter((c) => c.ok !== true);
  return (
    <ul className="rs-checks">
      {shown.map((c) => <li key={c.name}><Dot tone={c.ok === false ? "warn" : c.ok ? "up" : null} /><div><b>{c.name}.</b> {c.said}{c.instead ? <span className="rs-instead"> {c.instead.replace(/\.+$/, "")}.</span> : null}
        {c.to && onGo ? <button type="button" className="link" onClick={() => onGo(c.to, c.settings)}>{meta?.studies.find((s) => s.id === c.to)?.method ?? "Open it"}</button> : null}</div></li>)}
      {good.length ? <li><Dot tone="up" /><button type="button" className="link" onClick={() => setAll(!all)} aria-expanded={all}>{all ? "Hide what is fine" : `${good.length} ${good.length === 1 ? "condition is" : "conditions are"} met`}</button></li> : null}
    </ul>
  );
}

export function ChartCard({ chart, run, wide: w }: { chart: Answer["charts"][number]; run?: string; wide?: boolean }) {
  return (
    <section className="card" data-wide={w || undefined}>
      <header className="card-h"><h3>{chart.title}</h3>{run ? <div className="tools"><Menu className="btn icon sm ghost" title={`Save ${chart.title}`} width={180} label={<MoreHorizontal size={15} />}>
        {(["png", "svg", "pdf"] as const).map((k) => <MenuItem key={k} icon={<Download size={14} />} onClick={() => void save(`/runs/${run}/chart/${chart.id}?as=${k}&save=true`)}>{k.toUpperCase()}</MenuItem>)}
        <MenuItem icon={<Copy size={14} />} onClick={() => void copyImage(`${BASE}/runs/${run}/chart/${chart.id}?as=png`)}>Copy the picture</MenuItem></Menu></div> : null}</header>
      <div className="card-b"><Figure chart={chart} /></div>
    </section>
  );
}

async function copyImage(url: string) {
  try { await navigator.clipboard.write([new ClipboardItem({ "image/png": fetch(url).then((r) => r.blob()) })]); toast.success("Picture copied"); } catch { toast.error("The browser did not allow copying. Save it as PNG instead"); }
}

export function TableCard({ table: t, run, wide: w }: { table: AnswerTable; run?: string; wide?: boolean }) {
  const [star, setStar] = useState(true), [under, setUnder] = useState<"se" | "t">("se"), coef = t.cols.some((c) => c.as === "coef");
  const q = `&stars=${star}&under=${under}`;
  return (
    <section className="card" data-wide={w || undefined}>
      <header className="card-h"><h3>{t.title}</h3>{run ? <div className="tools"><Menu className="btn icon sm ghost" title={`Save ${t.title}`} width={220} label={<MoreHorizontal size={15} />}>
        <MenuItem icon={<Copy size={14} />} onClick={() => copyTable(t, star, under)}>Copy for Word or Excel</MenuItem>
        {([["docx", "Word"], ["xlsx", "Excel"], ["tex", "LaTeX"], ["csv", "CSV"]] as const).map(([k, name]) => <MenuItem key={k} icon={<Download size={14} />} onClick={() => void save(`/runs/${run}/table/${t.id}?as=${k}${q}`)}>{name}</MenuItem>)}
        {coef ? <><hr /><MenuRow label="Stars" items={[["On", () => setStar(true), star], ["Off", () => setStar(false), !star]]} /><MenuRow label="In brackets" items={[["Error", () => setUnder("se"), under === "se"], ["t", () => setUnder("t"), under === "t"]]} /></> : null}</Menu></div> : null}</header>
      <PrintTable table={t} star={star} under={under} />
    </section>
  );
}

/** One table of an answer. Coefficients carry their error under them, foot rows stand under a rule. */
export function PrintTable({ table: t, star = true, under = "se" }: { table: AnswerTable; star?: boolean; under?: "se" | "t" }) {
  const words = new Set(t.cols.filter((c, i) => i === 0 || c.as === "text").map((c) => c.key));
  const start = t.rows.findIndex((r) => r._foot || r._total), form = new Map(t.cols.map((c) => [c.key, columnForm(t.rows, c.key, c.as)]));
  return (
    <div className="card-b flush"><div className="rs-table"><table className="tbl">
      {t.cols.some((c) => c.label) ? <thead><tr>{t.cols.map((c) => <th key={c.key} className={words.has(c.key) ? undefined : "r"}><Word text={c.label} /></th>)}</tr></thead> : null}
      <tbody>{t.rows.map((r, i) => <tr key={i} data-foot={i === start || undefined} data-total={r._total ? true : undefined}>{t.cols.map((c) => { const v = r[c.key]; return <td key={c.key} className={words.has(c.key) ? (c === t.cols[0] ? "strong" : "t") : "r"}>{c === t.cols[0] && typeof v === "string" && explain(v) ? <Word text={v} /> : isCoef(v) ? <>{coefText(v.b, t.id)}{star ? <sup>{stars(v.p)}</sup> : null}{v[under] != null ? <small>({show(v[under], under === "t" ? "d2" : Math.abs(v[under] as number) >= 0.001 && Math.abs(v[under] as number) < 100 ? "d3" : "g")})</small> : null}</>
        : c.as === "tick" ? (v === null || v === undefined ? "" : <><Dot tone={v ? "up" : "warn"} /> {v ? "Yes" : "No"}</>) : show(v, (r._as as string) ?? form.get(c.key) ?? c.as)}</td>; })}</tr>)}</tbody>
    </table></div>{t.note ? <p className="rs-note">{t.note}</p> : null}</div>
  );
}

/** As HTML and as tabs, so that Word keeps it a table and Excel puts it in cells. */
function copyTable(t: AnswerTable, star: boolean, under: "se" | "t") {
  const cell = (r: AnswerTable["rows"][number], c: AnswerTable["cols"][number]) => { const v = r[c.key]; return isCoef(v) ? `${coefText(v.b, t.id)}${star ? stars(v.p) : ""}${v[under] != null ? ` (${show(v[under], "d3")})` : ""}` : show(v, (r._as as string) ?? form.get(c.key) ?? c.as); };
  const form = new Map(t.cols.map((c) => [c.key, columnForm(t.rows, c.key, c.as)]));
  const rows = [t.cols.map((c) => c.label), ...t.rows.map((r) => t.cols.map((c) => cell(r, c)))], safe = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const html = `<p><b>${safe(t.title)}</b></p><table style="border-collapse:collapse;font-family:'Times New Roman';font-size:11pt">${rows.map((r, i) => `<tr>${r.map((v, j) => `<td style="padding:2px 8px;text-align:${j ? "right" : "left"};${i === 0 ? "border-top:1.5px solid #000;border-bottom:1px solid #000;font-weight:bold;" : ""}${i === rows.length - 1 ? "border-bottom:1.5px solid #000;" : ""}">${safe(v)}</td>`).join("")}</tr>`).join("")}</table>${t.note ? `<p style="font-family:'Times New Roman';font-size:9pt"><i>Note.</i> ${safe(t.note)}</p>` : ""}`;
  navigator.clipboard.write([new ClipboardItem({ "text/html": new Blob([html], { type: "text/html" }), "text/plain": new Blob([rows.map((r) => r.join("\t")).join("\n")], { type: "text/plain" }) })]).then(() => toast.success("Table copied"), () => toast.error("The browser did not allow copying"));
}

function Code({ answer: a, run }: { answer: Answer; run?: string }) {
  const kinds = [["python", "Python", a.code], ["stata", "Stata", a.more.stata], ["r", "R", a.more.r]].filter((k): k is [string, string, string] => typeof k[2] === "string" && k[2] !== ""), [on, setOn] = useState(kinds[0]?.[0] ?? "python");
  const text = kinds.find((k) => k[0] === on)?.[2] ?? a.code;
  return <section><h3>The same in code{kinds.length > 1 ? <Segmented<string> label="Language" value={on} onChange={setOn} options={kinds.map(([value, label]) => ({ value, label }))} /> : null}</h3><pre className="rs-code">{text}</pre><div className="rs-row"><button type="button" className="btn sm" onClick={() => copy(text)}><Copy size={13} />Copy</button>{run && (a.more.stata || /read_csv|\bdf\b/.test(a.code)) ? <button type="button" className="btn sm" onClick={() => void save(`/runs/${run}/code`)}><Download size={13} />Save with its data</button> : null}</div></section>;
}

export const StudyLink = ({ page, study, children }: { page: Parameters<typeof hrefOf>[0]; study: string; children: React.ReactNode }) => <Link className="link" href={hrefOf(page, `/${study}`)}>{children}</Link>;
