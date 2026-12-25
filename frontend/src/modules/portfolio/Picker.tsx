"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { useActive, useCards } from "./api";

/** The portfolio every page follows. One that was deleted gives way to the newest. */
export function useChosen() {
  const { id, set } = useActive(), cards = useCards(), here = cards.data?.some((c) => c.id === id);
  return { id: here ? id : null, set, cards: cards.data ?? [], loading: cards.isLoading, error: cards.error as Error | null };
}

/** Keeps the chosen portfolio in the address as `?p=`, so any link opens the same one, and follows a link that names another. */
export function Follow() {
  const { id, set } = useActive(), cards = useCards().data, asked = useSearchParams()?.get("p") ?? null, path = usePathname(), seen = useRef<string | null>(null);
  useEffect(() => {
    if (!cards) return;
    const known = (x: string | null) => Boolean(x && cards.some((c) => c.id === x));
    if (asked !== seen.current) { seen.current = asked; if (known(asked) && asked !== id) { set(asked); return; } }
    const now = known(id) ? id : cards[0]?.id ?? null;
    if (now !== id) { set(now); return; }
    if (asked === now) return;
    const u = new URL(location.href);
    if (now) u.searchParams.set("p", now); else u.searchParams.delete("p");
    seen.current = now;
    history.replaceState(history.state, "", u);
  }, [asked, cards, id, set, path]);
  return null;
}

export function PortfolioSelect({ bare }: { bare?: boolean }) {
  const { id, set, cards } = useChosen();
  return <select className={bare ? "pf-name" : "input"} aria-label="Portfolio" value={id ?? ""} onChange={(e) => set(e.target.value)}>{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>;
}

export function BesideSelect({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  const { id, cards } = useChosen();
  return <select className="input" aria-label="Beside portfolio" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">None</option>{cards.filter((c) => c.id !== id && c.holdings).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>;
}
