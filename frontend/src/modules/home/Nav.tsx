import Link from "next/link";
import { MODULES } from "@/workspace/modules";
import { Mark } from "@/workspace/Mark";
import { ModuleSwitcher } from "@/workspace/ModuleSwitcher";
import "@/workspace/workspace.css";

export function Nav() {
  return (
    <header className="hm-nav">
      <Link href="/" className="hm-logo"><Mark />ATLAS</Link>
      <nav aria-label="Labs">{MODULES.map((m) => <Link key={m.id} href={m.href}>{m.label}</Link>)}</nav>
      <span className="hm-menu ws-tokens"><ModuleSwitcher current={undefined} label="Labs" themeClass="" /></span>
      <Link href="/factors/test" className="hm-btn sm">Test an idea</Link>
    </header>
  );
}
