"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { DatePick } from "@/kit/DatePick";
import { SlidersHorizontal } from "@/kit/icons";
import { Dialog } from "@/modules/portfolio/edit/Dialog";
import { Pick } from "@/modules/portfolio/views/parts";
import { SCREENER_BASE } from "@/modules/screener/base";
import { FEATURES, said, spread, STARTS, useCommon, type Starts, type View } from "./shared";

type Kept = { universe_id: string; name: string; symbols: string[] };
const useKeptNames = (on: boolean) => useQuery({ queryKey: ["screener", "universes"], enabled: on, retry: false, queryFn: () => fetch(`${SCREENER_BASE}/universes`).then((r) => (r.ok ? r.json() as Promise<{ universes: Kept[] }> : { universes: [] })) }).data?.universes ?? [];

/** Says which names and days the pages look at, and opens the window that sets them. */
export function CommonButton() {
  const { view, setOpen } = useCommon(), kept = useKeptNames(view.names === "screen");
  return <button type="button" className="btn sm ghost" aria-haspopup="dialog" onClick={() => setOpen(true)}><SlidersHorizontal size={13} />{said(view, kept.find((u) => u.universe_id === view.screen)?.name)}</button>;
}

export function Common() {
  const open = useCommon((s) => s.open);
  return open ? <Window /> : null;
}

function Window() {
  const now = useCommon(), [v, setV] = useState<View>(now.view), [s, setS] = useState<Starts>(now.starts), kept = useKeptNames(true), close = () => now.setOpen(false);
  const models = FEATURES.all.find((f) => f.id === "faexposure")?.inputs.find((i) => i.key === "model") as { options?: string[]; labels?: Record<string, string> } | undefined;
  const save = () => {
    const view = Object.fromEntries(Object.entries({ ...v, list: v.names === "list" ? v.list : undefined, screen: v.names === "screen" ? v.screen : undefined }).filter(([, x]) => x !== undefined && x !== "" && x !== 0)) as View;
    const starts = Object.fromEntries(Object.entries(s).filter(([, x]) => x !== undefined && x !== "")) as Starts;
    spread(now.starts, starts); now.set(view, starts); close();
  };
  const num = (label: string, value: number | undefined, unit: string, on: (n: number | undefined) => void, placeholder = "") => <label className="field"><span>{label}</span><span className="pf-num"><input className="input num" type="number" inputMode="decimal" min={0} step="any" aria-label={label} placeholder={placeholder} value={value ?? ""} onChange={(e) => on(e.target.value === "" ? undefined : Number(e.target.value))} />{unit}</span></label>;
  const short = v.names === "list" && !v.list?.trim(), lost = v.names === "screen" && !kept.some((u) => u.universe_id === v.screen);
  return <Dialog wide title="On every page" onClose={close} foot={<><button type="button" className="btn ghost" onClick={() => { setV({}); setS({}); }}>Clear</button><button type="button" className="btn" onClick={close}>Cancel</button><button type="button" className="btn primary" disabled={short || lost} onClick={save}>Save</button></>}>
    <section className="pf-presets"><h3>Names</h3>
      <Pick<"all" | "list" | "screen"> label="Names" value={v.names ?? "all"} options={[["all", "All"], ["list", "My list"], ...(kept.length ? [["screen", "From the Screener"] as ["screen", string]] : [])]} onChange={(k) => setV({ ...v, names: k === "all" ? undefined : k, screen: k === "screen" ? v.screen ?? kept[0]?.universe_id : v.screen })} />
      {v.names === "list" ? <textarea className="input fa-names" rows={3} aria-label="Tickers" placeholder="AAPL, MSFT, JPM" value={v.list ?? ""} onChange={(e) => setV({ ...v, list: e.target.value })} /> : null}
      {v.names === "screen" ? <select className="input" aria-label="List of the Screener" value={v.screen ?? ""} onChange={(e) => setV({ ...v, screen: e.target.value })}>{kept.map((u) => <option key={u.universe_id} value={u.universe_id}>{`${u.name}, ${u.symbols.length} names`}</option>)}</select> : null}
      <div className="pf-form">{num("Price then, at least", v.price, "$", (price) => setV({ ...v, price }))}{num("Worth then, at least", v.size, "$M", (size) => setV({ ...v, size }))}</div></section>
    <section className="pf-presets"><h3>Days</h3><div className="pf-form">
      <div className="field"><span>Build from</span><DatePick label="Build from" value={v.start ?? ""} empty="The start" onChange={(start) => setV({ ...v, start })} /></div>
      <div className="field"><span>Up to</span><DatePick label="Up to" value={v.end ?? ""} onChange={(end) => setV({ ...v, end })} /></div></div></section>
    <section className="pf-presets"><h3>Where settings start</h3><div className="pf-form">
      {(["cost", "dollars", "most"] as const).map((k) => <div key={k}>{num(STARTS[k][0], s[k] as number | undefined, STARTS[k][1], (n) => setS({ ...s, [k]: n }))}</div>)}
      <label className="field"><span>{STARTS.model[0]}</span><select className="input" value={String(s.model ?? "")} onChange={(e) => setS({ ...s, model: e.target.value || undefined })}><option value="">As the page has it</option>{(models?.options ?? []).map((o) => <option key={o} value={o}>{models?.labels?.[o] ?? o}</option>)}</select></label></div></section>
  </Dialog>;
}
