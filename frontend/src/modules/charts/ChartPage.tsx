"use client";

import { useEffect } from "react";
import type { FeatureSpec } from "@/modules/research/types";
import { seal } from "./api";
import { Chart } from "./Chart";
import { useDesk } from "./desk";

const AT = { place: "page", keep: "atlas-charts" } as const;
export default function ChartPage({ features }: { features: FeatureSpec[] }) {
  seal.until = null; useEffect(() => useDesk.setState({ features, build: null }), [features]);
  return <Chart at={AT} />;
}
