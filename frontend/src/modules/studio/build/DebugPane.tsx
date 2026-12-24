"use client";

import { Bug, CornerDownRight, StepBack, StepForward } from "lucide-react";
import { useEffect, useState } from "react";
import { DataTable } from "@/kit/DataTable";
import { studio } from "../api";
import { KV, pct, show } from "./DevParts";
import type { Debug, Spec } from "./devTypes";

/** What a breakpoint also needs: a condition, a hit number, another breakpoint first, or a value to watch. */
export type BpOpt = { condition: string; hit: string; after: string; watch: string };
export const NO_BP_OPT: BpOpt = { condition: "", hit: "", after: "", watch: "" };
export const bpExtra = (o: BpOpt) => { const [file, line] = o.after.split(":"); return { condition: o.condition || null, hit: Number(o.hit) > 0 ? Number(o.hit) : null, trigger: o.after ? { file, line: Number(line) } : null }; };

/** Bottom panel, Debug: step through bars and lines, watch expressions, see orders and fills of the paused bar. */
export function DebugPane({ spec, dbg, date, onDate, debug, onStepLine, goto, bps, at, opt, onOpt, onTrades }: {
  spec: Spec; dbg: Debug | null; date: string; onDate: (d: string) => void; debug: (body: Record<string, unknown>) => void; onStepLine: (how: "into" | "over" | "out") => void; goto: (file: string, line: number) => void;
  bps: Record<string, number[]>; at: { file: string; line: number }; opt: BpOpt; onOpt: (o: BpOpt) => void; onTrades: () => void;
}) {
  const [watches, setWatches] = useState<string[]>(() => { try { return JSON.parse(localStorage.getItem("studio:watch") ?? "[]"); } catch { return []; } });
  const [watchRows, setWatchRows] = useState<{ expression: string; error: string | null; value: unknown; history: { date: string; value: number }[] }[]>([]);
  const [watchIn, setWatchIn] = useState("");
  useEffect(() => {
    if (!dbg || !watches.length) { setWatchRows([]); return; }
    void studio<typeof watchRows>("POST", "/build/watch", { spec, symbol: dbg.symbol, date: dbg.date, expressions: watches }).then(setWatchRows, () => undefined);
  }, [dbg, watches]); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="dv-debug">
      <div className="dv-dbar">
        <input className="input" type="date" aria-label="Stop at date" value={date} onChange={(e) => onDate(e.target.value)} />
        <button className="btn sm primary" onClick={() => debug({ date })}><Bug size={13} />Stop here<kbd>F5</kbd></button>
        <button className="btn sm" disabled={!dbg?.previous_date} onClick={() => debug({ step: -1 })}><StepBack size={13} />Bar</button>
        <button className="btn sm" disabled={!dbg?.next_date} onClick={() => debug({ step: 1 })}><StepForward size={13} />Bar<kbd>F10</kbd></button>
        <button className="btn sm" disabled={!dbg} onClick={() => onStepLine("into")}><CornerDownRight size={13} />Line<kbd>F11</kbd></button>
        <button className="btn sm" disabled={!dbg?.breakpoint} title="Run called functions without stopping in them" onClick={() => onStepLine("over")}>Over</button>
        <button className="btn sm" disabled={(dbg?.breakpoint?.stack?.length ?? 0) < 2} title="Run to the caller (⇧F11)" onClick={() => onStepLine("out")}>Out</button>
        <button className="btn sm" onClick={() => debug({ breakpoint: { file: at.file, line: 1, exceptions: true } })}>Next exception</button>
        <button className="btn sm" disabled={!dbg} onClick={() => debug({ event: "order" })}>Next order</button>
        <button className="btn sm" disabled={!dbg} onClick={() => debug({ event: "fill" })}>Next fill</button>
        <button className="btn sm" disabled={!dbg} onClick={() => debug({ event: "equity", loss_fraction: 0.05 })}>Next 5% loss day</button>
        <span className="dv-sep" />
        <input className="input" aria-label="Breakpoint condition" placeholder="condition" value={opt.condition} onChange={(e) => onOpt({ ...opt, condition: e.target.value })} />
        <input className="input" type="number" min={1} style={{ width: 64 }} aria-label="Stop on hit number" placeholder="hit #" value={opt.hit} onChange={(e) => onOpt({ ...opt, hit: e.target.value })} />
        <select className="input" aria-label="Only after breakpoint" value={opt.after} onChange={(e) => onOpt({ ...opt, after: e.target.value })}><option value="">Always on</option>{Object.entries(bps).flatMap(([f, ls]) => ls.map((l) => <option key={`${f}:${l}`} value={`${f}:${l}`}>After {f}:{l}</option>))}</select>
        <button className="btn sm" onClick={() => debug({ breakpoint: { ...at, ...bpExtra(opt) } })}>Break at {at.file}:{at.line}</button>
        <span className="dv-sep" />
        <input className="input" style={{ width: 120 }} aria-label="Break when this value changes" placeholder="self.position" value={opt.watch} onChange={(e) => onOpt({ ...opt, watch: e.target.value.trim() })} />
        <button className="btn sm" disabled={!/^(self\.)?[A-Za-z_]\w*$/.test(opt.watch)} onClick={() => debug({ breakpoint: { file: at.file, line: 1, watch: opt.watch, hit: Number(opt.hit) > 0 ? Number(opt.hit) : null } })}>Break on change</button>
      </div>
      {dbg ? (
        <div className="dv-dgrid">
          <div><h4>{dbg.symbol} · {dbg.date} · bar {dbg.bar_index}{dbg.breakpoint ? ` · hit ${dbg.breakpoint.hit_count}` : ""}{dbg.breakpoint?.watch ? ` · ${dbg.breakpoint.watch.name}: ${JSON.stringify(dbg.breakpoint.watch.before)} → ${JSON.stringify(dbg.breakpoint.watch.after)}` : ""}{dbg.equity_change != null ? ` · ${pct(dbg.equity_change)}` : ""}</h4>
            {dbg.breakpoint?.exception ? <p className="bd-find error"><b>{dbg.breakpoint.exception}</b></p> : null}
            <KV rows={dbg.context} />
            {(dbg.breakpoint?.stack?.length ?? 0) > 1 ? <div className="dv-trace">{dbg.breakpoint!.stack!.map((f, i) => <button key={i} className="dv-item" onClick={() => goto(f.file, f.line)}>{f.function}<span>{f.file}:{f.line}</span></button>)}</div> : null}</div>
          <div><h4>{dbg.breakpoint ? "Locals and self" : "self"}</h4>
            {Object.entries({ ...dbg.state, ...(dbg.breakpoint?.locals ?? {}) }).filter(([, v]) => Array.isArray(v) && v.length > 0 && typeof v[0] === "object" && v[0] !== null && "entry_date" in v[0]).map(([k]) => <button key={k} className="btn sm ghost" onClick={() => onTrades()}>{k}: open in Trades</button>)}
            {Object.keys({ ...dbg.state, ...(dbg.breakpoint?.locals ?? {}) }).length ? <KV rows={{ ...dbg.state, ...(dbg.breakpoint?.locals ?? {}) }} /> : <p className="dv-empty">No attributes</p>}</div>
          <div><h4>Watch</h4>
            <form className="dv-dbar" onSubmit={(e) => { e.preventDefault(); if (!watchIn.trim()) return; const w = [...watches, watchIn.trim()]; setWatches(w); setWatchIn(""); try { localStorage.setItem("studio:watch", JSON.stringify(w)); } catch { /* private window */ } }}>
              <input className="input" aria-label="Watch expression" placeholder="rsi(close, 14)" value={watchIn} onChange={(e) => setWatchIn(e.target.value)} />
            </form>
            {watchRows.map((r, i) => <div key={r.expression} className="dv-watch"><code>{r.expression}</code><b className={r.error && !(r.expression in (dbg.breakpoint?.locals ?? {})) ? "error" : undefined} title={r.error ?? r.history.map((h) => `${h.date}  ${h.value}`).join("\n")}>{r.error ? String((dbg.breakpoint?.locals ?? {})[r.expression] ?? r.error) : (typeof r.value === "number" ? +r.value.toFixed(4) : String(r.value))}</b>
              <button className="icon-btn" aria-label="Remove watch" onClick={() => { const w = watches.filter((_, k) => k !== i); setWatches(w); try { localStorage.setItem("studio:watch", JSON.stringify(w)); } catch { /* private window */ } }}>×</button></div>)}</div>
          {dbg.events?.length ? <div><h4>This bar, in order</h4><ol className="dv-events">{dbg.events.map((e, i) => <li key={i}><b>{e.state}</b> {e.side}{e.quantity === null ? "" : ` ${show(e.quantity)}`} {e.symbol}{e.price === null ? "" : ` at ${show(e.price)}`}{[e.note, e.tag].filter(Boolean).map((x) => <i key={x}>{x}</i>)}</li>)}</ol></div> : null}
          <div><h4>Orders</h4>{dbg.orders.length ? <DataTable rows={dbg.orders} /> : <p className="dv-empty">None this bar</p>}
            <h4>Fills</h4>{dbg.fills.length ? <DataTable rows={dbg.fills} /> : <p className="dv-empty">None this bar</p>}</div>
        </div>
      ) : <p className="dv-empty">Stops at the last preview trade, or the date set</p>}
    </div>
  );
}
