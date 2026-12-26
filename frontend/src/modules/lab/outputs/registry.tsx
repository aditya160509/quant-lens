import dynamic from "next/dynamic";
import type { ComponentType } from "react";
import "./views.css";
import type { ViewProps } from "./types";

type Mod = Record<string, unknown>;
type Views = Record<string, ComponentType<ViewProps>>;

const skeleton = () => <div aria-busy="true" style={{ minHeight: 160 }} />;

/** Load one named view on first use; the heavy modules stay out of the first page bundle. */
function lazy(load: () => Promise<Mod>, name: string): ComponentType<ViewProps> {
  return dynamic(async () => (await load())[name] as ComponentType<ViewProps>, { ssr: false, loading: skeleton });
}
export function group(load: () => Promise<Mod>): Views {
  return new Proxy({} as Views, { get: (c, k: string) => (c[k] ??= lazy(load, k)) });
}
const P = group(() => import("./plots") as Promise<Mod>);
const T = group(() => import("./tables") as Promise<Mod>);
const R = group(() => import("./robustness") as Promise<Mod>);
const BarListSwitch = dynamic(
  async () => {
    const m = (await import("./robustness")) as unknown as Mod;
    return (m.withSwitch as (...a: unknown[]) => ComponentType<ViewProps>)(m.DivergingView, "Diverging", "Bars", m.AttributionBars);
  },
  { ssr: false, loading: skeleton },
);

/**
 * Every view by name. Layout items pick a view explicitly; otherwise the backend render hint
 * selects one, and anything unknown falls back to the sortable table so no output is ever hidden.
 */
export const VIEWS: Record<string, ComponentType<ViewProps>> = {
  // tables
  dataTable: T.DataTable, rankedTable: T.DataTable, keyValue: T.Facts, facts: T.Facts, testCard: T.TestsTable, tests: T.TestsTable, regressionTable: T.RegressionTable,
  tstats: T.TStatTable, reportCard: T.ReportCard, scorecard: T.Scorecard, publicationTable: T.PublicationTable, latex: T.Latex, csv: T.CsvExport,
  pdf: T.PdfExport, summaryLine: T.Prose, verdict: T.Prose, explanation: T.Prose, prose: T.Prose,
  // robustness
  specificationCurve: R.SpecificationCurveView, decisionLedger: T.DataTable, barList: BarListSwitch, diverging: R.DivergingView, byChoice: R.ByChoice, robustnessMatrix: R.RobustnessMatrix, boxSummary: R.StabilityView, stability: R.StabilityView,
  // time series
  lineChart: P.LineView, coefficientPath: P.CoefficientPath, growth: P.GrowthView, cumulative: P.CumulativeView, regimeRibbon: P.RegimeTimeline,
  breakScan: P.BreakScan, decayCurve: P.DecayCurve, sharpeDecay: P.SharpeDecay, syntheticPath: P.SyntheticPath, gapPlot: P.GapWithPlacebos,
  placeboPaths: P.GapWithPlacebos, conformalBand: P.ConformalBand,
  // bars and distributions
  portfolioLadder: P.PortfolioLadder, bars: P.BarsView, barCompare: P.OosCompare, correlogram: P.Correlogram, placeboRanking: P.PlaceboRanking,
  density: P.DensityView, donorWeights: P.DonorWeights, nullDistribution: P.NullDistributionView, distribution: P.HistogramView, power: P.PowerBars,
  // scatter
  scatter: P.ScatterView, qqPlot: P.QQView, partialResiduals: P.PartialResiduals, baconScatter: P.BaconScatter, rdPlot: P.RdPlot, zooScatter: P.ZooScatter, arCurve: P.ArCurve,
  // estimates with intervals
  eventStudy: P.EventStudy, placeboCutoffs: P.SensitivityView, quantile: P.QuantileView, forestPlot: P.ForestView, lovePlot: P.LovePlot, spanning: P.SpanningBetas,
  // matrices and gauges
  heatmap: P.DoubleSort, correlationMatrix: P.CorrelationMap, vitalityGauge: P.VitalityGauge, hlzRuler: P.HlzRuler, firstStage: P.FirstStage,
};

/** Views that draw an SVG chart, so their card offers SVG and PNG export. */
export const CHART_VIEWS = new Set([
  "specificationCurve", "byChoice", "diverging", "barList", "lineChart", "coefficientPath", "growth", "cumulative", "regimeRibbon", "breakScan", "decayCurve", "sharpeDecay",
  "syntheticPath", "gapPlot", "placeboPaths", "conformalBand", "portfolioLadder", "bars", "barCompare", "correlogram", "placeboRanking", "density",
  "donorWeights", "nullDistribution", "distribution", "power", "scatter", "qqPlot", "partialResiduals", "baconScatter", "rdPlot", "zooScatter", "arCurve",
  "eventStudy", "placeboCutoffs", "quantile", "forestPlot", "lovePlot", "spanning",
]);

export function viewFor(name: string): ComponentType<ViewProps> {
  return VIEWS[name] ?? T.DataTable;
}

/** Another lab adds its own views; chart views also get SVG and PNG export on their cards. */
export function registerViews(views: Record<string, ComponentType<ViewProps>>, charts: string[] = []) {
  // Two pages once took the same name and one silently showed the other's card. Reloading a module in development registers again, so only tests refuse it.
  for (const name of Object.keys(views)) if (VIEWS[name] && VIEWS[name] !== views[name] && process.env.NODE_ENV === "test") throw new Error(`Two views are called ${name}`);
  Object.assign(VIEWS, views);
  charts.forEach((c) => CHART_VIEWS.add(c));
}

/** Designed alternative lenses on the same output (e.g. a ranking by sector), offered first in a card's "View as" menu. */
export const ALT_VIEWS: Record<string, { label: string; view: string }[]> = {};

export function registerAlternates(alts: Record<string, { label: string; view: string }[]>) {
  Object.assign(ALT_VIEWS, alts);
}

/** Views that work out their answer on the page. They stay mounted under the reader's own chart, so their controls keep working. */
export const LIVE_VIEWS = new Set<string>();
export const registerLive = (views: string[]) => views.forEach((v) => LIVE_VIEWS.add(v));
