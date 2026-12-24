import dynamic from "next/dynamic";
import { Blend, Database, FileText, Link2, Radio, ChartLine, PencilRuler, ShieldCheck, SlidersHorizontal } from "@/kit/icons";
import { STUDIO_BASE } from "./base";
import { StudioContext, StrategiesPicker, StrategyPicker } from "./RunHeader";
import { isNum, pct } from "@/modules/research/format";
import type { HeroSpec } from "@/modules/research/Hero";
import { group, registerAlternates, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureResult, FeatureSpec, InputSpec, OutputSpec, RunRecord } from "@/modules/research/types";
import type { StudioMeta } from "./types";
import { lead } from "./leads";
import { StrategyNav } from "./StrategyNav";
import { SearchSpace } from "./views/sweep/SearchSpace";
import { FormulaBox, GoalPicker, LimitRows, MixBuilder } from "./views/sweep/Setup";

const CATALOG: Record<string, FeatureMeta> = {
  st01: { name: "Backtest", slug: "backtest", icon: ChartLine, question: "" },
  st02: { name: "Optimise", slug: "optimise", icon: SlidersHorizontal, question: "" },
  st03: { name: "Validate", slug: "validate", icon: ShieldCheck, question: "" },
  st04: { name: "Portfolio", slug: "portfolio", icon: Blend, question: "" },
  st05: { name: "Live", slug: "live", icon: Radio, question: "" },
};

const PAGES: Page[] = [
  { id: "build", label: "Build", icon: PencilRuler, question: "", features: [], slug: "build" },
  { id: "backtest", label: "Backtest", icon: ChartLine, question: "", features: ["st01"] },
  { id: "optimise", label: "Optimise", icon: SlidersHorizontal, question: "", features: ["st02"] },
  { id: "validate", label: "Validate", icon: ShieldCheck, question: "", features: ["st03"] },
  { id: "portfolio", label: "Portfolio", icon: Blend, question: "", features: ["st04"] },
  { id: "live", label: "Live", icon: Radio, question: "", features: ["st05"] },
  { id: "data", label: "Data", icon: Database, question: "", features: [], slug: "data", divider: true },
  { id: "report", label: "Report", icon: FileText, question: "", features: [], slug: "report", hidden: true },
  { id: "share", label: "Shared", icon: Link2, question: "", features: [], slug: "share", hidden: true },
];

type RawFeature = { id: string; name: string; inputs: InputSpec[]; outputs: { key: string; label: string; source: "tables" | "charts"; render: string }[] };
const VIEW: Record<string, string> = { table: "dataTable", lineChart: "lineChart" };
/** The open draft and the version travel with the strategy picker, not as form fields. */
const HIDDEN = new Set(["spec", "version"]);

function toSpec(f: RawFeature): FeatureSpec {
  const outputs: OutputSpec[] = f.outputs.map((o) => ({ key: o.key, title: o.label, source: o.source, render: VIEW[o.render] ?? "dataTable" }));
  return { id: f.id, name: f.name, description: "", inputs: f.inputs.filter((i) => !HIDDEN.has(i.key)), outputs };
}

const sign = (v: number, d = 0) => `${v > 0 ? "+" : ""}${pct(v, d)}`;

/** Portfolio hero: the combined line against each member. */
function portfolioHero(r: FeatureResult): HeroSpec | null {
  const m = r.meta as { headline?: string; names?: string[]; total_return?: number };
  const rows = (r.charts.combined ?? []) as Record<string, number>[];
  if (rows.length < 2 || !m.names) return null;
  const step = Math.max(1, Math.floor(rows.length / 320));
  const thin = (k: string) => rows.filter((_, i) => i % step === 0 || i === rows.length - 1).map((x) => x[k]);
  const g = (r.meta as { grade?: { grade: string } }).grade;
  return { figure: sign(m.total_return ?? 0), tone: (m.total_return ?? 0) >= 0 ? "up" : "down", versus: g ? `grade ${g.grade}` : undefined,
    lines: [{ label: "Combined", values: thin("combined"), color: "var(--accent)" }, ...m.names.map((n, i) => ({ label: n, values: thin(n), color: `var(--c${(i % 6) + 2})` }))] };
}

