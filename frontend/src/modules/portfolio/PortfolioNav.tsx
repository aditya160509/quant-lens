"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState } from "react";
import { Plus } from "@/kit/icons";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { usePanel, wholeOf } from "./api";
import { STARTS, uid, usePages } from "./home/pages";
import { useChosen } from "./Picker";

/** Every saved portfolio, one click from any page. The accounts of the open one are under it. */
export function PortfolioNav() {
  const { id, set, cards } = useChosen(), open = usePanel((s) => s.open);
  const router = useRouter(), path = usePathname(), query = useSearchParams(), show = path === "/portfolio" ? query?.get("show") ?? "" : "", all = show === "all", pages = usePages((s) => s.pages), add = usePages((s) => s.add), [menu, setMenu] = useState<MenuAt | null>(null), whole = cards.filter((c) => !c.parent);
  if (!cards.length) return null;
  const make = (name: string, cards: (typeof STARTS)[number][1]) => { const id = uid(); add({ id, name: name === "Empty" ? "New page" : name, cards: cards() }); setMenu(null); router.push(`/portfolio?show=${id}`); };
  return (<>
    <section className="nav-sec">
      <h2>Your pages<button type="button" className="btn icon ghost" aria-label="New page" title="New page" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setMenu({ x: r.left, y: r.bottom + 4 }); }}><Plus size={13} /></button></h2>
      <PopMenu at={menu} onClose={() => setMenu(null)} width={190}>{STARTS.map(([n, cards]) => <MenuItem key={n} onClick={() => make(n, cards)}>{n}</MenuItem>)}</PopMenu>
      {pages.map((p) => <button key={p.id} type="button" className="nav-item" aria-pressed={show === p.id} title={p.name} onClick={() => router.push(`/portfolio?show=${p.id}`)}><span className="label">{p.name}</span></button>)}
    </section>
    <section className="nav-sec">
      <h2>Portfolios<button type="button" className="btn icon ghost" aria-label="New portfolio" title="New portfolio" onClick={() => open({ kind: "import", into: null })}><Plus size={13} /></button></h2>
      {whole.length > 1 ? <button type="button" className="nav-item" aria-pressed={all} onClick={() => router.push("/portfolio?show=all")}><span className="label">All portfolios</span></button> : null}
      {cards.filter((c) => !c.parent || c.parent === (id && wholeOf(id))).map((c) => <button key={c.id} type="button" className="nav-item" data-under={c.parent ? true : undefined} aria-pressed={!all && c.id === id} title={c.name} onClick={() => { set(c.id); if (all) router.push(`/portfolio?p=${c.id}`); }}><span className="label">{c.parent ? c.name.slice(cards.find((x) => x.id === c.parent)!.name.length + 2) : c.name}</span></button>)}
    </section></>
  );
}
