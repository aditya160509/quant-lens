import { createElement } from "react";
import { ArrowLeftRight, CloudLightning, FlaskConical, Hourglass, Pencil, PieChart, ShieldCheck, SlidersHorizontal, TrendingUp } from "@/kit/icons";
import { group, registerAlternates, registerLive, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureLayout, Item } from "@/modules/research/layouts";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import type { Opt } from "@/modules/studio/views/validate/card";
import { useActive } from "./api";
import { PORTFOLIO_BASE } from "./base";
import { About, extraNow, SETTINGS, usePortfolioCard } from "./card";
import { ContextBar } from "./ContextBar";
import { MeasureSelect } from "./edit/Measures";
import { Home } from "./home/Home";
import { PortfolioNav } from "./PortfolioNav";
import { BesideSelect, CodeField, FileField } from "./Picker";

/** Every page is a feature with a `pf` id. The API lists its settings, its cards and what each column means; this file says where the cards go. */
const CATALOG: Record<string, FeatureMeta> = {
  pfoverview: { name: "Overview", slug: "overview", icon: PieChart, question: "How is my portfolio, and what should I do?" },
  pfperformance: { name: "Performance", slug: "performance", icon: TrendingUp, question: "What did I earn, and what made it?" },
  pfrisk: { name: "Risk", slug: "risk", icon: ShieldCheck, question: "What can I lose, and which holding causes it?" },
  pfstress: { name: "Stress", slug: "stress", icon: CloudLightning, question: "What happens in a crisis?" },
  pfconstruct: { name: "Construct", slug: "construct", icon: SlidersHorizontal, question: "What should I hold?" },
  pfbacktest: { name: "Backtest", slug: "backtest", icon: FlaskConical, question: "How would this mix have done, and does the rule matter?" },
  pfplan: { name: "Plan", slug: "plan", icon: Hourglass, question: "Will the money last?" },
  pfrebalance: { name: "Rebalance", slug: "rebalance", icon: ArrowLeftRight, question: "What do I trade?" },
  pftry: { name: "Try", slug: "try", icon: Pencil, question: "What if I changed it?" },
};
const page = (id: string, ...more: string[]): Page => ({ id, label: CATALOG[`pf${id}`].name, icon: CATALOG[`pf${id}`].icon, question: CATALOG[`pf${id}`].question, features: [`pf${id}`, ...more] });
const PAGES: Page[] = [page("performance"), page("risk"), page("stress"), page("construct"), { ...page("backtest", "pfplan"), label: "Backtest and plan" }, page("try"), page("rebalance")];

