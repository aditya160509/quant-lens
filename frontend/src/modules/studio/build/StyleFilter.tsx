"use client";

import { useState, type ReactNode } from "react";

/** Starters filtered by what they try to earn from; pressing the chosen style again shows all. */
export function useStyleFilter<T extends { style?: string }>(items: T[]): { chips: ReactNode; shown: T[] } {
  const [style, setStyle] = useState<string | null>(null);
  const styles = [...new Set(items.flatMap((t) => t.style ?? []))].sort((a, b) => a.localeCompare(b));
  return {
    shown: style ? items.filter((t) => t.style === style) : items,
    chips: styles.length > 1 ? <div className="dv-chips" role="group" aria-label="Style">{styles.map((s) => <button key={s} type="button" className="pill" aria-pressed={style === s} onClick={() => setStyle((x) => (x === s ? null : s))}>{s}</button>)}</div> : null,
  };
}
