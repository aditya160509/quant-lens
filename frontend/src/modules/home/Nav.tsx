"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { MODULES } from "@/workspace/modules";
import { Mark } from "@/workspace/Mark";
import { ModuleSwitcher } from "@/workspace/ModuleSwitcher";
import "@/workspace/workspace.css";

/** Takes the colour of the part of the page it is over. */
export function Nav() {
  const [light, setLight] = useState(false);
  useEffect(() => {
    const sheet = document.querySelector(".hm-day");
    if (!sheet) return;
    const seen = new IntersectionObserver(([e]) => setLight(Boolean(e?.isIntersecting)), { rootMargin: "-72px 0px -100% 0px" });
    seen.observe(sheet);
    return () => seen.disconnect();
  }, []);
  return (
    <header className="hm-nav" data-light={light || undefined}>
      <Link href="/" className="hm-logo"><Mark />ATLAS</Link>
      <nav aria-label="Labs">{MODULES.map((m) => <Link key={m.id} href={m.href}>{m.label}</Link>)}</nav>
      <span className={`hm-menu ws-tokens${light ? " is-light" : ""}`}><ModuleSwitcher current={undefined} label="Labs" themeClass={light ? " is-light" : ""} /></span>
      <Link href="/factors/test" className="hm-btn sm">Test an idea</Link>
    </header>
  );
}
