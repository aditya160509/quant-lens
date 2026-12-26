"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { Check as Tick, Copy, Download, MoreHorizontal } from "@/kit/icons";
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
      {Array.isArray(a.more.each) ? <Each events={a.more.each as OneEvent[]} onOpen={onGo ? (e) => onGo("event_one", { names: [e.ticker], day: e.date }) : undefined} /> : null}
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

const wide = (t?: AnswerTable) => Boolean(t && (t.cols.length > 5 || t.rows.some((r) => t.cols.reduce((n, c) => n + (typeof r[c.key] === "string" ? String(r[c.key]).length : 6), 0) > 84) || t.rows.some((r) => String(r[t.cols[0]?.key ?? ""] ?? "").length > 46)));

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

export function TableCard({ table: whole, run, wide: w }: { table: AnswerTable; run?: string; wide?: boolean }) {
  const [star, setStar] = useState(true), [under, setUnder] = useState<"se" | "t">("se"), coef = whole.cols.some((c) => c.as === "coef"), [hide, setHide] = useState<string[]>([]), [by, setBy] = useState<{ key: string; down: boolean } | null>(null);
  // Sorting is offered where rows are a list; a table of coefficients keeps its order.
  const list = !coef && whole.rows.length > 3 && whole.cols.some((c) => c.label), t = useMemo(() => {
    const foot = whole.rows.findIndex((r) => r._foot || r._total), body = foot < 0 ? whole.rows : whole.rows.slice(0, foot);
    const value = (r: (typeof body)[number]) => { const v = r[by?.key ?? ""]; return isCoef(v) ? v.b ?? null : v as string | number | null; };
    const rows = by ? [...body].sort((a, b) => { const x = value(a), y = value(b); if (x === null || x === undefined) return 1; if (y === null || y === undefined) return -1; return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y))) * (by.down ? -1 : 1); }) : body;
    return { ...whole, cols: whole.cols.filter((c) => !hide.includes(c.key)), rows: foot < 0 ? rows : [...rows, ...whole.rows.slice(foot)] };
  }, [whole, by, hide]);
  const q = `&stars=${star}&under=${under}${hide.map((k) => `&hide=${encodeURIComponent(k)}`).join("")}${by ? `&sort=${encodeURIComponent(by.key)}&down=${by.down}` : ""}`;
  return (
    <section className="card" data-wide={w || undefined}>
      <header className="card-h"><h3>{t.title}</h3>{run ? <div className="tools"><Menu className="btn icon sm ghost" title={`Save ${t.title}`} width={220} label={<MoreHorizontal size={15} />}>
        <MenuItem icon={<Copy size={14} />} onClick={() => copyTable(t, star, under)}>Copy for Word or Excel</MenuItem>
        {([["docx", "Word"], ["xlsx", "Excel"], ["tex", "LaTeX"], ["csv", "CSV"]] as const).map(([k, name]) => <MenuItem key={k} icon={<Download size={14} />} onClick={() => void save(`/runs/${run}/table/${t.id}?as=${k}${q}`)}>{name}</MenuItem>)}
        {coef ? <><hr /><MenuRow label="Stars" items={[["On", () => setStar(true), star], ["Off", () => setStar(false), !star]]} /><MenuRow label="In brackets" items={[["Error", () => setUnder("se"), under === "se"], ["t", () => setUnder("t"), under === "t"]]} /></> : null}{whole.cols.length > 3 ? <><hr /><div className="hd">Columns</div>{whole.cols.slice(1).map((c) => <MenuItem key={c.key} icon={<Tick size={13} style={{ opacity: hide.includes(c.key) ? 0 : 1 }} />} onClick={() => setHide(hide.includes(c.key) ? hide.filter((k) => k !== c.key) : [...hide, c.key])}>{c.label || c.key}</MenuItem>)}</> : null}</Menu></div> : null}</header>
      <PrintTable table={t} star={star} under={under} sort={list ? by : undefined} onSort={list ? (key) => setBy((o) => (o?.key === key ? (o.down ? { key, down: false } : null) : { key, down: true })) : undefined} />
    </section>
  );
}

