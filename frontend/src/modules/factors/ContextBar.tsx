"use client";

import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";
import { SlidersHorizontal } from "@/kit/icons";
import { day } from "@/modules/portfolio/views/parts";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import type { FeatureSpec } from "@/modules/research/types";
import { useLayout } from "@/workspace/layout";
import { metaFor, useFactor } from "./api";
import { CommonButton } from "./EveryPage";
import { useCommon, viewKey } from "./shared";
import { FactorPick, fetchAbout } from "./FactorPick";
import { SubjectPick, useStart } from "./Fields";
import { MixPick } from "./MixPick";
import { ModelTables } from "./ModelTables";
import { OwnFactor, Recipe } from "./OwnFactor";

const BUSY = new Set(["submitting", "queued", "running", "loading"]), STALE = 12 * 3600;
/** What each page last ran for, kept outside the page, which starts afresh with every run, so a run that fails is not started again. */
const TRIED = new Map<string, string>();

/** What the page is about. It answers by itself when it is opened, when another factor is chosen, and when its answer is half a day old. */
export function ContextBar({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const { id, set } = useFactor(), query = useSearchParams(), one = feature.id === "fafactor", m = run.result ? metaFor(run.result) : null, asked = query?.get("f") ?? null, linked = useRef(typeof location === "undefined" ? null : new URLSearchParams(location.search).get("run"));
  const bets = feature.id === "faexposure" || feature.id === "farisk", what = bets ? `${String(run.form.list ?? "")}|${String(run.form.portfolio_id ?? "")}` : "", ready = useStart(bets, run);
  const view = useCommon((s) => viewKey(s.view)), old = m ? Math.floor((Date.now() - Date.parse(`${m.as_of}T00:00:00Z`)) / 864e5) : 0;
  const about = useQuery({ queryKey: ["factor", id], enabled: one, staleTime: Infinity, retry: false, queryFn: () => fetchAbout(id) }), now = about.data ?? (m?.factor?.key === id ? m.factor : null);
  useEffect(() => { if (one && asked) set(asked); }, [one, asked, set]);
  useEffect(() => {
    if (BUSY.has(run.status) || !ready || (one && asked && asked !== id)) return;
    if (linked.current && linked.current === run.jobId && m) { linked.current = null; if (one && m.factor.key !== id) { set(m.factor.key); return; } } // a link to a run brings its own factor
    const key = `${one ? id : what}|${view}`, ran = m?.run.payload, fresh = m && viewKey(ran?.view) === view && (!one || m.factor.key === id) && (!bets || `${String(ran?.list ?? "")}|${String(ran?.portfolio_id ?? "")}` === what) && Date.now() / 1000 - m.at < STALE;
    if (fresh || TRIED.get(feature.id) === key) return;
    const t = setTimeout(() => { TRIED.set(feature.id, key); run.run(); }, 0); // a tick later: a request made while the page is still mounting loses its owner
    return () => clearTimeout(t);
  }, [asked, bets, feature.id, id, m, one, ready, run, set, view, what]);
  return (<>
    <div className="pf-ctx">{one ? <FactorPick now={now} /> : bets ? <SubjectPick run={run} /> : feature.id === "fatest" ? <OwnFactor run={run} inputs={feature.inputs} /> : null}
      {feature.inputs.length && (!one || now?.ours) ? <button type="button" className="btn sm ghost pf-desk" onClick={() => useLayout.getState().toggle("right")}><SlidersHorizontal size={13} />Settings</button> : null}
      {feature.id === "farisk" ? <ModelTables run={run} /> : null}
      <CommonButton />
      {m ? <span data-old={(old > 7 && !useCommon.getState().view.end && m.files?.[0]?.[0] === "Prices") || undefined}>Prices to {day(m.as_of)}{old > 7 && !useCommon.getState().view.end && m.files?.[0]?.[0] === "Prices" ? `, ${old} days old. Refresh the price file` : ""}</span> : null}
      {run.stale && !BUSY.has(run.status) ? <button type="button" className="btn sm" onClick={run.run}>Run with the new settings</button> : null}</div>
    {feature.id === "fatest" ? <Recipe run={run} /> : feature.id === "facombine" ? <div className="fa-recipe"><MixPick run={run} /></div> : null}
    {one && now ? <p className="fa-is">{now.says}{now.formula ? <code>{now.formula}</code> : null}{now.paper ? <span>{now.paper} {now.year}</span> : null}</p> : null}
  </>);
}
