import { describe, expect, it } from "vitest";
import { change, dollars, gained, odds, pct, pts, signed } from "../views/parts";

describe("Portfolio views", () => {
  it("share no name with another module and place every card once", async () => {
    await import("@/modules/studio/studioLab");
    const { PORTFOLIO_LAB: lab } = await import("../portfolioLab");
    for (const id of Object.keys(lab.catalog)) {
      const keys = lab.layouts[id].sections.flatMap((s) => s.items.map((i) => i.keys[0]));
      expect(new Set(keys).size, id).toBe(keys.length);
    }
    expect(lab.pages.flatMap((p) => p.features).sort()).toEqual(Object.keys(lab.catalog).filter((id) => id !== "pfoverview").sort());
  });
});

describe("Portfolio numbers", () => {
  it("never show a sign on what rounds to zero", () => {
    expect([pct(-0.0001, 1), pct(-1e-9), pts(-0.0002), signed(-0.0001, 1), change(-0.001)]).toEqual(["0.0%", "0.0%", "0.0", "0.0%", "0.00"]);
    expect([pct(-0.2), pts(0.021), signed(0.05, 0), change(0.126)]).toEqual(["-20%", "+2.1", "+5%", "+0.13"]);
  });
  it("never call a chance certain", () => {
    expect([odds(0), odds(1), odds(0.26), odds(null)]).toEqual(["Under 1%", "Over 99%", "26%", "–"]);
  });
  it("write money the same way everywhere", () => {
    expect([dollars(-1234.4), gained(50), dollars(undefined)]).toEqual(["-$1,234", "+$50", "–"]);
  });
});
