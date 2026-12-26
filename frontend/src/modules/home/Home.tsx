"use client";

import Image from "next/image";
import Link from "next/link";
import localFont from "next/font/local";
import { MODULES } from "@/workspace/modules";
import answers from "./answers.json";
import { Flow } from "./Flow";
import dawn from "./img/dawn.webp";
import night from "./img/night.webp";
import { Nav } from "./Nav";
import { Pieces } from "./Pieces";
import { Screens } from "./Screens";
import { Tunnel } from "./Tunnel";
import "./home.css";

const serif = localFont({ src: "./font/newsreader.woff2", weight: "400", variable: "--font-serif", display: "swap" });

export function Home() {
  return (
    <div className={`hm ${serif.variable}`}>
      <Nav />
      <main>
        <section className="hm-hero">
          <Image src={night} alt="The Nile and its delta at night, from the space station" priority sizes="(max-width: 900px) 260vw, 100vw" quality={90} placeholder="blur" className="hm-sky" />
          <h1>Is it real, or just luck?</h1>
          <Link href="/factors/test" className="hm-btn">Test an idea</Link>
        </section>
        <section className="hm-app"><Screens /></section>
        <section className="hm-part"><Tunnel /></section>
        <section className="hm-part right"><h2>Data in.<br /><span>Answers out.</span></h2><Flow /></section>
        <section className="hm-part"><h2>Made for the hard questions.</h2><Pieces /></section>
        <section className="hm-end">
          <Image src={dawn} alt="The sun rising over the edge of the Earth" fill sizes="(max-width: 900px) 260vw, 100vw" quality={90} placeholder="blur" className="hm-sun" />
          <h2>Bring your best idea.</h2>
          <Link href="/factors/test" className="hm-btn">Test an idea</Link>
        </section>
      </main>
      <footer className="hm-foot">
        <div>{MODULES.map((m) => <nav key={m.id} aria-label={m.label}><Link href={m.href}>{m.label}</Link>{m.pages?.filter((p) => p.href !== m.href).map((p) => <Link key={p.href} href={p.href}>{p.label}</Link>)}</nav>)}</div>
        <p>Photographs by NASA. Examples use US shares that still trade, to {new Date(answers.to).toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" })}. A research tool, not investment advice.</p>
      </footer>
    </div>
  );
}
