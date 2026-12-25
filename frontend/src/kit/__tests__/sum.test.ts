import { describe, expect, it } from "vitest";
import { sum } from "../sum";

describe("a sum typed in the search box", () => {
  it("follows the usual order and reads money, shares of and large numbers", () => {
    for (const [text, want] of [["2+3*4", 14], ["(2+3)*4", 20], ["-2^2", -4], ["2^3^2", 512], ["10-4-3", 3], ["100/8/2", 6.25], ["12% of 5000", 600], ["5000 + 3%", 5150], ["200 - 10%", 180], ["5% + 3%", 0.08], ["$1,250.50 x 2", 2501], ["250k/4", 62500], ["1.5m * 4%", 60000], ["=0.1+0.2", 0.3], ["2 * -3", -6]] as const) expect(sum(text), text).toBeCloseTo(want, 9);
  });
  it("leaves names and half a sum alone", () => {
    for (const text of ["AAPL", "BRK-B", "3M", "60/", "42", "", "1/0", "S&P 500", "edit - holdings", "(1+2"]) expect(sum(text), text).toBeNull();
  });
});
