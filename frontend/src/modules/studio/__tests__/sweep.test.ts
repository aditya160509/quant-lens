import { describe, expect, it } from "vitest";
import { axisOf, bandOf, frontOf, gridOf, lonePeaks, middleOf, rowFilter, sameTrades, smoothed, standIn, tenths, type Range } from "../views/sweep/calc";
import { fmt, groupedStats, labelOf, minusOf, signOf, statsOf, type Cell } from "../views/sweep/shared";
import type { FeatureResult } from "@/modules/research/types";

// Two parameters on the map (a, b) and a third (k) behind it; score = a + 10b + 100k, so every pick can be checked by hand.
const cells: Cell[] = [1, 2].flatMap((a) => [1, 2].flatMap((b) => [0, 1, 2].map((k) => ({ a, b, k, score: a + 10 * b + 100 * k, trades: 10 * k })))).map((c, i) => ({ ...c, trial: i + 1 }));
const ranges: Record<string, Range> = { a: [1, 3, 1], b: [1, 2, 1], k: [0, 2, 1] };
const scores = (g: ReturnType<typeof gridOf>) => g.top.map((r) => r.map((c) => c?.score ?? null));

describe("the map", () => {
  it("keeps a place for steps nobody tried", () => {
    expect(axisOf([20, 40], [20, 60, 20]).labels).toEqual(["20", "40", "60"]);
    expect(axisOf([0.1, 0.30000000000000004], [0.1, 0.3, 0.1]).at(0.30000000000000004)).toBe(2);
  });
  it("lists odd values, and bins them over the whole range once there are too many", () => {
    expect(axisOf([3, 1, 3], [0, 10, null]).values).toEqual([1, 3]);
    const many = axisOf(Array.from({ length: 40 }, (_, i) => 40 + i * 0.5), [0, 160, null]);
    expect([many.values.length, many.values[0], many.at(0), many.at(40), many.at(160)]).toEqual([16, 5, 0, 4, 15]);
  });
  it("shows the best, middle, worst or held setting of the parameters behind it", () => {
    const at = (over: "best" | "middle" | "worst", held?: Record<string, number>) => scores(gridOf(cells, ranges, "a", "b", "score", over, held));
    expect(at("best")).toEqual([[211, 212, null], [221, 222, null]]);
    expect(at("middle")).toEqual([[111, 112, null], [121, 122, null]]);
    expect(at("worst")).toEqual([[11, 12, null], [21, 22, null]]);
    expect(at("best", { k: 1 })).toEqual(at("middle"));
    expect(scores(gridOf(cells, ranges, "a", "a", "score", "best"))).toEqual([[221, 222, null]]);
  });
  it("takes a real setting as the middle and skips ones with no value", () => {
    expect(standIn([{ v: 1 }, { v: 4 }, { v: 2 }, { v: 9 }, { v: null }], "v", "middle")).toEqual({ v: 2 });
    expect(standIn([{ v: null }], "v", "best")).toBeNull();
    expect(["best", "worst"].map((o) => standIn([{ v: 1 }, { v: 4 }], "v", o as "best", -1)?.v)).toEqual([1, 4]);
  });
  it("smooths with the square itself counted twice, and marks a lone peak", () => {
    expect(smoothed([[1, 4, null]])).toEqual([[2, 3, null]]);
    const flat = [[0, 0, 0], [0, 9, 0], [0, 0, 0]];
    expect(lonePeaks(flat)[1]).toEqual([false, true, false]);
    expect(lonePeaks(flat.map((r) => r.map(() => 1))).flat().some(Boolean)).toBe(false);
  });
  it("picks the setting nearest the middle of a region", () => {
    expect(middleOf(cells, { k: [0, 2, 1] })?.k).toBe(1);
  });
});

