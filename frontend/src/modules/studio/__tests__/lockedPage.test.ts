import { describe, expect, it } from "vitest";
import { lockPage, readMessage, SANDBOX } from "../build/lockedPage";

describe("a strategy's own HTML page", () => {
  it("runs scripts and is allowed nothing else", () => { expect(SANDBOX).toBe("allow-scripts"); });

  it("puts our policy first and drops the page's own policy, base and links", () => {
    const doc = new DOMParser().parseFromString(lockPage(`<head><meta http-equiv="Content-Security-Policy" content="default-src *"><meta http-equiv="refresh" content="0;url=https://x.test"><base href="https://x.test"><link rel="dns-prefetch" href="//x.test"></head><p>hi`, { "--up": "green;}</style>" }, ["let a='</script>'"]), "text/html");
    const metas = doc.querySelectorAll("meta[http-equiv]");
    expect(metas).toHaveLength(1);
    expect(doc.head.firstElementChild).toBe(metas[0]);
    expect(metas[0].getAttribute("content")).toContain("connect-src 'none'");
    expect(doc.querySelector("base, link")).toBeNull();
    expect(doc.querySelectorAll("style")).toHaveLength(1);
    expect(doc.querySelectorAll("script")).toHaveLength(2);
    expect(doc.body.textContent).toBe("hi");
  });

  it("listens to a size and an open, and to nothing malformed", () => {
    const names = new Set(["SPY"]);
    expect(readMessage({ type: "size", height: 1e9 }, names)).toEqual({ type: "size", height: 4000 });
    expect(readMessage({ type: "open", symbol: "SPY", date: "2024-03-15", extra: 1 }, names)).toEqual({ type: "open", symbol: "SPY", date: "2024-03-15" });
    for (const bad of [null, "size", { type: "size", height: "9" }, { type: "size", height: NaN }, { type: "open", symbol: "EVIL", date: "2024-03-15" }, { type: "open", symbol: "SPY", date: "javascript:1" }, { type: "run" }]) expect(readMessage(bad, names)).toBeNull();
  });
});
