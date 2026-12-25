"use client";

import Image from "next/image";
import Link from "next/link";
import { MODULES } from "@/workspace/modules";
import answers from "./answers.json";
import luck from "./luck.json";
import { Desk } from "./Desk";
import { Glass } from "./Glass";
import { Idea } from "./Idea";
import dawn from "./img/dawn.webp";
import day from "./img/day.webp";
import night from "./img/night.webp";
import { Luck } from "./Luck";
import { Nav } from "./Nav";
import { Papers } from "./Papers";
import { LABS, SCREENS } from "./screens";
import "./home.css";

export function Home() {
  return (
    <div className="hm">
      <Nav />
      <main>
        <section className="hm-hero">
          <Image src={night} alt="The Nile and its delta at night from the space station, a line of light through the dark" priority sizes="100vw" quality={90} placeholder="blur" className="hm-sky" />
          <h1>Is it real, or just luck?</h1>
          <p>ATLAS tests a trading idea against everything that could fool you.</p>
          <Link href="/factors/test" className="hm-btn">Test an idea</Link>
        </section>

        <section className="hm-app"><Desk screens={SCREENS} /></section>

        <Glass picture="/sky.webp">
          <h2>Write an idea.<br />Get a straight answer.</h2>
          <Idea ideas={answers.ideas} />
          <p className="hm-note">On US shares that still trade, to {new Date(answers.to).toLocaleDateString("en-US", { month: "long", year: "numeric", timeZone: "UTC" })}. Companies that failed are missing, so a real record would differ.</p>
        </Glass>

        <section className="hm-luck">
          <div><h2>{luck.of} strategies.<br />One looks brilliant.</h2><p>Every one of them is made up. Each buys {luck.picked} shares and sells {luck.picked}, drawn from a hat every month since {luck.from}. The best still made {(luck.yearly * 100).toFixed(1)}% a year.</p></div>
          <Luck years={luck.years} />
        </section>

        <div className="hm-day">
          <Image src={day} alt="Sunlight on the sea between clouds, from orbit" sizes="100vw" quality={90} placeholder="blur" className="hm-dawnlight" />
          <section id="papers" className="hm-proof">
            <h2>Eight famous factors.<br />All eight earned less once published.</h2>
            <Papers papers={answers.papers} />
          </section>
          <section>
            <h2>Six labs, one set of numbers.</h2>
            <div className="hm-labs">{LABS.map((l) => { const m = MODULES.find((x) => x.id === l.id)!; return <Link key={l.id} href={m.href}>{l.shot ? <Image src={l.shot} alt="" sizes="(max-width: 960px) 92vw, 660px" quality={90} /> : null}<span><b>{m.label}</b>{l.says}</span></Link>; })}</div>
          </section>
        </div>

        <section className="hm-end">
          <Image src={dawn} alt="The sun rising over the edge of the Earth" fill sizes="100vw" quality={90} placeholder="blur" className="hm-sun" />
          <h2>Bring your best idea.</h2>
          <Link href="/factors/test" className="hm-btn">Test an idea</Link>
        </section>
      </main>
      <footer className="hm-foot">
        <div className="cols">{MODULES.map((m) => <nav key={m.id} aria-label={m.label}><Link href={m.href}>{m.label}</Link>{m.pages?.filter((p) => p.href !== m.href).map((p) => <Link key={p.href} href={p.href}>{p.label}</Link>)}</nav>)}</div>
        <p>Photographs by NASA. Factor returns from Kenneth French, AQR and Global Factor Data. ATLAS is a research tool, not investment advice.</p>
      </footer>
    </div>
  );
}
