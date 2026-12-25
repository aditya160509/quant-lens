import { createElement } from "react";
import { BookOpen, Layers, LayoutGrid } from "@/kit/icons";
import { About, ASK, INSIDE, SETTINGS, usePortfolioCard } from "@/modules/portfolio/card";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureLayout, Item } from "@/modules/research/layouts";
import { group, registerAlternates, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import type { Opt } from "@/modules/studio/views/validate/card";
import { ask, FACTORS_BASE, useFactor } from "./api";
import { ContextBar } from "./ContextBar";

/** Every page is a feature with an `fa` id. The API lists its settings, its cards and what each column means; this file says where the cards go. */
const CATALOG: Record<string, FeatureMeta> = {
  fanow: { name: "Overview", slug: "overview", icon: LayoutGrid, question: "Which factors are working now, and is that unusual?" },
  falibrary: { name: "Library", slug: "library", icon: BookOpen, question: "Which factors are there, and which still work?" },
  fafactor: { name: "Factor", slug: "factor", icon: Layers, question: "What is this factor, and does it still work?" },
};
const page = (id: string): Page => ({ id, label: CATALOG[`fa${id}`].name, icon: CATALOG[`fa${id}`].icon, question: CATALOG[`fa${id}`].question, features: [`fa${id}`] });

const N = group(() => import("./views/Now") as Promise<Record<string, unknown>>), L = group(() => import("./views/Library") as Promise<Record<string, unknown>>), F = group(() => import("./views/Factor") as Promise<Record<string, unknown>>);
registerViews({
  faRanked: N.RankedView, faQuilt: N.QuiltView, faSwings: N.SwingsView, faLinks: N.LinksView, faTurned: N.TurnedView, faSeason: N.SeasonView, faRoom: N.RoomView, faCrowd: N.CrowdView,
  faAll: L.AllView, faMap: L.MapView, faByTheme: L.ByThemeView,
  faGrowth: F.GrowthView, faRecord: F.RecordView, faRecordTable: F.RecordTable, faGroups: F.GroupsView, faSides: F.SidesView, faNames: F.NamesView, faCame: F.CameView, faWays: F.WaysView, faChoice: F.ChoiceView,
  faFading: F.FadingView, faTrading: F.TradingView, faLess: F.LessView, faWhere: F.WhereView, faAdds: F.AddsView, faTwin: F.TwinView, faTwinYears: F.TwinYears, faAlike: F.AlikeView, faThemes: F.ThemesView,
}, ["faLinks", "faSeason", "faMap", "faGrowth", "faRecord", "faGroups", "faSides", "faWays", "faFading", "faTrading", "faWhere", "faAdds", "faTwin", "faTwinYears"]);
registerAlternates({ faRecord: [{ label: "Every figure", view: "faRecordTable" }] });
Object.assign(INSIDE, { fl_where: ["by"], fl_growth: ["since"], f_ranked: ["span"], f_quilt: ["by"], fl_all: ["where"] });
ASK.factors = ask;

/** One output in its place. `card` is the question that answers it. It stays on the page when there are no rows, to say why. */
const put = (key: string, span: number, more: Partial<Item> = {}, card = key): Item => ({ keys: [key], span, opts: { card }, always: true, ...more });
/** A further picture of an answer that already has a card; the settings stay on the first. */
const also = (key: string, card: string, span: number, more: Partial<Item> = {}): Item => ({ keys: [key], span, opts: { card, second: true }, always: true, ...more });
/** Left out where the factor is one this app does not build: a published record has no names in it. */
const built = (r: FeatureResult) => Boolean((r.meta as { factor?: { ours: boolean } }).factor?.ours);
const own = { when: built };
const LAYOUTS: Record<string, FeatureLayout> = {
  fanow: { sections: [
    { id: "now", label: "Now", items: [put("f_ranked", 12), put("f_quilt", 12)] },
    { id: "risk", label: "Risk", items: [put("f_swings", 6), put("f_room", 6), put("f_crowd", 12)] },
    { id: "links", label: "Links", items: [put("f_links", 12), also("f_turned", "f_links", 12)] },
    { id: "season", label: "Months", items: [put("f_season", 12)] },
  ] },
  falibrary: { sections: [{ id: "all", label: "List", items: [put("fl_all", 12)] }, { id: "after", label: "After publication", items: [also("fl_map", "fl_all", 7), also("fl_themes_all", "fl_all", 5)] }] },
  fafactor: { sections: [
    { id: "record", label: "Record", items: [put("fl_growth", 12), put("fl_record", 7), put("fl_where", 5)] },
    { id: "groups", label: "Groups", items: [put("fl_groups", 6, own), put("fl_sides", 6, own), put("fl_fading", 12, own)] },
    { id: "names", label: "Names", items: [put("fl_names", 7, own), also("fl_came", "fl_names", 5, own)] },
    { id: "trading", label: "Trading", items: [put("fl_trading", 7, own), also("fl_less", "fl_trading", 5, own)] },
    { id: "ways", label: "Ways to build it", items: [put("fl_ways", 12, own), also("fl_choice", "fl_ways", 12, own)] },
    { id: "others", label: "Beside others", items: [put("fl_adds", 6), also("fl_themes", "fl_alike", 6), put("fl_alike", 12), put("fl_twin", 5, own), also("fl_twin_line", "fl_twin", 7, own)] },
  ] },
};

type Raw = FeatureSpec & { settings: Record<string, Opt[]> };
const verdict = (r: FeatureResult) => ({ headline: String(r.meta.headline ?? "") || null, tone: null });

export const FACTORS_LAB: LabConfig = {
  id: "factors",
  title: "Factors",
  root: "/factors",
  homeFeature: "fanow",
  base: FACTORS_BASE,
  catalog: CATALOG,
  pages: [page("library"), page("factor")],
  layouts: Object.fromEntries(Object.entries(LAYOUTS).map(([k, v]) => [k, { ...v, verdict }])),
  manifest: (raw) => (raw as { features: Raw[] }).features.map((f) => { Object.assign(SETTINGS, f.settings); return f; }),
  // The factor is chosen on its page, so it is not among the settings.
  submit: (id, payload) => ({ path: `/feature/${id}/jobs`, body: { payload: id === "fafactor" ? { ...payload, factor: useFactor.getState().id } : payload } }),
  contextBar: ContextBar,
  inspectorClosed: Object.keys(CATALOG),
  overview: { home: () => createElement("div", { className: "skel pf-skel" }), intro: "", stages: [] },
  runLabel: () => "Run",
  useCard: usePortfolioCard,
  about: (card) => createElement(About, card),
  signal: false,
};
