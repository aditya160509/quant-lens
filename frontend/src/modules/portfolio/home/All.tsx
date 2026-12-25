"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Plus } from "@/kit/icons";
import { KpiStrip } from "@/kit/KpiStrip";
import { isNum } from "@/modules/research/format";
import { call, KEY, usePanel } from "../api";
import { useChosen } from "../Picker";
import { dollars, Grid, pct, purse, signed, type Row } from "../views/parts";

type Todo = { what: string; why: string; rank: number };
type One = { id: string; name: string; counted: boolean; value?: number; day?: number; year?: number; vol?: number; below?: number; risk?: number; todo: Todo[]; rank: number; error: string | null };
type Every = { portfolios: One[]; value: number; day?: number; vol?: number; names: (Row & { in: string[] })[] };

/** Every portfolio, the ones that need the reader first, and what they come to together. */
export function All() {
  const router = useRouter(), { set } = useChosen(), open = usePanel((s) => s.open), [ids, setIds] = useState<string[] | null>(null);
  const q = useQuery({ queryKey: [KEY, "every", ids], queryFn: () => call<Every>("GET", `/everything${ids ? `?ids=${encodeURIComponent(ids.join(","))}` : ""}`), staleTime: 60_000, placeholderData: keepPreviousData }), d = q.data;
  if (q.error) return <div className="pf-home"><p className="pf-why" role="alert">{(q.error as Error).message}</p></div>;
  if (!d) return <div className="pf-home"><div className="skel pf-skel" /><div className="skel" style={{ height: 320, borderRadius: 12 }} /></div>;
  purse.value = d.value;
  const counted = d.portfolios.filter((p) => p.counted).map((p) => p.id), need = d.portfolios.filter((p) => p.rank <= 3).length;
  const go = (id: string) => { set(id); router.push(`/portfolio?p=${id}`); };
  const count = (id: string) => setIds(counted.includes(id) ? counted.filter((x) => x !== id) : [...counted, id]);
  return (
    <div className="pf-home" data-lab="portfolio">
      <header className="pf-head"><h1 className="pf-name">All portfolios</h1><span className="pf-btns"><button type="button" className="btn" onClick={() => open({ kind: "import", into: null })}><Plus size={14} />New portfolio</button></span></header>
      <KpiStrip items={[{ label: counted.length === d.portfolios.length ? "Value" : `Value, ${counted.length} of ${d.portfolios.length}`, value: dollars(d.value) }, ...(isNum(d.day) && d.value ? [{ label: "Day", value: signed(d.day / (d.value - d.day), 2), tone: d.day < 0 ? "var(--down)" : "var(--up)" }] : []), ...(isNum(d.vol) ? [{ label: "Volatility together", value: pct(d.vol, 1) }] : []), { label: "Need you", value: String(need) }]} />
      <section className="card pf-every"><div className="rs-scroll"><table className="ch-rows pf-grid" aria-label="Portfolios">
        <thead><tr><th scope="col">Portfolio</th><th scope="col" className="ch-set">What needs you</th><th scope="col">Value</th><th scope="col">Day</th><th scope="col">This year</th><th scope="col">Below its high</th><th scope="col">Volatility</th><th scope="col">Of the risk</th><th scope="col">Added up</th></tr></thead>
        <tbody>{d.portfolios.map((p) => (
          <tr key={p.id} data-click onClick={() => go(p.id)}>
            <th scope="row"><button type="button" className="pf-open">{p.name}</button></th>
            <td className="ch-set pf-need" data-rank={p.rank <= 0 ? "now" : p.rank <= 3 ? "soon" : undefined}>{p.error ?? (p.todo.length ? <>{p.todo[0].what}{p.todo.length > 1 ? <span title={p.todo.slice(1).map((t) => t.what).join("\n")}>{`and ${p.todo.length - 1} more`}</span> : null}</> : "Nothing")}</td>
            <td>{dollars(p.value)}</td><td data-tone={tint(p.day)}>{signed(p.day, 2)}</td><td data-tone={tint(p.year)}>{signed(p.year, 1)}</td><td>{pct(p.below, 1)}</td><td>{pct(p.vol, 1)}</td><td>{isNum(p.risk) ? pct(p.risk, 0) : ""}</td>
            <td onClick={(e) => e.stopPropagation()}>{p.error ? null : <input type="checkbox" aria-label={`Add up ${p.name}`} checked={p.counted} onChange={() => count(p.id)} />}</td>
          </tr>))}</tbody></table></div></section>
      {d.names.length ? <section className="card pf-every"><h2>Held in them</h2><div className="pf-tall"><Grid label="Held in all portfolios" rows={d.names.map((r) => ({ ...r, where: r.in.join(", ") }))} fields={{ where: { label: "In", unit: "text" } } as never} cols={[{ key: "name", label: "Holding" }, { key: "where", label: "In" }, { key: "value", label: "Value", write: dollars }, { key: "weight", label: "Of the money", write: (v) => pct(v, 1) }, { key: "risk", label: "Of the risk", write: (v) => pct(v, 1) }]} /></div></section> : null}
    </div>
  );
}
const tint = (v?: number) => (isNum(v) && Math.abs(v) >= 0.00005 ? (v < 0 ? "down" : "up") : undefined);
