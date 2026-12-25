"use client";

import Image from "next/image";
import Link from "next/link";
import localFont from "next/font/local";
import { MODULES } from "@/workspace/modules";
import answers from "./answers.json";
import { Desk } from "./Desk";
import dawn from "./img/dawn.webp";
import eye from "./img/eye.webp";
import night from "./img/night.webp";
import { Labs } from "./Labs";
import { Lit } from "./Lit";
import { Nav } from "./Nav";
import { Scene } from "./Scene";
import { SCREENS } from "./screens";
import "./home.css";

const serif = localFont({ src: "./font/newsreader.woff2", weight: "400", variable: "--font-serif", display: "swap" });
const pc = (v: number) => `${(v * 100).toFixed(1)}%`;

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
        <Scene />
        <section className="hm-eye">
          <Image src={eye} alt="The Eye of the Sahara, rings of worn rock in Mauritania" fill sizes="(max-width: 900px) 260vw, 100vw" quality={90} placeholder="blur" />
          <Lit>{`Momentum made ${pc(answers.momentum.then)} a year. Then everyone read the paper. Now it makes ${pc(answers.momentum.since)}.`}</Lit>
        </section>
        <section className="hm-app"><h2>Everything on one desk.</h2><Desk screens={SCREENS} /></section>
        <section className="hm-index"><Labs /></section>
        <section className="hm-end">
          <Image src={dawn} alt="The sun rising over the edge of the Earth" fill sizes="(max-width: 900px) 260vw, 100vw" quality={90} placeholder="blur" className="hm-sun" />
          <h2>Bring your best idea.</h2>
          <Link href="/factors/test" className="hm-btn">Test an idea</Link>
        </section>
      </main>
      <footer className="hm-foot">
        <nav aria-label="All labs">{MODULES.map((m) => <Link key={m.id} href={m.href}>{m.label}</Link>)}</nav>
        <p>Photographs by NASA. The example uses US shares that still trade, to {new Date(answers.to).toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" })}. A research tool, not investment advice.</p>
      </footer>
    </div>
  );
}
