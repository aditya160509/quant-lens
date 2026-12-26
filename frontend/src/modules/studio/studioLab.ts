import dynamic from "next/dynamic";
import { FolderKanban, ListTree, Sparkles, ChartCandlestick, Database, FileText, Link2, Radio, ChartLine, PencilRuler, ShieldCheck, SlidersHorizontal } from "@/kit/icons";
import { STUDIO_BASE } from "./base";
import { StudioContext, StrategiesPicker, StrategyPicker } from "./RunHeader";
import {  pct } from "@/modules/research/format";
import type { HeroSpec } from "@/modules/research/Hero";
import { group, registerAlternates, registerLive, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureResult, FeatureSpec, InputSpec, OutputSpec, RunRecord } from "@/modules/research/types";
import type { StudioMeta } from "./types";
import { studio } from "./api";
import { lead } from "./leads";
import { useStudioCard } from "./views/validate/card";
import { StrategyNav } from "./StrategyNav";
import { SearchSpace } from "./views/sweep/SearchSpace";
import { FormulaBox, GoalPicker, LimitRows, MixBuilder } from "./views/sweep/Setup";

const CATALOG: Record<string, FeatureMeta> = {
  st01: { name: "Backtest", slug: "backtest", icon: ChartLine, question: "" },
  st02: { name: "Optimise", slug: "optimise", icon: SlidersHorizontal, question: "" },
  st03: { name: "Validate", slug: "validate", icon: ShieldCheck, question: "" },
  st05: { name: "Live", slug: "live", icon: Radio, question: "" },
};

