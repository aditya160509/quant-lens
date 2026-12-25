import type { StaticImageData } from "next/image";
import type { Screen } from "./Desk";
import combine from "./img/combine.webp";
import factors from "./img/factors.webp";
import hidden from "./img/hidden.webp";
import own from "./img/own.webp";
import portfolio from "./img/portfolio.webp";
import research from "./img/research.webp";
import risk from "./img/risk.webp";
import studio from "./img/studio.webp";

/** Pictures of the app as it is, on real prices. */
export const SCREENS: Screen[] = [
  { id: "hidden", label: "Find", says: "What moves shares that nobody named, and what is only noise.", shot: hidden },
  { id: "combine", label: "Combine", says: "Mix what works, and see if changing the mix ever paid.", shot: combine },
  { id: "risk", label: "Weigh", says: "Where the risk really sits, next to where the money does.", shot: risk },
  { id: "own", label: "Own", says: "What you hold, what it made, and what to do next.", shot: own },
];

export const LABS: { id: string; says: string; shot?: StaticImageData }[] = [
  { id: "studio", says: "Write a strategy in blocks, a formula, Python or English. See how it took every crash.", shot: studio },
  { id: "factors", says: "See what really moves returns, and which way your book leans.", shot: factors },
  { id: "portfolio", says: "Find the holding that carries the risk, and what to change.", shot: portfolio },
  { id: "research", says: "Load a published anomaly and put it through a referee's tests.", shot: research },
  { id: "screener", says: "Filter, rank and score the market, then test the rule you used." },
  { id: "volatility", says: "See how much a price moves, and how much it will." },
  { id: "ml", says: "Train a model, then find out if it learned anything." },
];
