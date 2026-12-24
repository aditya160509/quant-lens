"use client";

import { ArrowDownToDot, ArrowUpFromDot, Redo, StepBack, StepForward, X } from "lucide-react";
import { useEffect, useState } from "react";
import { DataTable } from "@/kit/DataTable";
import { studio } from "../api";
import { Pop } from "../chart/Pop";
import { Empty, KV, pct, show } from "./DevParts";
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
        <input className="ch-date" type="date" aria-label="Stop at date" title="Stop at date" value={date} onChange={(e) => onDate(e.target.value)} />
        <button type="button" className="btn sm primary" title="Stop on this date (F5)" onClick={() => debug({ date })}>{dbg ? "Go" : "Start"}</button>
        <span className="dv-steps" role="group" aria-label="Step">
          <button type="button" className="ch-btn" disabled={!dbg?.previous_date} aria-label="Back one bar" title="Back one bar (⇧F10)" onClick={() => debug({ step: -1 })}><StepBack size={15} /></button>
          <button type="button" className="ch-btn" disabled={!dbg?.next_date} aria-label="Forward one bar" title="Forward one bar (F10)" onClick={() => debug({ step: 1 })}><StepForward size={15} /></button>
          <button type="button" className="ch-btn" disabled={!dbg} aria-label="Step into the next line" title="Step into the next line (F11)" onClick={() => onStepLine("into")}><ArrowDownToDot size={15} /></button>
          <button type="button" className="ch-btn" disabled={!dbg?.breakpoint} aria-label="Step over called functions" title="Step over called functions" onClick={() => onStepLine("over")}><Redo size={15} /></button>
          <button type="button" className="ch-btn" disabled={(dbg?.breakpoint?.stack?.length ?? 0) < 2} aria-label="Step out to the caller" title="Step out to the caller (⇧F11)" onClick={() => onStepLine("out")}><ArrowUpFromDot size={15} /></button>
        </span>
        <Pop label="Run to" text="Run to">
          <button type="button" role="menuitem" disabled={!dbg} onClick={() => debug({ event: "order" })}>Next order</button>
          <button type="button" role="menuitem" disabled={!dbg} onClick={() => debug({ event: "fill" })}>Next fill</button>
          <button type="button" role="menuitem" disabled={!dbg} onClick={() => debug({ event: "equity", loss_fraction: 0.05 })}>Next 5% loss day</button>
          <button type="button" role="menuitem" onClick={() => debug({ breakpoint: { file: at.file, line: 1, exceptions: true } })}>Next exception</button>
        </Pop>
        <Pop label="Breakpoint" text="Breakpoint" on={!!(opt.condition || opt.hit || opt.after || opt.watch)}>
          <div className="dv-bpform">
            <label>Only when<input className="input sm" placeholder="ctx.close[-1] > 400" value={opt.condition} onChange={(e) => onOpt({ ...opt, condition: e.target.value })} /></label>
            <label>On hit<input className="input sm" type="number" min={1} placeholder="1" value={opt.hit} onChange={(e) => onOpt({ ...opt, hit: e.target.value })} /></label>
            <label>Only after<select className="input sm" value={opt.after} onChange={(e) => onOpt({ ...opt, after: e.target.value })}><option value="">Any time</option>{Object.entries(bps).flatMap(([f, ls]) => ls.map((l) => <option key={`${f}:${l}`} value={`${f}:${l}`}>{f}:{l}</option>))}</select></label>
            <button type="button" className="btn sm" onClick={() => debug({ breakpoint: { ...at, ...bpExtra(opt) } })}>Run to {at.file}:{at.line}</button>
            <label>Value changes<input className="input sm" placeholder="self.position" value={opt.watch} onChange={(e) => onOpt({ ...opt, watch: e.target.value.trim() })} /></label>
            <button type="button" className="btn sm" disabled={!/^(self\.)?[A-Za-z_]\w*$/.test(opt.watch)} onClick={() => debug({ breakpoint: { file: at.file, line: 1, watch: opt.watch, hit: Number(opt.hit) > 0 ? Number(opt.hit) : null } })}>Run until it changes</button>
          </div>
        </Pop>
        {dbg ? <span className="dv-at"><b>{dbg.symbol}</b> {dbg.date}{dbg.equity_change != null ? <b className={dbg.equity_change >= 0 ? "up" : "down"}> {pct(dbg.equity_change)}</b> : null}</span> : null}
      </div>
      {dbg ? (
        <div className="dv-dgrid">
          <div><h4>{dbg.breakpoint ? `Hit ${dbg.breakpoint.hit_count}` : `Bar ${dbg.bar_index}`}{dbg.breakpoint?.watch ? `: ${dbg.breakpoint.watch.name} went from ${JSON.stringify(dbg.breakpoint.watch.before)} to ${JSON.stringify(dbg.breakpoint.watch.after)}` : ""}</h4>
            {dbg.breakpoint?.exception ? <p className="bd-find error"><b>{dbg.breakpoint.exception}</b></p> : null}
            <KV rows={dbg.context} />
            {(dbg.breakpoint?.stack?.length ?? 0) > 1 ? <div className="dv-trace">{dbg.breakpoint!.stack!.map((f, i) => <button key={i} className="dv-item" onClick={() => goto(f.file, f.line)}>{f.function}<span>{f.file}:{f.line}</span></button>)}</div> : null}</div>
          <div><h4>{dbg.breakpoint ? "Locals and self" : "self"}</h4>
            {Object.entries({ ...dbg.state, ...(dbg.breakpoint?.locals ?? {}) }).filter(([, v]) => Array.isArray(v) && v.length > 0 && typeof v[0] === "object" && v[0] !== null && "entry_date" in v[0]).map(([k]) => <button key={k} className="btn sm ghost" onClick={() => onTrades()}>{k}: open in Trades</button>)}
            {Object.keys({ ...dbg.state, ...(dbg.breakpoint?.locals ?? {}) }).length ? <KV rows={{ ...dbg.state, ...(dbg.breakpoint?.locals ?? {}) }} /> : <p className="dv-empty">self has no values yet</p>}</div>
          <div><h4>Watch</h4>
            <form className="dv-dbar" onSubmit={(e) => { e.preventDefault(); if (!watchIn.trim()) return; const w = [...watches, watchIn.trim()]; setWatches(w); setWatchIn(""); try { localStorage.setItem("studio:watch", JSON.stringify(w)); } catch { /* private window */ } }}>
              <input className="input" aria-label="Watch expression" placeholder="rsi(close, 14)" value={watchIn} onChange={(e) => setWatchIn(e.target.value)} />
            </form>
            {watchRows.map((r, i) => <div key={r.expression} className="dv-watch"><code>{r.expression}</code><b className={r.error && !(r.expression in (dbg.breakpoint?.locals ?? {})) ? "error" : undefined} title={r.error ?? r.history.map((h) => `${h.date}  ${h.value}`).join("\n")}>{r.error ? String((dbg.breakpoint?.locals ?? {})[r.expression] ?? r.error) : (typeof r.value === "number" ? +r.value.toFixed(4) : String(r.value))}</b>
              <button className="icon-btn" aria-label="Remove watch" onClick={() => { const w = watches.filter((_, k) => k !== i); setWatches(w); try { localStorage.setItem("studio:watch", JSON.stringify(w)); } catch { /* private window */ } }}><X size={12} /></button></div>)}</div>
          {dbg.events?.length ? <div><h4>This bar, in order</h4><ol className="dv-events">{dbg.events.map((e, i) => <li key={i}><b>{e.state}</b> {e.side}{e.quantity === null ? "" : ` ${show(e.quantity)}`} {e.symbol}{e.price === null ? "" : ` at ${show(e.price)}`}{[e.note, e.tag].filter(Boolean).map((x) => <i key={x}>{x}</i>)}</li>)}</ol></div> : null}
          <div><h4>Orders</h4>{dbg.orders.length ? <DataTable rows={dbg.orders} /> : <p className="dv-empty">None this bar</p>}
            <h4>Fills</h4>{dbg.fills.length ? <DataTable rows={dbg.fills} /> : <p className="dv-empty">None this bar</p>}</div>
        </div>
      ) : <Empty text="Not paused" action="Stop at the last trade" onAction={() => debug({})} />}
    </div>
  );
}