/** Live hero: entries and exits on the last bar. */
function liveHero(r: FeatureResult): HeroSpec | null {
  const m = r.meta as { headline?: string; stale?: boolean; as_of?: string };
  const n = ((r.tables.signals ?? []) as { action: string }[]).length;
  return { figure: String(n), tone: m.stale ? "warn" : null, versus: `signals on ${m.as_of}`, line: m.headline };
}

const LiveSweep = dynamic(() => import("./views/LiveSweep"), { ssr: false });
const BV = group(() => import("./views/BacktestViews") as Promise<Record<string, unknown>>);
const OV = group(() => import("./views/OptimiseViews") as Promise<Record<string, unknown>>);
const CV = group(() => import("./views/sweep/Choice") as Promise<Record<string, unknown>>);
const XV = group(() => import("./views/sweep/Pasts") as Promise<Record<string, unknown>>);
const MV = group(() => import("./views/sweep/More") as Promise<Record<string, unknown>>);
const EV = group(() => import("./views/sweep/Batch") as Promise<Record<string, unknown>>);
registerViews({ stTogether: MV.Together, stStyles: MV.Styles, stStates: MV.MarketStates, stSearchRun: MV.SearchRun, stElsewhere: EV.Elsewhere, stPasts: XV.OtherPasts, stTuningWorth: CV.TuningWorth, stWaysToPick: CV.WaysToPick, stExpect: CV.HonestExpectation, stProfile: CV.SearchProfile, stGroups: CV.DifferentSettings, stParamWorth: CV.ParameterWorth, stRetune: CV.Retune, stFade: CV.Fade, stSweepAnswer: OV.SweepAnswer, stParamMap: OV.ParamMap, stImportance: OV.Importance, stSweepScatter: OV.SweepScatter, stParallel: OV.ParallelLines, stSweepForward: OV.SweepForward, stSweepTable: OV.SweepTable, stSpread: OV.Spread, stHistory: OV.History, stSensitivity: OV.Sensitivity },
  ["stSweepScatter", "stSpread", "stSweepForward", "stHistory"]);
const PV = group(() => import("./views/PortfolioViews") as Promise<Record<string, unknown>>);
registerViews({ stTree: PV.Tree, stWeightsTime: PV.WeightsOverTime, stFrontier: PV.FrontierView, stPfRisk: PV.RiskStats, stPfBook: PV.DeployBook }, ["stWeightsTime", "stFrontier"]);
const VV = group(() => import("./views/ValidateViews") as Promise<Record<string, unknown>>);
registerViews({ stTiles: VV.Tiles, stCertificate: VV.Certificate, stWfMatrix: VV.WfMatrix, stCpcv: VV.Cpcv, stPower: VV.Power, stPboLogits: VV.PboLogits, stPboRanks: VV.PboRanks }, ["stTiles"]);
const VA = group(() => import("./views/validate/Verdict") as Promise<Record<string, unknown>>);
const VE = group(() => import("./views/validate/Evidence") as Promise<Record<string, unknown>>);
const VR = group(() => import("./views/validate/Record") as Promise<Record<string, unknown>>);
const VT = group(() => import("./views/validate/Try") as Promise<Record<string, unknown>>);
const VC = group(() => import("./views/validate/Compare") as Promise<Record<string, unknown>>);
registerViews({ stMoney: VT.Money, stShock: VT.Shock, stChallenge: VT.Challenge, stMarkets: VT.Markets, stVersus: VC.Versus, stRounds: VC.Rounds, stSet: VC.StrategySet });
registerViews({ stVerdict: VA.Verdict, stEdge: VA.EdgeSplit, stBreaking: VA.Breaking, stExpectLive: VA.Expect, stGradeCheck: VA.GradeCheck,
  stShuffled: VE.Shuffled, stRandomEntries: VE.RandomEntries, stWalk: VE.WalkForward, stSplits: VE.Splits, stLuck: VE.Luck, stHangs: VE.Hangs, stOtherPasts: VE.OtherPasts, stEachSetting: VE.Sensitivity, stExecution: VE.Execution, stTradeLuck: VE.TradeLuck, stMarketStates: VE.States, stCases: VE.Elsewhere, stFaults: VE.DataFaults,
  stHoldout: VR.Holdout, stValidations: VR.History, stPeers: VR.Peers, stManyValid: VR.Many, stTradeList: VR.TradeList }, ["stVerdict", "stEdge"]);
