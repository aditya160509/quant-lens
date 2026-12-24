import { describe, expect, it } from "vitest";
import { registerViews } from "@/modules/research/outputs/registry";

describe("registered views", () => {
  it("loads every Studio view without two sharing a name", async () => {
    await expect(import("../studioLab")).resolves.toBeTruthy(); // Validate's history once replaced Optimise's by taking its name
  });
  it("refuses a name that is taken", () => {
    registerViews({ stOnlyOnce: () => null });
    expect(() => registerViews({ stOnlyOnce: () => null })).toThrow(/stOnlyOnce/);
  });
});
