import { createElement } from "react";
import { Blend, BookOpen, FlaskConical, Layers, LayoutGrid, PieChart, ShieldCheck, Sigma } from "@/kit/icons";
import { About, ASK, INSIDE, SETTINGS, usePortfolioCard, useSettings } from "@/modules/portfolio/card";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureLayout, Item } from "@/modules/research/layouts";
import { group, registerAlternates, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import type { Opt } from "@/modules/studio/views/validate/card";
import { ask, FACTORS_BASE, useFactor, useOwn } from "./api";
import { FEATURES, useCommon, viewNow, type View } from "./shared";
import { ContextBar } from "./ContextBar";
import { FactorList, SavedPortfolio, SectorSelect } from "./Fields";

/** Every page is a feature with an `fa` id. The API lists its settings, its cards and what each column means; this file says where the cards go. */
const CATALOG: Record<string, FeatureMeta> = {
  fanow: { name: "Overview", slug: "overview", icon: LayoutGrid, question: "Which factors are working now, and is that unusual?" },
  falibrary: { name: "Library", slug: "library", icon: BookOpen, question: "Which factors are there, and which still work?" },
  fatest: { name: "Test", slug: "test", icon: FlaskConical, question: "Is my factor real?" },
  faexposure: { name: "Exposure", slug: "exposure", icon: PieChart, question: "Which factors am I betting on, and did they pay?" },
  farisk: { name: "Risk model", slug: "risk", icon: ShieldCheck, question: "How much could it move, and is that right?" },
  facombine: { name: "Combine", slug: "combine", icon: Blend, question: "Which mix of factors, and should it change?" },
  fahidden: { name: "Hidden factors", slug: "hidden", icon: Sigma, question: "What moves these names that nobody named?" },
  fafactor: { name: "Factor", slug: "factor", icon: Layers, question: "What is this factor, and does it still work?" },
};
const page = (id: string): Page => ({ id, label: CATALOG[`fa${id}`].name, icon: CATALOG[`fa${id}`].icon, question: CATALOG[`fa${id}`].question, features: [`fa${id}`] });

const D = group(() => import("./views/Deep") as Promise<Record<string, unknown>>);
const U = group(() => import("./views/Unseen") as Promise<Record<string, unknown>>);
const W = group(() => import("./views/Watch") as Promise<Record<string, unknown>>);
const K = group(() => import("./views/Holdings") as Promise<Record<string, unknown>>);
const C = group(() => import("./views/Combine") as Promise<Record<string, unknown>>);
const R = group(() => import("./views/Risk") as Promise<Record<string, unknown>>);
const T = group(() => import("./views/Test") as Promise<Record<string, unknown>>);
const N = group(() => import("./views/Now") as Promise<Record<string, unknown>>), L = group(() => import("./views/Library") as Promise<Record<string, unknown>>), F = group(() => import("./views/Factor") as Promise<Record<string, unknown>>), E = group(() => import("./views/Exposure") as Promise<Record<string, unknown>>), H = group(() => import("./views/Hidden") as Promise<Record<string, unknown>>);
registerViews({
  faRanked: N.RankedView, faQuilt: N.QuiltView, faSwings: N.SwingsView, faLinks: N.LinksView, faTurned: N.TurnedView, faSeason: N.SeasonView, faRoom: N.RoomView, faCrowd: N.CrowdView,
  faAll: L.AllView, faMap: L.MapView, faByTheme: L.ByThemeView,
  faGrowth: F.GrowthView, faRecord: F.RecordView, faRecordTable: F.RecordTable, faGroups: F.GroupsView, faSides: F.SidesView, faNames: F.NamesView, faCame: F.CameView, faWays: F.WaysView, faChoice: F.ChoiceView,
  faFading: F.FadingView, faTrading: F.TradingView, faLess: F.LessView, faWhere: F.WhereView, faAdds: F.AddsView, faTwin: F.TwinView, faTwinYears: F.TwinYears, faAlike: F.AlikeView, faThemes: F.ThemesView,
  faLoads: U.LoadsView, faTracedLines: U.TracedLines, faFoundSince: U.SinceTable, faChange: U.ChangeView, faSectorFirst: U.SectorFirst, faPriced: U.PricedView, faPricedLine: U.PricedLine, faOne: U.OneView, faOneTrades: U.OneTrades, faKnots: U.KnotsView, faNamed: U.NamedView, faKinds: U.KindsView,
  faYears: D.YearsView, faCosts: D.CostsView, faRoomFor: D.RoomView, faPure: D.PureView, faPureTable: D.PureTable, faWorld: D.WorldView, faFollow: D.FollowView, faStory: D.StoryView, faCompare: D.CompareView, faCompareLine: D.CompareLine, faTwinWhy: D.TwinWhy, faThemeLinks: D.ThemeLinks, faSpace: D.SpaceView, faFiles: D.FilesView, faChanged: D.ChangedView, faChecks: D.ChecksView, faJumps: D.JumpsView, faFailed: D.FailedView,
  faStrength: H.StrengthView, faWhat: H.WhatView, faSectors: H.SectorsView, faNamesMap: H.NamesMap, faFew: H.FewView, faGrip: H.GripView, faStretched: H.StretchedView, faTraded: H.TradedView, faTradedYears: H.TradedYears, faLeftPairs: H.LeftPairs,
  faLeads: W.LeadsView, faLengths: W.LengthsView, faCheap: W.CheapView, faCheapLine: W.CheapLine, faMine: W.MineView, faNews: W.NewsView, faAlerts: W.AlertsView, faBefore: W.BeforeView, faBeforeEach: W.BeforeEach, faCaught: W.CaughtView, faHeld: W.HeldView,
  faLedger: K.LedgerView, faLedgerLine: K.LedgerLine, faRiskNames: K.RiskNames, faFrom: K.FromView, faWithin: K.WithinView, faBets: K.BetsView, faOff: K.OffView, faOffLeft: K.OffLeft, faOffLine: K.OffLine, faMoved: K.MovedView, faFunds: K.FundsView, faShare: K.ShareView, faShareLine: K.ShareLine,
  faDry: K.DryView, faBaskets: K.BasketsView, faSeveral: K.SeveralView, faSeveralRisk: K.SeveralRisk, faGoal: K.GoalView, faGoalLeft: K.GoalLeft,
  faMix: C.MixView, faFixed: C.FixedView, faMixNow: C.MixNow, faTiming: C.TimingView, faTimingTable: C.TimingTable, faLead: C.LeadView, faTiltNow: C.TiltNow, faScaling: C.ScalingView, faScale: C.ScaleView, faStates: C.StatesView, faChance: C.ChanceView, faSpells: C.SpellsView,
  faEvents: C.EventsView, faCases: C.CasesView, faEconomy: C.EconomyView, faCorners: C.CornersView, faHold: C.HoldView, faLean: C.LeanView, faModes: C.ModesView, faOrders: C.OrdersView, faOrder: C.OrderView, faOrderTable: C.OrderTable, faMoney: C.MoneyView,
  faRiskNow: R.RiskNow, faRiskRight: R.RiskRight, faRiskCheck: R.RiskCheck, faRiskYears: R.RiskYears, faRiskCrises: R.RiskCrises, faRiskModels: R.RiskModels, faRiskExplains: R.RiskExplains, faRiskSaid: R.RiskSaid, faRiskFactors: R.RiskFactors, faRiskMisses: R.RiskMisses,
  faRiskShock: R.RiskShock, faRiskShockBy: R.RiskShockBy, faRiskPast: R.RiskPast, faRiskBack: R.RiskBack, faRiskDays: R.RiskDays, faRiskAfter: R.RiskAfter, faRiskBudget: R.RiskBudget,
  faVerdict: T.VerdictView, faTestGroups: T.TestGroups, faSteps: T.StepsView, faTestGrowth: T.TestGrowth, faTestYears: T.TestYears, faTestRolling: T.TestRolling, faRandom: T.RandomView, faDayLuck: T.DaysView, faTestAlike: T.TestAlike, faTestAdds: T.TestAdds, faTestBeside: T.BesideView,
  faAgree: T.AgreeView, faAgreeKinds: T.KindsView, faTwoWay: T.TwoView, faTestNames: T.TestNames, faSmooth: T.SmoothView, faMixes: T.MixesView, faMixWeights: T.MixWeights, faMany: T.ManyView, faSince: T.SinceView,
  faExposure: E.ExposureView, faStyles: E.StylesView, faHolds: E.HoldsView, faBoth: E.BothView, faSplit: E.SplitView, faSplitLine: E.SplitLine, faExposureTime: E.ExposureTime, faMacro: E.MacroView,
}, ["faTracedLines", "faChange", "faSectorFirst", "faPriced", "faPricedLine", "faOne", "faNamed", "faYears", "faCosts", "faRoomFor", "faPure", "faWorld", "faFollow", "faCompareLine", "faTwinWhy", "faThemeLinks", "faSpace", "faLengths", "faCheapLine", "faBefore", "faLedgerLine", "faFrom", "faWithin", "faOffLine", "faShareLine", "faDry", "faSeveral", "faMix", "faTiming", "faLead", "faScale", "faChance", "faEvents", "faOrder", "faMoney", "faRiskRight", "faRiskCheck", "faRiskYears", "faRiskCrises", "faRiskExplains", "faRiskSaid", "faRiskAfter", "faTestGroups", "faTestGrowth", "faTestYears", "faTestRolling", "faRandom", "faDayLuck", "faTestBeside", "faAgree", "faAgreeKinds", "faTwoWay", "faMixWeights", "faSince", "faStrength", "faSectors", "faNamesMap", "faGrip", "faTraded", "faExposure", "faHolds", "faSplitLine", "faExposureTime", "faMacro", "faLinks", "faSeason", "faMap", "faGrowth", "faRecord", "faGroups", "faSides", "faWays", "faFading", "faTrading", "faWhere", "faAdds", "faTwin", "faTwinYears"]);
registerAlternates({ faTiming: [{ label: "Every figure", view: "faTimingTable" }], faRecord: [{ label: "Every figure", view: "faRecordTable" }] });
Object.assign(INSIDE, { fh_loads: ["turn"], fh_one: ["name"], fl_compare: ["with_"], fe_ledger: ["span"], fe_bets: ["meant"], fe_off: ["factor"], fe_share: ["name"], fe_baskets: ["baskets"], fe_goal: ["want"], fc_hold: ["mode"], fc_events: ["what", "factor", "dates"], fr_shock: ["moves"], fr_budget: ["budget"], ft_two: ["by", "factor"], ft_many: ["list"], fl_where: ["by"], fl_growth: ["since"], f_ranked: ["span", "start", "end", "pin"], f_cheap: ["factor"], f_mine: ["portfolio", "days"], f_news: ["since"], f_alerts: ["kept"], f_caught: ["portfolio"], f_quilt: ["by"], fl_all: ["where"], fe_styles: ["by"], fe_split: ["span"], fe_time: ["factor"] });
ASK.factors = ask;

/** One output in its place. `card` is the question that answers it. It stays on the page when there are no rows, to say why. */
const put = (key: string, span: number, more: Partial<Item> = {}, card = key): Item => ({ keys: [key], span, opts: { card }, always: true, ...more });
/** A further picture of an answer that already has a card; the settings stay on the first. */
const also = (key: string, card: string, span: number, more: Partial<Item> = {}): Item => ({ keys: [key], span, opts: { card, second: true }, always: true, ...more });
/** Left out where the factor is one this app does not build: a published record has no names in it. */
const built = (r: FeatureResult) => Boolean((r.meta as { factor?: { ours: boolean } }).factor?.ours);
const own = { when: built };
/** A line the reader brought or kept has no paper behind it. */
const theirs = { when: (r: FeatureResult) => !/^(file|hidden):/.test((r.meta as { factor?: { key: string } }).factor?.key ?? "") };
const mixed = { when: (r: FeatureResult) => !(r.meta as { refused?: Record<string, string> }).refused?.ft_mixes };
/** Settings of Test and Combine that their own bars hold, so the panel leaves them out. */
const IN_BAR = new Set(["idea", "parts", "formula", "file", "mix", "factors", "fixed"]);
const LAYOUTS: Record<string, FeatureLayout> = {
  fanow: { sections: [
    { id: "now", label: "Now", items: [put("f_ranked", 12), put("f_mine", 6), put("f_news", 6), put("f_quilt", 12)] },
    { id: "lead", label: "Leaders", items: [put("f_lead", 12)] },
    { id: "cheap", label: "Cheap or dear", items: [put("f_cheap", 7), also("f_cheap_line", "f_cheap", 5)] },
    { id: "risk", label: "Risk", items: [put("f_swings", 6), put("f_room", 6), put("f_lengths", 12)] },
    { id: "crowd", label: "Crowding", items: [put("f_crowd", 12), put("f_before", 5), also("f_before_each", "f_before", 7), put("f_caught", 12), put("f_held", 12, { when: (r) => Boolean(r.tables.f_held) })] },
    { id: "links", label: "Links", items: [put("f_links", 12), also("f_turned", "f_links", 12)] },
    { id: "season", label: "Months", items: [put("f_season", 12)] },
    { id: "lines", label: "My lines", items: [put("f_alerts", 12)] },
  ] },
  falibrary: { sections: [{ id: "all", label: "List", items: [put("fl_all", 12)] }, { id: "after", label: "After publication", items: [also("fl_map", "fl_all", 7), also("fl_themes_all", "fl_all", 5)] }, { id: "links", label: "Themes", items: [put("fl_links", 12), also("fl_space", "fl_links", 12)] }, { id: "data", label: "Data", items: [put("fl_files", 12), also("fl_changed", "fl_files", 12), put("fl_checks", 12), also("fl_jumps", "fl_checks", 12), also("fl_failed", "fl_checks", 12)] }] },
  fatest: { sections: [
    { id: "verdict", label: "Verdict", items: [put("ft_verdict", 5), put("ft_groups", 7), put("ft_since", 12, { when: (r) => Boolean((r.meta as { run?: { payload?: { idea?: string } } }).run?.payload?.idea) })] },
    { id: "record", label: "Record", items: [put("ft_growth", 12), also("ft_years", "ft_growth", 6), also("ft_rolling", "ft_growth", 6)] },
    { id: "luck", label: "Luck", items: [put("ft_random", 6), put("ft_days", 6)] },
    { id: "new", label: "Is it new?", items: [put("ft_alike", 6), put("ft_adds", 6), also("ft_beside", "ft_adds", 12)] },
    { id: "strength", label: "Strength", items: [put("ft_agree", 7), also("ft_kinds", "ft_agree", 5), put("ft_two", 12)] },
    { id: "names", label: "Names", items: [put("ft_names", 12)] },
    { id: "build", label: "How it is built", items: [put("ft_steps", 6), put("ft_smooth", 6), put("ft_mixes", 6, mixed), also("ft_weights", "ft_mixes", 6, mixed)] },
    { id: "many", label: "Many at once", items: [put("ft_many", 12)] },
  ] },
  faexposure: { sections: [
    { id: "now", label: "Exposure", items: [put("fe_returns", 6), put("fe_styles", 6), also("fe_holds", "fe_styles", 12)] },
    { id: "bets", label: "Bets", items: [put("fe_bets", 6), put("fe_off", 6), also("fe_off_line", "fe_off", 6), also("fe_off_left", "fe_off", 6), put("fe_goal", 6), also("fe_goal_left", "fe_goal", 6)] },
    { id: "earned", label: "What it earned", items: [put("fe_ledger", 5), also("fe_ledger_line", "fe_ledger", 7), put("fe_split", 5), also("fe_split_line", "fe_split", 7)] },
    { id: "where", label: "Where it comes from", items: [put("fe_names", 6), put("fe_moved", 6), also("fe_from", "fe_names", 12), put("fe_sector", 12)] },
    { id: "share", label: "One share", items: [put("fe_share", 6), also("fe_share_line", "fe_share", 6)] },
    { id: "beside", label: "Beside others", items: [put("fe_funds", 6), also("fe_several_risk", "fe_several", 6), put("fe_several", 12)] },
    { id: "time", label: "Through time", items: [put("fe_time", 12)] },
    { id: "both", label: "Checks", items: [put("fe_both", 6), put("fe_macro", 6), put("fe_dry", 6), put("fe_baskets", 6)] },
  ] },
  farisk: { sections: [
    { id: "now", label: "Now", items: [put("fr_now", 7), put("fr_budget", 5), put("fr_right", 12)] },
    { id: "whatif", label: "What if", items: [put("fr_shock", 6), also("fr_shock_by", "fr_shock", 6), put("fr_back", 5), put("fr_past", 7)] },
    { id: "like", label: "Days like now", items: [also("fr_days_all", "fr_days", 7), put("fr_days", 5)] },
    { id: "check", label: "Is the model right?", items: [put("fr_check", 6), put("fr_models", 6), also("fr_years", "fr_check", 12), also("fr_crises", "fr_check", 12)] },
    { id: "factors", label: "Factors", items: [also("fr_factors", "fr_explains", 12), put("fr_explains", 12), also("fr_said", "fr_explains", 6), put("fr_misses", 6)] },
  ] },
  facombine: { sections: [
    { id: "mix", label: "The mix", items: [put("fc_mix", 12), also("fc_fixed", "fc_mix", 7), also("fc_weights", "fc_mix", 5)] },
    { id: "timing", label: "Should it change?", items: [put("fc_timing", 6), also("fc_now", "fc_timing", 6), also("fc_lead", "fc_timing", 12), put("fc_swings", 7), also("fc_scale", "fc_swings", 5)] },
    { id: "when", label: "When", items: [put("fc_economy", 8), also("fc_corners", "fc_economy", 4), put("fc_states", 5), also("fc_chance", "fc_states", 7), also("fc_spells", "fc_states", 12), put("fc_events", 7), also("fc_cases", "fc_events", 5)] },
    { id: "names", label: "Names", items: [also("fc_modes", "fc_hold", 7), also("fc_lean", "fc_hold", 5), put("fc_hold", 12)] },
    { id: "orders", label: "Orders", items: [put("fc_orders", 12)] },
    { id: "money", label: "Money", items: [put("fc_money", 12), put("fc_order", 7), also("fc_order_table", "fc_order", 5)] },
  ] },
  fahidden: { sections: [
    { id: "count", label: "Factors", items: [put("fh_strength", 12), put("fh_what", 12), also("fh_sectors", "fh_what", 6), put("fh_map", 6), put("fh_named", 6), put("fh_sector_first", 6), put("fh_kinds", 12)] },
    { id: "every", label: "Every name", items: [put("fh_loads", 12)] },
    { id: "time", label: "Through time", items: [put("fh_lines", 7), also("fh_since", "fh_lines", 5), put("fh_grip", 7), put("fh_change", 5)] },
    { id: "enough", label: "Of use", items: [put("fh_few", 5), put("fh_priced", 7), also("fh_priced_line", "fh_priced", 12)] },
    { id: "left", label: "What is left", items: [put("fh_left", 12), put("fh_one", 7), also("fh_one_trades", "fh_one", 5), put("fh_pairs", 12), put("fh_groups", 12)] },
    { id: "trade", label: "Trading it", items: [put("fh_traded", 8), also("fh_traded_years", "fh_traded", 4)] },
  ] },
  fafactor: { sections: [
    { id: "record", label: "Record", items: [put("fl_growth", 12), put("fl_record", 7), put("fl_where", 5), put("fl_years", 12)] },
    { id: "story", label: "Story", items: [put("fl_story", 12, theirs)] },
    { id: "world", label: "Countries", items: [put("fl_world", 12, theirs)] },
    { id: "groups", label: "Groups", items: [put("fl_groups", 6, own), put("fl_sides", 6, own), put("fl_fading", 12, own)] },
    { id: "names", label: "Names", items: [put("fl_names", 7, own), also("fl_came", "fl_names", 5, own)] },
    { id: "trading", label: "Trading", items: [put("fl_trading", 7, own), also("fl_less", "fl_trading", 5, own), put("fl_costs", 7, own), also("fl_band", "fl_trading", 5, own), put("fl_room", 12, own)] },
    { id: "ways", label: "Ways to build it", items: [put("fl_ways", 12, own), also("fl_choice", "fl_ways", 12, own)] },
    { id: "others", label: "Beside others", items: [put("fl_adds", 6), put("fl_funds", 6), put("fl_alike", 6), also("fl_themes", "fl_alike", 6), put("fl_twin", 5, own), also("fl_twin_line", "fl_twin", 7, own), also("fl_twin_why", "fl_twin", 12, { when: (r) => Boolean((r.tables.fl_twin_why as unknown[] | undefined)?.length) }), put("fl_pure", 12, own), also("fl_pure_table", "fl_pure", 12, own)] },
    { id: "compare", label: "Compare", items: [put("fl_compare", 12), also("fl_compare_line", "fl_compare", 12)] },
  ] },
};

/** What a page is asked with: its settings, what it is about, and the names and days set for every page. */
export const payloadOf = (id: string, form: Record<string, unknown>) => ({ ...form, ...viewNow(), ...(id === "fafactor" ? { factor: useFactor.getState().id } : id === "fatest" ? { idea: useOwn.getState().id } : {}) });
/** Every card of a page with its place, for the reader's own pages. */
export const placesOf = (id: string): Item[] => LAYOUTS[id]?.sections.flatMap((s) => s.items) ?? [];

type Raw = FeatureSpec & { settings: Record<string, Opt[]> };
const verdict = (r: FeatureResult) => ({ headline: String(r.meta.headline ?? "") || null, tone: null });

export const FACTORS_LAB: LabConfig = {
  id: "factors",
  title: "Factors",
  root: "/factors",
  homeFeature: "fanow",
  base: FACTORS_BASE,
  catalog: CATALOG,
  pages: [page("library"), page("factor"), page("test"), page("exposure"), page("risk"), page("combine"), page("hidden")],
  layouts: Object.fromEntries(Object.entries(LAYOUTS).map(([k, v]) => [k, { ...v, verdict }])),
  manifest: (raw) => { FEATURES.all = (raw as { features: Raw[] }).features; return (raw as { features: Raw[] }).features.map((f) => { Object.assign(SETTINGS, f.settings); return f.id === "fatest" || f.id === "facombine" ? { ...f, inputs: f.inputs.map((i) => (IN_BAR.has(i.key) ? { ...i, depends_on: { field: "in_bar", values: ["shown"] } } : i)) } : f; }); },
  // The factor is chosen on its page, so it is not among the settings.
  submit: (id, payload) => ({ path: `/feature/${id}/jobs`, body: { payload: payloadOf(id, payload) } }),
  more: { get: () => ({ factor: useFactor.getState().id, idea: useOwn.getState().id, view: useCommon.getState().view, settings: useSettings.getState().mine }), set: (v) => { const m = v as { factor?: string; idea?: string; view?: View; settings?: ReturnType<typeof useSettings.getState>["mine"] }; if (m.factor) useFactor.getState().set(m.factor); useOwn.getState().set(m.idea ?? ""); useCommon.setState({ view: m.view ?? {} }); if (m.settings) useSettings.setState((s) => ({ mine: { ...s.mine, ...m.settings } })); } },
  contextBar: ContextBar,
  inspectorClosed: Object.keys(CATALOG),
  overview: { home: () => createElement("div", { className: "skel pf-skel" }), intro: "", stages: [] },
  widgets: { portfolio_id: SavedPortfolio, of: SectorSelect, sector: SectorSelect, have: FactorList, out_factors: FactorList, factors: FactorList },
  runLabel: () => "Run",
  useCard: usePortfolioCard,
  about: (card) => createElement(About, card),
  signal: false,
};
