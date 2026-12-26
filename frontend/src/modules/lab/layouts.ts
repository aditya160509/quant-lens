import { first, isNum, label, num, out, pval, rowsOf, tstat } from "./format";
import { lab } from "./lab";
import type { FeatureResult, FeatureSpec } from "./types";
import type { HeroSpec } from "./Hero";

export type Tone = "up" | "down" | "warn";
export type Verdict = { headline: string | null; tone: Tone | null };

/** One card. `keys` lets a single card combine several outputs (e.g. three event-study estimators). */
export type Item = { keys: string[]; view?: string; span: number; title?: string; hint?: string; opts?: Record<string, unknown>; flush?: boolean; /** Shown even when the run holds no rows for it: the card works its own out, or says why it could not run. */ always?: boolean; /** Method footnote, only where the method changes how to read the card. */ note?: string; /** Label of the designed view, shown with its alternates as a visible switch instead of a menu. */ toggle?: string; /** A reader's duplicate of this card, numbered from 1; it keeps its own view. */ copy?: number; /** Leave the card out of a run it has nothing to say about. */ when?: (r: FeatureResult) => boolean };
export type Section = { id: string; label: string; intro?: string; items: Item[] };
/** `drop`: outputs kept out of the page on purpose; they stay in the JSON export. */
export type FeatureLayout = { sections: Section[]; verdict?: (r: FeatureResult) => Verdict; drop?: string[]; /** The run's lead figure and picture, shown above the evidence. */ hero?: (r: FeatureResult) => HeroSpec | null; /** The first card already states the result: no headline, figure or strip above it. */ bare?: boolean };

const card = (keys: string | string[], span: number, extra: Omit<Item, "keys" | "span"> = {}): Item => ({ keys: Array.isArray(keys) ? keys : [keys], span, ...extra });
const exportSection = (keys: string[]): Section => ({ id: "export", label: "Export", intro: "Tables ready for a paper, and the raw numbers.", items: keys.map((k) => card(k, 12)) });

const EXPORT_RENDERS = new Set(["latex", "csv", "pdf"]);
const WIDE = new Set(["specificationCurve", "byChoice", "robustnessMatrix", "regressionTable", "publicationTable", "eventStudy", "lineChart", "coefficientPath", "heatmap", "regimeRibbon", "decayCurve", "syntheticPath", "reportCard", "dataTable"]);

/** The purpose-built layout, or one generated from the manifest so new outputs always appear. */
export function layoutFor(feature: FeatureSpec): FeatureLayout {
  const custom = lab().layouts?.[feature.id];
  const placed = new Set(custom?.sections.flatMap((s) => s.items.flatMap((i) => i.keys)) ?? []);
  const prose = new Set(["summaryLine", "verdict"]);
  const extra = feature.outputs.filter((o) => !placed.has(o.key) && !custom?.drop?.includes(o.key) && !EXPORT_RENDERS.has(o.render) && !(custom && prose.has(o.render)) && o.render !== "decisionLedger");
  if (custom) {
    return extra.length ? { ...custom, sections: [...custom.sections, { id: "more", label: "More", items: extra.map((o) => card(o.key, WIDE.has(o.render) ? 12 : 6)) }] } : custom;
  }
  const exports = feature.outputs.filter((o) => EXPORT_RENDERS.has(o.render));
  return {
    sections: [
      { id: "results", label: "Results", items: extra.map((o) => card(o.key, WIDE.has(o.render) ? 12 : 6)) },
      ...(exports.length ? [exportSection(exports.map((o) => o.key))] : []),
    ],
  };
}

export function verdictFor(feature: FeatureSpec, result: FeatureResult): Verdict {
  const custom = lab().layouts?.[feature.id]?.verdict;
  if (custom) return custom(result);
  if (typeof result.meta.headline === "string") return { headline: result.meta.headline, tone: null };
  const prose = feature.outputs.find((o) => o.render === "summaryLine" || o.render === "verdict");
  const row = prose ? rowsOf(result[prose.source]?.[prose.key])[0] : undefined;
  const text = row ? [row.summary, row.message, row.verdict].find((v): v is string => typeof v === "string") : undefined;
  return { headline: text ?? null, tone: null };
}