const LV = group(() => import("./views/LiveViews") as Promise<Record<string, unknown>>);
registerViews({ stOrders: LV.Orders, stPaper: LV.Paper, stAlerts: LV.Alerts, stReconcile: LV.Reconcile }, ["stOrders", "stPaper"]);
const TS = group(() => import("@/modules/screener/test/TearSheet") as Promise<Record<string, unknown>>);
const RS = group(() => import("./views/run/RunStats") as Promise<Record<string, unknown>>);
const RT = group(() => import("./views/run/RunTrades") as Promise<Record<string, unknown>>);
const RL = group(() => import("./views/run/RunLabs") as Promise<Record<string, unknown>>);
const RB = group(() => import("./views/run/RunBatch") as Promise<Record<string, unknown>>);
const RR = group(() => import("./views/run/RunRecord") as Promise<Record<string, unknown>>);
registerViews({ stRecord: RR.RunRecord, stOrderOutcomes: RR.OrderOutcomes, stCode: RR.RunCode, stDrivers: RR.Drivers, stBatch: RB.RunBatch, stStats: RS.RunStats, stWarnings: RS.RunWarnings, stTrades: RT.RunTrades, stWhatIf: RT.WhatIfExits, stCostLab: RL.CostLab, stMonteCarlo: RL.MonteCarlo, stReturnShape: RL.ReturnShape, stRolling: RL.Rolling, stHoldings: RL.Holdings,
  stEquity: BV.Equity, stStartDates: BV.StartDates, stSurvivorship: BV.Survivorship, stCarriedBy: BV.CarriedBy, stTradeShape: BV.TradeShape, stTradeReturns: BV.TradeReturns, stHoldTime: BV.HoldTime, stCrises: BV.Crises, 
  stDrawdowns: BV.Drawdowns, stByRegime: BV.ByRegime, stSeasonality: BV.Seasonality, stPerName: BV.PerName, stConditions: BV.Conditions, stRuleCheck: BV.RuleCheck, stNameMap: BV.NameMap, stSideEquity: BV.SideEquity,
  stRunSettings: BV.RunSettings, stEventStudy: BV.EventStudy, monthlyHeatmap: TS.MonthlyHeatmap, yearlyVsBenchmark: TS.YearlyVsBenchmark, underwater: TS.Underwater },
  ["stEquity", "stStartDates", "stSurvivorship", "stTradeShape", "stCrises", "stRolling", "stReturnShape", "stHoldings", "stCostLab", "stWhatIf", "stMonteCarlo"]);
registerAlternates({ stTradeShape: [{ label: "Returns", view: "stTradeReturns" }, { label: "Hold time", view: "stHoldTime" }], stCarriedBy: [{ label: "Table", view: "dataTable" }], stCrises: [{ label: "Table", view: "dataTable" }],
  stStartDates: [{ label: "Table", view: "dataTable" }], stDrawdowns: [{ label: "Table", view: "dataTable" }] });

const BuildPage = dynamic<{ features: FeatureSpec[]; id?: string }>(() => import("./build/BuildPage"), { ssr: false });
const ReportPage = dynamic<{ features: FeatureSpec[]; id?: string }>(() => import("./report/ReportPage"), { ssr: false });
const SharePage = dynamic<{ features: FeatureSpec[]; id?: string }>(() => import("./share/SharePage"), { ssr: false });
const DataPage = dynamic<{ features: FeatureSpec[] }>(() => import("./data/DataPage"), { ssr: false });
const HomePage = dynamic<{ features: FeatureSpec[]; runs: RunRecord[] }>(() => import("./home/StudioHome"), { ssr: false });