/** One table of an answer. Coefficients carry their error under them, foot rows stand under a rule. */
export function PrintTable({ table: t, star = true, under = "se", sort, onSort }: { table: AnswerTable; star?: boolean; under?: "se" | "t"; sort?: { key: string; down: boolean } | null; onSort?: (key: string) => void }) {
  const words = new Set(t.cols.filter((c, i) => i === 0 || c.as === "text").map((c) => c.key));
  const start = t.rows.findIndex((r) => r._foot || r._total), form = new Map(t.cols.map((c) => [c.key, columnForm(t.rows, c.key, c.as)]));
  return (
    <div className="card-b flush"><div className="rs-table"><table className="tbl">
      {t.cols.some((c) => c.label) ? <thead><tr>{t.cols.map((c) => <th key={c.key} className={words.has(c.key) ? undefined : "r"} aria-sort={sort?.key === c.key ? (sort.down ? "descending" : "ascending") : undefined}>{onSort && c.label ? <button type="button" className="rs-sort" onClick={() => onSort(c.key)}><Word text={c.label} />{sort?.key === c.key ? (sort.down ? " ↓" : " ↑") : ""}</button> : <Word text={c.label} />}</th>)}</tr></thead> : null}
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

type OneEvent = { ticker: string; date: string; move: number; points: [number, number][] };

/** Every event behind the average, best to worst, all on one scale. */
function Each({ events, onOpen }: { events: OneEvent[]; onOpen?: (e: OneEvent) => void }) {
  const [all, setAll] = useState(false), days = events[0]?.points.map((p) => p[0]) ?? [], ys = events.flatMap((e) => e.points.map((p) => Math.abs(p[1]))).sort((a, b) => a - b), top = ys[Math.floor(ys.length * 0.98)] || 1;
  const x = (d: number) => ((d - days[0]!) / Math.max(1, days.at(-1)! - days[0]!)) * 100, y = (v: number) => 20 - (Math.max(-top, Math.min(top, v)) / top) * 18;
  if (events.length < 2) return null;
  // The first and the last of a long list say most, so those are shown until all are asked for.
  const some = all || events.length <= 12 ? events : [...events.slice(0, 6), ...events.slice(-6)];
  return <section className="card rs-each"><header className="card-h"><h3>Every event, best to worst</h3>{events.length > 12 ? <div className="tools"><button type="button" className="btn sm ghost" onClick={() => setAll(!all)}>{all ? "Only the ends" : `All ${events.length}`}</button></div> : null}</header>
    <ul>{some.map((e) => { const tone = e.move >= 0 ? "var(--up)" : "var(--down)"; return <li key={`${e.ticker}${e.date}`}><button type="button" disabled={!onOpen} title={`${e.ticker}, ${e.date}. Look at this one alone`} onClick={() => onOpen?.(e)}><span><b>{e.ticker}</b><em style={{ color: tone }}>{e.move > 0 ? "+" : ""}{show(e.move, "d1")}%</em></span>
      <svg viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden><line x1="0" x2="100" y1="20" y2="20" /><line x1={x(0)} x2={x(0)} y1="0" y2="40" /><path d={e.points.map(([d, v], i) => `${i ? "L" : "M"}${x(d).toFixed(1)} ${y(v).toFixed(1)}`).join("")} style={{ stroke: tone }} /></svg><time>{e.date}</time></button></li>; })}</ul></section>;
}

function Code({ answer: a, run }: { answer: Answer; run?: string }) {
  const kinds = [["python", "Python", a.code], ["stata", "Stata", a.more.stata], ["r", "R", a.more.r]].filter((k): k is [string, string, string] => typeof k[2] === "string" && k[2] !== ""), [on, setOn] = useState(kinds[0]?.[0] ?? "python");
  const text = kinds.find((k) => k[0] === on)?.[2] ?? a.code;
  return <section><h3>The same in code{kinds.length > 1 ? <Segmented<string> label="Language" value={on} onChange={setOn} options={kinds.map(([value, label]) => ({ value, label }))} /> : null}</h3><pre className="rs-code">{text}</pre><div className="rs-row"><button type="button" className="btn sm" onClick={() => copy(text)}><Copy size={13} />Copy</button>{run && (a.more.stata || /read_csv|\bdf\b/.test(a.code)) ? <button type="button" className="btn sm" onClick={() => void save(`/runs/${run}/code`)}><Download size={13} />Save with its data</button> : null}</div></section>;
}

export const StudyLink = ({ page, study, children }: { page: Parameters<typeof hrefOf>[0]; study: string; children: React.ReactNode }) => <Link className="link" href={hrefOf(page, `/${study}`)}>{children}</Link>;
