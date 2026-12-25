"use client";

import { Plus } from "@/kit/icons";
import { usePanel } from "./api";
import { useChosen } from "./Picker";

/** Every saved portfolio, one click from any page. */
export function PortfolioNav() {
  const { id, set, cards } = useChosen(), open = usePanel((s) => s.open);
  if (!cards.length) return null;
  return (
    <section className="nav-sec">
      <h2>Portfolios<button type="button" className="btn icon ghost" aria-label="New portfolio" title="New portfolio" onClick={() => open({ kind: "import", into: null })}><Plus size={13} /></button></h2>
      {cards.map((c) => <button key={c.id} type="button" className="nav-item" aria-pressed={c.id === id} title={c.name} onClick={() => set(c.id)}><span className="label">{c.name}</span></button>)}
    </section>
  );
}
