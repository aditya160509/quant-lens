"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { BrainCircuit, CandlestickChart, Database, FileText, FlaskConical, Layers, ListFilter, PieChart, Upload, Waves } from "@/kit/icons";
import { Mark } from "@/workspace/Mark";
import { layers } from "./layers";
import { stage } from "./stage";

const TILES = [["Prices", CandlestickChart], ["Factor data", FileText], ["Rates", Database], ["Your files", Upload], ["Screener", ListFilter, "/screener"], ["Factors", Layers, "/factors"], ["Research", FlaskConical, "/research"], ["Volatility", Waves, "/volatility"], ["ML", BrainCircuit, "/ml"], ["Studio", CandlestickChart, "/studio"], ["Your portfolio", PieChart, "/portfolio"]] as const;

/** What goes in, what works on it, and what comes out, as three sheets of glass. The list under it is the same thing for a keyboard or a screen reader. */
export function Flow() {
  const view = useRef<HTMLCanvasElement>(null), list = useRef<HTMLUListElement>(null), router = useRouter();
  useEffect(() => stage(view.current!, async (T, renderer) => {
    await document.fonts.ready; const [mark, ...icons] = [...list.current!.querySelectorAll("svg")];
    return layers(T, renderer, view.current!, TILES.map(([name], i) => ({ name, icon: icons[i]! })), mark!, getComputedStyle(view.current!).fontFamily, (lab) => router.push(TILES[4 + lab]![2]!));
  }, { sharp: 1.75 }), [router]);
  return (
    <div className="hm-flow">
      <canvas ref={view} aria-hidden />
      <ul ref={list}><li><Mark /></li>{TILES.map(([name, Icon, to]) => <li key={name}><Icon />{to ? <Link href={to}>{name}</Link> : name}</li>)}</ul>
    </div>
  );
}
