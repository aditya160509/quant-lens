"use client";

import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import type { Loaded, RunSum } from "./strategySpec";

const run = (r?: RunSum) => (r ? `${((r.total_return ?? 0) * 100).toFixed(1).replace("-", "−")}%, Sharpe ${r.sharpe?.toFixed(2).replace("-", "−") ?? "–"}, ${r.trades ?? "–"} trades` : "Not run");
/** What this draft changes against an older version, and how each one's backtest did. */
export function VersionDiff({ diff, loaded, onClose }: { diff: { version: number; rows: [string, string, string][] }; loaded: Loaded | null; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return (
    <dialog ref={ref} className="sh-import vd" aria-label={`Compare with v${diff.version}`} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <header><h3>Changes since v{diff.version}</h3><button type="button" className="icon-btn" aria-label="Close" title="Close" onClick={() => ref.current?.close()}><X size={15} /></button></header>
      {diff.rows.length ? <table><thead><tr><th /><th>v{diff.version}</th><th>This draft</th></tr></thead><tbody>
        {diff.rows.map(([k, a, b]) => <tr key={k}><th scope="row">{k.replace(/_/g, " ")}</th><td><del>{a || "–"}</del></td><td><ins>{b || "–"}</ins></td></tr>)}
        {loaded ? <tr><th scope="row">backtest</th><td>{run(loaded.runs_by_version[diff.version])}</td><td>{loaded.runs_by_version[loaded.version] ? `v${loaded.version}: ${run(loaded.runs_by_version[loaded.version])}` : "Not run"}</td></tr> : null}
      </tbody></table> : <p className="dv-scope">No changes</p>}
    </dialog>
  );
}
