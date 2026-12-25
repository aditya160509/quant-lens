"use client";

import { useState } from "react";
import { DASHES, INKS, WIDTHS, typedIn, type Drawn, type LineLook, type Look } from "@/charts/look";
import { Eye, EyeOff, RotateCcw } from "@/kit/icons";
import "./look-panel.css";

/** How this chart is drawn: each line's colour, stroke and whether it shows, then the value axis. */
export function LookPanel({ lines, format, look = {}, log, onLook, onLog, onReset }: { lines: Drawn[]; format: (v: number) => string; look?: Look; log?: boolean; onLook: (l: Look) => void; onLog: (on: boolean) => void; onReset: () => void }) {
  const [open, setOpen] = useState<string | null>(lines.length === 1 ? lines[0].key : null), unit = typedIn(format), shown = lines.filter((l) => !look.lines?.[l.key]?.off).length;
  const line = (key: string, patch: LineLook) => { const next = Object.fromEntries(Object.entries({ ...look.lines?.[key], ...patch }).filter(([, v]) => v !== undefined && v !== false)), rest = { ...look.lines, [key]: next }; if (!Object.keys(next).length) delete rest[key]; const { lines: _, ...axis } = look; void _; onLook(Object.keys(rest).length ? { ...axis, lines: rest } : axis); };
  const end = (key: "lo" | "hi" | "at", text: string) => { const v = text.trim() === "" ? undefined : Number(text.replace(/[,$%\s]/g, "")), { [key]: _, ...rest } = look; void _; if (v === undefined) onLook(rest); else if (Number.isFinite(v)) onLook({ ...rest, [key]: unit.value(v) }); };
  const field = (key: "lo" | "hi" | "at", label: string) => <label className="lk-end"><span>{label}</span><input className="input sm" inputMode="decimal" key={`${key}${look[key] ?? ""}`} defaultValue={look[key] === undefined ? "" : unit.show(look[key]!)} placeholder={key === "at" ? "None" : "Auto"} onBlur={(e) => end(key, e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") end(key, e.currentTarget.value); }} />{unit.unit ? <i>{unit.unit}</i> : null}</label>;
  return (
    <div className="lk">
      <ul>{lines.map((l) => {
        const own = look.lines?.[l.key] ?? {}, color = own.color ?? l.color, dash = own.dash ?? (l.dash ? "dash" : "solid"), width = own.width ?? l.width, on = open === l.key;
        return <li key={l.key} data-off={own.off || undefined}>
          <div className="lk-row"><button type="button" aria-expanded={on} onClick={() => setOpen(on ? null : l.key)}><svg width={22} height={10} aria-hidden><line x1={2} x2={20} y1={5} y2={5} stroke={color} strokeWidth={Math.max(1.5, width)} strokeDasharray={DASHES[dash]} strokeLinecap="round" /></svg><span>{l.label}</span></button>
            {lines.length > 1 ? <button type="button" className="icon-btn" aria-pressed={!own.off} aria-label={`${own.off ? "Show" : "Hide"} ${l.label}`} title={own.off ? "Show" : "Hide"} disabled={!own.off && shown === 1} onClick={() => line(l.key, { off: !own.off })}>{own.off ? <EyeOff size={14} /> : <Eye size={14} />}</button> : null}</div>
          {on ? <div className="lk-set">
            <div className="lk-inks" role="radiogroup" aria-label={`Colour of ${l.label}`}>{INKS.map((c) => <button key={c} type="button" role="radio" aria-checked={color === c} aria-label={c.slice(6, -1)} style={{ background: c }} onClick={() => line(l.key, { color: c })} />)}<label data-on={own.color?.startsWith("#") || undefined} style={own.color?.startsWith("#") ? { background: own.color } : undefined} title="Any colour"><input type="color" aria-label="Any colour" value={own.color?.startsWith("#") ? own.color : "#4c8dff"} onChange={(e) => line(l.key, { color: e.target.value })} /></label></div>
            <div className="lk-two"><select className="input sm" aria-label="Stroke" value={dash} onChange={(e) => line(l.key, { dash: e.target.value as LineLook["dash"] })}><option value="solid">Solid</option><option value="dash">Dashed</option><option value="dot">Dotted</option></select>
              <select className="input sm" aria-label="Weight" value={WIDTHS.reduce((a, [w]) => (Math.abs(w - width) < Math.abs(a - width) ? w : a), WIDTHS[0][0])} onChange={(e) => line(l.key, { width: Number(e.target.value) })}>{WIDTHS.map(([w, t]) => <option key={w} value={w}>{t}</option>)}</select></div>
          </div> : null}</li>;
      })}</ul>
      <div className="lk-axis">{field("lo", "Lowest")}{field("hi", "Highest")}{field("at", "Line at")}</div>
      <label className="lk-log">Log scale<input type="checkbox" className="switch" checked={log ?? false} onChange={(e) => onLog(e.target.checked)} /></label>
      <button type="button" className="btn sm ghost" disabled={!look.lines && look.lo === undefined && look.hi === undefined && look.at === undefined && log === undefined} onClick={onReset}><RotateCcw size={12} />Reset</button>
    </div>
  );
}
