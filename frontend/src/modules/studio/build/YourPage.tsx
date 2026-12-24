"use client";

import { useQuery } from "@tanstack/react-query";
import { studio } from "../api";
import type { QuickRun } from "./devTypes";
import { Empty } from "./DevParts";
import { ReportView } from "./ReportView";

type Starter = { name: string; rule: string; file: string; code: string };
export const PAGE_FILES = ["results.py", "report.html"];

/** The strategy's own results page: what it drew, or the starters to begin one from. */
export function YourPage({ quick, files, canEdit, onStart, onRun, onOpen }: {
  quick: QuickRun | null; files: Record<string, string>; canEdit: boolean; onStart: (file: string, code: string) => void; onRun: () => void; onOpen: (symbol: string, date: string) => void;
}) {
  const has = PAGE_FILES.some((f) => files[f]?.trim()), report = quick?.result?.report;
  const starters = useQuery({ queryKey: ["studio", "results-pages"], enabled: !has && !report, staleTime: Infinity, queryFn: () => studio<{ results_pages: Starter[] }>("GET", "/templates").then((d) => d.results_pages) });
  if (report) return <ReportView report={report} onOpen={onOpen} />;
  if (has) return <Empty text="Run to draw your page" action="Run" onAction={onRun} />;
  if (!canEdit) return <Empty text="This strategy has no page of its own" />;
  return (
    <div className="dv-starters">
      {starters.data?.map((s) => <button key={s.name} type="button" onClick={() => onStart(s.file, s.code)}><b>{s.name}</b><span>{s.rule}</span></button>)}
      <button type="button" onClick={() => onStart("results.py", "def on_finish(result, report):\n    report.metric(\"Return\", result.equity.iloc[-1] / result.equity.iloc[0] - 1, \"percent\", good=\"high\")\n    report.plot(\"Equity\", result.equity)\n")}><b>Blank page</b></button>
    </div>
  );
}
