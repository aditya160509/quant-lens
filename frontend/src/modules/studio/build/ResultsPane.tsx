"use client";

import Link from "next/link";
import { ExternalLink, X } from "lucide-react";
import { type ReactNode, useEffect, useState } from "react";
import { DataTable } from "@/kit/DataTable";
import { Empty, Flame, pct, PreviewSummary } from "./DevParts";
import type { DevPreview, Profile, QuickRun, RunSum } from "./devTypes";
import { RunSummary, StatStrip } from "./RunSummary";

type Source = "run" | "preview" | "saved";
/** Overview tab: the finished run or the live preview, one at a time, with the strategy's inputs beside it. */
export function ResultsPane({ quick, prev, symbol, saved, version, canRun, starting, stale, profile, onProfile, onPreview, onRun, inputs }: {
  quick: QuickRun | null; prev: DevPreview | null; symbol: string; saved?: RunSum; version?: number; canRun: boolean; starting: boolean; stale: boolean; profile: Profile | "loading" | null; onProfile: (p: null) => void;
  onPreview: () => void; onRun: () => void; inputs: ReactNode;
}) {
  const m = quick?.result?.meta, busy = starting || quick?.status === "queued" || quick?.status === "running", failed = quick?.status === "failed";
  const has: Source[] = [...(quick || busy ? ["run" as const] : []), ...(prev ? ["preview" as const] : []), ...(!quick && saved ? ["saved" as const] : [])];
  const [pick, setPick] = useState<Source | null>(null);
  // A new run takes the screen; before any run the preview does.
  useEffect(() => setPick(null), [quick?.job_id]);
  const src = pick && has.includes(pick) ? pick : has[0], label: Record<Source, string> = { run: quick?.level === "full" ? "Full run" : "Quick run", preview: "Preview", saved: `Version ${version}` };
  if (profile) return (
    <div className="dv-over-pane">
      <div className="dv-srcbar"><b>Profile of the preview</b><button type="button" className="icon-btn" aria-label="Close profile" title="Close" onClick={() => onProfile(null)}><X size={14} /></button></div>
      {profile === "loading" ? <Empty text="Profiling…" /> : <div className="dv-dgrid">
        {profile.stacks?.length ? <div style={{ gridColumn: "1 / -1" }}><Flame stacks={profile.stacks} /></div> : null}
        <div><h4>Slowest lines</h4>{profile.lines?.length ? <DataTable rows={profile.lines.map((l) => ({ line: l.line, file: l.file ?? "main.py", seconds: l.seconds, hits: l.hits ?? null, source: l.source ?? "" }))} /> : <Empty text="Nothing slow enough to measure" />}</div>
        <div><h4>Time per function</h4>{profile.functions?.length ? <DataTable rows={profile.functions.map((f) => ({ function: f.function ?? f.name ?? "", seconds: f.seconds, calls: f.calls ?? null }))} /> : <Empty text="No function calls recorded" />}</div>
      </div>}
    </div>
  );
  return (
    <div className="dv-over-pane" data-inputs={inputs ? "" : undefined}>
      <div className="dv-over-main">
        {has.length ? <div className="dv-srcbar">
          <span className="ch-seg" role="group" aria-label="Results from">{has.map((s) => <button key={s} type="button" aria-pressed={src === s} onClick={() => setPick(s)}>{label[s]}</button>)}</span>
          {stale && src !== "preview" ? <span className="dv-stale" title="The code differs from the run shown">Edited since</span> : null}
          <span style={{ flex: 1 }} />
          {src === "run" && m && quick ? <><Link className="btn sm ghost" href={`/studio/report/${quick.job_id}`}>Report</Link>
            <button type="button" className="icon-btn" aria-label="Open the report in its own window" title="Open the report in its own window" onClick={() => window.open(`/studio/report/${quick.job_id}`, "atlas-report", "popup,width=1180,height=820")}><ExternalLink size={13} /></button></> : null}
        </div> : null}
        {!src ? <Empty text="No results yet" action={canRun ? "Run" : undefined} onAction={onRun} /> : null}
        {src === "run" ? <>
          {busy && !m ? <div className="dv-prog" role="status"><i style={{ width: `${quick?.progress?.percent ?? 2}%` }} /><span>{quick?.progress?.message ?? "Queued"}</span></div> : null}
          {failed ? <div className="dv-fail" role="alert"><b>The run failed</b><p>{quick.error}</p></div> : null}
          {quick?.status === "cancelled" ? <Empty text="Run cancelled" action="Run again" onAction={onRun} /> : null}
          {m && quick ? <RunSummary quick={quick} compact /> : null}
        </> : null}
        {src === "preview" && prev ? prev.status !== "ok" ? <div className="dv-fail" role="alert"><b>The preview failed</b><p>{prev.reason}</p></div>
          : prev.trades.length ? <><p className="dv-scope">{symbol}{prev.bars?.length ? `, ${prev.bars[0]!.date} to ${prev.bars.at(-1)!.date}` : ""}</p><PreviewSummary trades={prev.trades} totalReturn={(prev as { total_return?: number }).total_return} /></>
          : <Empty text={`No closed trades on ${symbol}${prev.bars?.length ? ` from ${prev.bars[0]!.date} to ${prev.bars.at(-1)!.date}` : ""}`} action="Preview again" onAction={onPreview} /> : null}
        {src === "saved" && saved ? <StatStrip stats={[{ label: "Return", value: pct(saved.total_return), tone: (saved.total_return ?? 0) >= 0 ? "up" : "down" }, { label: "Sharpe", value: saved.sharpe?.toFixed(2) ?? "–" }, { label: "Trades", value: String(saved.trades ?? "–") }]} /> : null}
      </div>
      {inputs ? <aside className="dv-over-inputs" aria-label="Inputs">{inputs}</aside> : null}
    </div>
  );
}
