"use client";

import { useEffect, useState } from "react";
import { DatePick, readDate } from "@/kit/DatePick";
import { Plus, X } from "@/kit/icons";

type Row = { day: string; sum: string };
/** "2020-03-23 5000, 2021-01-04 -2000", the way the server reads it, as rows; null when a part is not a date and an amount. */
export function readSums(text: string): Row[] | null {
  const rows = text.split(/[;\n]|,(?=\s*\d{4}-)/).map((x) => x.trim()).filter(Boolean).map((x) => { const [, day, sum] = /^(\S+)\s+(.+)$/.exec(x) ?? [], n = Number(sum?.replace(/[$,]/g, "")); return day && readDate(day) && Number.isFinite(n) ? { day: readDate(day)!, sum: String(n) } : null; });
  return rows.every((r) => r !== null) ? rows : null;
}
const amount = (s: string) => { const n = Number(s.replace(/[$,\s]/g, "")); return s.trim() && Number.isFinite(n) && n !== 0 ? n : null; };
export const writeSums = (rows: Row[]) => rows.filter((r) => r.day && amount(r.sum) !== null).sort((a, b) => a.day.localeCompare(b.day)).map((r) => `${r.day} ${amount(r.sum)}`).join(", ");

/** Money put in or taken out on chosen days: a day and an amount a row, a minus for money taken out. A row counts once it has both. */
export function DatedSums({ label, value, onChange }: { label: string; value: string; onChange: (text: string) => void }) {
  const [rows, setRows] = useState<Row[]>(() => readSums(value) ?? []);
  // A reset elsewhere replaces the rows; the reader's own half-written row stays.
  useEffect(() => { setRows((now) => (writeSums(now) === writeSums(readSums(value) ?? []) ? now : readSums(value) ?? [])); }, [value]);
  const put = (next: Row[], keep = true) => { setRows(next); const text = writeSums(next); if (keep && text !== value) onChange(text); };
  const edit = (i: number, part: Partial<Row>, keep = true) => put(rows.map((r, k) => (k === i ? { ...r, ...part } : r)), keep);
  return (
    <div className="ds" role="group" aria-label={label}><span>{label}</span>
      {rows.map((r, i) => <div key={i}><DatePick sm label={`Day ${i + 1}`} empty={null} value={r.day} onChange={(day) => edit(i, { day })} />
        <input className="input sm num" inputMode="text" aria-label={`Amount on day ${i + 1}`} placeholder="5000 or -2000" value={r.sum} onChange={(e) => edit(i, { sum: e.target.value }, false)} onBlur={() => put(rows)} onKeyDown={(e) => { if (e.key === "Enter") put(rows); }} />
        <button type="button" className="icon-btn" aria-label={`Remove day ${i + 1}`} title="Remove" onClick={() => put(rows.filter((_, k) => k !== i))}><X size={12} /></button></div>)}
      <button type="button" className="btn sm ghost" onClick={() => setRows([...rows, { day: "", sum: "" }])}><Plus size={12} />Add a day</button>
    </div>
  );
}
