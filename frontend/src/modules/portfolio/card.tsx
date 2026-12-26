"use client";

import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { syncPart } from "@/modules/research/cardSync";
import type { Item } from "@/modules/research/layouts";
import { useLens } from "@/modules/research/OutputCard";
import { useExplore } from "@/modules/research/outputs/explore";
import type { FeatureResult, FeatureSpec } from "@/modules/research/types";
import { CardSettings, type Opt } from "@/modules/studio/views/validate/card";
import type { Call } from "@/lib/request";
import { call } from "./api";

type Values = Record<string, unknown>;
export type Meta = { detail: Record<string, unknown>; refused: Record<string, string>; as_of: string; at: number; took: Record<string, number>; portfolio: { id: string; name: string; updated: number; value: number; benchmark: string; benchmark_name: string }; run: { page: string; payload: Values; lab?: string }; /** What the answer was read from, and when it was made. */ files?: [string, string][] };
export const metaOf = (r: FeatureResult) => r.meta as unknown as Meta;

/** Where the cards of each lab ask. A lab that uses these cards adds itself. */
export const ASK: Record<string, Call> = { portfolio: call };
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
export type Slice = { group?: string[]; account?: string[]; tag?: string[]; ref?: string[]; age?: string[]; against?: string; since?: string; until?: string; as_of?: string };
/** How the cards are set: period, grouping, columns, the view each one is in. */
export type Look = { mine: Record<string, Values>; lens: Record<string, string>; configs: Record<string, unknown> };
const general = (k: string) => !k.includes(":"), ours = (k: string) => /^((log|look):)?pf/.test(k), some = <T,>(o: Record<string, T>, on: (k: string) => boolean) => Object.fromEntries(Object.entries(o).filter(([k]) => on(k)));
export const lookNow = (): Look => ({ mine: some(useSettings.getState().mine, general), lens: some(useLens.getState().lens, ours), configs: some(useExplore.getState().configs, ours) });
/** Puts the cards back as they were kept. What belongs to one portfolio, or to a page of the reader's own, stays. */
export const putLook = (l: Look) => {
  useSettings.setState((s) => ({ mine: { ...some(s.mine, (k) => !general(k)), ...l.mine } }));
  useLens.setState((s) => ({ lens: { ...some(s.lens, (k) => !ours(k)), ...l.lens } }));
  useExplore.setState((s) => ({ configs: { ...some(s.configs, (k) => !ours(k)), ...(l.configs as typeof s.configs) } }));
};
type Views = { /** Every sum as a share of the portfolio. */ hide: boolean; setHide: (hide: boolean) => void; now: Record<string, Slice>; kept: { name: string; slice: Slice; look?: Look }[]; set: (id: string, s: Slice) => void; keep: (name: string, s: Slice) => void; forget: (name: string) => void };
export const useSlices = create<Views>()(persist((set) => ({
  hide: false, setHide: (hide) => set({ hide }), now: {}, kept: [],
  set: (id, slice) => set((s) => ({ now: { ...s.now, [id]: slice } })),
  keep: (name, slice) => set((s) => ({ kept: [...s.kept.filter((k) => k.name !== name), { name, slice, look: lookNow() }].slice(-30) })),
  forget: (name) => set((s) => ({ kept: s.kept.filter((k) => k.name !== name) })),
}), { name: "portfolio-slices", storage: createJSONStorage(() => localStorage) }));
syncPart("portfolio_views", { get: () => useSlices.getState().kept, set: (kept: never) => useSlices.setState({ kept }), subscribe: useSlices.subscribe, empty: (v: unknown[]) => !v.length });
/** What is asked of the server beside the portfolio itself: weights being tried, a filter, another benchmark. */
export type Extra = { draft?: string; slice?: string; against_all?: string; since?: string; until?: string; as_of?: string };
export const extraOf = (id: string | null, feature: string, on: string | null, mine: Record<string, Values>, now: Record<string, Slice>): Extra => {
  const draft = feature === "pftry" ? "" : draftOf(id, on, mine), { against, since, until, as_of, ...rest } = (id && now[id]) || {}, some = Object.fromEntries(Object.entries(rest).filter(([, v]) => v?.length));
  return { ...(draft ? { draft } : {}), ...(Object.keys(some).length ? { slice: JSON.stringify(some) } : {}), ...(against ? { against_all: against } : {}), ...(since ? { since } : {}), ...(until ? { until } : {}), ...(as_of ? { as_of } : {}) };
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
export const INSIDE: Record<string, string[]> = { random: ["of"], own_rules: ["rules"], neutral: ["own", "with_"], large: ["holding"], ways: ["futures"], pair: ["first", "second"], between: ["start", "end"], replay: ["start", "end", "chain"], scenarios: ["chances"], whatif: ["weights", "locked", "give"], holdings: ["by", "then"], waiting: ["yearly"], through: ["what", "as_"], lead: ["months"], scales: ["marks"], income: ["by"], worlds: ["sets"], sale: ["holding", "money"], money: ["start", "monthly", "streams"], spread: ["years"], beats: ["other"], yardsticks: ["list"], phases: ["rows"], goals: ["rows", "monthly"], contest: ["by", "which"], accounts: ["terms", "yields"], copy: ["fund", "count"], scenario: ["shocks", "follow", "level", "swings", "length", "back", "back_days"], by_group: ["against"], drivers: ["of"], over_time: ["method"], value: ["period"], changes: ["since"], untouched: ["start"], start_end: ["show"], lots: ["show"], rolling: ["what"], fall_chance: ["fall"], crisis_path: ["crisis"], reverse: ["loss", "days"], jump: ["level"], added: ["by"], shares: ["by"], saving: ["goal", "years"], names: ["by"], name_limits: ["one"] };

/** A card answered with the settings on it. The page's own answer is used while they are the ones it started with. */
export function usePortfolioCard({ item, result }: { item: Item; feature: FeatureSpec; result: FeatureResult }): { result: FeatureResult; tool?: ReactNode; busy?: boolean } {
  const card = item.opts?.card as string | undefined, opts = card ? SETTINGS[card] : undefined, m = metaOf(result), place = useContext(CardPlace), key = card ? keyOf(card, result, place.at) : "";
  const own = useSettings((s) => (card ? s.mine[key] : undefined)) ?? NONE, set = useSettings((s) => s.set);
  const start = useMemo<Values>(() => startOf(opts ?? [], place.defaults), [opts, place.defaults]), now = useMemo(() => ({ ...start, ...own }), [start, own]);
  const other = Boolean(opts?.some((o) => !same(now[o.key], start[o.key]))), wanted = JSON.stringify(now), [asked, setAsked] = useState(wanted);
  const live = LIVE.has(card ?? ""), last = useRef(0);
  useEffect(() => { const t = setTimeout(() => { last.current = Date.now(); setAsked(wanted); }, live ? Math.max(0, 150 - (Date.now() - last.current)) : 180); return () => clearTimeout(t); }, [wanted, live]);
  const q = useQuery({ queryKey: ["portfolio-card", card, m.run?.payload, m.portfolio?.updated, m.as_of, asked], enabled: Boolean(card && other && (live || asked === wanted)), staleTime: Infinity, retry: false, placeholderData: keepPreviousData,
    queryFn: () => ASK[m.run.lab ?? "portfolio"]<Answered>("POST", `/ask/${card}`, { page: m.run.page, payload: m.run.payload, options: JSON.parse(asked) as Values }) });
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

/** How a card got its numbers: in words, with the settings and the days it used. */
export function About({ item, feature, result }: { item: Item; feature: FeatureSpec; result: FeatureResult }) {
  const card = String(item.opts?.card ?? ""), m = metaOf(result), spec = feature.outputs.find((o) => o.key === item.keys[0]) as (FeatureSpec["outputs"][number] & { how?: string }) | undefined, [now] = useOptions(card, result), opts = (SETTINGS[card] ?? []).filter((o) => o.kind !== "text" || now[o.key]);
  const said = (o: Opt) => { const v = now[o.key]; if (o.kind === "share") return `${Number((Number(v) * 100).toFixed(2))}%`; if (o.kind === "switch") return v ? "Yes" : "No"; if (o.kind === "choice") return String(o.choices?.find(([k]) => k === v)?.[1] ?? v); return `${String(v)}${o.unit ? ` ${o.unit}` : ""}`.slice(0, 120); };
  const page = feature.inputs.filter((i) => i.key !== "portfolio_id" && m.run.payload[i.key] !== undefined && m.run.payload[i.key] !== "" && (!i.depends_on || i.depends_on.values.includes(m.run.payload[i.depends_on.field] as never))).map((i) => [i.label, String((i as { labels?: Record<string, string> }).labels?.[String(m.run.payload[i.key])] ?? m.run.payload[i.key]) + (i.unit ? ` ${i.unit}` : "")] as [string, string]), d = m.detail[card] as { from?: string; to?: string; days?: number } | undefined;
  return <div className="pf-about"><p>{spec?.how}</p>
    <h4 className="insp-h">Days</h4><p>{`${d?.from && /^\d{4}-/.test(d.from) ? `${d.from} to ` : "Prices to "}${d?.to && /^\d{4}-/.test(d.to) ? d.to : m.as_of}${typeof d?.days === "number" && d.days > 1 ? `, ${d.days.toLocaleString("en-US")} days` : ""}`}</p>
    {m.files?.length ? <><h4 className="insp-h">Files</h4><dl>{m.files.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl></> : null}
    {opts.length ? <><h4 className="insp-h">This card</h4><dl>{opts.map((o) => <div key={o.key}><dt>{o.label}</dt><dd>{said(o)}</dd></div>)}</dl></> : null}
    {page.length ? <><h4 className="insp-h">This page</h4><dl>{page.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v.slice(0, 120)}</dd></div>)}</dl></> : null}
    {typeof m.took?.[card] === "number" ? <p className="pf-say">{`Worked out in ${m.took[card] < 0.01 ? "under 0.01" : m.took[card].toFixed(2)} s.`}</p> : null}</div>;
}
