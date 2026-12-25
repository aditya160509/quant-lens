import type { StaticImageData } from "next/image";
import type { Screen } from "./Desk";
import aurora from "./img/aurora.webp";
import bank from "./img/bank.webp";
import clouds from "./img/clouds.webp";
import combine from "./img/combine.webp";
import delta from "./img/delta.webp";
import dunes from "./img/dunes.webp";
import hidden from "./img/hidden.webp";
import ice from "./img/ice.webp";
import own from "./img/own.webp";
import risk from "./img/risk.webp";
import river from "./img/river.webp";

/** Pictures of the app as it is, on real prices. */
export const SCREENS: Screen[] = [
  { id: "own", label: "Own", shot: own },
  { id: "risk", label: "Weigh", shot: risk },
  { id: "hidden", label: "Find", shot: hidden },
  { id: "combine", label: "Combine", shot: combine },
];

/** A place on Earth for each lab, by its id in the workspace. */
export const PLACES: Record<string, { shot: StaticImageData; alt: string }> = {
  screener: { shot: river, alt: "The red channels of the Betsiboka river, Madagascar" },
  studio: { shot: delta, alt: "The Lena river delta, Siberia" },
  portfolio: { shot: bank, alt: "Shallow turquoise banks of the Bahamas" },
  factors: { shot: dunes, alt: "Sand dunes from orbit" },
  volatility: { shot: aurora, alt: "An aurora over the Earth" },
  ml: { shot: ice, alt: "A glacier meeting a lake" },
  research: { shot: clouds, alt: "Clouds throwing long shadows at sunset" },
};
