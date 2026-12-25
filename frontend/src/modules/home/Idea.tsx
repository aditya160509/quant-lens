"use client";

import { useEffect, useRef, useState } from "react";
import { Check, X } from "@/kit/icons";
import { Line, type Point } from "./Line";

export type Tested = { key: string; said: string; formula: string; sentence: string; checks: { check: string; value: string; line: string; passed: boolean }[]; line: { date: string; net: number }[] };
const TYPE = 24, WAIT = 300, EACH = 150; // milliseconds a letter, before the checks, and for each of them

/** The Test page in small: an idea becomes a rule, the rule meets six checks, and the answer is said. */
export function Idea({ ideas }: { ideas: Tested[] }) {
  const [at, setAt] = useState(0), [ms, setMs] = useState(-1), box = useRef<HTMLDivElement>(null), idea = ideas[at]!, points: Point[] = idea.line.map((p) => ({ date: p.date, value: p.net }));
  const typed = idea.formula.length * TYPE, end = typed + WAIT + idea.checks.length * EACH + 200, done = ms >= end;
  useEffect(() => {
    const el = box.current;
    if (!el || ms !== -1) return;
    const seen = new IntersectionObserver(([e]) => { if (e?.isIntersecting) setMs(0); }, { threshold: 0.35 });
    seen.observe(el);
    return () => seen.disconnect();
  }, [ms]);
  useEffect(() => {
    if (ms !== 0) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) { const now = setTimeout(() => setMs(end), 0); return () => clearTimeout(now); }
    const began = performance.now(), tick = setInterval(() => { const t = performance.now() - began; setMs(Math.max(1, t)); if (t >= end) clearInterval(tick); }, 40);
    timer.current = tick;
  }, [ms, end]);
  const timer = useRef<ReturnType<typeof setInterval>>(undefined);
  useEffect(() => () => clearInterval(timer.current), []);
  const pick = (i: number) => { clearInterval(timer.current); setAt(i); setMs(0); };
  return (
    <div className="hm-window" data-slab ref={box}>
      <div className="hm-ideas" role="group" aria-label="Ideas to test">{ideas.map((x, i) => <button key={x.key} type="button" aria-pressed={i === at} onClick={() => pick(i)}>{x.said}</button>)}</div>
      <div className="hm-test">
        <div className="hm-rule"><code>{idea.formula.slice(0, Math.floor(Math.max(ms, 0) / TYPE))}{done ? null : <i />}</code></div>
        <p className="hm-said" data-on={done || undefined} aria-live="polite">{done ? idea.sentence : ""}</p>
        <div className="hm-both">
          <ol className="hm-checks">{idea.checks.map((c, i) => { const on = ms > typed + WAIT + i * EACH; return <li key={c.check} data-on={on || undefined} data-ok={c.passed || undefined}><span className="mark">{c.passed ? <Check size={14} aria-label="Passed" /> : <X size={14} aria-label="Failed" />}</span><span>{c.check}</span><b>{c.value}</b></li>; })}</ol>
          <div className="hm-grown" data-on={done || undefined}><Line key={idea.key} points={points} label={`${idea.said}, after costs`} after=", after costs" /></div>
        </div>
      </div>
    </div>
  );
}
