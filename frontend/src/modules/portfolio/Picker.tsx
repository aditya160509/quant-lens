"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import toast from "react-hot-toast";
import { usePages } from "./home/pages";
import { call, useActive, useCards, useDo, wholeOf, type Saved } from "./api";

/** The portfolio every page follows. One that was deleted gives way to the newest. */
export function useChosen() {
  const { id, set } = useActive(), cards = useCards(), here = cards.data?.some((c) => c.id === id);
  return { id: here ? id : null, set, cards: cards.data ?? [], loading: cards.isLoading, error: cards.error as Error | null };
}

/** Keeps the chosen portfolio in the address as `?p=`, so any link opens the same one, and follows a link that names another. */
export function Follow() {
  const { id, set } = useActive(), cards = useCards().data, query = useSearchParams(), asked = query?.get("p") ?? null, path = usePathname(), seen = useRef<string | null>(null), router = useRouter(), { fresh } = useDo();
  // A link to a run of Studio's old Portfolio page opens the portfolio that run was about.
  const old = path === "/portfolio" ? query?.get("run") ?? null : null, opened = useRef<string | null>(null);
  useEffect(() => {
    if (!old || opened.current === old) return;
    opened.current = old;
    void call<Saved>("POST", `/portfolios/from-run/${encodeURIComponent(old)}`).then(async (p) => { await fresh(); router.replace(`/portfolio/construct?p=${p.id}`); }, (e: Error) => { toast.error(e.message); router.replace("/portfolio"); });
  }, [old, router, fresh]);
  useEffect(() => {
    if (!cards) return;
    const known = (x: string | null) => Boolean(x && cards.some((c) => c.id === x));
    if (asked !== seen.current) { seen.current = asked; if (known(asked) && asked !== id) { set(asked); return; } }
    const now = known(id) ? id : id && known(wholeOf(id)) ? wholeOf(id) : cards[0]?.id ?? null;
    if (now !== id) { set(now); return; }
    if (asked === now) return;
    const u = new URL(location.href);
    if (now) u.searchParams.set("p", now); else u.searchParams.delete("p");
    seen.current = now;
    history.replaceState(null, "", u);
  }, [asked, cards, id, set, path]);
  return null;
}

export function PortfolioSelect({ bare }: { bare?: boolean }) {
  const { id, set, cards } = useChosen(), router = useRouter(), pages = usePages((s) => s.pages);
  return <select className={bare ? "pf-name" : "input"} aria-label="Portfolio" value={id ?? ""} onChange={(e) => (e.target.value.startsWith("show=") ? router.push(`/portfolio?${e.target.value}`) : set(e.target.value))}>{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}{cards.filter((c) => !c.parent).length > 1 ? <option value="show=all">All portfolios</option> : null}{pages.length ? <optgroup label="Your pages">{pages.map((p) => <option key={p.id} value={`show=${p.id}`}>{p.name}</option>)}</optgroup> : null}</select>;
}

export function BesideSelect({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  const { id, cards } = useChosen();
  return <select className="input" aria-label="Beside portfolio" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)}><option value="">None</option>{cards.filter((c) => c.id !== id && c.holdings).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>;
}

/** The reader's own weighting method. Tab indents, as in an editor. */
export function CodeField({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  return <textarea className="input pf-code" rows={12} spellCheck={false} aria-label="Your method" value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} onKeyDown={(e) => {
    if (e.key !== "Tab" || e.shiftKey) return;
    e.preventDefault();
    const t = e.currentTarget, at = t.selectionStart;
    t.setRangeText("    ", at, t.selectionEnd, "end");
    onChange(t.value);
  }} />;
}

/** Weights by date, pasted or from a file. */
export function FileField({ value, onChange }: { value: unknown; onChange: (v: unknown) => void }) {
  return <div className="pf-paste"><textarea className="input pf-code" rows={7} spellCheck={false} aria-label="Weights by date" placeholder={"date,SPY,TLT\n2020-01-31,60,40\n2020-02-28,40,60"} value={String(value ?? "")} onChange={(e) => onChange(e.target.value)} />
    <input type="file" accept=".csv,.tsv,.txt" aria-label="A file of weights by date" onChange={(e) => { const f = e.target.files?.[0]; if (f) void f.text().then(onChange); e.target.value = ""; }} /></div>;
}
