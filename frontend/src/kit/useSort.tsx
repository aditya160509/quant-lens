"use client";

import { useMemo, useState, type ReactNode } from "react";

type By = { key: string; dir: 1 | -1 } | null;
export type Sort = { by: By; setBy: (by: By) => void };
/** A header that sorts by its column: once for the highest first, again for the lowest, a third time for the order it came in. */
export function Th({ s: { by, setBy }, k, children, className }: { s: Sort; k: string; children: ReactNode; className?: string }) {
  const on = by?.key === k ? by.dir : undefined;
  return <th scope="col" className={className} aria-sort={on ? (on < 0 ? "descending" : "ascending") : undefined}><button type="button" className="th-sort" data-dir={on} onClick={() => setBy(!on ? { key: k, dir: -1 } : on < 0 ? { key: k, dir: 1 } : null)}>{children}</button></th>;
}

/** The rows in the order the reader chose. `read` says what each sortable column holds. */
export function useSort<T>(rows: T[], read: Record<string, (r: T) => number | string | null | undefined>) {
  const [by, setBy] = useState<By>(null), sorted = useMemo(() => {
    if (!by || !read[by.key]) return rows;
    const of = read[by.key], empty = (v: unknown) => v === null || v === undefined || Number.isNaN(v);
    return [...rows].sort((a, b) => { const x = of(a), y = of(b); if (empty(x) || empty(y)) return Number(empty(x)) - Number(empty(y)); return (typeof x === "number" && typeof y === "number" ? x - y : String(x).localeCompare(String(y), undefined, { numeric: true })) * by.dir; });
    // `read` is written inline by the caller and never changes meaning.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [rows, by]);
  return [sorted, { by, setBy }] as const;
}
