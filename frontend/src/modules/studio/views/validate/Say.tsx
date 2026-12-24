import type { FeatureResult } from "@/modules/research/types";
import { Skipped } from "../BacktestViews";
import { Mark } from "./Mark";
import { testOf } from "./shared";

/** What a test found: its mark, then the finding in plain words. The mark carries the colour, so a long finding never reads as an error. */
export function Say({ result, test }: { result: FeatureResult; test: string }) {
  const t = testOf(result, test);
  return t && t.status !== "skipped" && t.finding ? <p className="va-say"><Mark status={t.status} />{t.finding.replace(/^./, (c) => c.toUpperCase())}</p> : null;
}
export const Missing = ({ result, test }: { result: FeatureResult; test: string }) => <Skipped reason={testOf(result, test)?.reason || "not run"} />;
