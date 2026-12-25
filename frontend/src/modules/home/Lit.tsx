"use client";

import { motion, useReducedMotion, useScroll, useTransform, type MotionValue } from "framer-motion";
import { useRef } from "react";

function Word({ p, from, to, children }: { p: MotionValue<number>; from: number; to: number; children: string }) {
  return <motion.span style={{ opacity: useTransform(p, [from, to], [0.22, 1]) }}>{children} </motion.span>;
}

/** A sentence whose words light up as the reader reaches them. */
export function Lit({ children }: { children: string }) {
  const box = useRef<HTMLHeadingElement>(null), still = useReducedMotion(), { scrollYProgress: p } = useScroll({ target: box, offset: ["start 0.85", "end 0.45"] }), words = children.split(" ");
  return <h2 ref={box}>{still ? children : words.map((w, i) => <Word key={i} p={p} from={i / words.length} to={(i + 1) / words.length}>{w}</Word>)}</h2>;
}