const V = group(() => import("./views/Overview") as Promise<Record<string, unknown>>), P = group(() => import("./views/Performance") as Promise<Record<string, unknown>>), R = group(() => import("./views/Risk") as Promise<Record<string, unknown>>), S = group(() => import("./views/Stress") as Promise<Record<string, unknown>>);
const C = group(() => import("./views/Construct") as Promise<Record<string, unknown>>), B = group(() => import("./views/Backtest") as Promise<Record<string, unknown>>), L = group(() => import("./views/Plan") as Promise<Record<string, unknown>>), O = group(() => import("./views/Rebalance") as Promise<Record<string, unknown>>), T = group(() => import("./views/Strategies") as Promise<Record<string, unknown>>), X = group(() => import("./views/Choices") as Promise<Record<string, unknown>>), M = group(() => import("./views/Moves") as Promise<Record<string, unknown>>), K = group(() => import("./views/Causes") as Promise<Record<string, unknown>>), I = group(() => import("./views/Ideas") as Promise<Record<string, unknown>>), U = group(() => import("./views/Life") as Promise<Record<string, unknown>>), N = group(() => import("./views/Contest") as Promise<Record<string, unknown>>), G = group(() => import("./views/Trading") as Promise<Record<string, unknown>>), D = group(() => import("./views/Decide") as Promise<Record<string, unknown>>), Q = group(() => import("./views/History") as Promise<Record<string, unknown>>), Y = group(() => import("./views/Try") as Promise<Record<string, unknown>>);
registerViews({
  pfValue: V.ValueLine, pfActions: V.Actions, pfHoldings: V.Holdings, pfAllocation: V.Allocation, pfChanges: V.ChangesView, pfGuard: V.GuardView,
  pfEarned: P.EarnedView, pfGrowth: P.GrowthView, pfPeriods: P.PeriodsView, pfYears: P.YearsView, pfMonths: P.MonthsView, pfAdded: P.AddedView, pfSources: P.SourcesView, pfByGroup: P.ByGroupView, pfSkill: P.SkillView, pfFactors: P.FactorsView, pfUntouched: P.UntouchedView, pfFalls: P.FallsView, pfUnder: P.UnderView, pfRolling: P.RollingView, pfLots: P.LotsView,
  pfShares: R.SharesView, pfSharesTable: R.SharesTable, pfDrivers: R.DriversView, pfVolatility: R.VolatilityView, pfVolLine: R.VolLine, pfLoss: R.LossView, pfLossLine: R.LossLine, pfFallChance: R.FallChance, pfCorrelation: R.CorrelationView, pfTree: R.TreeView, pfTail: R.TailView, pfTailHoldings: R.TailHoldings, pfOneBet: R.OneBet, pfSelling: R.Selling,
  pfCrises: S.CrisesView, pfCrisisHoldings: S.CrisisHoldings, pfCrisisPath: S.CrisisPath, pfScenario: S.ScenarioView, pfScenarios: S.ScenariosView, pfReverse: S.ReverseView, pfJump: S.JumpView, pfWorst: S.WorstView, pfHedge: S.HedgeView,
  pfWeights: C.WeightsView, pfMethodWeights: C.MethodWeights, pfBinding: C.BindingView, pfFrontier: C.FrontierView, pfMethods: C.MethodsView, pfMethodLines: C.MethodLines, pfWeightsTime: C.WeightsTime, pfJumps: C.JumpsView, pfEstimates: C.EstimatesView, pfBestMix: C.BestMix, pfMixPoints: C.MixPoints, pfAdd: C.AddOne, pfBet: C.BetSize,
  pfBacktest: B.BacktestLine, pfStats: B.StatsView, pfVerdict: B.VerdictView, pfRules: B.RulesView, pfTiming: B.TimingView, pfStartEnd: B.StartEnd, pfCosts: B.CostsView, pfTax: B.TaxView, pfMoney: B.MoneyView, pfSwitches: B.SwitchesView, pfSwitchLines: B.SwitchLines,
  pfPlan: L.PlanView, pfPlanOut: L.PlanOut, pfSpending: L.SpendingView, pfSpendRates: L.SpendRates, pfSaving: L.SavingView, pfPlanGuards: L.PlanGuards,
  pfNames: T.NamesView, pfNamesTable: T.NamesTable, pfNameLimits: T.NameLimits, pfTogether: T.TogetherView, pfCapacity: T.CapacityView, pfWithout: T.WithoutView, pfPaper: T.PaperView, pfPaperBy: T.PaperBy, pfStrategyOrders: T.StrategyOrders,
  pfPhases: U.PhasesView, pfPhasePaths: U.PhasePaths, pfGoals: U.GoalsView,
  pfYardsticks: Q.Yardsticks, pfYardstickLines: Q.YardstickLines, pfLookInside: K.LookInside,
  pfSpread: N.SpreadView, pfInto: N.IntoView, pfBeats: N.BeatsView, pfContest: N.ContestView,
  pfCheck: G.CheckView, pfSchedule: G.ScheduleView, pfSale: G.SaleView, pfSaleWays: G.SaleWays, pfBuyBack: G.BuyBack, pfAccounts: G.AccountsView, pfAccountMix: G.AccountMix, pfConduct: G.ConductView, pfSellingDry: G.SellingDry,
  pfPace: D.PaceView,
  pfWhy: D.WhyView, pfHowFar: D.HowFar, pfWorlds: D.WorldsView, pfWorldWeights: D.WorldWeights, pfCopy: D.CopyView, pfCopyCount: D.CopyCount, pfCopyLine: D.CopyLine, pfSlide: D.Slide,
  pfQuilt: Q.QuiltView, pfBeside: Q.BesideView, pfWaiting: Q.WaitingView, pfThrough: Q.ThroughView, pfThroughShares: Q.ThroughShares, pfLeadLine: Q.LeadLine, pfLeadPhases: Q.LeadPhases, pfLeadHoldings: Q.LeadHoldings, pfScales: Q.ScalesView, pfIncome: Q.IncomeView, pfIncomeBy: Q.IncomeBy,
  pfSpendWays: L.SpendWays, pfSpendLines: L.SpendLines,
  pfWhatIf: Y.WhatIf, pfWhatIfWeights: Y.WhatIfWeights, pfWhatIfLines: Y.WhatIfLines,
  pfRoutes: O.RoutesView, pfRouteLines: O.RouteLines, pfLarge: O.LargeView, pfLargeRest: O.LargeRest,
  pfIdeas: I.IdeasView, pfTradeSkill: I.TradeSkill, pfTradeList: I.TradeList, pfSizes: I.SizesView, pfDecisions: I.DecisionsView,
  pfNeutral: K.NeutralView, pfHidden: K.HiddenView, pfPair: K.PairView, pfBetween: K.BetweenView, pfScenarioFan: S.ScenarioFan, pfScenarioMix: S.ScenarioMix, pfReplay: S.ReplayView, pfReplayPath: S.ReplayPath,
  pfOwnRules: M.OwnRules, pfSwitchList: M.SwitchList, pfBorrow: M.BorrowView, pfBorrowLevels: M.BorrowLevels, pfCut: M.CutView, pfCutWays: M.CutWays,
  pfResultRisks: X.ResultRisks, pfNear: X.NearView, pfRandom: X.RandomView,
  pfOrders: O.OrdersView, pfDrift: O.DriftView, pfWorthIt: O.WorthIt, pfLotsSold: O.LotsSold, pfHarvest: O.HarvestView,
}, ["pfBeats", "pfHowFar", "pfCopyLine", "pfCopyCount", "pfThrough", "pfLeadLine", "pfThroughShares", "pfWhatIfLines", "pfSizes", "pfValue", "pfAllocation", "pfEarned", "pfGrowth", "pfMonths", "pfUnder", "pfRolling", "pfUntouched", "pfVolatility", "pfVolLine", "pfLossLine", "pfFallChance", "pfTree", "pfTail", "pfTailHoldings", "pfCrisisPath", "pfJump", "pfFrontier", "pfMethodLines", "pfWeightsTime", "pfJumps", "pfMixPoints", "pfBet", "pfBacktest", "pfVerdict", "pfTiming", "pfCosts", "pfMoney", "pfSwitchLines", "pfPlan", "pfPlanOut", "pfSpendRates", "pfPaper"]);
registerAlternates({ pfNames: [{ label: "Every name", view: "pfNamesTable" }], pfShares: [{ label: "Every figure", view: "pfSharesTable" }], pfCorrelation: [{ label: "Tree", view: "pfTree" }] });
registerLive(["pfPaper", "pfNameLimits", "pfWhatIf", "pfScenario", "pfOrders", "pfWeights", "pfActions", "pfHoldings"]);

