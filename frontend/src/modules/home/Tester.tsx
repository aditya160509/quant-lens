"use client";

import { useEffect, useRef, useState } from "react";
import { ArrowUp, BarChart3, Check, ChevronDown, Code2, Maximize2, Sparkles, X } from "@/kit/icons";
import answers from "./answers.json";
import { useGlass } from "./glass";

const CHECKS = ["More than luck", "Better than random picks", "Not a copy", "Left after costs", "Good in both halves", "More than five shares"], SENT = 900, EACH = 430, TYPE = 62;

/** An idea is typed, sent, and meets the six checks of the Test page, on the labs' own numbers. */
export function Tester({ go }: { go: boolean }) {
  const pane = useRef<HTMLDivElement>(null);
  useGlass(pane);
  const [at, setAt] = useState(0), [ms, setMs] = useState(0), idea = answers.ideas[at]!, typed = idea.said.length * TYPE, sent = typed + SENT, end = sent + CHECKS.length * EACH + 300, [verdict, detail] = idea.sentence.split(": ");
  useEffect(() => {
    if (!go) return;
    const began = matchMedia("(prefers-reduced-motion: reduce)").matches ? -1e6 : performance.now() + 700, tick = setInterval(() => { const t = Math.max(0, performance.now() - began); setMs(t); if (t > end) clearInterval(tick); }, 33);
    return () => clearInterval(tick);
  }, [go, at, end]);
  const next = () => { setMs(0); setAt((at + 1) % answers.ideas.length); };
  return (
    <div className="hm-tester" ref={pane} data-sent={ms > sent || undefined}>
      <div className="tabs"><span data-on><Sparkles size={15} />Idea</span><span><Code2 size={15} />Formula</span><span className="end"><Maximize2 size={14} /><X size={14} /></span></div>
      <div className="paper">
        <p>{idea.said.slice(0, Math.floor(ms / TYPE))}{ms < sent ? <i /> : null}</p>
        <ul>{CHECKS.map((c, i) => { const r = idea.checks[i]!, on = ms > sent + (i + 1) * EACH, now = !on && ms > sent + i * EACH; return <li key={c} data-on={on || undefined} data-now={now || undefined} data-ok={r.passed || undefined}><em>{on ? r.passed ? <Check size={11} aria-label="Passed" /> : <X size={11} aria-label="Failed" /> : null}</em>{c}</li>; })}</ul>
        <div className="said" aria-live="polite">{ms > end ? <><b>{verdict}.</b> <span>{detail?.split(",")[0]}</span></> : null}</div>
        <div className="foot"><span><BarChart3 size={14} />US shares<ChevronDown size={12} /></span><span>Monthly<ChevronDown size={12} /></span><button type="button" onClick={next} data-ready={(ms > typed && ms < sent) || ms > end || undefined} aria-label="Test another idea"><ArrowUp size={15} /></button></div>
      </div>
    </div>
  );
}
