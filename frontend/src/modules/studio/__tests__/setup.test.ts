import { describe, expect, it } from "vitest";
import { rangeFor, readLimits, stretch, writeLimits } from "../views/sweep/Setup";

describe("Optimise setup", () => {
  it("reads and writes limits, leaving a formula as typed", () => {
    const rows = readLimits("trades > 30, max_drawdown >= -0.25 and cagr / 2 > 0.1");
    expect(rows).toEqual([{ key: "trades", op: ">=", value: 30 }, { key: "max_drawdown", op: ">=", value: -0.25 }, { text: "cagr / 2 > 0.1" }]);
    expect(writeLimits(rows)).toBe("trades >= 30, max_drawdown >= -0.25, cagr / 2 > 0.1");
  });
  it("fills a range from what a parameter is", () => {
    expect(rangeFor("slow", 200)).toEqual({ min: 100, max: 400, step: 20 });
    expect(rangeFor("rsi_low", 30)).toEqual({ min: 15, max: 45, step: 5 });
    expect(rangeFor("stop", 0.05)).toEqual({ min: 0.03, max: 0.1, step: 0.01 });
    expect(rangeFor("bars", 1)).toMatchObject({ min: 1, max: 2 });
  });
  it("widens and narrows around the same middle and never crosses zero", () => {
    expect(stretch({ min: 20, max: 100, step: 10 }, 1.5)).toEqual({ min: 10, max: 120, step: 10 });
    expect(stretch({ min: 20, max: 100, step: 10 }, 0.5)).toEqual({ min: 40, max: 80, step: 5 });
    expect(stretch({ min: 1, max: 5, step: 1 }, 1.5).min).toBeGreaterThan(0);
  });
});
