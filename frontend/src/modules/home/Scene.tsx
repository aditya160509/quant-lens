"use client";

import { motion, useMotionValueEvent, useReducedMotion, useScroll, useTransform } from "framer-motion";
import Image from "next/image";
import { useRef, useState } from "react";
import { Check, X } from "@/kit/icons";
import answers from "./answers.json";
import day from "./img/day.webp";
import lights from "./img/lights.webp";
import storm from "./img/storm.webp";

const CHECKS = ["More than luck", "Better than random picks", "Something new", "Left after costs", "Good in both halves", "More than five shares"];
const BEATS = [
  { title: "Say it.", line: "In plain words, or as a formula.", shot: lights, alt: "Cities at night under an aurora, from the space station" },
  { title: "Storm it.", line: "Six ways to prove you wrong.", shot: storm, alt: "The eye of a typhoon from the space station" },
  { title: "See it clearly.", line: "One honest answer.", shot: day, alt: "Sunlight on the sea between clouds, from orbit" },
];

/** One picture stays while the page scrolls: it draws in from the whole screen, then the idea is said, tested and answered on it. */
export function Scene() {
  const track = useRef<HTMLElement>(null), still = useReducedMotion(), [at, setAt] = useState(0);
  const { scrollYProgress: p } = useScroll({ target: track, offset: ["start start", "end end"] });
  const in_ = useTransform(p, [0.05, 0.24], still ? [1, 1] : [0, 1]), open = useTransform(p, [0, 0.12], still ? [0, 0] : [1, 0]), told = useTransform(p, [0.17, 0.26], still ? [1, 1] : [0, 1]);
  const clip = useTransform(in_, (v) => `inset(calc(var(--t) * ${v}) calc(var(--x) * ${v}) calc(var(--b) * ${v}) calc(var(--x) * ${v}) round ${28 * v}px)`), scale = useTransform(in_, [0, 1], [1.12, 1]);
  useMotionValueEvent(p, "change", (v) => setAt(v < 0.48 ? 0 : v < 0.75 ? 1 : 2));
  return (
    <section className="hm-scene" ref={track} data-beat={at}>
      <div className="hm-stage">
        <motion.div className="hm-shots" style={{ clipPath: clip }}>
          {BEATS.map((b, i) => <motion.div key={b.title} className="hm-shot" data-on={i === at || undefined} style={{ scale }}><Image src={b.shot} alt={b.alt} fill sizes="(max-width: 900px) 260vw, 100vw" quality={90} /></motion.div>)}
        </motion.div>
        <motion.h2 className="hm-open" style={{ opacity: open }}>Every idea shines at night.</motion.h2>
        <motion.div className="hm-told" style={{ opacity: told }}>{BEATS.map((b, i) => <div key={b.title} data-on={i === at || undefined}><h3>{b.title}</h3><p>{b.line}</p></div>)}</motion.div>
        <motion.div className="hm-on" style={{ opacity: told }}>
          <div className="hm-say" data-on={at === 0 || undefined}><span>{answers.said}</span></div>
          <ul className="hm-proofs" data-on={at === 1 || undefined}>{CHECKS.map((c, i) => <li key={c} style={{ transitionDelay: at === 1 ? `${200 + i * 110}ms` : "0ms" }}>{answers.passed[i] ? <Check size={16} aria-label="Passed" /> : <X size={16} aria-label="Failed" />}{c}</li>)}</ul>
          <div className="hm-answer" data-on={at === 2 || undefined}><b>{answers.sentence.split(":")[0]}.</b><span>{answers.sentence.split(": ")[1]}</span></div>
        </motion.div>
      </div>
    </section>
  );
}
