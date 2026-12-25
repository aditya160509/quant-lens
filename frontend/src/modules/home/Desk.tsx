"use client";

import Image, { type StaticImageData } from "next/image";
import { useRef, useState, type KeyboardEvent } from "react";

export type Screen = { id: string; label: string; says: string; shot: StaticImageData };

/** The app itself, a screen for each question. */
export function Desk({ screens }: { screens: Screen[] }) {
  const [at, setAt] = useState(0), tabs = useRef<HTMLDivElement>(null);
  const key = (e: KeyboardEvent) => {
    const to = e.key === "ArrowRight" ? at + 1 : e.key === "ArrowLeft" ? at - 1 : null;
    if (to === null) return;
    e.preventDefault(); const next = (to + screens.length) % screens.length; setAt(next); tabs.current?.querySelectorAll<HTMLElement>("button")[next]?.focus();
  };
  return (
    <div className="hm-desk">
      <div className="hm-frame">{screens.map((s, i) => <Image key={s.id} src={s.shot} alt={`${s.label} in ATLAS: ${s.says}`} sizes="(max-width: 1360px) 96vw, 1320px" quality={90} priority={i === 0} data-on={i === at || undefined} aria-hidden={i !== at} />)}</div>
      <div className="hm-tabs" role="tablist" aria-label="Screens" ref={tabs} onKeyDown={key}>{screens.map((s, i) => <button key={s.id} type="button" role="tab" aria-selected={i === at} tabIndex={i === at ? 0 : -1} onClick={() => setAt(i)}><b>{s.label}</b><span>{s.says}</span></button>)}</div>
    </div>
  );
}
