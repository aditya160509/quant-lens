import { describe, expect, it } from "vitest";
import { autoShapes, pivots } from "../chart/auto";

const bar = (i: number, p: number) => ({ time: Date.UTC(2024, 0, 1 + i), open: p, high: p + 0.5, low: p - 0.5, close: p, volume: 1 });

describe("automatic lines", () => {
  it("draws support under a rising wave, from swings already confirmed", () => {
    const bars = Array.from({ length: 200 }, (_, i) => bar(i, 100 + i * 0.1 + 5 * Math.sin(i / 8)));
    expect(pivots(bars, "low").every((p) => p.i <= bars.length - 9)).toBe(true);
    const support = autoShapes(bars, "up", "down").find((s) => s.text.startsWith("Support"))!;
    expect(support.y2).toBeGreaterThan(support.y1);
  });
  it("names a double top only once price breaks the low between the two", () => {
    const run = (from: number, step: number, n: number) => Array.from({ length: n }, (_, i) => from + i * step);
    const has = (end: number) => autoShapes([...run(80, 0.7, 30), ...run(100, -1, 15), ...run(86, 1, 15), ...run(100, -1, end)].map((p, i) => bar(i, p)), "up", "down").some((s) => s.text === "Double top");
    expect(has(10)).toBe(false);
    expect(has(25)).toBe(true);
  });
});
