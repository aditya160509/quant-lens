"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ChevronDown } from "@/kit/icons";
import { MODULES } from "@/workspace/modules";
import { Mark } from "@/workspace/Mark";

const MENUS = [{ name: "Find", labs: ["screener", "factors", "research"] }, { name: "Build", labs: ["studio", "ml"] }, { name: "Own", labs: ["portfolio", "volatility"] }];

/** Clear over the opening, glass once the page moves. A menu shows its labs with every page in them. */
export function Nav() {
  const [open, setOpen] = useState<number | null>(null), [moved, setMoved] = useState(false), late = useRef<ReturnType<typeof setTimeout>>(undefined), bar = useRef<HTMLElement>(null);
  useEffect(() => {
    const scroll = () => setMoved(scrollY > 24);
    scroll(); addEventListener("scroll", scroll, { passive: true });
    return () => { removeEventListener("scroll", scroll); clearTimeout(late.current); };
  }, []);
  const soon = (to: number | null, wait: number) => { clearTimeout(late.current); late.current = setTimeout(() => setOpen(to), wait); };
  return (
    <header className="hm-nav" ref={bar} data-moved={moved || undefined} data-open={open !== null || undefined} onPointerLeave={() => soon(null, 160)}
      onKeyDown={(e) => { if (e.key === "Escape" && open !== null) { const was = open; setOpen(null); bar.current?.querySelectorAll<HTMLElement>("[data-menu]")[was]?.focus(); } }} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOpen(null); }}>
      <div className="bar">
        <Link href="/" className="hm-logo"><Mark />ATLAS</Link>
        <nav aria-label="Labs">{MENUS.map((m, i) => <button key={m.name} type="button" data-menu aria-expanded={open === i} aria-controls="hm-panel" onPointerEnter={(e) => { if (e.pointerType === "mouse") soon(i, open === null ? 60 : 0); }} onClick={() => { clearTimeout(late.current); setOpen(open === i ? null : i); }}>{m.name}<ChevronDown size={13} aria-hidden /></button>)}</nav>
        <span className="side"><Link href="/portfolio" className="quiet">Open ATLAS</Link><Link href="/factors/test" className="hm-btn sm">Test an idea</Link></span>
      </div>
      <div className="panel" id="hm-panel" inert={open === null} onPointerEnter={() => clearTimeout(late.current)}>
        {MENUS.map((m, i) => <div key={m.name} className="set" data-on={open === i || undefined} inert={open !== i}>{m.labs.map((id) => { const lab = MODULES.find((x) => x.id === id)!, Icon = lab.icon; return (
          <div key={id}><Link href={lab.href} className="lab"><Icon size={18} aria-hidden /><b>{lab.label}</b><span>{lab.blurb}</span></Link><ul>{lab.pages?.filter((p) => p.href !== lab.href).map((p) => <li key={p.href}><Link href={p.href}>{p.label}</Link></li>)}</ul></div>); })}</div>)}
      </div>
    </header>
  );
}
