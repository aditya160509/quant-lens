"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useMemo } from "react";
import { studio } from "../api";

type Node = { strategy: string; name: string; version: number; at: number; actor: string; parent: [string, number] | null; runs: number; tries: number; sharpe: number | null; total_return: number | null; job_id: string | null };
const W = 176, H = 58, GX = 34, GY = 14;
/** Versions from left to right, copies on their own line under the version they were taken from. */
export function Family({ project }: { project: string }) {
  const rows = useQuery({ queryKey: ["studio", "runs", "tree", project], queryFn: () => studio<{ rows: Node[] }>("GET", `/runs/tree${project ? `?project=${project}` : ""}`) }).data?.rows;
  const at = useMemo(() => { const place = new Map<string, { n: Node; x: number; y: number }>(), key = (s: string, v: number) => `${s}:${v}`, by = new Map<string, Node[]>(); for (const n of rows ?? []) by.set(n.strategy, [...(by.get(n.strategy) ?? []), n]); let line = 0;
    const lay = (sid: string, x: number) => { const list = by.get(sid); if (!list || place.has(key(sid, list[0]!.version))) return; const y = line++; list.forEach((n, i) => place.set(key(sid, n.version), { n, x: x + i, y })); for (const [other, l] of by) if (l[0]!.parent?.[0] === sid && other !== sid) { const from = place.get(key(sid, l[0]!.parent[1])); lay(other, (from?.x ?? x) + 1); } };
    for (const [sid, l] of [...by].sort((a, b) => b[1].at(-1)!.at - a[1].at(-1)!.at)) if (!l[0]!.parent || !by.has(l[0]!.parent[0])) lay(sid, 0); return { all: [...place.values()], get: (p: [string, number]) => place.get(key(...p)), lines: line }; }, [rows]);
  if (!rows) return null; if (!rows.length) return <p className="rn-none">No strategies yet</p>; const wide = Math.max(...at.all.map((p) => p.x)) + 1, best = new Map<string, number>(); for (const { n } of at.all) if (n.sharpe !== null) best.set(n.strategy, Math.max(best.get(n.strategy) ?? -Infinity, n.sharpe)); const X = (x: number) => 16 + x * (W + GX), Y = (y: number) => 16 + y * (H + GY);
  return <div className="rn-scroll rn-family"><div style={{ width: X(wide), height: Y(at.lines) }}><svg width={X(wide)} height={Y(at.lines)} aria-hidden>{at.all.map(({ n, x, y }) => { const p = n.parent && at.get(n.parent); return p ? <path key={`${n.strategy}${n.version}`} d={p.y === y ? `M${X(p.x) + W} ${Y(y) + H / 2}H${X(x)}` : `M${X(p.x) + W / 2} ${Y(p.y) + H}C${X(p.x) + W / 2} ${Y(y) + H / 2} ${X(p.x) + W / 2} ${Y(y) + H / 2} ${X(x)} ${Y(y) + H / 2}`} /> : null; })}</svg>
    {at.all.map(({ n, x, y }) => <Link key={`${n.strategy}${n.version}`} href={n.job_id ? `/studio/backtest?run=${n.job_id}` : `/studio/build/${n.strategy}`} data-best={(n.sharpe !== null && best.get(n.strategy) === n.sharpe) || undefined} style={{ left: X(x), top: Y(y), width: W, height: H }}><b>{n.version === 1 || n.parent?.[0] !== n.strategy ? n.name : `Version ${n.version}`}</b><span>{n.tries ? `${n.tries.toLocaleString()} ${n.tries === 1 ? "try" : "tries"}` : "Not tested"}</span>{n.sharpe !== null ? <em>{n.sharpe.toFixed(2)}</em> : null}</Link>)}</div></div>;
}
