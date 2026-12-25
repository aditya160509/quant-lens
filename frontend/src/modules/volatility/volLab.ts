import { createElement } from "react";
import { Gauge, Waves } from "@/kit/icons";
import { About, ASK, INSIDE as TOLD, SETTINGS, usePortfolioCard, useSettings } from "@/modules/portfolio/card";
import type { FeatureMeta, LabConfig, Page } from "@/modules/research/lab";
import type { FeatureLayout, Item } from "@/modules/research/layouts";
import { group, registerViews } from "@/modules/research/outputs/registry";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import type { Opt } from "@/modules/studio/views/validate/card";
import { ask, CHOICES, payloadOf, useVol, VOL_BASE, type Common } from "./api";
import { ContextBar } from "./ContextBar";
import { INSIDE } from "./inside";

/** Every page is a feature with a `vo` id. The API lists its settings, its cards and how each is drawn; this file says where the cards go. */
const CATALOG: Record<string, FeatureMeta> = {
  voname: { name: "Name", slug: "name", icon: Waves, question: "How much does this move, and how much will it?" },
  voforecast: { name: "Forecast", slug: "forecast", icon: Gauge, question: "How right is the forecast?" },
};
const page = (id: string): Page => ({ id, label: CATALOG[`vo${id}`].name, icon: CATALOG[`vo${id}`].icon, question: CATALOG[`vo${id}`].question, features: [`vo${id}`] });

const D = group(() => import("./Draw") as Promise<Record<string, unknown>>);
registerViews({ voDraw: D.DrawView }, ["voDraw"]);
ASK.volatility = ask;

/** One output in its place. It stays on the page when there are no rows, to say why. */
const put = (key: string, span: number, more: Partial<Item> = {}, card = key): Item => ({ keys: [key], span, opts: { card }, always: true, ...more });
/** A further picture of an answer that already has a card; the settings stay on the first. */
const also = (key: string, card: string, span: number): Item => ({ keys: [key], span, opts: { card, second: true }, always: true, when: (r: FeatureResult) => !(r.meta as { refused?: Record<string, string> }).refused?.[card] });
const LAYOUTS: Record<string, FeatureLayout> = {
  voname: { sections: [
    { id: "now", label: "Now", items: [put("v_line", 12), also("v_ahead", "v_line", 12)] },
    { id: "past", label: "Against its past", items: [put("v_cone", 6), put("v_several", 6), put("v_said", 12), put("v_long", 12)] },
    { id: "days", label: "Its days", items: [put("v_big", 7), put("v_jumps", 5), put("v_season", 6), put("v_clock", 6), put("v_night", 12)] },
    { id: "how", label: "How it behaves", items: [put("v_shock", 6), put("v_hangs", 6), put("v_sides", 6), put("v_tails", 6), also("v_tail_count", "v_tails", 6), put("v_measures", 6)] },
    { id: "why", label: "What moves it", items: [put("v_drive", 7), also("v_drive_vol", "v_drive", 5), put("v_alike", 7), put("v_adds", 5)] },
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
  homeFeature: "voname",
  homeLabel: "Name",
  base: VOL_BASE,
  catalog: CATALOG,
  pages: [page("forecast")],
  layouts: Object.fromEntries(Object.entries(LAYOUTS).map(([k, v]) => [k, { ...v, verdict }])),
  manifest: (raw) => {
    const { features, common } = raw as { features: Raw[]; common: typeof CHOICES };
    Object.assign(CHOICES, common);
    for (const f of features) { Object.assign(SETTINGS, f.settings); Object.assign(INSIDE.all, f.inside); Object.assign(TOLD, f.inside); }
    return features;
  },
  submit: (id, payload) => ({ path: `/feature/${id}/jobs`, body: { payload: payloadOf(payload) } }),
  more: { get: () => ({ name: useVol.getState().name, common: useVol.getState().common, settings: useSettings.getState().mine }), set: (v) => { const m = v as { name?: string; common?: Common; settings?: ReturnType<typeof useSettings.getState>["mine"] }; if (m.name) useVol.getState().setName(m.name); useVol.setState({ common: m.common ?? {} }); if (m.settings) useSettings.setState((s) => ({ mine: { ...s.mine, ...m.settings } })); } },
  contextBar: ContextBar,
  inspectorClosed: Object.keys(CATALOG),
  overview: { home: () => createElement("div", { className: "skel pf-skel" }), intro: "", stages: [] },
  runLabel: () => "Run",
  useCard: usePortfolioCard,
  about: (card) => createElement(About, card),
  signal: false,
};