describe("reading the settings", () => {
  it("spreads one parameter over the others", () => {
    expect(bandOf(cells, "k", "score", ranges.k)[1]).toEqual({ value: 1, label: "1", n: 4, lo: 111, q1: 111.75, mid: 116.5, q3: 121.25, hi: 122, trades: 10 });
  });
  it("cuts the ranking into equal groups, best first", () => {
    const rows = Array.from({ length: 20 }, (_, i) => ({ s: i, u: i < 10 ? 0 : 1 }) as Cell);
    expect(tenths(rows, "s", "u", 1, 5)).toEqual([[16, 19, 1], [12, 15, 1], [8, 11, 0.5], [4, 7, 0], [0, 3, 0]].map(([from, to, mean], i) => ({ group: i + 1, n: 4, from, to, mean })));
    expect(tenths(rows, "s", "u", -1, 5)[0]).toEqual({ group: 1, n: 4, from: 0, to: 3, mean: 0 });
    expect(tenths(rows.slice(0, 3), "s", "u", 1, 5)).toEqual([]);
  });
  it("joins settings that made the same trades and never joins unknown ones", () => {
    const t = { trades: 3, total_return: 0.1, max_drawdown: -0.2, sharpe: 1 }, unknown = { trades: null, total_return: null, max_drawdown: null, sharpe: null };
    const rows: Cell[] = [{ ...t, trial: 1, neighbourhood: 1 }, { ...t, trial: 2, neighbourhood: 2 }, { ...t, trades: 4, trial: 3, neighbourhood: 5 }, { ...unknown, trial: 4 }, { ...unknown, trial: 5 }];
    expect(sameTrades(rows).map((g) => [g.cell.trial, g.trials])).toEqual([[2, [1, 2]], [3, [3]], [4, [4]], [5, [5]]]);
  });
  it("keeps only points nothing beats on both axes", () => {
    expect(frontOf([{ x: 1, y: 3 }, { x: 2, y: 2 }, { x: 1.5, y: 1 }, { x: 3, y: 1 }])).toEqual([{ x: 3, y: 1 }, { x: 2, y: 2 }, { x: 1, y: 3 }]);
    expect(frontOf([{ x: 1, y: 1 }, { x: 2, y: 3 }, { x: 3, y: 2 }], -1, 1)).toEqual([{ x: 1, y: 1 }, { x: 2, y: 3 }]);
  });
});

describe("filter by formula", () => {
  const cols: [string, string][] = [["sharpe", "Sharpe"], ["unseen_sharpe", "Unseen Sharpe"], ["win_rate", "Win rate"], ["trades", "Trades"]];
  const row: Cell = { sharpe: 1.2, unseen_sharpe: 0.9, win_rate: 0.45, trades: 40 };
  const pass = (text: string, r = row) => { const f = rowFilter(text, cols); return f.test ? f.test(r) : f.error; };
  it("compares columns, labels, percentages and arithmetic", () => {
    expect(["sharpe > 1 & trades >= 40", "Win rate > 40%", "unseen sharpe > sharpe * 0.7", "(sharpe - unseen_sharpe) / 2 < 0.2", ""].map((t) => pass(t))).toEqual([true, true, true, true, true]);
    expect(pass("sharpe > 1 and trades > 40")).toBe(false);
  });
  it("binds and before or", () => {
    expect(pass("trades > 1 | trades > 100 & sharpe > 5")).toBe(true);
    expect(pass("trades > 100 & sharpe > 5 | trades > 1")).toBe(true);
  });
  it("never passes an unknown value and says what is wrong", () => {
    expect(pass("sharpe < 5", { ...row, sharpe: null })).toBe(false);
    expect(pass("profit > 1")).toBe("No column called profit");
    expect(pass("sharpe")).toBe("Write it as sharpe > 1 & trades > 40");
    expect(pass("(sharpe > ")).toBe("Write it as sharpe > 1 & trades > 40");
    expect(pass("sharpe > 1 +")).toBe("Something is missing");
    expect(pass("sharpe > alert(1)")).toBe("No column called alert");
  });
});

describe("statistics", () => {
  const sweep = (objective: string, statistics?: object) => ({ meta: { objective, objective_label: "Goal", parameters: ["a"], statistics }, tables: { cells: [{ a: 1, score: 0.25, cagr: 0.25, sharpe: 1, unseen_sharpe: 0.5, unseen_return: 0.1, annual_vol: 0.2, made_up: 3 }] }, charts: {} }) as unknown as FeatureResult;
  const sent = sweep("cagr", { cagr: ["CAGR", "pct", true], sharpe: ["Sharpe", "num", true], annual_vol: ["Volatility", "pct", false], made_up: ["Made up", "int", true] });
  it("takes labels, units and direction from the server, and the goal's unit from the statistic it is", () => {
    expect([labelOf("annual_vol", sent), signOf("annual_vol", sent), fmt("annual_vol", sent)(0.2), fmt("score", sent)(0.25), fmt("made_up", sent)(3)]).toEqual(["Volatility", -1, "20.0%", "25.0%", "3"]);
  });
  it("offers each statistic once, under a heading, and only sensible differences", () => {
    expect(statsOf(sent)).toEqual(["score", "sharpe", "unseen_sharpe", "unseen_return", "annual_vol", "made_up"]);
    expect(groupedStats(sent)).toEqual([["Return for risk", ["score", "sharpe"]], ["Unseen", ["unseen_sharpe", "unseen_return"]], ["Risk", ["annual_vol"]], ["Other", ["made_up"]]]);
    expect([minusOf("score", sent), minusOf("sharpe", sent), minusOf("annual_vol", sent)]).toEqual([[], ["unseen_sharpe"], []]);
  });
  it("still reads a run from before the server sent its own", () => {
    const old = sweep("sharpe");
    expect([statsOf(old).includes("sharpe"), labelOf("cagr", old), fmt("cagr", old)(0.25), minusOf("score", old)[0]]).toEqual([false, "CAGR", "25.0%", "unseen_sharpe"]);
  });
});