export const STUDIO_LAB: LabConfig = {
  id: "studio",
  title: "Studio",
  homeLabel: "Home",
  root: "/studio",
  base: STUDIO_BASE,
  catalog: CATALOG,
  pages: PAGES,
  layouts: {
    st01: {
      bare: true,
      sections: [
        { id: "overview", label: "Overview", items: [
          { keys: ["statistics"], span: 12, view: "stStats", title: "Statistics" },
          { keys: ["equity_curve"], span: 12, view: "stEquity", title: "Equity and drawdown" },
          { keys: ["warnings"], span: 12, view: "stWarnings", title: "Reasons to doubt it" },
          { keys: ["start_dates"], span: 12, view: "stStartDates", title: "Start dates" },
          { keys: ["equity_curve"], span: 12, view: "stSurvivorship", title: "Survivorship", when: (r) => (r.meta as StudioMeta).survivorship.status === "ok" },
          { keys: ["side_equity"], span: 12, view: "stSideEquity", title: "Long and short", when: (r) => ["long", "short"].every((side) => ((r.tables.side_stats ?? []) as { side: string; count: number }[]).some((x) => x.side === side && x.count > 0)) },
        ] },
        { id: "trades", label: "Trades", items: [
          { keys: ["trades"], span: 12, view: "stTrades", title: "Trades" },
          { keys: ["trades"], span: 12, view: "stWhatIf", title: "Other exits" },
          { keys: ["carried_by"], span: 5, view: "stCarriedBy", title: "Carried by" },
          { keys: ["trades"], span: 7, view: "stTradeShape", title: "Trade shape", toggle: "Excursion" },
          { keys: ["event_study"], span: 12, view: "stEventStudy", title: "Around entries" },
          { keys: ["orders", "statistics"], span: 12, view: "stOrderOutcomes", title: "Orders", when: (r) => ((r.tables.orders ?? []) as unknown[]).length > 0 },
        ] },
        { id: "returns", label: "Returns", items: [
          { keys: ["equity_curve"], span: 8, view: "monthlyHeatmap", title: "Calendar" },
          { keys: ["equity_curve"], span: 4, view: "yearlyVsBenchmark", title: "Each year" },
          { keys: ["equity_curve"], span: 12, view: "stReturnShape", title: "Daily returns" },
          { keys: ["rolling"], span: 12, view: "stRolling", title: "Rolling" },
          { keys: ["seasonality"], span: 12, view: "stSeasonality", title: "Seasonality" },
        ] },
        { id: "risk", label: "Risk", items: [
          { keys: ["drawdowns"], span: 12, view: "stDrawdowns", title: "Drawdowns" },
          { keys: ["run_ups"], span: 12, view: "dataTable", title: "Run-ups" },
          { keys: ["exposure"], span: 12, view: "stDrivers", title: "What drove the return" },
          { keys: ["crises"], span: 12, view: "stCrises", title: "Crisis periods" },
          { keys: ["by_regime"], span: 7, view: "stByRegime", title: "By regime" },
          { keys: ["conditions"], span: 5, view: "stConditions", title: "Conditions" },
        ] },
        { id: "holdings", label: "Holdings", items: [
          { keys: ["exposure"], span: 12, view: "stHoldings", title: "Holdings and exposure" },
          { keys: ["per_name"], span: 5, view: "stNameMap", title: "Profit map" },
          { keys: ["per_name"], span: 7, view: "stPerName", title: "Per-name results" },
        ] },
        { id: "costs", label: "Costs", items: [
          { keys: ["equity_curve"], span: 12, view: "stCostLab", title: "Costs" },
        ] },
        { id: "paths", label: "Luck", items: [
          { keys: ["trade_mc"], span: 12, view: "stMonteCarlo", title: "Trade Monte Carlo" },
          { keys: ["rule_check"], span: 12, view: "stRuleCheck", title: "Rule check" },
        ] },
        { id: "compare", label: "Compare", items: [
          { keys: ["run_settings"], span: 12, view: "stBatch", title: "Several runs at once" },
        ] },
        { id: "run", label: "Run", items: [
          { keys: ["run_settings"], span: 12, view: "stRecord", title: "Record" },
          { keys: ["run_settings"], span: 12, view: "stCode", title: "Code" },
          { keys: ["run_settings"], span: 12, view: "stRunSettings", title: "Run settings" },
        ] },
      ],
      drop: ["cost_ladder", "my_limits", "limits", "attribution", "weights", "ruin", "streaks", "holdings", "side_stats"],
    },
    st03: {
      bare: true,
      drop: ["verdict", "search", "luck", "windows", "splits", "folds", "cpcv", "pbo_pairs", "noise_runs", "redrawn", "parameters", "nudge", "cost_sweep", "mc_trades", "years", "unseen", "related", "markets", "stops", "shifted", "sanity", "holdout"],
      sections: [
        { id: "verdict", label: "Verdict", items: [
          { keys: ["tiles"], span: 12, view: "stVerdict", title: "Verdict" },
          { keys: ["edge"], span: 7, view: "stEdge", title: "Skill and market" },
          { keys: ["breaking"], span: 5, view: "stBreaking", title: "Breaking points" },
          { keys: ["tiles"], span: 7, view: "stExpectLive", title: "Expected live performance" },
          { keys: ["tiles"], span: 5, view: "stGradeCheck", title: "Grade accuracy" },
        ] },
        { id: "edge", label: "Edge", items: [
          { keys: ["mcpt"], span: 6, view: "stShuffled", title: "Shuffled prices" },
          { keys: ["vs_random"], span: 6, view: "stRandomEntries", title: "Random entries" },
          { keys: ["walk_forward"], span: 12, view: "stWalk", title: "Walk-forward" },
          { keys: ["lottery"], span: 6, view: "stLuck", title: "Luck test" },
          { keys: ["splits"], span: 6, view: "stSplits", title: "Random out-of-sample" },
          { keys: ["concentration"], span: 12, view: "stHangs", title: "Concentration and decay" },
          { keys: ["wf_matrix"], span: 6, view: "stWfMatrix", title: "Walk-forward matrix" },
          { keys: ["cpcv_paths"], span: 6, view: "stCpcv", title: "Cross-validation paths" },
          { keys: ["pbo_logits"], span: 6, view: "stPboLogits", title: "Overfitting" },
          { keys: ["tiles"], span: 6, view: "stPower", title: "Statistical power" },
        ] },
        { id: "stress", label: "Stress", items: [
          { keys: ["noise"], span: 12, view: "stOtherPasts", title: "Altered price history" },
          { keys: ["sensitivity"], span: 12, view: "stEachSetting", title: "Parameter sensitivity" },
          { keys: ["execution"], span: 12, view: "stExecution", title: "Costs and fills" },
          { keys: ["exits"], span: 12, view: "stTradeLuck", title: "Trade simulation" },
          { keys: ["regimes"], span: 6, view: "stMarketStates", title: "Market regimes" },
          { keys: ["data"], span: 6, view: "stFaults", title: "Data quality" },
          { keys: ["shocks"], span: 12, view: "stCases", title: "Shocks and other markets" },
        ] },
        { id: "try", label: "Scenarios", items: [
          { keys: ["tiles"], span: 12, view: "stMoney", title: "Position size and capital" },
          { keys: ["tiles"], span: 12, view: "stShock", title: "Custom shock" },
          { keys: ["tiles"], span: 12, view: "stChallenge", title: "Funded-account challenge" },
          { keys: ["tiles"], span: 12, view: "stMarkets", title: "Other markets" },
        ] },
        { id: "compare", label: "Compare", items: [
          { keys: ["tiles"], span: 12, view: "stVersus", title: "Strategy comparison" },
          { keys: ["tiles"], span: 12, view: "stRounds", title: "Elimination rounds" },
          { keys: ["tiles"], span: 12, view: "stSet", title: "Combined portfolio" },
          { keys: ["tiles"], span: 6, view: "stManyValid", title: "Validate other strategies" },
          { keys: ["peers"], span: 6, view: "stPeers", title: "Similarity to saved strategies" },
        ] },
        { id: "record", label: "History", items: [
          { keys: ["tiles"], span: 6, view: "stHoldout", title: "Hold-out" },
          { keys: ["tiles"], span: 6, view: "stCertificate", title: "Certificate" },
          { keys: ["tiles"], span: 12, view: "stValidations", title: "Validation history" },
          { keys: ["tiles"], span: 12, view: "stTradeList", title: "Import a trade list" },
        ] },
      ],
    },
    st04: {
      hero: portfolioHero,
      sections: [
        { id: "together", label: "Together", items: [
          { keys: ["combined"], span: 12, view: "lineChart", title: "Combined vs each" },
          { keys: ["methods"], span: 6, view: "dataTable", title: "Allocation methods" },
          { keys: ["weights"], span: 6, view: "dataTable", title: "Weights" },
          { keys: ["weights_over_time"], span: 12, view: "stWeightsTime", title: "Weights over time" },
        ] },
        { id: "relations", label: "Correlation", items: [
          { keys: ["correlation"], span: 7, view: "dataTable", title: "Correlation" },
          { keys: ["overlap"], span: 5, view: "dataTable", title: "Overlap" },
          { keys: ["correlation"], span: 12, view: "stTree", title: "Clusters" },
          { keys: ["marginal"], span: 6, view: "dataTable", title: "Marginal contribution" },
          { keys: ["members"], span: 6, view: "dataTable", title: "Members" },
          { keys: ["rolling_correlation"], span: 7, view: "lineChart", title: "Average pair correlation, 6-month rolling" },
          { keys: ["drawdown_overlap"], span: 5, view: "dataTable", title: "In drawdown together (deeper than 5%)" },
        ] },
        { id: "risk", label: "Risk", items: [
          { keys: ["risk_share"], span: 5, view: "stPfRisk", title: "Diversification and stress" },
          { keys: ["risk_share"], span: 7, view: "stFrontier", title: "Efficient frontier" },
          { keys: ["risk_share"], span: 6, view: "dataTable", title: "Share of risk" },
          { keys: ["crises"], span: 6, view: "dataTable", title: "Crisis windows" },
          { keys: ["dropout"], span: 12, view: "dataTable", title: "Without each member" },
          { keys: ["capacity"], span: 6, view: "dataTable", title: "Capacity by sleeve" },
          { keys: ["exposure"], span: 6, view: "dataTable", title: "Sector exposure, last bar" },
        ] },
        { id: "grade", label: "Grade", items: [{ keys: ["risk_share"], span: 12, view: "stTiles", title: "Combined grade" }] },
        { id: "paper", label: "Paper", items: [{ keys: ["risk_share"], span: 12, view: "stPfBook", title: "One paper book" }] },
      ],
    },
    st05: {
      hero: liveHero,
      sections: [
        { id: "today", label: "Today", items: [
          { keys: ["signals"], span: 7, view: "dataTable", title: "Signals" },
          { keys: ["signals"], span: 5, view: "stOrders", title: "Orders" },
          { keys: ["near"], span: 12, view: "dataTable", title: "Near triggers" },
        ] },
        { id: "paper", label: "Paper", items: [
          { keys: ["forward"], span: 12, view: "lineChart", title: "Paper vs backtest band" },
          { keys: ["forward"], span: 6, view: "stPaper", title: "Paper" },
          { keys: ["segments"], span: 6, view: "dataTable", title: "Segments" },
          { keys: ["fills"], span: 12, view: "dataTable", title: "Fills" },
        ] },
        { id: "reconcile", label: "Reconcile", items: [
          { keys: ["reconcile"], span: 12, view: "stReconcile", title: "Reconcile" },
          { keys: ["reconcile"], span: 12, view: "dataTable", title: "Matched" },
        ] },
        { id: "alerts", label: "Alerts", items: [
          { keys: ["deliveries"], span: 6, view: "stAlerts", title: "Channels" },
          { keys: ["deliveries"], span: 6, view: "dataTable", title: "Deliveries" },
        ] },
      ],
    },
    st02: {
      bare: true,
      sections: [
        { id: "answer", label: "Answer", items: [
          { keys: ["heatmap"], span: 12, view: "stSweepAnswer", title: "Setting to use" },
          { keys: ["cells"], span: 12, view: "stTuningWorth", title: "Is tuning worth it" },
          { keys: ["heatmap"], span: 12, view: "stParamMap", title: "Map" },
          { keys: ["cells"], span: 12, view: "stWaysToPick", title: "Ways to pick" },
          { keys: ["cells"], span: 12, view: "stExpect", title: "Sharpe to expect" },
          { keys: ["warnings"], span: 12, view: "stWarnings", title: "Reasons to doubt it" },
          { keys: ["cells"], span: 12, view: "stSensitivity", title: "Around it" },
        ] },
        { id: "unseen", label: "Unseen", items: [
          { keys: ["cells"], span: 12, view: "stSweepScatter", title: "One statistic against another" },
          { keys: ["cells"], span: 12, view: "stPasts", title: "On other pasts" },
          { keys: ["cells"], span: 12, view: "stRetune", title: "When to choose again" },
          { keys: ["cells"], span: 6, view: "stFade", title: "How long a choice lasts" },
          { keys: ["cells"], span: 6, view: "stStates", title: "By market state" },
          { keys: ["cells"], span: 12, view: "stElsewhere", title: "The same sweep elsewhere" },
          { keys: ["spread"], span: 12, view: "stSpread", title: "Equity of the settings" },
        ] },
        { id: "search", label: "Search", items: [
          { keys: ["cells"], span: 12, view: "stParallel", title: "Every setting" },
          { keys: ["importance"], span: 5, view: "stImportance", title: "What matters" },
          { keys: ["cells"], span: 7, view: "stParamWorth", title: "Worth choosing" },
          { keys: ["cells"], span: 6, view: "stTogether", title: "Acting together" },
          { keys: ["cells"], span: 6, view: "stSearchRun", title: "How the search went" },
          { keys: ["cells"], span: 12, view: "stProfile", title: "Health of the search" },
          { keys: ["cells"], span: 12, view: "stStyles", title: "Best of each style" },
          { keys: ["cells"], span: 12, view: "stGroups", title: "Settings that differ" },
          { keys: ["cells"], span: 12, view: "stHistory", title: "Best so far" },
        ] },
        { id: "sets", label: "Table", items: [
          { keys: ["cells"], span: 12, view: "stSweepTable", title: "Settings" },
        ] },
      ],
      drop: ["top_sets", "pareto", "stability", "walk", "forward_windows"],
    },
  },
  manifest: (raw) => (raw as { features: RawFeature[] }).features.filter((f) => f.id in CATALOG).map(toSpec),
  submit: (featureId, payload) => {
    // A run with no strategy picked uses the last one used anywhere in Studio (the picker lives in the closed inspector).
    let sid = payload.strategy_id;
    if (!sid) { try { sid = localStorage.getItem("studio:strategy"); } catch { /* storage blocked */ } }
    return { path: `/feature/${featureId}/jobs`, body: { payload: { ...payload, strategy_id: sid || undefined } } };
  },
  signal: false,
  contextBar: StudioContext,
  liveView: LiveSweep,
  navExtra: StrategyNav,
  widgets: { space: SearchSpace, objective: GoalPicker, mix: MixBuilder, limits: LimitRows, custom: FormulaBox, held: StrategiesPicker, strategy_id: StrategyPicker, benchmark_strategy: StrategyPicker, strategy_ids: StrategiesPicker, switch_off: StrategyPicker },
  takeaway: (_feature, key, view, result) => lead(view ?? key, result),
  runLabel: (f) => ({ st02: "Run sweep", st03: "Run validation", st04: "Combine", st05: "Get signals" } as Record<string, string>)[f] ?? "Run backtest",
  defaultUniverse: "Top names by liquidity",
  specials: { build: BuildPage, data: DataPage, report: ReportPage, share: SharePage },
  ownPanels: ["build"],
  fullWidth: ["home", "data", "report", "share"],
  overview: { home: HomePage, intro: "", stages: [] },
};
