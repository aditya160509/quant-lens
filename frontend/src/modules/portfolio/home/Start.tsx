"use client";

import { EMPTY, useDo, usePanel, useTemplates } from "../api";
import { pct } from "../views/parts";

/** The first visit: bring a portfolio, or start from a ready one. */
export function Start() {
  const open = usePanel((s) => s.open), act = useDo(), ready = useTemplates().data ?? [];
  return (
    <div className="pf-home pf-start">
      <h1>Add your portfolio</h1>
      <div className="pf-btns"><button type="button" className="btn primary" onClick={() => open({ kind: "import", into: null })}>Paste or upload</button><button type="button" className="btn" onClick={() => open({ kind: "edit", id: null })}>Type it in</button></div>
      {ready.length ? <><h2>Start from a ready one</h2><ul>{ready.map((t) => <li key={t.name}><button type="button" onClick={() => void act.create({ ...EMPTY, name: t.name, holdings: t.holdings })}><b>{t.name}</b><span>{t.holdings.map((h) => `${h.ref} ${pct(h.weight, 0)}`).join(", ")}</span></button></li>)}</ul></> : null}
    </div>
  );
}