/** One output in its place. `card` is the question that answers it. It stays on the page when there are no rows, to say why. */
const put = (key: string, card: string, span: number, more: Partial<Item> = {}): Item => ({ keys: [key], span, opts: { card }, always: true, ...more });
/** A further picture of an answer that already has a card; the settings stay on the first. */
const also = (key: string, card: string, span: number, more: Partial<Item> = {}) => put(key, card, span, { ...more, opts: { card, second: true } });
/** Shown only when the card had an answer: a page without trades has no lots, one without strategies no names inside. */
const has = (card: string) => (r: FeatureResult) => !(r.meta as { refused?: Record<string, string> }).refused?.[card];
const traded = has("lots"), ready = has("orders");
export const OVERVIEW: Item[] = [put("value_line", "value", 8), put("actions", "actions", 4), put("guard", "guard", 4), put("holdings", "holdings", 12), put("changes", "changes", 5), put("allocation", "allocation", 7)];
const LAYOUTS: Record<string, FeatureLayout> = {
  pfoverview: { sections: [{ id: "all", label: "Overview", items: OVERVIEW }] },
  pfperformance: { sections: [
    { id: "return", label: "Return", items: [put("earned", "earned", 7), put("years", "periods", 5), put("periods", "periods", 12), put("growth", "earned", 12, { when: traded }), put("months", "months", 12), put("waiting", "waiting", 12)] },
    { id: "holdings", label: "What made it", items: [put("added", "added", 12), put("sources", "sources", 5, { when: traded }), put("untouched", "untouched", 7, { when: traded }), put("lots", "lots", 12, { when: traded }), put("quilt", "quilt", 12), put("beside", "beside", 12)] },
    { id: "income", label: "Income", items: [put("income", "income", 7, { when: has("income") }), also("income_by", "income", 5, { when: has("income") })] },
    { id: "decisions", label: "Decisions", items: [put("trade_skill", "trade_skill", 6, { when: traded }), put("sizes", "sizes", 6, { when: traded }), also("trade_list", "trade_skill", 12, { when: traded }), put("conduct", "conduct", 12, { when: traded }), put("decisions", "decisions", 12)] },
    { id: "benchmark", label: "Against the benchmark", items: [put("yardsticks", "yardsticks", 7), also("yardstick_lines", "yardsticks", 5), put("skill", "skill", 12), put("factors", "factors", 12, { when: has("factors") }), put("by_group", "by_group", 12), also("lead_line", "lead", 7), also("lead_holdings", "lead", 5), put("lead_phases", "lead", 12)] },
    { id: "falls", label: "Falls", items: [also("under", "falls", 12), put("falls", "falls", 12), put("rolling", "rolling", 12)] },
  ] },
  pfrisk: { sections: [
    { id: "causes", label: "What causes it", items: [put("risk_shares", "shares", 6), put("drivers", "drivers", 6), put("hidden", "hidden", 12), put("between", "between", 12), put("look_inside", "look_inside", 12)] },
    { id: "loss", label: "What you can lose", items: [put("loss_methods", "loss", 7), also("loss_line", "loss", 5), put("volatility_methods", "volatility", 7), also("volatility_line", "volatility", 5), put("fall_chance", "fall_chance", 12)] },
    { id: "together", label: "What moves together", items: [put("correlation", "correlation", 7), also("tail_holdings", "tail_correlation", 5), put("tail_correlation", "tail_correlation", 5), put("one_bet", "one_bet", 7), put("pair", "pair", 12)] },
    { id: "time", label: "Through time", items: [put("through", "through", 6), also("through_shares", "through", 6), put("scales", "scales", 12)] },
    { id: "hedge", label: "Hedge", items: [put("neutral", "neutral", 12)] },
    { id: "selling", label: "Selling", items: [put("selling", "selling", 12), also("selling_dry", "selling", 12)] },
    { id: "strategies", label: "Strategies", items: [put("names", "names", 7, { when: has("names") }), put("name_limits", "name_limits", 5, { when: has("together") }), put("together", "together", 12, { when: has("together") }), put("capacity", "capacity", 12, { when: has("capacity") })] },
  ], drop: ["hidden_loads", "neutral_drivers"] },
  pfstress: { sections: [
    { id: "past", label: "Past crises", items: [put("crises", "crises", 6), put("crisis_path", "crisis_path", 6), put("crisis_holdings", "crises", 12), put("replay", "replay", 7), also("replay_path", "replay", 5), put("worst", "worst", 12)] },
    { id: "own", label: "Your own", items: [put("scenario", "scenario", 6), also("scenario_fan", "scenario", 6), put("scenarios", "scenarios", 12), also("scenario_mix", "scenarios", 12, { always: false, when: (r) => Boolean((r.meta as { detail?: Record<string, { chances?: number }> }).detail?.scenarios?.chances) }), put("reverse", "reverse", 6), put("jump", "jump", 6)] },
    { id: "hedge", label: "Hedges", items: [put("hedge", "hedge", 12)] },
  ] },
  pfconstruct: { sections: [
    { id: "weights", label: "Weights", items: [put("weights", "weights", 6), put("frontier", "frontier", 6), put("method_weights", "weights", 12), also("frontier_mixes", "frontier", 12), put("why", "why", 12, { when: (r) => Object.values((r.meta as { detail?: { why?: { moved?: Record<string, number> } } }).detail?.why?.moved ?? {}).some((v) => v > 5e-4) }), put("binding", "binding", 12, { always: false }), put("how_far", "how_far", 12), put("near", "near", 12), put("result_risks", "result_risks", 12)] },
    { id: "unseen", label: "On unseen years", items: [put("methods", "methods", 12), also("method_lines", "methods", 12), put("pace", "pace", 8), put("jumps", "over_time", 4), put("weights_time", "over_time", 6), put("estimates", "estimates", 6)] },
    { id: "views", label: "Your views", items: [put("ideas", "ideas", 12)] },
    { id: "choose", label: "Choose from more", items: [put("best_mix", "best_mix", 12), also("mix_points", "best_mix", 5), put("add", "add", 7)] },
    { id: "worlds", label: "Several futures", items: [put("worlds", "worlds", 7), also("world_weights", "worlds", 5)] },
    { id: "copy", label: "Copy a fund", items: [put("copy", "copy", 6), also("copy_count", "copy", 6), also("copy_line", "copy", 12)] },
    { id: "size", label: "Size", items: [put("bet", "bet", 12)] },
  ], drop: ["frontier_points", "near_mixes"] },
  pfbacktest: { sections: [
    { id: "result", label: "Result", items: [put("bt_growth", "result", 8), put("bt_verdict", "verdict", 4), put("bt_stats", "result", 12, { view: "pfStats" }), put("bt_start_end", "start_end", 12), put("bt_beats", "beats", 12), put("bt_contest", "contest", 12), put("bt_random", "random", 12), put("bt_without", "without", 12)] },
    { id: "rules", label: "Rebalancing", items: [put("bt_rules", "rules", 12), put("bt_timing", "timing", 6), put("bt_costs", "costs", 6), put("bt_weights", "weights_time", 12)] },
    { id: "money", label: "Money and tax", items: [put("bt_money", "money", 12), put("bt_spread", "spread", 12), put("bt_into", "into", 12), put("bt_tax", "after_tax", 12)] },
    { id: "switch", label: "Rules", items: [put("bt_own", "own_rules", 12), also("bt_switch_list", "own_rules", 12), put("bt_switches", "switches", 12), also("bt_switch_lines", "switches", 12), put("bt_cut", "cutting", 12), also("bt_cut_ways", "cutting", 12)] },
    { id: "borrow", label: "Borrowing", items: [put("bt_borrow", "borrowing", 12), also("bt_borrow_levels", "borrowing", 12)] },
    { id: "history", label: "History", items: [put("bt_months", "calendar", 12), put("bt_falls", "calendar", 12), put("bt_rolling", "calendar", 12)] },
  ] },
  pfplan: { sections: [
    { id: "outlook", label: "Outlook", items: [put("plan_paths", "outlook", 8), also("plan_out", "outlook", 4), put("plan_guards", "guards", 12)] },
    { id: "phases", label: "Phases", items: [put("plan_phases", "phases", 12), also("phase_paths", "phases", 12)] },
    { id: "goals", label: "Goals", items: [put("plan_goals", "goals", 12)] },
    { id: "amounts", label: "What to take or pay", items: [put("plan_spending", "spending", 6), put("plan_saving", "saving", 6), also("plan_rates", "spending", 12)] },
    { id: "ways", label: "Ways to spend", items: [put("spend_ways", "ways", 12), also("spend_lines", "ways", 12)] },
  ] },
  pftry: { sections: [{ id: "all", label: "Try", items: [put("whatif", "whatif", 12), also("whatif_lines", "whatif", 6), also("whatif_weights", "whatif", 6)] }] },
  pfrebalance: { sections: [
    { id: "orders", label: "Orders", items: [put("orders", "orders", 12), put("check", "check", 6, { when: ready }), put("schedule", "schedule", 6, { when: ready }), put("drift", "drift", 7, { when: ready }), put("worth_it", "worth_it", 5, { when: ready })] },
    { id: "ways", label: "Ways there", items: [put("routes", "routes", 7, { when: ready }), also("route_lines", "routes", 5, { when: ready }), put("large", "large", 7), also("large_rest", "large", 5)] },
    { id: "tax", label: "Lots and tax", items: [put("lots_sold", "lots_sold", 12, { when: ready }), put("harvest", "harvest", 12, { when: ready }), also("buy_back", "harvest", 12, { when: (r) => Boolean((r.tables.buy_back as unknown[] | undefined)?.length) }), put("sale", "sale", 7), also("sale_ways", "sale", 5)] },
    { id: "accounts", label: "Accounts", items: [put("accounts", "accounts", 7), also("account_mix", "accounts", 5)] },
    { id: "paper", label: "Paper", items: [put("paper", "paper", 12), put("paper_by", "paper", 12, { when: (r) => Boolean((r.tables.paper_by as unknown[] | undefined)?.length) }), put("strategy_orders", "strategy_orders", 12, { when: has("strategy_orders") })] },
  ] },
};

