import { createElement } from "react";
import { CalendarDays, Gauge, Layers, LayoutGrid, ListFilter, Scale, Share2, Waves } from "@/kit/icons";
import { About, ASK, INSIDE as TOLD, SETTINGS, usePortfolioCard, useSettings } from "@/modules/portfolio/card";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureLayout, Item } from "@/modules/research/layouts";
import { group, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import type { Opt } from "@/modules/studio/views/validate/card";
import { ask, CHOICES, payloadOf, useVol, VOL_BASE, type Common } from "./api";
import { ContextBar } from "./ContextBar";
import { INSIDE } from "./inside";
import { UniverseSelect } from "./UniverseSelect";
import { SectorSelect } from "@/modules/factors/Fields";

/** Every page is a feature with a `vo` id. The API lists its settings, its cards and how each is drawn; this file says where the cards go. */
const CATALOG: Record<string, FeatureMeta> = {
  vonow: { name: "Overview", slug: "overview", icon: LayoutGrid, question: "How nervous is the market, and is that unusual?" },
  voscreen: { name: "Screen", slug: "screen", icon: ListFilter, question: "Which names are loud or quiet for them?" },
  voname: { name: "Name", slug: "name", icon: Waves, question: "How much does this move, and how much will it?" },
  voforecast: { name: "Forecast", slug: "forecast", icon: Gauge, question: "How right is the forecast?" },
  vooptions: { name: "Options", slug: "options", icon: Layers, question: "What does the market charge for movement?" },
  voevents: { name: "Events", slug: "events", icon: CalendarDays, question: "What does this date add?" },
  votogether: { name: "Together", slug: "together", icon: Share2, question: "Do things move at once?" },
  vosize: { name: "Size", slug: "size", icon: Scale, question: "What should I do about it?" },
};
const page = (id: string): Page => ({ id, label: CATALOG[`vo${id}`].name, icon: CATALOG[`vo${id}`].icon, question: CATALOG[`vo${id}`].question, features: [`vo${id}`] });

const D = group(() => import("./Draw") as Promise<Record<string, unknown>>);
registerViews({ voDraw: D.DrawView }, ["voDraw"]);
ASK.volatility = ask;

/** One output in its place. It stays on the page when there are no rows, to say why. */
const put = (key: string, span: number, more: Partial<Item> = {}, card = key): Item => ({ keys: [key], span, opts: { card }, always: true, ...more });
/** A further picture of an answer that already has a card; the settings stay on the first. */
const also = (key: string, card: string, span: number): Item => ({ keys: [key], span, opts: { card, second: true }, always: true, when: (r: FeatureResult) => !(r.meta as { refused?: Record<string, string> }).refused?.[card] });
/** Only once a portfolio is chosen for every page. */
const mine = { when: (r: FeatureResult) => Boolean((r.meta as { run?: { payload?: { common?: Common } } }).run?.payload?.common?.portfolio) };
const LAYOUTS: Record<string, FeatureLayout> = {
  vonow: { sections: [
    { id: "now", label: "Now", items: [put("vm_barometer", 12), also("vm_parts", "vm_barometer", 6), put("vm_changed", 6), put("vm_mine", 12, mine)] },
    { id: "state", label: "State", items: [put("vm_state", 12), also("vm_state_table", "vm_state", 7), put("vm_late", 5)] },
    { id: "why", label: "Why", items: [put("vm_why", 6), also("vm_beta", "vm_why", 6), put("vm_noise", 12), put("vm_news", 12)] },
    { id: "wide", label: "Everywhere", items: [put("vm_world", 12), put("vm_breadth", 6), also("vm_sectors", "vm_breadth", 6), put("vm_map", 12)] },
    { id: "past", label: "In the past", items: [put("vm_like", 6), also("vm_like_days", "vm_like", 6), put("vm_shock", 6), also("vm_shock_days", "vm_shock", 6)] },
  ] },
  voscreen: { sections: [
    { id: "all", label: "Names", items: [put("vs_all", 12)] },
    { id: "picture", label: "Picture", items: [put("vs_cloud", 12), put("vs_groups", 6), put("vs_two", 6)] },
    { id: "changed", label: "Changed", items: [put("vs_woken", 12), put("vs_moved", 12)] },
    { id: "coiled", label: "Gone quiet", items: [put("vs_coiled", 12), also("vs_coiled_after", "vs_coiled", 12)] },
    { id: "due", label: "Results soon", items: [put("vs_due", 12)] },
    { id: "own", label: "Own or market", items: [put("vs_own", 12)] },
  ] },
  vooptions: { sections: [
    { id: "curve", label: "Curve", items: [put("vx_curve", 6), put("vx_futures", 6), also("vx_futures_table", "vx_futures", 12), put("vx_slope", 6), also("vx_slope_after", "vx_slope", 6), put("vx_family", 12)] },
    { id: "surface", label: "Surface", items: [put("vx_surface", 12), also("vx_fit", "vx_surface", 12), put("vx_smile", 6), put("vx_moves", 6), put("vx_forward", 6), put("vx_past", 6), put("vx_outcomes", 6), also("vx_chances", "vx_outcomes", 6), put("vx_follows", 6), put("vx_check", 6)] },
    { id: "premium", label: "Premium", items: [put("vx_premium", 12), also("vx_premium_years", "vx_premium", 6), also("vx_premium_eras", "vx_premium", 6), put("vx_dear", 12), put("vx_sold", 6), also("vx_sold_eras", "vx_sold", 6)] },
    { id: "funds", label: "Funds", items: [put("vx_roll", 7), also("vx_roll_years", "vx_roll", 5), put("vx_drag", 6), also("vx_drag_table", "vx_drag", 6)] },
    { id: "tail", label: "Tail", items: [put("vx_tail", 7), also("vx_tail_after", "vx_tail", 5), put("vx_price", 12)] },
  ] },
  voevents: { sections: [
    { id: "ahead", label: "Ahead", items: [put("ve_ahead", 12), put("ve_calendar", 12)] },
    { id: "results", label: "Results", items: [put("ve_results", 12), also("ve_results_table", "ve_results", 12), put("ve_others", 12)] },
    { id: "kinds", label: "Kinds of date", items: [put("ve_kinds", 12), put("ve_path", 6), also("ve_cases", "ve_path", 6), put("ve_clock", 6), put("ve_charged", 6)] },
  ] },
  votogether: { sections: [
    { id: "now", label: "Now", items: [put("vt_implied", 12), put("vt_dispersion", 6), put("vt_split", 6)] },
    { id: "pairs", label: "Pairs", items: [put("vt_average", 5), also("vt_matrix", "vt_average", 7), put("vt_pair", 7), also("vt_pair_when", "vt_pair", 5)] },
    { id: "fall", label: "In a fall", items: [put("vt_fall", 5), put("vt_calm", 7), put("vt_odd", 6), also("vt_odd_days", "vt_odd", 6)] },
    { id: "loud", label: "Loud together", items: [put("vt_loud", 12), put("vt_leads", 7), also("vt_net", "vt_leads", 5)] },
    { id: "force", label: "One force", items: [put("vt_one", 6), put("vt_contest", 6)] },
  ] },
  vosize: { sections: [
    { id: "steady", label: "Steady risk", items: [put("vz_steady", 12), also("vz_figures", "vz_steady", 7), also("vz_exposure", "vz_steady", 5), put("vz_rules", 12), put("vz_where", 12)] },
    { id: "position", label: "A position", items: [put("vz_position", 12), put("vz_kelly", 6), put("vz_drag", 6), also("vz_drag_line", "vz_drag", 12)] },
    { id: "loss", label: "Losses", items: [put("vz_limits", 5), also("vz_broken", "vz_limits", 7), put("vz_worst", 6), also("vz_worst_table", "vz_worst", 6), put("vz_protect", 12)] },
    { id: "states", label: "States", items: [put("vz_states", 7), also("vz_states_table", "vz_states", 5)] },
    { id: "budget", label: "My budget", items: [put("vz_budget", 12, mine)] },
    { id: "lines", label: "My lines", items: [put("vz_alerts", 12)] },
  ] },
  voname: { sections: [
    { id: "now", label: "Now", items: [put("v_line", 12), also("v_ahead", "v_line", 12)] },
    { id: "past", label: "Against its past", items: [put("v_cone", 6), put("v_several", 6), put("v_said", 12), put("v_long", 12)] },
    { id: "days", label: "Its days", items: [put("v_big", 7), put("v_jumps", 5), put("v_season", 6), put("v_clock", 6), put("v_night", 12)] },
    { id: "how", label: "How it behaves", items: [put("v_shock", 6), put("v_hangs", 6), put("v_sides", 6), put("v_tails", 6), also("v_tail_count", "v_tails", 6), put("v_measures", 6)] },
    { id: "why", label: "What moves it", items: [put("v_drive", 7), also("v_drive_vol", "v_drive", 5), put("v_alike", 12), put("v_adds", 12, mine)] },
  ] },
  voforecast: { sections: [
    { id: "board", label: "Scoreboard", items: [put("vw_all", 6), put("vw_direct", 6), put("vw_one", 12)] },
    { id: "ranges", label: "Ranges", items: [put("vw_held", 5), also("vw_held_line", "vw_held", 7)] },
    { id: "when", label: "Where and when", items: [put("vw_years", 6), put("vw_where", 6)] },
    { id: "inside", label: "Inside it", items: [put("vw_listens", 6), also("vw_listens_line", "vw_listens", 6), put("vw_what_if", 6), put("vw_refit", 6)] },
    { id: "yours", label: "Yours", items: [put("vw_own", 6), put("vw_implied", 6), put("vw_upload", 6), put("vw_record", 6)] },
  ] },
};
/** Every card of a page with its place, for the reader's own pages. */
export const placesOf = (id: string): Item[] => LAYOUTS[id]?.sections.flatMap((s) => s.items) ?? [];

type Raw = FeatureSpec & { settings: Record<string, Opt[]>; inside: Record<string, string[]> };
const verdict = (r: FeatureResult) => ({ headline: String(r.meta.headline ?? "") || null, tone: null });

export const VOL_LAB: LabConfig = {
  id: "volatility",
  title: "Volatility",
  root: "/volatility",
  homeFeature: "vonow",
  base: VOL_BASE,
  catalog: CATALOG,
  pages: ["screen", "name", "forecast", "options", "events", "together", "size"].map(page),
  layouts: Object.fromEntries(Object.entries(LAYOUTS).map(([k, v]) => [k, { ...v, verdict }])),
  manifest: (raw) => {
    const { features, common } = raw as { features: Raw[]; common: typeof CHOICES };
    Object.assign(CHOICES, common);
    for (const f of features) { Object.assign(SETTINGS, f.settings); Object.assign(INSIDE.all, f.inside); Object.assign(TOLD, f.inside); }
    return features;
  },
  submit: (id, payload) => ({ path: `/feature/${id}/jobs`, body: { payload: payloadOf(payload) } }),
  more: { get: () => ({ name: useVol.getState().name, chain: useVol.getState().chain, common: useVol.getState().common, settings: useSettings.getState().mine }), set: (v) => { const m = v as { name?: string; chain?: string; common?: Common; settings?: ReturnType<typeof useSettings.getState>["mine"] }; if (m.name) useVol.getState().setName(m.name); if (m.chain) useVol.getState().setChain(m.chain); useVol.setState({ common: m.common ?? {} }); if (m.settings) useSettings.setState((s) => ({ mine: { ...s.mine, ...m.settings } })); } },
  contextBar: ContextBar,
  inspectorClosed: Object.keys(CATALOG),
  overview: { home: () => createElement("div", { className: "skel pf-skel" }), intro: "", stages: [] },
  widgets: { sector: SectorSelect, universe: UniverseSelect },
  runLabel: () => "Run",
  useCard: usePortfolioCard,
  about: (card) => createElement(About, card),
  signal: false,
};
