"use client";

import { useQuery } from "@tanstack/react-query";
import { ask } from "./api";

type List = { id: string; name: string; count: number };
/** Universes kept in the Screener. */
export function UniverseSelect({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  const q = useQuery({ queryKey: ["volatility", "lists"], staleTime: 60_000, queryFn: () => ask<{ lists: List[] }>("GET", "/lists").then((r) => r.lists) });
  return <select className="input" aria-label="Only a saved universe" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">All</option>{q.data?.map((l) => <option key={l.id} value={l.id}>{l.name}, {l.count.toLocaleString("en-US")}</option>)}</select>;
}
