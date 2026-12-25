"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import toast from "react-hot-toast";
import { call, KEY, usePanel } from "../api";
import { Dialog } from "./Dialog";

type Values = Record<string, number | string | null | undefined>;
const SHARES: [string, string][] = [["rate_short", "Tax on gains within a year"], ["rate_long", "Tax on later gains"], ["inflation", "Inflation a year"], ["fee", "Fee a year"]], NEW: [string, string][] = [["band", "A holding may drift by"], ["holding", "Largest holding"]];
export const usePresets = () => useQuery({ queryKey: [KEY, "presets"], queryFn: () => call<{ presets: Values }>("GET", "/presets").then((d) => d.presets), staleTime: 300_000 });

export function Presets() {
  const { panel, open } = usePanel(), kept = usePresets().data;
  return panel?.kind === "presets" && kept ? <Window start={kept} onClose={() => open(null)} /> : null;
}

/** Where settings start on every page, and what a new portfolio starts with. An empty box leaves the app's own. */
function Window({ start, onClose }: { start: Values; onClose: () => void }) {
  const [v, setV] = useState<Record<string, string>>(() => Object.fromEntries(Object.entries(start).filter(([, x]) => x !== null && x !== undefined).map(([k, x]) => [k, [...SHARES, ...NEW].some(([s]) => s === k) ? String(Number((Number(x) * 100).toFixed(4))) : String(x)]))), client = useQueryClient(), [busy, setBusy] = useState(false);
  const field = (k: string, label: string, unit: string) => <label key={k} className="field"><span>{label}</span><span className="pf-num"><input className="input num" inputMode="decimal" aria-label={label} value={v[k] ?? ""} onChange={(e) => setV({ ...v, [k]: e.target.value })} />{unit}</span></label>;
  const save = async () => {
    setBusy(true);
    const share = new Set([...SHARES, ...NEW].map(([k]) => k)), text = new Set(["lots", "estimator", "benchmark"]), body = Object.fromEntries(Object.entries(v).filter(([, x]) => x.trim() !== "").map(([k, x]) => [k, text.has(k) ? x.trim() : Number(x) / (share.has(k) ? 100 : 1)]));
    try { await call("PUT", "/presets", body); await client.invalidateQueries(); toast.success("Every page now starts from these"); onClose(); } catch (e) { toast.error(e instanceof Error ? e.message : "Not saved"); } finally { setBusy(false); }
  };
  return (
    <Dialog wide title="Where settings start" onClose={onClose} foot={<><button type="button" className="btn" onClick={onClose}>Cancel</button><button type="button" className="btn primary" disabled={busy} onClick={() => void save()}>Save</button></>}>
      <section className="pf-presets"><h3>Costs and tax</h3><div className="pf-form">{field("cost", "Cost of a trade", "bps")}{SHARES.map(([k, l]) => field(k, l, "%"))}
        <label className="field"><span>Sell first</span><select className="input" value={v.lots ?? ""} onChange={(e) => setV({ ...v, lots: e.target.value })}><option value="">As each page has it</option><option value="least_tax">Least tax</option><option value="fifo">Oldest</option><option value="highest">Highest cost</option></select></label></div></section>
      <section className="pf-presets"><h3>Estimates</h3><div className="pf-form">{field("window", "Past days used", "days")}</div></section>
      <section className="pf-presets"><h3>A new portfolio</h3><div className="pf-form"><label className="field"><span>Compare with</span><input className="input" value={v.benchmark ?? ""} placeholder="SPY" onChange={(e) => setV({ ...v, benchmark: e.target.value.toUpperCase() })} /></label>{NEW.map(([k, l]) => field(k, l, k === "band" ? "points" : "%"))}</div></section>
    </Dialog>
  );
}
