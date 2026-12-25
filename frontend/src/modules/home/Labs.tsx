"use client";

import Image from "next/image";
import Link from "next/link";
import { useState } from "react";
import { MODULES } from "@/workspace/modules";
import { PLACES } from "./screens";

/** Every lab by name; the one pointed at opens its picture. */
export function Labs() {
  const [at, setAt] = useState(0);
  return (
    <ul className="hm-labs">
      {MODULES.map((m, i) => { const place = PLACES[m.id]; return <li key={m.id} data-on={i === at || undefined}><Link href={m.href} onPointerEnter={() => setAt(i)} onFocus={() => setAt(i)}>{place ? <span className="pic"><Image src={place.shot} alt={place.alt} fill sizes="(max-width: 900px) 92vw, 48vw" quality={90} /></span> : null}<b>{m.label}</b><span className="says">{m.blurb}</span></Link></li>; })}
    </ul>
  );
}
