"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Plus } from "@/kit/icons";
import { useHome } from "./api";
import { SweepNotice } from "./views/sweep/Notice";

/** The strategies worked on last, one click from every Studio page. */
export function StrategyNav() {
  const list = useHome().data?.strategies ?? [], path = usePathname() ?? "";
  if (!list.length) return <SweepNotice />;
  return (
    <section className="nav-sec"><SweepNotice />
      <h2>Strategies<Link href="/studio/build" className="btn icon ghost" aria-label="New strategy" title="New strategy"><Plus size={13} /></Link></h2>
      {list.slice(0, 8).map((s) => (
        <Link key={s.id} href={`/studio/build/${s.id}`} className="nav-item" aria-current={path === `/studio/build/${s.id}` ? "page" : undefined} title={s.name}><span className="label">{s.name}</span></Link>
      ))}
      {list.length > 8 ? <Link href="/studio" className="nav-item"><span className="label nav-more">All {list.length}</span></Link> : null}
    </section>
  );
}
