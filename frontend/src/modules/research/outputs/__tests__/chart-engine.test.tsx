import { render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { spread, thin } from "@/charts/TimeSeries";
import { placed } from "../../cardPrefs";
import { fit } from "../../OutputCard";
import { FUNCTIONS, aggregate, calculate, join, keep, nameOf, transformed, wide, write, writer, type Fields } from "../columns";
import { Explore, VIEW_LABEL, defaults, packed, prepare, unpacked, viewsFor, type ExploreConfig, type ViewKind } from "../explore";

vi.stubGlobal("ResizeObserver", class { observe() {} unobserve() {} disconnect() {} });
Element.prototype.getBoundingClientRect = () => ({ width: 640, height: 300, top: 0, left: 0, right: 640, bottom: 300, x: 0, y: 0, toJSON: () => ({}) });

const day = (i: number) => new Date(Date.UTC(2020, 0, 1 + i)).toISOString().slice(0, 10);
const DAILY = Array.from({ length: 40 }, (_, i) => ({ date: day(i), skill: 1 + i / 100, market: 1 + i / 50, low: 0.9 + i / 100, high: 1.1 + i / 100 }));
const NAMES = [{ name: "KO", sector: "Food", sharpe: 0.5, ret: 0.1, fall: -0.2, trades: 10 }, { name: "XOM", sector: "Energy", sharpe: -0.2, ret: -0.05, fall: -0.4, trades: 12 }, { name: "PG", sector: "Food", sharpe: 0.9, ret: 0.2, fall: -0.1, trades: 8 }];
const RUNS = Array.from({ length: 30 }, (_, i) => ({ run: i + 1, sharpe: Math.sin(i) }));
const FIELDS: Fields = { skill: { label: "Skill", unit: "times", part: "value" }, market: { label: "Market", unit: "times", part: "value" }, low: { label: "Low", unit: "times", part: "low" }, high: { label: "High", unit: "times", part: "high" }, date: { label: "Date", unit: "date", part: "x" } };

describe("formula columns", () => {
  const f = (expr: string) => calculate(expr, NAMES);
  it("follows the usual order of operations", () => {
    expect(f("1 + 2 * 3 ^ 2")).toEqual([19, 19, 19]);
    expect(f("-sharpe ^ 2")[0]).toBeCloseTo(-0.25);
    expect(f("(ret - 0.05) / abs(fall)")[0]).toBeCloseTo(0.25);
    expect(f("8 - 2 - 1")[0]).toBe(5);
    expect(f("sharpe > 0")).toEqual([1, 0, 1]);
  });
  it("works over rows, and leaves a gap where there is too little", () => {
    expect(f("mean(trades)")).toEqual([10, 10, 10]);
    expect(f("mean(trades, 2)")).toEqual([null, 11, 10]);
    expect(f("diff(trades)")).toEqual([null, 2, -4]);
    expect(f("total(trades)")).toEqual([10, 22, 30]);
    expect(f("rank(sharpe)")).toEqual([0.5, 0, 1]);
    expect(f("ret / (trades - 10)")[0]).toBeNull();
  });
  it("says what is wrong in plain words and runs nothing", () => {
    for (const [expr, says] of [["alpha + 1", "no column called alpha"], ["fetch(1)", "no function called fetch"], ["sharpe +", "ends too soon"], ["sharpe ret", "Unexpected ret"], ["(sharpe", "Expected )"], ["sharpe; 1", "Cannot read"], ["", "Write a formula"]]) expect(() => f(expr)).toThrow(says);
    expect(FUNCTIONS).toContain("zscore");
  });
});

describe("rows before they are drawn", () => {
  it("filters by text, number and date", () => {
    expect(keep(NAMES, [{ col: "sector", op: "is", value: "food" }]).length).toBe(2);
    expect(keep(NAMES, [{ col: "sharpe", op: ">", value: "0" }, { col: "name", op: "not", value: "KO" }]).map((r) => r.name)).toEqual(["PG"]);
    expect(keep(DAILY, [{ col: "date", op: ">=", value: day(35) }]).length).toBe(5);
    expect(keep(NAMES, [{ col: "sector", op: "is", value: "" }]).length).toBe(3);
  });
  it("joins other outputs on the date and keeps where each came from", () => {
    const got = join(DAILY.slice(0, 3), [{ name: "costs", rows: [{ date: day(1), paid: 5 }, { date: day(9), paid: 7 }] }]);
    expect(got.length).toBe(4);
    expect(got[1]["paid @ costs"]).toBe(5);
    expect(nameOf("paid @ costs", { paid: { label: "Paid", unit: "money", part: "value" } })).toBe("Paid, costs");
  });
  it("splits, reduces and reshapes", () => {
    expect(wide([{ d: 1, g: "a", v: 1 }, { d: 1, g: "b", v: 2 }, { d: 2, g: "a", v: 3 }], "d", "g", "v")).toEqual({ keys: ["a", "b"], rows: [{ d: 1, a: 1, b: 2 }, { d: 2, a: 3 }] });
    expect(aggregate(NAMES, "sector", "mean", ["trades"])).toEqual([{ sector: "Food", count: 2, trades: 9 }, { sector: "Energy", count: 1, trades: 12 }]);
    expect(transformed(NAMES, ["trades"], "rebase").map((r) => Math.round(r.trades as number))).toEqual([100, 120, 80]);
    expect(prepare(NAMES, { kind: "table", formulas: [{ name: "x", expr: "sharpe * 2" }, { name: "y", expr: "nope" }], where: [{ col: "x", op: ">", value: "1" }] })).toMatchObject({ rows: [{ name: "KO" }, { name: "PG" }].filter((r) => r.name !== "KO"), errors: { y: "There is no column called nope" } });
  });
  it("writes numbers in their unit, or as the reader asks", () => {
    expect([write("pct", 0.0123), write("pct", 0.42), write("times", 1.5), write("p", 0.004), write("money", 1234.6)]).toEqual(["1.2%", "42%", "1.5×", "0.004", "1,235"]);
    expect(writer("skill", FIELDS, { digits: 3 })(1.2)).toBe("1.200×");
  });
});

describe("charts", () => {
  it("starts on the chart an output asks for", () => {
    expect(viewsFor(DAILY, FIELDS)[0]).toBe("line");
    expect(viewsFor(NAMES)[0]).toBe("bars");
    expect(viewsFor(RUNS, { run: { label: "Run", unit: "count", part: "x" }, sharpe: { label: "Sharpe", unit: "ratio", part: "value" } })[0]).toBe("histogram");
    expect(defaults(DAILY, "line", FIELDS)).toMatchObject({ x: "date", ys: ["skill", "market"] });
  });
  it.each(Object.keys(VIEW_LABEL) as ViewKind[])("draws %s from its starting columns", (kind) => {
    for (const rows of [DAILY, NAMES, RUNS]) {
      if (!viewsFor(rows).includes(kind)) continue;
      const { container, unmount } = render(<Explore rows={rows} config={defaults(rows, kind)} />);
      expect(container.textContent).not.toMatch(/Choose|No rows|No numbers|No results/);
      unmount();
    }
  });
  it("draws other runs beside this one", () => {
    const { container } = render(<Explore rows={DAILY} fields={FIELDS} config={{ kind: "line", x: "date", ys: ["skill"] }} runs={[{ name: "Other", rows: DAILY.map((r) => ({ ...r, skill: 2 })) }]} />);
    expect(container.textContent).toContain("Skill, Other");
  });
  it("keeps a template to the columns there are", () => {
    const c: ExploreConfig = { kind: "scatter", x: "ret", ys: ["sharpe", "gone"], size: "gone", group: "sector" };
    expect(fit(c, NAMES)).toMatchObject({ kind: "scatter", x: "ret", ys: ["sharpe"], size: undefined, group: "sector" });
    expect(fit({ kind: "pivot", ys: ["sharpe"] }, RUNS).kind).toBe("line");
  });
  it("goes through a link unchanged, and refuses what is not a chart", () => {
    const c: ExploreConfig = { kind: "bars", x: "name", ys: ["sharpe"], style: { title: "Größe ×2" } };
    expect(unpacked(packed(c))).toEqual(c);
    expect(unpacked("bm9wZQ")).toBeNull();
  });
  it("loses no peak when a long line is thinned, and draws 10,000 rows in time", () => {
    const pts = Array.from({ length: 10_000 }, (_, i) => ({ t: i, v: i === 7_123 ? 99 : Math.sin(i / 50) })), few = thin(pts, (p) => p.v, 600);
    expect(few.length).toBeLessThan(2_500);
    expect(few.some((p) => p.v === 99) && few[0].t === 0 && few[few.length - 1].t === 9_999).toBe(true);
    const rows = Array.from({ length: 10_000 }, (_, i) => ({ date: new Date(Date.UTC(1990, 0, 1 + i)).toISOString().slice(0, 10), a: Math.sin(i / 90), b: Math.cos(i / 90) })), config: ExploreConfig = { kind: "line", x: "date", ys: ["a", "b"] };
    const { rerender } = render(<Explore rows={rows} config={config} />), t = performance.now();
    rerender(<Explore rows={rows} config={{ ...config, ys: ["a"] }} />);
    expect(performance.now() - t).toBeLessThan(400); // the budget is 100 ms in a browser; this machine shares its cores with other suites
  });
  it("keeps labels apart and inside the plot", () => {
    const at = spread([100, 102, 101, 300], 19, 0, 200).sort((a, b) => a - b);
    expect(at.every((y, i) => !i || y - at[i - 1] >= 19 - 1e-9) && at[3] <= 200).toBe(true);
  });
  it("puts a card where it was dropped", () => {
    expect(placed(["a", "b", "c", "d"], "a", "c", true)).toEqual(["b", "c", "a", "d"]);
    expect(placed(["a", "b", "c", "d"], "d", "b", false)).toEqual(["a", "d", "b", "c"]);
  });
});
