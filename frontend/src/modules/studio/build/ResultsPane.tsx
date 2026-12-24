"use client";

import Link from "next/link";
import { DataTable } from "@/kit/DataTable";
import { Flame, pct } from "./DevParts";
import type { Profile, QuickRun, RunSum } from "./devTypes";
import { RunSummary } from "./RunSummary";

/** The Results tab: the last quick or full run, its progress, or the profile of a preview. */
export function ResultsPane({ quick, saved: r, version, canRun, running, starting, stale, profile, config, onFull, onProfile, onCancel }: {
  quick: QuickRun | null; saved?: RunSum; version?: number; canRun: boolean; running: boolean; starting: boolean; stale: boolean; profile: Profile | "loading" | null; config: string;
  onFull: () => void; onProfile: () => void; onCancel: () => void;
}) {
  const m = quick?.result?.meta;
  return (
    <div className="dv-results">
      <div className="dv-dbar">
        <button className="btn sm" disabled={!canRun || running} onClick={onFull}>Full backtest<kbd>⌘⇧↵</kbd></button>
        <button className="btn sm" onClick={onProfile}>Profile</button>
        {running ? <button className="btn sm" onClick={onCancel}>Cancel<kbd>Esc</kbd></button> : null}
        {quick ? <span className="dv-count">{config !== "Default" ? `${config}, ` : ""}{quick.level === "quick" ? "not in the ledger" : "recorded in the ledger"}</span> : null}
        {m && quick?.job_id ? <span className="dv-dbar-end"><Link className="btn sm" href={`/studio/report/${quick.job_id}`}>Open report</Link><button className="btn sm ghost" title="Open the report in its own window" onClick={() => window.open(`/studio/report/${quick.job_id}`, "atlas-report", "popup,width=1180,height=820")}>Pop out</button>{quick.level === "full" ? <Link className="btn sm" href="/studio/backtest">Open in Backtest</Link> : null}</span> : null}
      </div>
      {running ? <div className="dv-prog"><i style={{ width: `${quick!.progress?.percent ?? 2}%` }} /><span>{quick!.progress?.message ?? "Queued"}</span></div> : null}
      {quick?.status === "failed" ? <p className="bd-find error"><b>Failed</b>{quick.error}</p> : null}
      {quick?.status === "cancelled" ? <p className="dv-empty">Cancelled</p> : null}
      {!quick && !r && !starting && !profile ? <p className="dv-empty">Run a backtest to see results.</p> : null}
      {m ? <>
        <RunSummary quick={quick!} />
      </> : !quick && r ? (
        <div className="kpis">
          <div className="kpi"><span>v{version} return</span><b>{pct(r.total_return)}</b></div>
          <div className="kpi"><span>Sharpe</span><b>{r.sharpe?.toFixed(2) ?? "—"}</b></div>
          <div className="kpi"><span>Trades</span><b>{r.trades ?? "—"}</b></div>
        </div>
      ) : null}
      {stale && (m || r) ? <p className="bd-find warning"><b>Edited</b>the code differs from the run shown</p> : null}
      {profile === "loading" ? <p className="dv-empty">Profiling…</p> : profile ? <div className="dv-dgrid">
        <div><h4>Slowest lines</h4>{profile.lines?.length ? <DataTable rows={profile.lines.map((l) => ({ line: l.line, file: l.file ?? "main.py", seconds: l.seconds, hits: l.hits ?? null, source: l.source ?? "" }))} /> : <p className="dv-empty">No data</p>}</div>
        {profile.stacks?.length ? <div style={{ gridColumn: "1 / -1" }}><h4>Flame graph</h4><Flame stacks={profile.stacks} /></div> : null}
        <div><h4>Time per function</h4>{profile.functions?.length ? <DataTable rows={profile.functions.map((f) => ({ function: f.function ?? f.name ?? "", seconds: f.seconds, calls: f.calls ?? null }))} /> : <p className="dv-empty">No data</p>}</div>
      </div> : null}
    </div>
  );
}
