"use client";

import { useEffect, useState } from "react";
import { Check, X } from "@/kit/icons";
import answers from "./answers.json";

export const CHECKS = ["More than luck", "Better than random picks", "Not a copy", "Left after costs", "Good in both halves", "More than five shares"];
const TYPE = 32, EACH = 170;

/** The Test page in small: an idea is typed, meets six checks, and gets its answer. */
export function Tester({ go }: { go: boolean }) {
  const [at, setAt] = useState(0), [ms, setMs] = useState(0), idea = answers.ideas[at]!, typed = idea.said.length * TYPE, end = typed + 400 + CHECKS.length * EACH + 250, [verdict, detail] = idea.sentence.split(": ");
  useEffect(() => {
    if (!go) return;
    const began = matchMedia("(prefers-reduced-motion: reduce)").matches ? -1e6 : performance.now(), tick = setInterval(() => { const t = performance.now() - began; setMs(t); if (t > end) clearInterval(tick); }, 33);
    return () => clearInterval(tick);
  }, [go, at, end]);
  return (
    <div className="hm-tester">
      <div className="ask"><span>{idea.said.slice(0, Math.floor(ms / TYPE))}</span>{ms < typed ? <i /> : null}</div>
      <ul>{CHECKS.map((c, i) => { const r = idea.checks[i]!, on = ms > typed + 400 + i * EACH; return <li key={c} data-on={on || undefined} data-ok={r.passed || undefined}><em>{on ? r.passed ? <Check size={13} aria-label="Passed" /> : <X size={13} aria-label="Failed" /> : null}</em>{c}<span>{i === 2 ? r.value.split(" ")[0] + " alike" : r.value.split(" without")[0]}</span></li>; })}</ul>
      <div className="said" data-on={ms > end || undefined} aria-live="polite">{ms > end ? <><b>{verdict}</b><span>{detail?.split(",")[0]}</span></> : null}</div>
      <div className="more" role="group" aria-label="Ideas">{answers.ideas.map((x, i) => <button key={x.said} type="button" aria-pressed={i === at} onClick={() => { setMs(0); setAt(i); }}>{x.said}</button>)}</div>
    </div>
  );
}
