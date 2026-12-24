import { describe, expect, it } from "vitest";
import { causalBox, MAX_BRICKS, transformBars } from "../chart/bars";
import { csvCell, toCsv } from "@/charts/export";
import { decodeLink, encodeLink, VIEW0 } from "../chart/view";
import { firstAt, volumeMap, volumeProfile } from "../chart/volume";

const bar = (i: number, close: number) => ({ time: i * 864e5, open: close, high: close + 1, low: close - 1, close, volume: 100 });

describe("transformBars", () => {
  it("leaves time-based styles alone", () => {
    const src = [bar(0, 10), bar(1, 11)];
    expect(transformBars(src, "candles")).toBe(src);
  });
  it("renko adds one brick per box crossed, with unique times", () => {
    const src = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 30].map((c, i) => bar(i, 100 + c));
    const out = transformBars(src, "renko");
    expect(out.length).toBeGreaterThan(1);
    expect(new Set(out.map((b) => b.time)).size).toBe(out.length);
    // Each brick is one box as of the bar that completed it (bricks from one bar sit 1 ms apart).
    const box = causalBox(src);
    expect(out.every((b) => Math.abs(Math.abs(b.close - b.open) - box[Math.floor(b.time / 864e5)]!) < 1e-9)).toBe(true);
  });
  it("line break only adds a line when the close breaks the last line", () => {
    const out = transformBars([bar(0, 10), bar(1, 12), bar(2, 11), bar(3, 13)], "linebreak");
    expect(out.map((b) => b.close)).toEqual([10, 12, 13]);
  });
  it("range bars close once the span reaches a box; kagi and point and figure reverse after their threshold", () => {
    const src = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 20, 26, 14, 8, 2].map((c, i) => bar(i, 100 + c));
    for (const style of ["range", "kagi", "pnf"]) {
      const out = transformBars(src, style);
      expect(out.length).toBeGreaterThan(1);
      expect(out.every((b, i) => !i || b.time > out[i - 1]!.time)).toBe(true);
    }
    const kagi = transformBars(src, "kagi");
    expect(kagi.at(-1)!.close).toBeLessThan(kagi.at(-1)!.open);
  });
  it("is causal: appending future bars never changes a synthetic bar built from the prefix", () => {
    const closes = [100, 103, 99, 106, 110, 104, 98, 92, 97, 105, 115, 108, 101, 96, 103, 112, 120, 111, 104, 99, 95, 102, 109, 118, 125];
    const all = closes.map((c, i) => ({ ...bar(i, c), high: c + 1 + (i % 3), low: c - 1 - (i % 2) }));
    // A huge late swing would have widened a window-end ATR box for all history.
    all.push(...[400, 30, 420, 25].map((c, i) => bar(closes.length + i, c)));
    let compared = 0;
    for (const style of ["renko", "range", "kagi", "pnf", "linebreak"]) {
      for (const cut of [8, 15, 25]) {
        const head = transformBars(all.slice(0, cut), style), full = transformBars(all, style);
        // Kagi and point and figure end on the swing still in progress, which later bars may extend.
        const done = style === "kagi" || style === "pnf" ? head.slice(0, -1) : head;
        expect(full.slice(0, done.length)).toEqual([...done]);
        compared += done.length;
      }
    }
    expect(compared).toBeGreaterThan(30);
  });
  it("rejects non-positive or NaN prices and caps bricks instead of hanging", () => {
    const good = [bar(0, 10), bar(1, 11), bar(2, 12)];
    for (const bad of [bar(1, 0), bar(1, -5), { ...bar(1, 11), close: NaN }, { ...bar(1, 11), high: 5 }]) {
      const src = [good[0]!, bad, good[2]!];
      for (const style of ["renko", "range", "kagi", "pnf"]) {
        const out = transformBars(src, style);
        expect(out.invalid).toMatch(/showing candles/);
        expect([...out]).toEqual(src);
      }
    }
    // A large gap is bounded by the box, which includes the gapping bar's own true range.
    const gap = [...Array.from({ length: 20 }, (_, i) => ({ ...bar(i, 1), high: 1.0001, low: 0.9999 })), bar(20, 1e6)];
    expect(transformBars(gap, "renko").length).toBeLessThan(100);
    // A long quiet trend makes one brick per bar: past the cap it is flagged, not drawn.
    const trend = Array.from({ length: MAX_BRICKS + 5000 }, (_, i) => { const c = 1 + i * 0.001; return { time: i * 864e5, open: c, high: c, low: c, close: c, volume: 1 }; });
    const t = performance.now(), out = transformBars(trend, "renko");
    expect(out.invalid).toContain(MAX_BRICKS.toLocaleString());
    expect(out.length).toBe(trend.length);
    expect(performance.now() - t).toBeLessThan(1000);
  });
});

describe("toCsv", () => {
  it("quotes per RFC 4180, neutralises formula text and keeps numbers numeric", () => {
    expect(toCsv([["date", 'a,"b"', "line\nbreak"], ["2024-01-02", -1.5, null], ["=HYPERLINK(1)", "+x", "@y"]])).toBe(
      `date,"a,""b""","line\nbreak"\r\n2024-01-02,-1.5,\r\n'=HYPERLINK(1),'+x,'@y`);
    expect(csvCell("-2")).toBe("'-2");
    expect(csvCell(-2)).toBe("-2");
    expect(csvCell(NaN)).toBe("");
  });
});

describe("volume at price", () => {
  const bar = (time: number, low: number, high: number, volume: number, up = true) => ({ time, open: up ? low : high, high, low, close: up ? high : low, volume });
  const row = (p: number) => 10 - p; // row 0 holds 9 to 10, row 9 holds 0 to 1
  it("spreads a bar's volume over its range, halves it on schedule and never reads later bars", () => {
    const bars = [bar(0, 4, 6, 100), bar(1, 4, 6, 0), bar(2, 0, 1, 50)];
    const first = volumeMap(bars, 0, 0, 10, 1, row), all = volumeMap(bars, 0, 2, 10, 1, row);
    expect([...first]).toEqual([0, 0, 0, 0, 50, 50, 0, 0, 0, 0]);
    expect([...all.slice(0, 10)]).toEqual([...first]);
    expect(all[10 + 4]).toBeCloseTo(25);
    expect(all[20 + 9]).toBeCloseTo(50);
  });
  it("drops the part of a bar outside the grid instead of squeezing it in", () => {
    expect([...volumeMap([bar(0, 8, 12, 100)], 0, 0, 10, 1, row)].slice(0, 3)).toEqual([25, 25, 0]);
  });
  it("finds the busiest price and the rows around it that hold 70% of the volume", () => {
    const p = volumeProfile([bar(0, 4, 5, 60), bar(1, 5, 6, 30, false), bar(2, 0, 1, 10)], 0, 2, 10, row);
    expect([p.poc, p.va, p.up[5], p.down[4]]).toEqual([5, [4, 5], 60, 30]);
  });
  it("puts a date on the bar that holds it", () => {
    expect([firstAt([{ time: 5 }, { time: 10 }], 6), firstAt([{ time: 5 }], 9)]).toEqual([1, 1]);
  });
});

describe("chart link", () => {
  it("round-trips a view and refuses anything else", () => {
    const l = { sym: "BRK-B", view: { ...VIEW0, tf: "1w" as const, heat: true }, compare: ["SPY"], spread: null, range: { from: 1, to: 2 } };
    expect(decodeLink(encodeLink(l))).toEqual(l);
    expect(decodeLink("not a link")).toBeNull();
    expect(decodeLink(btoa(JSON.stringify({ sym: "<b>" })))).toBeNull();
  });
});
