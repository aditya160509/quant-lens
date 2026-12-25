import { describe, expect, it } from "vitest";

describe("Factors views", () => {
  it("share no name with another module and place every card once", async () => {
    await import("@/modules/portfolio/portfolioLab");
    await import("@/modules/studio/studioLab");
    const { FACTORS_LAB: lab } = await import("../factorsLab");
    for (const id of Object.keys(lab.catalog)) {
      const keys = lab.layouts![id].sections!.flatMap((s) => s.items.map((i) => i.keys[0]));
      expect(new Set(keys).size, id).toBe(keys.length);
    }
    expect(lab.pages.flatMap((p) => p.features).concat(lab.homeFeature!).sort()).toEqual(Object.keys(lab.catalog).sort());
  });
});
