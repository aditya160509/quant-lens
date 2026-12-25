"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { syncPart } from "@/modules/research/cardSync";
import type { Item } from "@/modules/research/layouts";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import { CardSettings, type Opt } from "@/modules/studio/views/validate/card";
import { call } from "./api";

type Values = Record<string, unknown>;
export type Meta = { detail: Record<string, unknown>; refused: Record<string, string>; as_of: string; at: number; took: Record<string, number>; portfolio: { id: string; name: string; updated: number; value: number; benchmark: string; benchmark_name: string }; run: { page: string; payload: Values } };
export const metaOf = (r: FeatureResult) => r.meta as unknown as Meta;

/** Settings of each card as the page lists them, filled when the pages are read. */
export const SETTINGS: Record<string, Opt[]> = {};
/** Cards whose settings name holdings, so each portfolio keeps its own. */
const OWN = new Set(["whatif", "scenario", "by_group", "drivers", "pair", "between", "large", "worlds", "sale", "accounts"]);
const keyOf = (card: string, r: FeatureResult, at = "") => `${at ? `${at}:` : ""}${OWN.has(card) ? `${metaOf(r).portfolio.id}:` : ""}${card}`;
/** Where a card stands on a page of the reader's own: it keeps its settings there, and starts from what the page was given for all of them. */
export const CardPlace = createContext<{ at: string; defaults: Values }>({ at: "", defaults: {} });
const startOf = (opts: Opt[], given: Values) => Object.fromEntries(opts.map((o) => [o.key, given[o.key] ?? o.default]));

/** What the reader set on each card, kept between runs and devices. */
export const useSettings = create<{ mine: Record<string, Values>; set: (key: string, v: Values | null) => void }>()(persist((set) => ({
  mine: {}, set: (key, v) => set((s) => ({ mine: v && Object.keys(v).length ? { ...s.mine, [key]: v } : Object.fromEntries(Object.entries(s.mine).filter(([k]) => k !== key)) })),
}), { name: "portfolio-card-settings", storage: createJSONStorage(() => localStorage) }));
syncPart("portfolio", { get: () => useSettings.getState().mine, set: (mine: never) => useSettings.setState({ mine }), subscribe: useSettings.subscribe, empty: (v: object) => !Object.keys(v).length });

/** The portfolio whose trial every page shows in place of what is held. It lasts until the tab closes. */
export const useTrial = create<{ on: string | null; show: (id: string | null) => void }>()(persist((set) => ({ on: null, show: (on) => set({ on }) }), { name: "portfolio-trial", storage: createJSONStorage(() => sessionStorage) }));
/** The weights being tried on a portfolio, when they are shown on every page. */
export const draftOf = (id: string | null, on: string | null, mine: Record<string, Values>) => (id && on === id ? String(mine[`${id}:whatif`]?.weights ?? "") : "");
/** What to show of a portfolio on every page: the holdings that pass, and what to compare them with. */
export type Slice = { group?: string[]; account?: string[]; tag?: string[]; ref?: string[]; age?: string[]; against?: string; since?: string; until?: string };
type Views = { /** Every sum as a share of the portfolio. */ hide: boolean; setHide: (hide: boolean) => void; now: Record<string, Slice>; kept: { name: string; slice: Slice }[]; set: (id: string, s: Slice) => void; keep: (name: string, s: Slice) => void; forget: (name: string) => void };
export const useSlices = create<Views>()(persist((set) => ({
  hide: false, setHide: (hide) => set({ hide }), now: {}, kept: [],
  set: (id, slice) => set((s) => ({ now: { ...s.now, [id]: slice } })),
  keep: (name, slice) => set((s) => ({ kept: [...s.kept.filter((k) => k.name !== name), { name, slice }].slice(-30) })),
  forget: (name) => set((s) => ({ kept: s.kept.filter((k) => k.name !== name) })),
}), { name: "portfolio-slices", storage: createJSONStorage(() => localStorage) }));
syncPart("portfolio_views", { get: () => useSlices.getState().kept, set: (kept: never) => useSlices.setState({ kept }), subscribe: useSlices.subscribe, empty: (v: unknown[]) => !v.length });
/** What is asked of the server beside the portfolio itself: weights being tried, a filter, another benchmark. */
export type Extra = { draft?: string; slice?: string; against_all?: string; since?: string; until?: string };
export const extraOf = (id: string | null, feature: string, on: string | null, mine: Record<string, Values>, now: Record<string, Slice>): Extra => {
  const draft = feature === "pftry" ? "" : draftOf(id, on, mine), { against, since, until, ...rest } = (id && now[id]) || {}, some = Object.fromEntries(Object.entries(rest).filter(([, v]) => v?.length));
  return { ...(draft ? { draft } : {}), ...(Object.keys(some).length ? { slice: JSON.stringify(some) } : {}), ...(against ? { against_all: against } : {}), ...(since ? { since } : {}), ...(until ? { until } : {}) };
};
export const extraNow = (id: string | null, feature: string) => extraOf(id, feature, useTrial.getState().on, useSettings.getState().mine, useSlices.getState().now);
export const useExtra = (id: string | null, feature: string): Extra => { const on = useTrial((s) => s.on), mine = useSettings((s) => s.mine), now = useSlices((s) => s.now), text = JSON.stringify(extraOf(id, feature, on, mine, now)); return useMemo(() => JSON.parse(text) as Extra, [text]); };

