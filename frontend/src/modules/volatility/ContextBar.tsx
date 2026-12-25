"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { SlidersHorizontal } from "@/kit/icons";
import { day } from "@/modules/portfolio/views/parts";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import type { FeatureSpec } from "@/modules/research/types";
import { useLayout } from "@/workspace/layout";
import { CHOICES, metaFor, ONE, useVol } from "./api";
import { ChainPick } from "./ChainPick";
import { NamePick } from "./NamePick";
import { SendTo } from "./SendTo";

const BUSY = new Set(["submitting", "queued", "running", "loading"]), STALE = 12 * 3600;
/** What each page last ran for, kept outside the page, which starts afresh with every run, so a run that fails is not started again. */
const TRIED = new Map<string, string>();
const same = (a: unknown, b: unknown) => JSON.stringify(Object.entries(a ?? {}).sort()) === JSON.stringify(Object.entries(b ?? {}).sort());

/** What the page is about. It answers by itself when it is opened, when another name is chosen, and when its answer is half a day old. */
export function ContextBar({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const { name, chain, common, setName, setOpen } = useVol(), query = useSearchParams(), one = ONE.has(feature.id), opt = feature.id === "vooptions", m = run.result ? metaFor(run.result) : null, asked = query?.get("n") ?? null, taken = useRef<string | null>(null), linked = useRef(typeof location === "undefined" ? null : new URLSearchParams(location.search).get("run"));
  useEffect(() => { if (asked && taken.current !== asked) { taken.current = asked; setName(asked); } }, [asked, setName]);
  useEffect(() => {
    if (BUSY.has(run.status) || (asked && taken.current !== asked)) return;
    const ran = m?.run.payload;
    if (linked.current && linked.current === run.jobId && m) { linked.current = null; if (ran?.name && ran.name !== name) { setName(String(ran.name)); return; } } // a link to a run brings its own name
    const key = `${one ? name : opt ? chain : ""}|${JSON.stringify(common)}`, fresh = m && same(ran?.common, common) && (!one || ran?.name === name) && (!opt || ran?.chain === chain) && Date.now() / 1000 - m.at < STALE;
    if (fresh || TRIED.get(feature.id) === key) return;
    const t = setTimeout(() => { TRIED.set(feature.id, key); run.run(); }, 0); // a tick later: a request made while the page is still mounting loses its owner
    return () => clearTimeout(t);
  }, [asked, chain, common, feature.id, m, name, one, opt, run, setName]);
  const old = m ? Math.floor((Date.now() - Date.parse(`${m.as_of}T00:00:00Z`)) / 864e5) : 0, unit = CHOICES.units.find(([k]) => k === (common.unit ?? "year"))?.[1];
  return <div className="pf-ctx">{one ? <NamePick now={m?.subject ?? null} /> : opt ? <ChainPick /> : null}
    {feature.inputs.length ? <button type="button" className="btn sm ghost pf-desk" onClick={() => useLayout.getState().toggle("right")}><SlidersHorizontal size={13} />Settings</button> : null}
    <button type="button" className="btn sm ghost" aria-haspopup="dialog" onClick={() => setOpen(true)}>{unit ? `Volatility ${unit.toLowerCase()}` : "Every page"}</button>
    {feature.id === "voscreen" ? <SendTo run={run} /> : null}
    {m ? <span data-old={old > 7 || undefined}>Prices to {day(m.as_of)}{old > 7 ? `, ${old} days old. Refresh the price file` : ""}</span> : null}
    {run.stale && !BUSY.has(run.status) ? <button type="button" className="btn sm" onClick={run.run}>Run with the new settings</button> : null}</div>;
}
