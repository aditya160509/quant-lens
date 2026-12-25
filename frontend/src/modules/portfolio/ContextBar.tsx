"use client";

import { useEffect, useRef } from "react";
import { Pencil, SlidersHorizontal } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import type { FeatureSpec } from "@/modules/research/types";
import { useLayout } from "@/workspace/layout";
import { usePanel } from "./api";
import { metaOf, useExtra, useTrial } from "./card";
import { Filter } from "./Filter";
import { PortfolioSelect, useChosen } from "./Picker";
import { day, dollars } from "./views/parts";

const BUSY = new Set(["submitting", "queued", "running", "loading"]), STALE = 12 * 3600;

/** What each page last ran for. Kept outside the page, which starts afresh with every run, so a run that fails is not started again. */
const TRIED = new Map<string, string>();

const said = (p: Record<string, unknown>) => JSON.stringify([p.draft ?? "", p.slice ?? "", p.against_all ?? ""]);
export const TrialNote = ({ stop }: { stop: () => void }) => <span className="pf-trial">Showing your trial<button type="button" className="btn sm ghost" onClick={stop}>Stop</button></span>;

/** Which portfolio this page is about. The page answers by itself when the portfolio or its holdings changed since the last run. */
export function ContextBar({ feature, run }: { feature: FeatureSpec; run: FeatureRun }) {
  const { id, set, cards, loading } = useChosen(), card = cards.find((c) => c.id === id), open = usePanel((s) => s.open);
  const m = run.result ? metaOf(run.result) : null, linked = useRef(typeof location !== "undefined" ? new URLSearchParams(location.search).get("run") : null);
  const extra = useExtra(id, feature.id), draft = said(extra), stop = useTrial((s) => s.show), was = said(m?.run.payload ?? {});
  useEffect(() => {
    if (!card || loading || BUSY.has(run.status)) return;
    // A link to a run brings its own portfolio with it.
    if (linked.current && linked.current === run.jobId && m) { linked.current = null; if (m.portfolio.id !== card.id && cards.some((c) => c.id === m.portfolio.id)) { set(m.portfolio.id); return; } }
    const key = `${card.id}:${card.updated}:${draft}`, fresh = m && m.portfolio.id === card.id && was === draft && Math.abs(m.portfolio.updated - card.updated) < 1e-3 && Date.now() / 1000 - m.at < STALE && (!card.as_of || card.as_of === m.as_of);
    if (fresh || TRIED.get(feature.id) === key || !card.holdings) return;
    // Started a tick later: a request made while the page is still mounting loses its owner.
    const t = setTimeout(() => { TRIED.set(feature.id, key); run.run(); }, 0);
    return () => clearTimeout(t);
  }, [card, cards, draft, feature.id, loading, m, run, set, was]);
  useEffect(() => {
    const fit = () => { const at = document.querySelector<HTMLElement>(".results-scroll"), root = document.documentElement.style; if (at) { root.setProperty("--pf-wide", String(at.clientWidth)); root.setProperty("--pf-tall", String(at.scrollHeight)); } };
    window.addEventListener("beforeprint", fit);
    return () => window.removeEventListener("beforeprint", fit);
  }, []);
  if (!card) return loading ? null : <div className="pf-ctx"><button type="button" className="btn primary" onClick={() => open({ kind: "import", into: null })}>Add a portfolio</button></div>;
  return (
    <div className="pf-ctx"><PortfolioSelect />{m ? <p className="pf-print">{card.name}, {dollars(m.portfolio.value)}. Prices to {day(m.as_of)}.</p> : null}
      <button type="button" className="btn sm ghost" onClick={() => open({ kind: "edit", id: card.id })}><Pencil size={13} />Edit</button>
      {feature.inputs.length ? <button type="button" className="btn sm ghost pf-desk" onClick={() => useLayout.getState().toggle("right")}><SlidersHorizontal size={13} />Settings</button> : null}
      {m ? <span>Prices to {day(m.as_of)}</span> : null}<Filter id={card.id} />{extra.draft ? <TrialNote stop={() => stop(null)} /> : null}{card.error ? <span className="pf-bad">{card.error}</span> : null}
      {run.stale && !BUSY.has(run.status) ? <button type="button" className="btn sm" onClick={run.run}>Run with the new settings</button> : null}</div>
  );
}
