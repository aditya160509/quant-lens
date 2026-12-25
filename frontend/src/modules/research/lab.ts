import type { LucideIcon } from "@/kit/icons";
import type { ComponentType, ReactNode } from "react";
import type { FeatureLayout, Item } from "./layouts";
import type { FeatureRun } from "./ResearchApp";
import type { FeatureResult, FeatureSpec, InputSpec, RunRecord } from "./types";

/**
 * One workspace engine serves several labs (Research, Machine learning). A lab supplies its API,
 * catalog, pages and layouts; everything else (nav, forms, cards, view-as, dock, runs) is shared.
 * Feature ids are unique across labs (ML ids carry an "ml" prefix), so runs, card preferences and
 * saved forms never collide in the shared stores.
 */
export type FeatureMeta = { name: string; slug: string; icon: LucideIcon; question: string };
export type Page = { id: string; label: string; icon: LucideIcon; question: string; features: string[]; slug?: string; /** A line above this page in the sidebar. */ divider?: boolean; /** Reached from links and the palette, not the sidebar. */ hidden?: boolean };

export type LabConfig = {
  id: string;
  title: string;
  /** More of the lab's own content under the pages in the sidebar. */
  navExtra?: ComponentType;
  /** A feature that is the root page itself, with its settings and exports. */
  homeFeature?: string;
  /** Name of the root page in the nav; "Overview" when unset. */
  homeLabel?: string;
  /** Route root, e.g. "/research". */
  root: string;
  /** API base for manifest and jobs. */
  base: string;
  catalog: Record<string, FeatureMeta>;
  pages: Page[];
  /** Features shown inside another feature's page. */
  merged?: Record<string, string>;
  layouts?: Record<string, FeatureLayout>;
  /** The /features response as specs. */
  manifest: (raw: unknown) => FeatureSpec[];
  /** Request that starts a job for a feature. */
  submit: (featureId: string, payload: Record<string, unknown>) => { path: string; body: unknown };
  /** Overview intro and the ordered stages its feature cards are grouped into. */
  /** Replaces the run-context chips above the results. */
  contextBar?: ComponentType<{ feature: FeatureSpec; run: FeatureRun }>;
  /** Shown under the progress bar while a run is going, fed by the job's progress (e.g. a map that fills in). */
  liveView?: ComponentType<{ feature: FeatureSpec; progress: unknown }>;
  /** Feature ids whose page opens with the inspector shut. */
  inspectorClosed?: string[];
  /** Where a finished run becomes a report with the reader's own name and sections; replaces the printed page. */
  report?: (jobId: string) => string;
  /** Special pages that bring their own panels; the study inspector and runs dock stay out of their way. */
  ownPanels?: string[];
  /** Pages with nothing to set ("home" is the root page): full width, no inspector or runs dock. */
  fullWidth?: string[];
  /** Saves the current settings under a name (the Screener keeps them as a saved screen). */
  save?: (name: string, feature: FeatureSpec, payload: Record<string, unknown>) => Promise<unknown>;
  /** One-click fixes for a failed run: a label and the form change that addresses the message. */
  fixes?: (message: string, feature: FeatureSpec, form: Record<string, unknown>) => { label: string; patch: Record<string, unknown> }[];
  overview?: {
    /** Replaces the whole overview page. */
    home?: ComponentType<{ features: FeatureSpec[]; runs: RunRecord[] }>;
    intro: string;
    stages: { id: string; label: string; intro: string; ids: string[] }[];
    /** Large "start here" tiles above the stages; each shows its feature's latest verdict once it has run. */
    actions?: { id: string; title: string; body: string; cta: string }[];
    /** Replaces the start tiles once any of them has a finished run: the latest answer from each page. */
    today?: ComponentType<{ features: FeatureSpec[]; runs: RunRecord[] }>;
    /** Words for the headline counts, e.g. "Held up" instead of "Pass". */
    words?: { tests: string; pass: string; mixed: string; fail: string };
  };
  /** What a saved view keeps besides a page's form, and how it is put back. */
  more?: { get: () => unknown; set: (v: unknown) => void };
  /** A custom control for an input, keyed by the input's key. */
  widgets?: Record<string, ComponentType<{ field: InputSpec; value: unknown; onChange: (v: unknown) => void }>>;
  /** Per-filter counts from a finished run, keyed by the filter's metric name. */
  funnel?: (result: FeatureResult | undefined) => Record<string, { removed: number; remaining: number; bottleneck?: boolean }>;
  /** What an empty ticker list means for this lab, shown in the Universe chip. */
  defaultUniverse?: string;
  /** Pages with their own component instead of a feature, keyed by Page.id (needs Page.slug). The "verified" key
   * also serves /<root>/verified/[id], with the id passed in. */
  specials?: Record<string, ComponentType<{ features: FeatureSpec[]; id?: string }>>;
  /** Exhibit titles that state the finding; null keeps the descriptive title. Labs that set it also number their exhibits. */
  /** What a card says about how it was made, in place of the feature's own description. */
  about?: (card: { item: Item; feature: FeatureSpec; result: FeatureResult }) => ReactNode;
  takeaway?: (featureId: string, key: string, view: string | undefined, result: FeatureResult) => string | null;
  /** Verb on the run button for a feature, e.g. "Train and test"; defaults to "Run study". */
  runLabel?: (featureId: string) => string;
  /** A card may answer again with settings of its own: the result it should draw, a control for its bar, and whether an answer is on its way. Called for every card of the lab. */
  useCard?: (card: { item: Item; feature: FeatureSpec; result: FeatureResult }) => { result: FeatureResult; tool?: ReactNode; busy?: boolean };
  /** Runs a reader's script on a run's tables; labs without it do not offer Python outputs. */
  script?: (jobId: string, code: string) => Promise<{ rows: Record<string, unknown>[]; stdout: string; error: string | null; error_line: number | null }>;
  /** Research extras: Signal and Report card pages, projects, ledger, active signal. */
  signal: boolean;
};

let current: LabConfig | null = null;

export function setLab(config: LabConfig) {
  current = config;
}

export function lab(): LabConfig {
  if (!current) throw new Error("No lab is mounted");
  return current;
}

/** True when the id belongs to the mounted lab, so background polling never asks the wrong API. */
export const owns = (featureId: string) => Boolean(current && featureId in current.catalog);

/** The run button's verb for a feature in the mounted lab. */
export const runLabel = (featureId: string) => current?.runLabel?.(featureId) ?? "Run study";
