"use client";

import { Plus } from "@/kit/icons";
import { usePanel, wholeOf } from "./api";
import { useChosen } from "./Picker";

/** Every saved portfolio, one click from any page. The accounts of the open one are under it. */
export function PortfolioNav() {
  const { id, set, cards } = useChosen(), open = usePanel((s) => s.open);
  if (!cards.length) return null;
  return (
    <section className="nav-sec">
      <h2>Portfolios<button type="button" className="btn icon ghost" aria-label="New portfolio" title="New portfolio" onClick={() => open({ kind: "import", into: null })}><Plus size={13} /></button></h2>
      {cards.filter((c) => !c.parent || c.parent === (id && wholeOf(id))).map((c) => <button key={c.id} type="button" className="nav-item" data-under={c.parent ? true : undefined} aria-pressed={c.id === id} title={c.name} onClick={() => set(c.id)}><span className="label">{c.parent ? c.name.slice(cards.find((x) => x.id === c.parent)!.name.length + 2) : c.name}</span></button>)}
    </section>
  );
}