/** Cards that follow a hand: asked while it moves, not once it rests. */
const LIVE = new Set(["whatif"]);
const NONE: Values = {}, same = (a: unknown, b: unknown) => a === b || (typeof a === "number" && typeof b === "number" && Math.abs(a - b) < 1e-9);

/** The settings of one card from inside it, for controls that are part of the card itself. */
export function useOptions(card: string, result: FeatureResult): [Values, (change: Values) => void, (() => void) | null] {
  const place = useContext(CardPlace), key = keyOf(card, result, place.at), mine = useSettings((s) => s.mine[key]) ?? NONE, set = useSettings((s) => s.set), opts = SETTINGS[card] ?? [];
  const start: Values = startOf(opts, place.defaults), now = { ...start, ...mine };
  return [now, (change) => { const next = { ...now, ...change }; set(key, Object.fromEntries(Object.entries(next).filter(([k, v]) => !same(v, start[k])))); }, Object.keys(mine).length ? () => set(key, null) : null];
}

type Answered = { tables: FeatureResult["tables"]; charts: FeatureResult["charts"]; detail: Values; options: Values; took: number };
/** Settings a card shows in its own body, so its menu leaves them out. */
const INSIDE: Record<string, string[]> = { random: ["of"], own_rules: ["rules"], neutral: ["own", "with_"], large: ["holding"], ways: ["futures"], pair: ["first", "second"], between: ["start", "end"], replay: ["start", "end", "chain"], scenarios: ["chances"], whatif: ["weights", "locked", "give"], holdings: ["by", "then"], waiting: ["yearly"], through: ["what", "as_"], lead: ["months"], scales: ["marks"], income: ["by"], worlds: ["sets"], sale: ["holding", "money"], money: ["start", "monthly", "streams"], spread: ["years"], beats: ["other"], contest: ["by", "which"], accounts: ["terms", "yields"], copy: ["fund", "count"], scenario: ["shocks", "follow", "level", "swings", "length", "back", "back_days"], by_group: ["against"], drivers: ["of"], over_time: ["method"], value: ["period"], changes: ["since"], untouched: ["start"], start_end: ["show"], lots: ["show"], rolling: ["what"], fall_chance: ["fall"], crisis_path: ["crisis"], reverse: ["loss", "days"], jump: ["level"], added: ["by"], shares: ["by"], saving: ["goal", "years"], names: ["by"], name_limits: ["one"] };

/** A card answered with the settings on it. The page's own answer is used while they are the ones it started with. */
export function usePortfolioCard({ item, result }: { item: Item; feature: FeatureSpec; result: FeatureResult }): { result: FeatureResult; tool?: ReactNode; busy?: boolean } {
  const card = item.opts?.card as string | undefined, opts = card ? SETTINGS[card] : undefined, m = metaOf(result), place = useContext(CardPlace), key = card ? keyOf(card, result, place.at) : "";
  const own = useSettings((s) => (card ? s.mine[key] : undefined)) ?? NONE, set = useSettings((s) => s.set);
  const start = useMemo<Values>(() => startOf(opts ?? [], place.defaults), [opts, place.defaults]), now = useMemo(() => ({ ...start, ...own }), [start, own]);
  const other = Boolean(opts?.some((o) => !same(now[o.key], start[o.key]))), wanted = JSON.stringify(now), [asked, setAsked] = useState(wanted);
  const live = LIVE.has(card ?? ""), last = useRef(0);
  useEffect(() => { const t = setTimeout(() => { last.current = Date.now(); setAsked(wanted); }, live ? Math.max(0, 150 - (Date.now() - last.current)) : 180); return () => clearTimeout(t); }, [wanted, live]);
  const q = useQuery({ queryKey: ["portfolio-card", card, m.run?.payload, m.portfolio?.updated, m.as_of, asked], enabled: Boolean(card && other && (live || asked === wanted)), staleTime: Infinity, retry: false, placeholderData: keepPreviousData,
    queryFn: () => call<Answered>("POST", `/ask/${card}`, { page: m.run.page, payload: m.run.payload, options: JSON.parse(asked) as Values }) });
  const got = other ? q.data : undefined, error = other ? (q.error as Error | null)?.message : undefined;
  const shown = useMemo<FeatureResult>(() => {
    if (!card || (!got && !error)) return result;
    const { [card]: _, ...rest } = m.refused;
    return { ...result, tables: { ...result.tables, ...got?.tables }, charts: { ...result.charts, ...got?.charts }, meta: { ...result.meta, detail: { ...m.detail, ...got?.detail }, refused: error ? { ...rest, [card]: error } : rest } as unknown as FeatureResult["meta"] };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [got, error, result, card]);
  const menu = opts?.filter((o) => !INSIDE[card!]?.includes(o.key));
  return {
    result: shown, busy: other && (q.isFetching || asked !== wanted),
    tool: menu?.length && !item.opts?.second ? <CardSettings name={item.title ?? card!} opts={menu} now={now} start={start} used={start} names={[]} error={error} onChange={(v) => { const inside = Object.fromEntries(Object.entries(own).filter(([k]) => INSIDE[card!]?.includes(k))); set(key, { ...inside, ...v }); }} /> : undefined,
  };
}
