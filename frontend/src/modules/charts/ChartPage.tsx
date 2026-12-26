"use client";

import { useEffect } from "react";
import type { FeatureSpec } from "@/modules/research/types";
import { seal } from "./api";
import { Chart } from "./Chart";
import { goTo } from "./code/Results";
import { useDesk, visit } from "./desk";

const AT = { place: "page", keep: "atlas-charts" } as const;
/** `?symbol=AAPL&at=2020-03-16` opens a name on a day, for links from runs, alerts and tables. */
function useLink() {
  const ready = useDesk((s) => !!s.ws);
  useEffect(() => {
    if (!ready) return; const q = new URLSearchParams(location.search), symbol = q.get("symbol"), day = Date.parse(q.get("at") ?? ""); if (!symbol && !day) return;
    history.replaceState(null, "", location.pathname); if (symbol) visit(symbol); if (day) { const t = setTimeout(() => goTo(day), 1500); return () => clearTimeout(t); }
  }, [ready]);
}
export default function ChartPage({ features }: { features: FeatureSpec[] }) {
  seal.until = null; useEffect(() => useDesk.setState({ features, build: null }), [features]);
  useLink(); return <Chart at={AT} />;
}
