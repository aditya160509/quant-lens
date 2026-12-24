"use client";

import { Play, Square } from "lucide-react";
import type { ReactNode } from "react";
import { Pop } from "../chart/Pop";
import type { RunConfigs } from "./RunConfigs";

/** Run, and what else can run: the levels, the saved configurations, and what the page adds. */
export function RunButton({ rc, canRun, starting, running, symbol, onRun, onCancel, onPreview, onConfigs, children }: {
  rc: RunConfigs; canRun: boolean; starting: boolean; running: boolean; symbol: string; onRun: (level: "quick" | "full") => void; onCancel: () => void; onPreview: () => void; onConfigs: () => void; children?: ReactNode;
}) {
  const off = !canRun || starting || running;
  return (
    <span className="dv-run-split">
      {running ? <button type="button" className="btn dv-execute" title="Cancel the run (Esc)" onClick={onCancel}><Square size={12} fill="currentColor" />Cancel</button>
        : <button type="button" className="btn dv-execute" disabled={off} title={canRun ? "Quick run (⌘↵)" : "Add rules or code to run"} onClick={() => onRun("quick")}><Play size={14} />{starting ? "Running…" : "Run"}</button>}
      <Pop label="Run options" end>
        <button type="button" role="menuitem" disabled={off} onClick={() => onRun("quick")}>Quick run<kbd>⌘↵</kbd></button>
        <button type="button" role="menuitem" disabled={off} onClick={() => onRun("full")}>Full run<kbd>⇧⌘↵</kbd></button>
        <button type="button" role="menuitem" onClick={onPreview}>Preview on {symbol}</button>
        {children}
        <hr />
        {rc.list.map((c) => <button key={c.name} type="button" role="menuitemradio" aria-checked={c.name === rc.cur.name} onClick={() => rc.select(c.name)}>{c.name}</button>)}
        <button type="button" role="menuitem" onClick={onConfigs}>Edit configurations…</button>
      </Pop>
    </span>
  );
}
