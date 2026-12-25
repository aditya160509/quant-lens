"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Plus } from "@/kit/icons";
import { usePanel, wholeOf } from "./api";
import { useChosen } from "./Picker";

/** Every saved portfolio, one click from any page. The accounts of the open one are under it. */
export function PortfolioNav() {
  const { id, set, cards } = useChosen(), open = usePanel((s) => s.open);
  const router = useRouter(), path = usePathname(), query = useSearchParams(), all = path === "/portfolio" && query?.get("show") === "all", whole = cards.filter((c) => !c.parent);
  if (!cards.length) return null;
  return (
    <section className="nav-sec">
      <h2>Portfolios<button type="button" className="btn icon ghost" aria-label="New portfolio" title="New portfolio" onClick={() => open({ kind: "import", into: null })}><Plus size={13} /></button></h2>
      {whole.length > 1 ? <button type="button" className="nav-item" aria-pressed={all} onClick={() => router.push("/portfolio?show=all")}><span className="label">All portfolios</span></button> : null}
      {cards.filter((c) => !c.parent || c.parent === (id && wholeOf(id))).map((c) => <button key={c.id} type="button" className="nav-item" data-under={c.parent ? true : undefined} aria-pressed={!all && c.id === id} title={c.name} onClick={() => { set(c.id); if (all) router.push(`/portfolio?p=${c.id}`); }}><span className="label">{c.parent ? c.name.slice(cards.find((x) => x.id === c.parent)!.name.length + 2) : c.name}</span></button>)}
    </section>
  );
}
