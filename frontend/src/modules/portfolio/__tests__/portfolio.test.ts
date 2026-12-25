import { addUp } from "../views/Overview";
import { giveWay } from "../views/Try";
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
  it("lets the others give way in proportion, and leaves the locked alone", () => {
    const at = { A: 0.4, B: 0.3, C: 0.2 };
    const next = giveWay(at, "A", 0.5, ["C"]);
    expect(next).toEqual({ A: 0.5, B: expect.closeTo(0.2, 9), C: 0.2 });
    const two = giveWay(at, "A", 0.2, []);
    expect(two.B / two.C).toBeCloseTo(1.5, 9);
    expect(two.A + two.B + two.C).toBeCloseTo(0.9, 9);
    expect(giveWay(at, "A", 1, ["C"]).B).toBe(0);
    expect(giveWay(at, "D", 0.09, []).A).toBeCloseTo(0.36, 9);
  });
  it("adds holdings up by one or two things", () => {
    const rows = [{ ref: "A", name: "A", group: "Shares", account: "X", value: 110, weight: 0.55, day: 0.1, gain: 10, risk: 0.7 }, { ref: "B", name: "B", group: "Shares", account: "Y", value: 50, weight: 0.25, day: 0, gain: null, risk: 0.3 }, { ref: "", name: "Cash", group: "Cash", value: 40, weight: 0.2, day: 0 }];
    const [shares, cash] = addUp(rows, ["group"]);
    expect(shares).toMatchObject({ name: "Shares", value: 160, gain: 10, gain_share: 0.1 });
    expect(shares.day).toBeCloseTo(160 / 150 - 1, 12);
    expect(cash.name).toBe("Cash");
    expect(addUp(rows, ["group", "account"]).map((r) => r.name)).toEqual(["Shares, X", "Shares, Y", "Cash"]);
  });
});
