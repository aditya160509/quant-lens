"use client";

import { useState } from "react";
import { useCards } from "@/modules/portfolio/api";
import { Dialog } from "@/modules/portfolio/edit/Dialog";
import { Pick } from "@/modules/portfolio/views/parts";
import { CHOICES, useVol, type Common as Values } from "./api";

export function Common() {
  const open = useVol((s) => s.open);
  return open ? <Window /> : null;
}

/** What holds for every page: how a day is measured, how volatility is written, and whose money it is about. */
function Window() {
  const now = useVol(), [v, setV] = useState<Values>(now.common), cards = useCards().data ?? [], close = () => now.setOpen(false);
  const save = () => { now.set(Object.fromEntries(Object.entries(v).filter(([, x]) => x !== undefined && x !== "")) as Values); close(); };
  return <Dialog title="On every page" onClose={close} foot={<><button type="button" className="btn ghost" onClick={() => setV({})}>Clear</button><button type="button" className="btn" onClick={close}>Cancel</button><button type="button" className="btn primary" onClick={save}>Save</button></>}>
    <section className="pf-presets"><h3>Write volatility as</h3><Pick label="Write volatility as" value={v.unit ?? "year"} options={CHOICES.units} onChange={(unit) => setV({ ...v, unit: unit === "year" ? undefined : unit })} /></section>
    <section className="pf-presets"><h3>Measure a day by</h3><Pick label="Measure a day by" value={v.measure ?? "range"} options={CHOICES.measures} onChange={(measure) => setV({ ...v, measure: measure === "range" ? undefined : measure })} /></section>
    <section className="pf-presets"><h3>My money</h3><div className="pf-form">
      <label className="field"><span>Held in one name</span><span className="pf-num"><input className="input num" type="number" min={1} step="any" placeholder="10000" value={v.hold ?? ""} onChange={(e) => setV({ ...v, hold: e.target.value === "" ? undefined : Number(e.target.value) })} /></span></label>
      <label className="field"><span>Portfolio</span><select className="input" value={v.portfolio ?? ""} onChange={(e) => setV({ ...v, portfolio: e.target.value || undefined })}><option value="">None</option>{cards.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label></div></section>
  </Dialog>;
}