const PAGES: Page[] = [
  { id: "chart", label: "Chart", icon: ChartCandlestick, question: "", features: [], slug: "chart" },
  { id: "build", label: "Build", icon: PencilRuler, question: "", features: [], slug: "build" },
  { id: "backtest", label: "Backtest", icon: ChartLine, question: "", features: ["st01"] },
  { id: "optimise", label: "Optimise", icon: SlidersHorizontal, question: "", features: ["st02"] },
  { id: "validate", label: "Validate", icon: ShieldCheck, question: "", features: ["st03"] },
  { id: "runs", label: "Runs", icon: ListTree, question: "", features: [], slug: "runs" },
  { id: "projects", label: "Projects", icon: FolderKanban, question: "", features: [], slug: "projects" },
  { id: "agents", label: "Agents", icon: Sparkles, question: "", features: [], slug: "agents" },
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
const RW = group(() => import("./views/run/Why") as Promise<Record<string, unknown>>);
const RM = group(() => import("./views/run/Money") as Promise<Record<string, unknown>>);
const RI = group(() => import("./views/run/Times") as Promise<Record<string, unknown>>);
const RC = group(() => import("./views/run/Compare") as Promise<Record<string, unknown>>);
registerViews({ stRunList: RC.RunList, stAgainst: RC.AgainstRun });
const RD = group(() => import("./views/run/Decide") as Promise<Record<string, unknown>>);
const RX = group(() => import("./views/run/Draws") as Promise<Record<string, unknown>>);
const RA = group(() => import("./views/run/Across") as Promise<Record<string, unknown>>);
registerViews({ stDecisions: RD.Decisions, stAfterExit: RD.AfterExit, stLife: RD.TradeLife, stBets: RD.BetSizes, stCapture: RD.Capture, stSides: RD.RandomSides, stTwoValues: RD.TwoValues, stClaim: RD.ClaimPath,
  stCopies: RX.Copies, stFork: RX.ForkRun, stChoices: RX.DayChoices, stDoubtful: RX.DoubtfulPrices, stBeforeAfter: RX.BeforeAfter, stLimitUse: RX.LimitUse, stRoomYears: RX.RoomYears, stShortCosts: RX.ShortCosts, stBlend: RX.BlendSettings,
  stRuleMemory: RA.RuleMemory, stFollowed: RA.Followed, stAfterUpdate: RA.AfterUpdate, stRealFills: RA.RealFills, stQuestions: RA.InvestorQuestions, stClock: RA.OneClock },
  ["stAfterExit", "stLife", "stBets", "stCapture", "stSides", "stClaim", "stCopies", "stFork", "stBeforeAfter", "stLimitUse", "stRoomYears", "stShortCosts", "stBlend", "stClock"]);
registerViews({ stRules: RW.RuleValue, stSeparators: RW.Separators, stEntryValue: RW.EntryValue, stSkipped: RW.LeftBehind, stBetween: RW.MadeBy, stDay: RW.BookDay, stInside: RW.InsideTrade, stEdgeRatio: RW.EdgeRatio, stExitMap: RW.ExitMap, stTiming: RW.TradeTiming,
  stSizes: RM.AccountSizes, stOrderSizes: RM.OrderSizes, stFills: RM.FillPrices, stSizing: RM.OtherSizes, stOverlay: RM.Overlay, stCashflow: RM.Cashflow, stTax: RM.AfterTax, stRebalance: RM.RebalanceDay,
  stPeriods: RI.Stretches, stPeriodTable: RI.StretchTable, stWhen: RI.WhenTrue, stCalendarDays: RI.CalendarDays, stYears: RI.Years, stMonths: RI.MonthsAgainst },
  ["stEntryValue", "stSkipped", "stBetween", "stInside", "stEdgeRatio", "stTiming", "stSizes", "stOrderSizes", "stFills", "stSizing", "stOverlay", "stCashflow", "stTax", "stRebalance", "stWhen", "stCalendarDays", "stMonths"]);
registerAlternates({ stInside: [{ label: "Edge ratio", view: "stEdgeRatio" }], stPeriods: [{ label: "Table", view: "stPeriodTable" }], stYears: [{ label: "Against the benchmark", view: "yearlyVsBenchmark" }] });
registerViews({ stRecord: RR.RunRecord, stOrderOutcomes: RR.OrderOutcomes, stCode: RR.RunCode, stDrivers: RR.Drivers, stBatch: RB.RunBatch, stStats: RS.RunStats, stWarnings: RS.RunWarnings, stTrades: RT.RunTrades, stWhatIf: RT.WhatIfExits, stCostLab: RL.CostLab, stMonteCarlo: RL.MonteCarlo, stReturnShape: RL.ReturnShape, stRolling: RL.Rolling, stHoldings: RL.Holdings,
  stEquity: BV.Equity, stStartDates: BV.StartDates, stSurvivorship: BV.Survivorship, stCarriedBy: BV.CarriedBy, stTradeShape: BV.TradeShape, stTradeReturns: BV.TradeReturns, stHoldTime: BV.HoldTime, 
  stDrawdowns: BV.Drawdowns, stByRegime: BV.ByRegime, stSeasonality: BV.Seasonality, stPerName: BV.PerName, stConditions: BV.Conditions, stRuleCheck: BV.RuleCheck, stNameMap: BV.NameMap, stSideEquity: BV.SideEquity,
  stRunSettings: BV.RunSettings, stEventStudy: BV.EventStudy, monthlyHeatmap: TS.MonthlyHeatmap, yearlyVsBenchmark: TS.YearlyVsBenchmark, underwater: TS.Underwater },
  ["stEquity", "stStartDates", "stSurvivorship", "stTradeShape", "stRolling", "stReturnShape", "stHoldings", "stCostLab", "stWhatIf", "stMonteCarlo"]);
registerAlternates({ stTradeShape: [{ label: "Returns", view: "stTradeReturns" }, { label: "Hold time", view: "stHoldTime" }], stCarriedBy: [{ label: "Table", view: "dataTable" }],
  stStartDates: [{ label: "Table", view: "dataTable" }], stDrawdowns: [{ label: "Table", view: "dataTable" }] });

const ChartPage = dynamic<{ features: FeatureSpec[] }>(() => import("@/modules/charts/ChartPage"), { ssr: false });
const BuildPage = dynamic<{ features: FeatureSpec[]; id?: string }>(() => import("./build/BuildPage"), { ssr: false });
const ReportPage = dynamic<{ features: FeatureSpec[]; id?: string }>(() => import("./report/ReportPage"), { ssr: false });
const SharePage = dynamic<{ features: FeatureSpec[]; id?: string }>(() => import("./share/SharePage"), { ssr: false });
const AgentsPage = dynamic<{ features: FeatureSpec[] }>(() => import("./agents/AgentsPage"), { ssr: false });
const RunsPage = dynamic<{ features: FeatureSpec[] }>(() => import("./runs/RunsPage"), { ssr: false });
const ProjectsPage = dynamic<{ features: FeatureSpec[] }>(() => import("./projects/ProjectsPage"), { ssr: false });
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
          { keys: ["copy_band", "copy_ranges", "copies"], span: 12, view: "stCopies", title: "The same run, many times", always: true, opts: { ask: "copies" } },
          { keys: ["warnings"], span: 12, view: "stWarnings", title: "Reasons to doubt it" },
          { keys: ["years"], span: 12, view: "stYears", title: "Each year" },
          { keys: ["side_equity"], span: 12, view: "stSideEquity", title: "Long and short", when: (r) => ["long", "short"].every((side) => ((r.tables.side_stats ?? []) as { side: string; count: number }[]).some((x) => x.side === side && x.count > 0)) },
        ] },
        { id: "why", label: "Why", items: [
          { keys: ["decision_skill"], span: 12, view: "stDecisions", title: "Skill by decision", always: true, opts: { ask: "decisions" } },
          { keys: ["rule_value"], span: 12, view: "stRules", title: "What each rule adds", always: true, opts: { ask: "rules" } },
          { keys: ["separators"], span: 12, view: "stSeparators", title: "What separates winners", always: true, opts: { ask: "separators" } },
          { keys: ["entry_groups", "entry_points", "entry_range"], span: 12, view: "stEntryValue", title: "Value at entry", always: true, opts: { ask: "entry_value" } },
          { keys: ["skipped_groups", "random_picks", "skipped"], span: 12, view: "stSkipped", title: "Signals left behind", always: true, opts: { ask: "skipped" } },
          { keys: ["capture"], span: 12, view: "stCapture", title: "From signal to profit", always: true, opts: { ask: "capture" } },
          { keys: ["claim_path", "claim_events"], span: 12, view: "stClaim", title: "One condition on its own", always: true, opts: { ask: "claim" } },
          { keys: ["two_values"], span: 12, view: "stTwoValues", title: "Two values at entry", always: true, opts: { ask: "two_values" } },
          { keys: ["day_choices"], span: 12, view: "stChoices", title: "Choices on one day", always: true, opts: { ask: "choices" } },
        ] },
        { id: "trades", label: "Trades", items: [
          { keys: ["trades"], span: 12, view: "stTrades", title: "Trades" },
          { keys: ["trade_path", "edge_ratio"], span: 6, view: "stInside", title: "Inside the average trade", always: true, opts: { ask: "inside" } },
          { keys: ["event_study"], span: 6, view: "stEventStudy", title: "Around entries" },
          { keys: ["trades"], span: 7, view: "stTradeShape", title: "Trade shape" },
          { keys: ["carried_by"], span: 5, view: "stCarriedBy", title: "Carried by" },
          { keys: ["exit_map"], span: 12, view: "stExitMap", title: "Stops against targets", always: true, opts: { ask: "exit_map" } },
          { keys: ["trades"], span: 12, view: "stWhatIf", title: "Other exits" },
          { keys: ["timing"], span: 12, view: "stTiming", title: "Entry and exit timing", always: true, opts: { ask: "timing" } },
          { keys: ["after_exit", "after_lines"], span: 12, view: "stAfterExit", title: "After the exit", always: true, opts: { ask: "after_exit" } },
          { keys: ["trade_life", "life_years"], span: 12, view: "stLife", title: "Life of a trade", always: true, opts: { ask: "life" } },
          { keys: ["bet_sizes"], span: 12, view: "stBets", title: "Trades by size", always: true, opts: { ask: "bets" } },
          { keys: ["random_sides"], span: 12, view: "stSides", title: "Sides dealt at random", always: true, opts: { ask: "sides" }, when: (r) => ["long", "short"].every((side) => ((r.tables.side_stats ?? []) as { side: string; count: number }[]).some((x) => x.side === side && x.count > 0)) },
          { keys: ["orders", "statistics"], span: 12, view: "stOrderOutcomes", title: "Orders", when: (r) => ((r.tables.orders ?? []) as unknown[]).length > 0 },
        ] },
        { id: "returns", label: "Returns", items: [
          { keys: ["equity_curve"], span: 12, view: "monthlyHeatmap", title: "Calendar" },
          { keys: ["equity_curve"], span: 12, view: "stReturnShape", title: "Daily returns" },
          { keys: ["rolling"], span: 12, view: "stRolling", title: "Rolling" },
          { keys: ["months"], span: 12, view: "stMonths", title: "Months against the benchmark" },
          { keys: ["calendar_days"], span: 7, view: "stCalendarDays", title: "Calendar effects", always: true, opts: { ask: "calendar" } },
          { keys: ["seasonality"], span: 5, view: "stSeasonality", title: "Seasonality" },
        ] },
        { id: "risk", label: "Risk", items: [
          { keys: ["drawdowns"], span: 12, view: "stDrawdowns", title: "Drawdowns" },
          { keys: ["made_by", "made_line"], span: 12, view: "stBetween", title: "Who made it, who lost it", always: true, opts: { ask: "between" } },
          { keys: ["stretches", "stretch_lines"], span: 12, view: "stPeriods", title: "Named periods", always: true, opts: { ask: "periods" } },
          { keys: ["when_true", "when_line"], span: 12, view: "stWhen", title: "While a condition holds", always: true, opts: { ask: "when" } },
          { keys: ["by_regime"], span: 7, view: "stByRegime", title: "By regime" },
          { keys: ["conditions"], span: 5, view: "stConditions", title: "Conditions" },
          { keys: ["exposure"], span: 12, view: "stDrivers", title: "What drove the return" },
          { keys: ["limit_use", "limit_breaches", "limit_line"], span: 12, view: "stLimitUse", title: "Limits through the run", always: true, opts: { ask: "limits" } },
          { keys: ["doubtful_trades", "doubtful_days", "doubtful_line"], span: 12, view: "stDoubtful", title: "Doubtful prices", always: true, opts: { ask: "doubtful" } },
          { keys: ["run_ups"], span: 12, view: "dataTable", title: "Run-ups" },
        ] },
        { id: "holdings", label: "Holdings", items: [
          { keys: ["equity_curve"], span: 12, view: "stClock", title: "One clock" },
          { keys: ["exposure"], span: 12, view: "stHoldings", title: "Holdings and exposure" },
          { keys: ["per_name"], span: 5, view: "stNameMap", title: "Profit map" },
          { keys: ["per_name"], span: 7, view: "stPerName", title: "Per-name results" },
          { keys: ["book_day", "fills_day", "reads_day"], span: 12, view: "stDay", title: "The book on one day", always: true, opts: { ask: "day" } },
        ] },
        { id: "money", label: "Money", items: [
          { keys: ["equity_curve"], span: 12, view: "stCostLab", title: "Costs" },
          { keys: ["account_sizes"], span: 12, view: "stSizes", title: "Results by account size", always: true, opts: { ask: "sizes" } },
          { keys: ["order_sizes"], span: 12, view: "stOrderSizes", title: "Orders against volume", always: true, opts: { ask: "orders" } },
          { keys: ["room_years"], span: 12, view: "stRoomYears", title: "Room by year", always: true, opts: { ask: "room" } },
          { keys: ["short_names", "short_line"], span: 12, view: "stShortCosts", title: "Cost of being short", always: true, opts: { ask: "short_costs" }, when: (r) => ((r.tables.side_stats ?? []) as { side: string; count: number }[]).some((x) => x.side === "short" && x.count > 0) },
          { keys: ["fill_prices", "fill_lines"], span: 12, view: "stFills", title: "Other fills", always: true, opts: { ask: "fills" } },
          { keys: ["sizing", "sizing_lines"], span: 12, view: "stSizing", title: "Other ways to size", always: true, opts: { ask: "sizing" } },
          { keys: ["overlay", "overlay_levels"], span: 12, view: "stOverlay", title: "At another size", always: true, opts: { ask: "overlay" } },
          { keys: ["cashflow", "withdrawals"], span: 12, view: "stCashflow", title: "Money in and out", always: true, opts: { ask: "cashflow" } },
          { keys: ["after_tax", "tax_years"], span: 12, view: "stTax", title: "After fees and tax", always: true, opts: { ask: "after_tax" } },
        ] },
        { id: "paths", label: "Luck", items: [
          { keys: ["fork_line", "fork_trades"], span: 12, view: "stFork", title: "Without one trade", always: true, opts: { ask: "fork" } },
          { keys: ["blend_line", "blend_settings"], span: 12, view: "stBlend", title: "Settings around it, together", always: true, opts: { ask: "blend" }, when: (r) => ((r.tables.run_settings ?? []) as { group: string }[]).some((x) => x.group === "Parameters") },
          { keys: ["trade_mc"], span: 12, view: "stMonteCarlo", title: "Trade Monte Carlo" },
          { keys: ["start_dates"], span: 12, view: "stStartDates", title: "Start dates" },
          { keys: ["rebalance_days", "rebalance_lines"], span: 12, view: "stRebalance", title: "Rebalance day", always: true, opts: { ask: "rebalance" } },
          { keys: ["equity_curve"], span: 12, view: "stSurvivorship", title: "Survivorship", when: (r) => (r.meta as StudioMeta).survivorship.status === "ok" },
          { keys: ["rule_check"], span: 12, view: "stRuleCheck", title: "Rule check" },
        ] },
        { id: "compare", label: "Compare", items: [
          { keys: ["run_settings"], span: 12, view: "stRunList", title: "Every run" },
          { keys: ["run_settings"], span: 12, view: "stAgainst", title: "Against another run" },
          { keys: ["before_after", "split_line"], span: 12, view: "stBeforeAfter", title: "Before and after a date", always: true, opts: { ask: "before_after" } },
          { keys: ["run_settings"], span: 12, view: "stRealFills", title: "Your broker's fills" },
          { keys: ["run_settings"], span: 12, view: "stFollowed", title: "Versions since they were saved" },
          { keys: ["run_settings"], span: 12, view: "stRuleMemory", title: "What each kind of rule has done" },
          { keys: ["run_settings"], span: 12, view: "stBatch", title: "Several runs at once" },
        ] },
        { id: "run", label: "Run", items: [
          { keys: ["run_settings"], span: 12, view: "stRecord", title: "Record" },
          { keys: ["run_settings"], span: 12, view: "stAfterUpdate", title: "On today's prices" },
          { keys: ["run_settings"], span: 12, view: "stQuestions", title: "An investor's questions" },
          { keys: ["run_settings"], span: 12, view: "stCode", title: "Code" },
          { keys: ["run_settings"], span: 12, view: "stRunSettings", title: "Run settings" },
        ] },
      ],
      drop: ["cost_ladder", "my_limits", "limits", "attribution", "weights", "ruin", "streaks", "holdings", "side_stats", "crises"],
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
  useCard: useStudioCard,
  report: (jobId) => `/studio/report/${jobId}`,
  script: (jobId, code) => studio("POST", `/jobs/${jobId}/outputs/python`, { code }),
  liveView: LiveSweep,
  navExtra: StrategyNav,
  widgets: { space: SearchSpace, objective: GoalPicker, mix: MixBuilder, limits: LimitRows, custom: FormulaBox, held: StrategiesPicker, strategy_id: StrategyPicker, benchmark_strategy: StrategyPicker },
  takeaway: (_feature, key, view, result) => lead(view ?? key, result),
  runLabel: (f) => ({ st02: "Run sweep", st03: "Run validation", st05: "Get signals" } as Record<string, string>)[f] ?? "Run backtest",
  defaultUniverse: "Top names by liquidity",
  specials: { agents: AgentsPage, runs: RunsPage, projects: ProjectsPage, chart: ChartPage, build: BuildPage, data: DataPage, report: ReportPage, share: SharePage },
  ownPanels: ["build", "chart", "projects", "runs", "agents"],
  fullWidth: ["home", "data", "report", "share"],
  overview: { home: HomePage, intro: "", stages: [] },
};
