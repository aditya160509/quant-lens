"use client";

import { useMemo, useState, useSyncExternalStore, type ReactNode } from "react";
import toast from "react-hot-toast";
import { SERIES } from "@/charts/core";
import { downloadCsv } from "@/charts/export";
import { Copy, Download } from "@/kit/icons";
import { Th, useSort } from "@/kit/useSort";
import { isNum } from "@/modules/research/format";
import { write, type Fields, type Unit } from "@/modules/research/outputs/columns";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { Leads, type Lead } from "@/modules/studio/views/run/answer";
import { metaOf } from "../card";
import "../portfolio.css";

export { Leads, type Lead };
export type Row = ViewProps["rows"][number];
export const rowsOf = (r: FeatureResult, key: string) => (r.tables[key] ?? []) as Row[];
/** What a card found besides its rows. */
export const found = <T,>(r: FeatureResult, card: string) => metaOf(r).detail[card] as T | undefined;

/** The colour of a range: sure to be above zero, sure to be below, or neither. */
export const sure = (lo: unknown, hi: unknown) => (Number(lo) > 0 ? "up" as const : Number(hi) < 0 ? "down" as const : "muted" as const);
export const pct = (v: unknown, d?: number) => (isNum(v) ? `${(v * 100).toFixed(d ?? (Math.abs(v) < 0.0995 ? 1 : 0)).replace(/^-(?=[0.]+$)/, "")}%` : "–");
/** A plus in front of what is above zero, and no sign on what rounds to zero. */
const plus = (text: string, up: boolean) => (/[1-9]/.test(text) ? `${up ? "+" : ""}${text}` : text.replace("-", ""));
export const pts = (v: unknown, d = 1) => (isNum(v) ? plus((v * 100).toFixed(d), v > 0) : "–");
/** The change in a ratio. */
export const change = (v: unknown) => (isNum(v) ? plus(v.toFixed(2), v > 0) : "–");
export const signed = (v: unknown, d?: number) => (isNum(v) ? plus(pct(v, d), v > 0) : "–");
/** A colour for each name, the first ones the strongest. */
export const shades = (names: string[]) => Object.fromEntries(names.map((n, i) => [n, i < SERIES.length ? SERIES[i] : `color-mix(in oklab, ${SERIES[i % SERIES.length]} ${i < 12 ? 55 : 30}%, var(--text-4))`]));
/** A chance, without calling anything certain. */
export const odds = (v: unknown) => (!isNum(v) ? "–" : v < 0.01 ? "Under 1%" : v > 0.99 ? "Over 99%" : pct(v, 0));
export const f2 = (v: unknown) => (isNum(v) ? v.toFixed(2) : "–");
/** What money is written against while sums are hidden: each is then a share of the portfolio. */
export const purse = { hidden: false, value: 1 };
export const dollars = (v: unknown) => (!isNum(v) ? "–" : purse.hidden ? `${pct(v / (purse.value || 1), 1)}` : isNum(v) ? `${v < 0 ? "-" : ""}$${write("money", Math.abs(v))}` : "–");
export const gained = (v: unknown) => (isNum(v) ? `${v > 0 ? "+" : ""}${dollars(v)}` : "–");
export const tone = (v: unknown) => (isNum(v) && Math.abs(v) > 1e-9 ? (v > 0 ? "up" : "down") : undefined);
export const day = (v: unknown) => (typeof v === "string" && /^\d{4}-\d{2}-\d{2}/.test(v) ? new Date(`${v}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }) : "–");

export function cellText(unit: Unit | undefined, v: unknown): string {
  if (v === null || v === undefined || v === "") return "–";
  if (unit === "date") return day(v);
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (!isNum(v)) return String(v);
  if (unit === "money") return dollars(v);
  if (unit === "pct") return pct(v);
  return write(unit, v);
}

/** Holds a card's place with the reason when its question cannot be answered. */
export function Card({ result, card, children }: { result: FeatureResult; card: string; children: () => ReactNode }) {
  const why = metaOf(result).refused[card];
  purse.value = metaOf(result).portfolio?.value ?? 1;
  return why ? <p className="pf-why" role="status">{why}</p> : <div className="rs">{children()}</div>;
}

type Col = { key: string; label?: string; write?: (v: unknown, r: Row) => ReactNode; tone?: boolean; wide?: boolean; /** Shaded by its size against the largest in the column. */ heat?: boolean };
/** Rows that fit what was typed: words and wildcards such as A*, and a minus in front of what to leave out. */
export function sift(rows: Row[], text: string): Row[] {
  const words = text.trim().toLowerCase().split(/\s+/).filter(Boolean).map((w) => { const no = w.length > 1 && w.startsWith("-"), t = no ? w.slice(1) : w; return { no, wild: t.includes("*") ? new RegExp(`^${t.split("*").map((x) => x.replace(/[.+?^${}()|[\]\\]/g, "\\$&")).join(".*")}$`) : null, t }; });
  if (!words.length) return rows;
  const has = (r: Row, w: (typeof words)[number]) => Object.values(r).some((v) => typeof v === "string" && (w.wild ? w.wild.test(v.toLowerCase()) : v.toLowerCase().includes(w.t)));
  const yes = words.filter((w) => !w.no), no = words.filter((w) => w.no);
  return rows.filter((r) => (!yes.length || yes.every((w) => has(r, w))) && !no.some((w) => has(r, w)));
}

const LONG = 14, narrow = () => (typeof matchMedia === "function" ? matchMedia("(max-width: 520px)") : null);
/** Rows of a card as a table. Names and units come from the output's own columns; every column sorts, and one with nothing in it is left out. A long table can be searched, and on a phone each row opens on a tap. `sums` are columns whose total is shown, for the rows that are left. */
export function Grid({ rows: given, fields, cols, on, onRow, label, first, sums }: { rows: Row[]; fields?: Fields; cols: (string | Col)[]; on?: (r: Row) => boolean; onRow?: (r: Row) => void; label?: string; sums?: string[]; /** What the first cell shows in place of its text. */ first?: (r: Row) => ReactNode }) {
  const [text, setText] = useState(""), [open, setOpen] = useState<number | null>(null), small = useSyncExternalStore((f) => { const m = narrow(); m?.addEventListener("change", f); return () => m?.removeEventListener("change", f); }, () => narrow()?.matches ?? false, () => false), rows = useMemo(() => sift(given, text), [given, text]);
  const list = cols.map((c): Col => (typeof c === "string" ? { key: c } : c)).filter((c) => !given.length || given.some((r) => r[c.key] !== null && r[c.key] !== undefined && r[c.key] !== "")), [sorted, sort] = useSort<Row>(rows, Object.fromEntries(list.map((c) => [c.key, (r: Row) => r[c.key] as number | string | null | undefined])));
  const isText = (c: Col) => ["text", "date", "bool"].includes(fields?.[c.key]?.unit ?? ""), said = (c: Col, r: Row, j: number): ReactNode => (c.write ? c.write(r[c.key], r) : j === 0 && first ? first(r) : cellText(fields?.[c.key]?.unit, r[c.key])), hue = (c: Col, r: Row, t: ReactNode) => (c.tone && /[1-9]/.test(typeof t === "string" ? t : "1") ? tone(r[c.key]) : undefined), name = (c: Col) => c.label ?? fields?.[c.key]?.label ?? c.key;
  const total = (c: Col) => { if (!sums?.includes(c.key)) return ""; const v = rows.reduce((s, r) => s + (isNum(r[c.key]) ? (r[c.key] as number) : 0), 0); return c.write ? c.write(v, {}) : cellText(fields?.[c.key]?.unit, v); };
  const tops = Object.fromEntries(list.filter((c) => c.heat).map((c) => [c.key, Math.max(...rows.map((r) => Math.abs(Number(r[c.key]) || 0)), 1e-12)])), shade = (c: Col, r: Row) => (c.heat && isNum(r[c.key]) ? { background: `color-mix(in oklab, ${Number(r[c.key]) < 0 ? "var(--down)" : "var(--accent)"} ${Math.round((Math.abs(Number(r[c.key])) / tops[c.key]) * 34)}%, transparent)` } : undefined);
  const find = given.length > LONG ? <input className="input sm pf-sift" type="search" aria-label={`Find in ${label ?? "the table"}`} placeholder="Find, or -leave out" value={text} onChange={(e) => setText(e.target.value)} /> : null;
  if (small && list.length > 3) {
    const main = list.findIndex((c, j) => j > 0 && !isText(c));
    return <>{find}<ul className="pf-cards" aria-label={label}>{sorted.map((r, i) => { const m = list[main < 0 ? 1 : main], t = said(m, r, 1); return <li key={i} data-on={on?.(r) || undefined}><button type="button" aria-expanded={open === i} onClick={() => { setOpen(open === i ? null : i); onRow?.(r); }}><span>{said(list[0], r, 0)}</span><span className="num" data-tone={hue(m, r, t)}>{t}</span></button>
      {open === i ? <dl>{list.filter((_, j) => j > 0).map((c) => { const v = said(c, r, 1); return v === "" || v === null ? null : <div key={c.key}><dt>{name(c)}</dt><dd data-tone={hue(c, r, v)}>{v}</dd></div>; })}</dl> : null}</li>; })}</ul></>;
  }
  return (<>{find}
    <div className="rs-scroll"><table className="ch-rows pf-grid" aria-label={label}>
      <thead><tr>{list.map((c) => <Th key={c.key} s={sort} k={c.key} className={isText(c) ? "ch-set" : undefined}>{name(c)}</Th>)}</tr></thead>
      <tbody>{sorted.map((r, i) => (
        <tr key={i} data-on={on?.(r) || undefined} data-click={onRow ? true : undefined} onClick={onRow ? () => onRow(r) : undefined}>
          {list.map((c, j) => { const text = said(c, r, j); return j === 0 ? <th key={c.key} scope="row" data-long={(typeof text === "string" && text.length > 18) || undefined}>{text}</th> : <td key={c.key} className={isText(c) ? `ch-set${c.wide ? " pf-wide" : ""}` : undefined} data-tone={hue(c, r, text)} style={shade(c, r)}>{text}</td>; })}
        </tr>))}</tbody>
      {sums && rows.length > 1 ? <tfoot><tr>{list.map((c, j) => (j === 0 ? <th key={c.key} scope="row">{rows.length < given.length ? `${rows.length} of ${given.length}` : "Total"}</th> : <td key={c.key}>{total(c)}</td>))}</tr></tfoot> : null}
    </table></div></>
  );
}

type Pair = { label: string; /** 0 is a heading for the rows of level 1 under it. */ level?: number; a?: number | null; b: number | null; note?: string };
/** Bars for each row on one scale from a shared zero. With `a` they come in pairs: the money against the risk, the portfolio against its benchmark. `tones` colours gains and losses. */
export function Pairs({ rows, a, b, format, onPick, tones, top }: { rows: Pair[]; a?: string; b: string; format: (v: number) => string; onPick?: (label: string) => void; tones?: boolean; /** Where the scale ends, when not at the longest bar. */ top?: number }) {
  const all = rows.flatMap((r) => [r.a, r.b]).filter(isNum), lo = Math.min(0, ...all), hi = Math.max(0, top ?? 0, ...all), span = hi - lo || 1, at = (v: number) => ((v - lo) / span) * 100;
  const bar = (v: number | null | undefined, cls: string) => (isNum(v) ? <i className={cls} data-tone={tones && cls === "b" ? tone(v) : undefined} style={{ left: `${at(Math.min(v, 0))}%`, width: `${(Math.abs(v) / span) * 100}%` }} /> : null);
  return (
    <div className="pf-pairs" data-one={a ? undefined : true} role="table" aria-label={a ? `${b} and ${a}` : b}>
      {a ? <div className="pf-pairs-key" role="row"><span role="columnheader"><i className="a" />{a}</span><span role="columnheader"><i className="b" />{b}</span></div> : null}
      {rows.map((r) => (
        <div key={`${r.level ?? ""}${r.label}`} role="row" className="pf-pair" data-level={r.level} data-click={onPick ? true : undefined} title={r.note} onClick={onPick ? () => onPick(r.label) : undefined}>
          <span role="rowheader">{r.label}</span>
          <span className="pf-pair-track" aria-hidden="true">{lo < 0 && hi > 0 ? <u style={{ left: `${at(0)}%` }} /> : null}{a ? bar(r.a, "a") : null}{bar(r.b, "b")}</span>
          {a ? <span role="cell" className="num" data-was>{isNum(r.a) ? format(r.a) : "–"}</span> : null}
          <span role="cell" className="num">{isNum(r.b) ? format(r.b) : "–"}</span>
        </div>))}
    </div>
  );
}

/** From the least to the most for each row on one scale, with a mark on where it is. */
export function Ranges({ rows, band, mark, format }: { rows: { label: string; lo: number; hi: number; at: number }[]; band: string; mark: string; format: (v: number) => string }) {
  const lo = Math.min(0, ...rows.map((r) => r.lo)), hi = Math.max(...rows.map((r) => r.hi), 0.01), x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  return (
    <div className="pf-drift" role="table" aria-label={band}>
      <div className="pf-pairs-key" role="row"><span role="columnheader"><i className="band" />{band}</span><span role="columnheader"><i className="end" />{mark}</span></div>
      {rows.map((r) => <div key={r.label} role="row" className="pf-pair"><span role="rowheader">{r.label}</span><span className="pf-drift-track" aria-hidden="true"><s style={{ left: x(r.lo), width: `calc(${x(r.hi)} - ${x(r.lo)})` }} /><i className="end" style={{ left: x(r.at) }} /></span>
        <span role="cell" className="num">{format(r.at)}</span><span role="cell" className="num" data-was>{`${format(r.lo)} to ${format(r.hi)}`}</span></div>)}
    </div>
  );
}

/** An amount of money, typed. */
export function Amount({ label, value, onChange, least = 0 }: { label: string; value: number; onChange: (v: number) => void; least?: number }) {
  const [typed, setTyped] = useState<string | null>(null);
  const take = (raw: string) => { const v = Number(raw.replace(/[$,\s]/g, "")); setTyped(null); if (raw.trim() && Number.isFinite(v)) onChange(Math.max(least, v)); };
  return <label className="pf-inline pf-amount">{label}<span className="input sm"><i>$</i><input className="num" inputMode="decimal" value={typed ?? value.toLocaleString("en-US")} onFocus={(e) => e.target.select()} onChange={(e) => setTyped(e.target.value)} onBlur={(e) => take(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") take(e.currentTarget.value); }} /></span></label>;
}
/** A choice of a few, inside a card. */
export function Pick<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: [T, string][]; onChange: (v: T) => void }) {
  return <div className="pf-pick" role="radiogroup" aria-label={label}>{options.map(([k, text]) => <button key={k} type="button" role="radio" aria-checked={k === value} onClick={() => onChange(k)}>{text}</button>)}</div>;
}
/** Orders to take away, as text or as a file. */
export function TakeOrders({ rows }: { rows: { side: string; name: string; shares: number; price: number; money: number }[] }) {
  const copy = () => void navigator.clipboard.writeText(rows.map((r) => `${r.side} ${shares(r.shares)} ${r.name}`).join("\n")).then(() => toast.success("Orders copied"));
  return <span className="pf-take"><button type="button" className="icon-btn" aria-label="Copy orders" title="Copy" onClick={copy}><Copy size={14} /></button><button type="button" className="icon-btn" aria-label="Download orders" title="Download CSV" onClick={() => downloadCsv(rows.map((r) => ({ Side: r.side, Symbol: r.name, Shares: r.shares, "Last price": r.price, Money: r.money })), "orders")}><Download size={14} /></button></span>;
}
export const shares = (v: unknown) => (isNum(v) ? v.toLocaleString("en-US", { maximumFractionDigits: Number.isInteger(v) ? 0 : 4 }) : "–");
/** Cash the trades say nothing about is not in their record. */
export const Unrecorded = ({ cash }: { cash?: number }) => (cash ? <Say>{`Without the ${dollars(cash)} in cash: the trades do not say when it came.`}</Say> : null);
export const Say = ({ children }: { children: ReactNode }) => <p className="pf-say">{children}</p>;
