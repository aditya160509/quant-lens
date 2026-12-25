"use client";

import Image from "next/image";
import Link from "next/link";
import localFont from "next/font/local";
import { MODULES } from "@/workspace/modules";
import answers from "./answers.json";
import { Lean, Risk, Shocks, Ways } from "./Cells";
import { Desk } from "./Desk";
import dawn from "./img/dawn.webp";
import night from "./img/night.webp";
import storm from "./img/storm.webp";
import { Nav } from "./Nav";
import { CHECKS } from "./Tester";
import "./home.css";

const serif = localFont({ src: "./font/newsreader.woff2", weight: "400", variable: "--font-serif", display: "swap" });
const nvidia = answers.holdings.find((h) => h.name === "NVDA")!;

export function Home() {
  return (
    <div className={`hm ${serif.variable}`}>
      <Nav />
      <main>
        <section className="hm-hero">
          <Image src={night} alt="The Nile and its delta at night, from the space station" priority sizes="(max-width: 900px) 260vw, 100vw" quality={90} placeholder="blur" className="hm-sky" />
          <h1>Is it real, or just luck?</h1>
          <p>ATLAS tests your trading idea before your money does.</p>
          <Link href="/factors/test" className="hm-btn">Test an idea</Link>
        </section>
        <section className="hm-app"><Desk /></section>

        <section className="hm-storm">
          <Image src={storm} alt="The eye of a typhoon, from the space station" fill sizes="(max-width: 900px) 260vw, 100vw" quality={90} placeholder="blur" />
          <h2>We put every idea<br />through a storm.</h2>
          <ul>{CHECKS.map((c) => <li key={c}>{c}</li>)}</ul>
        </section>

        <section className="hm-part">
          <h2>Know what you own.<br /><span>And what it could do to you.</span></h2>
          <div className="hm-cells wide">
            <article><Risk /><p><b>Risk.</b> NVIDIA is {(nvidia.weight * 100).toFixed(0)}% of this money and {(nvidia.risk * 100).toFixed(0)}% of its risk.</p></article>
            <article><Lean /><p><b>Exposure.</b> Which way you lean, next to the market.</p></article>
          </div>
        </section>
        <section className="hm-part">
          <h2>Write it your way.<br /><span>Then see how it took every shock.</span></h2>
          <div className="hm-cells">
            <article><Ways /><p><b>Studio.</b> English, blocks, a formula or Python. The same strategy.</p></article>
            <article><Shocks /><p><b>Backtest.</b> That strategy in blue, SPY in grey.</p></article>
          </div>
        </section>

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
