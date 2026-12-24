"use client";

import { Search, Star } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { studio } from "../api";

export type IndicatorInfo = { name: string; title: string; overlay: boolean; inputs: Record<string, [number, number, number, number]>; outputs: string[] };
const FAV_KEY = "studio:indicators:fav";
const readFav = (): string[] => { try { return JSON.parse(localStorage.getItem(FAV_KEY) ?? "[]"); } catch { return []; } };

/** `self.<var> = self.use(ta.Name, input=default, ...)` at the end of Strategy.init (made when missing), plus `from studio import ta`. Null without a Strategy class. */
export function insertUse(code: string, ind: Pick<IndicatorInfo, "name" | "inputs">): string | null {
  const lines = code.split("\n");
  const cls = lines.findIndex((l) => /^class\s+Strategy\b.*:\s*$/.test(l));
  if (cls < 0) return null;
  const base = ind.name.replace(/([a-z])([A-Z])/g, "$1_$2").toLowerCase();
  let name = base;
  for (let i = 2; new RegExp(`self\\.${name}\\b`).test(code); i++) name = `${base}_${i}`;
  const args = Object.entries(ind.inputs).map(([k, v]) => `, ${k}=${v[0]}`).join("");
  const end = (from: number, indent: number) => { let last = from; for (let i = from + 1; i < lines.length; i++) { const l = lines[i]!; if (!l.trim()) continue; if (l.length - l.trimStart().length <= indent) break; last = i; } return last; };
  const body = lines.slice(cls + 1).find((l) => l.trim()), step = body ? body.length - body.trimStart().length : 4;
  const init = lines.findIndex((l, i) => i > cls && i <= end(cls, 0) && /^\s+def\s+init\s*\(\s*self\b/.test(l));
  const use = `self.${name} = self.use(ta.${ind.name}${args})`;
  if (init >= 0) {
    const pad = lines[init]!.length - lines[init]!.trimStart().length + step;
    lines.splice(end(init, pad - step) + 1, 0, `${" ".repeat(pad)}${use}`);
  } else lines.splice(cls + 1, 0, `${" ".repeat(step)}def init(self, ctx):`, `${" ".repeat(2 * step)}${use}`, "");
  const out = lines.join("\n");
  return /^\s*(from\s+studio\s+import\s+.*\bta\b|import\s+studio\.ta)/m.test(out) ? out : `from studio import ta\n${/^(import|from)\s/.test(out) ? "" : "\n"}${out}`;
}

/** Every indicator the code can use, favourites first; picking one writes its `self.use` line. Arrows move, Enter adds. */
export function IndicatorPicker({ onPick, onClose }: { onPick: (ind: IndicatorInfo) => void; onClose: () => void }) {
  const { data, error } = useQuery({ queryKey: ["studio", "indicators"], queryFn: () => studio<{ indicators: IndicatorInfo[] }>("GET", "/indicators"), staleTime: Infinity });
  const [q, setQ] = useState(""), [at, setAt] = useState(0), [fav, setFav] = useState(readFav);
  const box = useRef<HTMLDialogElement>(null);
  useEffect(() => { box.current?.showModal(); }, []);
  const toggle = (n: string) => setFav((f) => { const next = f.includes(n) ? f.filter((x) => x !== n) : [...f, n]; try { localStorage.setItem(FAV_KEY, JSON.stringify(next)); } catch { /* blocked */ } return next; });
  const groups = useMemo(() => {
    const hit = (data?.indicators ?? []).filter((i) => !q || `${i.name} ${i.title}`.toLowerCase().includes(q.toLowerCase())), rest = hit.filter((i) => !fav.includes(i.name));
    return ([["Favourites", hit.filter((i) => fav.includes(i.name))], ["On price", rest.filter((i) => i.overlay)], ["In its own pane", rest.filter((i) => !i.overlay)]] as const).filter(([, l]) => l.length);
  }, [data, q, fav]);
  const flat = groups.flatMap(([, l]) => l), on = flat[Math.min(at, flat.length - 1)];
  useEffect(() => { box.current?.querySelector("[aria-selected=true]")?.scrollIntoView({ block: "nearest" }); }, [on]);
  return (
    <dialog ref={box} className="ch-ind" aria-label="Indicators" onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <label className="ch-ind-q"><Search size={16} aria-hidden /><input autoFocus placeholder="Search indicators" aria-label="Search indicators" value={q} onChange={(e) => { setQ(e.target.value); setAt(0); }}
        onKeyDown={(e) => {
          if (e.key === "Enter" && on) { e.preventDefault(); onPick(on); }
          if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); setAt((x) => Math.max(0, Math.min(flat.length - 1, x + (e.key === "ArrowDown" ? 1 : -1)))); }
        }} /></label>
      <div className="ch-ind-list" role="listbox" aria-label="Indicators">
        {error ? <p className="dv-empty">{(error as Error).message}</p> : data && !flat.length ? <p className="dv-empty">Nothing matches</p> : null}
        {groups.map(([label, list]) => <section key={label} role="group" aria-label={label}><h3>{label}</h3>
          {list.map((i) => (
            <div key={i.name} role="option" aria-selected={i === on} title={`Adds self.use(ta.${i.name}) to Strategy.init`} onMouseMove={() => setAt(flat.indexOf(i))} onClick={() => onPick(i)}>
              <b>{i.title}</b><code>{i.name}{Object.keys(i.inputs).length ? `(${Object.values(i.inputs).map((v) => v[0]).join(", ")})` : ""}</code>
              <button type="button" className="icon-btn" title={fav.includes(i.name) ? "Remove from favourites" : "Add to favourites"} aria-label={`Favourite ${i.title}`} aria-pressed={fav.includes(i.name)} onClick={(e) => { e.stopPropagation(); toggle(i.name); }}><Star size={14} /></button>
            </div>))}
        </section>)}
      </div>
    </dialog>
  );
}
