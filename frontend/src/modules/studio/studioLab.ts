import dynamic from "next/dynamic";
import { Blend, Database, FileText, Link2, Radio, ChartLine, PencilRuler, ShieldCheck, SlidersHorizontal } from "@/kit/icons";
import { STUDIO_BASE } from "./base";
import { StudioContext, StrategiesPicker, StrategyPicker } from "./RunHeader";
import { isNum, pct } from "@/modules/research/format";
import type { HeroSpec } from "@/modules/research/Hero";
import { group, registerAlternates, registerLive, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureResult, FeatureSpec, InputSpec, OutputSpec, RunRecord } from "@/modules/research/types";
import type { StudioMeta } from "./types";
import { studio } from "./api";
import { lead } from "./leads";
import { useValidateCard } from "./views/validate/card";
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

type RawFeature = { id: string; name: string; inputs: InputSpec[]; outputs: { key: string; label: string; source: "tables" | "charts"; render: string; primary?: boolean; fields?: OutputSpec["fields"] }[] };
const VIEW: Record<string, string> = { table: "dataTable", lineChart: "lineChart" };
/** The open draft and the version travel with the strategy picker, not as form fields. */
const HIDDEN = new Set(["spec", "version"]);

function toSpec(f: RawFeature): FeatureSpec {
  const outputs: OutputSpec[] = f.outputs.map((o) => ({ key: o.key, title: o.label, source: o.source, render: VIEW[o.render] ?? "dataTable", primary: o.primary, fields: o.fields }));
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
registerViews({ stTiles: VV.Tiles }, ["stTiles"]);
const VA = group(() => import("./views/validate/Verdict") as Promise<Record<string, unknown>>);
const VE = group(() => import("./views/validate/Edge") as Promise<Record<string, unknown>>);
const VS = group(() => import("./views/validate/Stress") as Promise<Record<string, unknown>>);
const VR = group(() => import("./views/validate/Record") as Promise<Record<string, unknown>>);
const VT = group(() => import("./views/validate/Try") as Promise<Record<string, unknown>>);
const VC = group(() => import("./views/validate/Compare") as Promise<Record<string, unknown>>);
registerViews({ stMoney: VT.Money, stShock: VT.Shock, stChallenge: VT.Challenge, stMarkets: VT.Markets, stVersus: VC.Versus, stRounds: VC.Rounds, stSet: VC.StrategySet });
const VALIDATE_VIEWS = { stVerdict: VA.Verdict, stEdge: VA.EdgeSplit, stBreaking: VA.Breaking, stExpectLive: VA.Expect, stGradeCheck: VA.GradeCheck,
  stShuffled: VE.Shuffled, stShuffledP: VE.ShuffledP, stRandomEntries: VE.RandomEntries, stWalk: VE.WalkForward, stWalkBefore: VE.WalkBefore, stWalkTimeline: VE.WalkTimeline, stWfMatrix: VE.WfMatrix, stSplits: VE.Splits, stLuck: VE.Luck, stCpcv: VE.Cpcv, stOverfit: VE.Overfit, stOverfitPairs: VE.OverfitPairs, stPower: VE.Power, stHangs: VE.Hangs,
  stAltered: VS.Altered, stAlteredDrift: VS.AlteredDrift, stRedrawn: VS.Redrawn, stRedrawnPaths: VS.RedrawnPaths, stEachSetting: VS.Sensitivity, stPairMap: VS.PairMap, stNudged: VS.Nudged, stCombinations: VS.Combinations, stExecution: VS.Execution, stTradeLuck: VS.TradeLuck, stMarketStates: VS.States, stShocks: VS.Shocks, stStarts: VS.Starts, stCases: VS.Elsewhere, stFaults: VS.DataFaults, stLookAhead: VS.LookAhead,
  stHoldout: VR.Holdout, stCertificate: VR.Certificate, stValidations: VR.History, stPeers: VR.Peers, stManyValid: VR.Many, stTradeList: VR.TradeList };
registerViews(VALIDATE_VIEWS, Object.keys(VALIDATE_VIEWS).filter((v) => !["stVerdict", "stCertificate", "stPeers", "stFaults", "stLookAhead", "stBreaking"].includes(v)));
registerLive(["stMoney", "stShock", "stChallenge", "stMarkets", "stVersus", "stRounds", "stSet", "stManyValid", "stValidations", "stTradeList", "stGradeCheck"]);
registerAlternates({ stShuffled: [{ label: "p value as markets are added", view: "stShuffledP" }], stWalk: [{ label: "Before and after", view: "stWalkBefore" }, { label: "Timeline", view: "stWalkTimeline" }], stOverfit: [{ label: "Each split", view: "stOverfitPairs" }], stAltered: [{ label: "Drift over time", view: "stAlteredDrift" }], stRedrawn: [{ label: "Paths", view: "stRedrawnPaths" }],
  stEachSetting: [{ label: "Two together, as a map", view: "stPairMap" }, { label: "All nudged", view: "stNudged" }, { label: "Every combination", view: "stCombinations" }] });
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
      drop: ["verdict", "luck", "splits", "cpcv", "years", "holdout", "tiles", "invariants"],
      sections: [
        { id: "verdict", label: "Verdict", items: [
          { keys: ["tiles"], span: 12, view: "stVerdict", title: "Verdict" },
          { keys: ["edge"], span: 7, view: "stEdge", title: "Skill and market", always: true, opts: { check: "edge" } },
          { keys: ["breaking"], span: 5, view: "stBreaking", title: "Breaking points", always: true, opts: { check: "breaking" } },
          { keys: ["alarm", "expected"], span: 7, view: "stExpectLive", title: "Expected live performance", always: true, opts: { check: "expect" } },
          { keys: ["accuracy"], span: 5, view: "stGradeCheck", title: "Grade accuracy", always: true },
        ] },
        { id: "edge", label: "Edge", items: [
          { keys: ["mcpt", "search"], span: 6, view: "stShuffled", title: "Shuffled prices", always: true, opts: { check: "shuffled" } },
          { keys: ["vs_random"], span: 6, view: "stRandomEntries", title: "Random entries", always: true, opts: { check: "random" } },
          { keys: ["walk_forward", "windows"], span: 12, view: "stWalk", title: "Walk-forward", always: true, opts: { check: "walk" } },
          { keys: ["lottery", "luck"], span: 6, view: "stLuck", title: "Luck", always: true, opts: { check: "luck" } },
          { keys: ["splits", "folds"], span: 6, view: "stSplits", title: "Random out-of-sample", always: true, opts: { check: "splits" } },
          { keys: ["wf_matrix"], span: 6, view: "stWfMatrix", title: "Walk-forward matrix", always: true, opts: { check: "matrix" } },
          { keys: ["pbo_pairs"], span: 6, view: "stOverfit", title: "Overfitting", always: true, opts: { check: "pbo" } },
          { keys: ["cpcv_paths", "cpcv"], span: 6, view: "stCpcv", title: "Cross-validation paths", always: true, opts: { check: "cpcv" } },
          { keys: ["power_years", "power"], span: 6, view: "stPower", title: "Statistical power", always: true, opts: { check: "power" } },
          { keys: ["concentration", "skill_years"], span: 12, view: "stHangs", title: "Concentration and decay", always: true, opts: { check: "hangs" } },
        ] },
        { id: "stress", label: "Stress", items: [
          { keys: ["noise_runs", "noise"], span: 6, view: "stAltered", title: "Altered price history", always: true, opts: { check: "altered" } },
          { keys: ["redrawn_runs", "redrawn"], span: 6, view: "stRedrawn", title: "Redrawn price history", always: true, opts: { check: "redrawn" } },
          { keys: ["sensitivity", "pair", "nudge", "parameters"], span: 12, view: "stEachSetting", title: "Parameter sensitivity", always: true, opts: { check: "sensitivity" } },
          { keys: ["execution", "cost_sweep"], span: 12, view: "stExecution", title: "Costs and fills", always: true, opts: { check: "execution" } },
          { keys: ["mc_runs", "exits", "stops", "fewer_wins", "mc_trades"], span: 12, view: "stTradeLuck", title: "Trade simulation", always: true, opts: { check: "trades" } },
          { keys: ["shocks", "shock_lines"], span: 12, view: "stShocks", title: "Shocks", always: true, opts: { check: "shocks" } },
          { keys: ["regimes", "years"], span: 6, view: "stMarketStates", title: "Market regimes", always: true, opts: { check: "regimes" } },
          { keys: ["shifted"], span: 6, view: "stStarts", title: "Later starts", always: true, opts: { check: "starts" } },
          { keys: ["unseen", "related", "other_markets"], span: 4, view: "stCases", title: "Other names", always: true, opts: { check: "names" } },
          { keys: ["data"], span: 4, view: "stFaults", title: "Data quality", always: true, opts: { check: "data" } },
          { keys: ["sanity"], span: 4, view: "stLookAhead", title: "Look-ahead", always: true, opts: { check: "trust" } },
        ] },
        { id: "try", label: "Scenarios", items: [
          { keys: ["money", "money_paths", "money_years"], span: 12, view: "stMoney", title: "Position size and capital", always: true },
          { keys: ["shock", "shock_dates"], span: 12, view: "stShock", title: "Custom shock", always: true },
          { keys: ["challenge", "challenge_paths", "challenge_ends"], span: 12, view: "stChallenge", title: "Funded-account challenge", always: true },
          { keys: ["markets", "market_names"], span: 12, view: "stMarkets", title: "Other markets", always: true },
        ] },
        { id: "compare", label: "Compare", items: [
          { keys: ["versus", "versus_lines"], span: 12, view: "stVersus", title: "Strategy comparison", always: true },
          { keys: ["rounds", "rounds_left"], span: 12, view: "stRounds", title: "Elimination rounds", always: true },
          { keys: ["set", "set_members", "set_together", "set_tests"], span: 12, view: "stSet", title: "Combined portfolio", always: true },
          { keys: ["many"], span: 6, view: "stManyValid", title: "Validate other strategies", always: true },
          { keys: ["peers"], span: 6, view: "stPeers", title: "Similarity to saved strategies", always: true },
        ] },
        { id: "record", label: "History", items: [
          { keys: ["validations"], span: 12, view: "stValidations", title: "Validation history", always: true },
          { keys: ["holdout"], span: 6, view: "stHoldout", title: "Hold-out", always: true },
          { keys: ["certificate"], span: 6, view: "stCertificate", title: "Certificate", always: true },
          { keys: ["trade_list", "trade_list_tests"], span: 12, view: "stTradeList", title: "Import a trade list", always: true },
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
          { keys: ["forward"], span: 6, view: "stPaper", title: "Paper", always: true },
          { keys: ["segments"], span: 6, view: "dataTable", title: "Segments" },
          { keys: ["fills"], span: 12, view: "dataTable", title: "Fills" },
        ] },
        { id: "reconcile", label: "Reconcile", items: [
          { keys: ["reconcile"], span: 12, view: "stReconcile", title: "Reconcile", always: true },
          { keys: ["reconcile"], span: 12, view: "dataTable", title: "Matched" },
        ] },
        { id: "alerts", label: "Alerts", items: [
          { keys: ["deliveries"], span: 6, view: "stAlerts", title: "Channels", always: true },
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
  useCard: useValidateCard,
  script: (jobId, code) => studio("POST", `/jobs/${jobId}/outputs/python`, { code }),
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