/** Every card of a page with its place, for the reader's own pages. */
export const placesOf = (id: string): Item[] => LAYOUTS[id]?.sections.flatMap((s) => s.items) ?? [];
export const NAME = (id: string) => CATALOG[id]?.name ?? id;

type Raw = FeatureSpec & { settings: Record<string, Opt[]> };
const empty = (r: FeatureResult) => ({ headline: String(r.meta.headline ?? "") || null, tone: null });

export const PORTFOLIO_LAB: LabConfig = {
  id: "portfolio",
  title: "Portfolio",
  root: "/portfolio",
  base: PORTFOLIO_BASE,
  catalog: CATALOG,
  pages: PAGES,
  layouts: Object.fromEntries(Object.entries(LAYOUTS).map(([k, v]) => [k, { ...v, verdict: empty }])),
  // The portfolio is chosen once for every page, so no page has it among its settings.
  manifest: (raw) => (raw as { features: Raw[] }).features.map((f) => { Object.assign(SETTINGS, f.settings); return { ...f, inputs: f.inputs.filter((i) => i.key !== "portfolio_id") }; }),
  submit: (id, payload) => ({ path: `/feature/${id}/jobs`, body: { payload: { ...payload, portfolio_id: useActive.getState().id, ...extraNow(useActive.getState().id, id) } } }),
  contextBar: ContextBar,
  navExtra: PortfolioNav,
  fullWidth: ["home"],
  inspectorClosed: Object.keys(CATALOG),
  widgets: { against: BesideSelect, code: CodeField, file: FileField, own_goal: MeasureSelect },
  overview: { home: Home, intro: "", stages: [] },
  runLabel: () => "Run",
  useCard: usePortfolioCard,
  about: (card) => createElement(About, card),
  signal: false,
};
