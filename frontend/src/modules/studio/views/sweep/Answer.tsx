"use client";

import { useRouter } from "next/navigation";
import toast from "react-hot-toast";
import { MoreHorizontal, Play, Save } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { copyText, studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { Skipped } from "../BacktestViews";
import { useBacktest } from "./Picked";
import { chosenOf, exhausted, fmt, indexOf, metaOf, paramText, pineInputs, pythonFor, save, sweepAgain } from "./shared";

const f2 = (v: number) => v.toFixed(2);
const chosenCell = (r: FeatureResult) => indexOf(r).cells.get(chosenOf(r) ?? -1);

/** The answer in a sentence, with the strongest reasons each way. */
export function AnswerText({ result }: { result: FeatureResult }) {
  const a = metaOf(result).answer;
  if (!a?.text) return null;
  return <div className="sw-say"><p>{a.text}</p>{a.for.length + a.against.length ? <ul>{a.for.map((t) => <li key={t} data-for><span className="sr-only">For: </span>{t}</li>)}{a.against.map((t) => <li key={t}><span className="sr-only">Against: </span>{t}</li>)}</ul> : null}</div>;
}

/** How the chosen setting scored where the search looked and where it did not. A figure the run does not have is left out. */
export function AnswerTiles({ result }: { result: FeatureResult }) {
  const m = metaOf(result), p = m.plateau, cell = chosenCell(result), label = m.objective_label, score = fmt("score", result);
  if (!cell) return null;
  const tile = (l: string, v: unknown, f: (x: number) => string, title?: string, tone?: "up" | "down" | null) => (isNum(v) ? <div key={l} title={title}><dt>{l}</dt><dd className="num" data-tone={tone ?? undefined}>{f(v)}</dd></div> : null), way = (v: unknown, line = 0) => (isNum(v) ? (v > line ? "up" : "down") : null);
  return (
    <dl className="rs-tiles">
      {p.status === "plateau" ? tile(`${label}, neighbours`, p.centre_score, score, "Middle score of the settings around it") : null}
      {tile("Best single setting", p.best_score, score, p.best ? paramText(p.best) : undefined)}
      {m.objective !== "sharpe" ? tile("Sharpe", cell.sharpe, f2) : null}
      {tile("Luck alone", m.hurdle, f2, "Sharpe the best of this many tries would reach with no edge at all", isNum(cell.sharpe) && isNum(m.hurdle) && cell.sharpe <= m.hurdle ? "down" : null)}
      {tile("Random does as well", m.choice?.random?.as_good, (v) => (v < 0.01 ? "under 1%" : pct(v, 0)), m.choice?.random ? `The best of as many random strategies, with the same number of trades, days held and sides: Sharpe ${m.choice.random.best.toFixed(2)} against ${m.choice.random.ours.toFixed(2)}, both before costs` : undefined, isNum(m.choice?.random?.as_good) ? (m.choice!.random!.as_good <= 0.05 ? "up" : m.choice!.random!.as_good >= 0.2 ? "down" : null) : null)}
      {tile("Unseen Sharpe", cell.unseen_sharpe, f2, `From ${m.unseen_from}, which the search never saw`, way(cell.unseen_sharpe))}
      {tile("Unseen return", cell.unseen_return, (v) => pct(v, 1), `From ${m.unseen_from}`, way(cell.unseen_return))}
      {tile("Max drawdown", cell.max_drawdown, (v) => pct(v, 1), undefined, "down")}
      {tile("Trades", cell.trades, (v) => v.toLocaleString())}
      {m.stability ? tile("Nearby within 20%", m.stability.within_20pct, (v) => pct(v, 0), `Of ${m.stability.cells} settings up to ${m.stability.radius} step${m.stability.radius > 1 ? "s" : ""} away`) : null}
    </dl>
  );
}

/** The answer: the setting to use, why, how it scored, and everything that can be done with the whole sweep. */
export function SweepAnswer({ result }: ViewProps) {
  const router = useRouter(), run = useBacktest(result), m = metaOf(result), cell = chosenCell(result), use = m.plateau.status === "plateau" ? m.plateau.centre : m.plateau.best, sid = m.strategy?.id, own = sid && m.source?.matches !== false, job = m.run?.id;
  if (!use || !cell) return <Skipped reason={m.plateau.reason ?? "no setting has a result"} />;
  const declared = m.spec?.params ?? {}, pine = pineInputs(Object.fromEntries(Object.entries(use).filter(([k]) => m.source || k in declared)), m.ranges), took = m.searched ?? m.seconds, item = (label: string, go: () => void) => <button type="button" role="menuitem" onClick={go}>{label}</button>, fail = (e: Error) => toast.error(e.message);
  const link = () => void studio<{ token: string }>("POST", `/strategies/${sid}/share?${new URLSearchParams({ job_id: job ?? "", ...(m.strategy?.version ? { version: String(m.strategy.version) } : {}) })}`).then((r) => copyText(`${location.origin}/studio/share/${r.token}`, "Read-only link copied"), fail);
  return (
    <div className="rs">
      <div className="rs-bar"><b className="sw-pick num">{paramText(use)}</b>
        {own ? <button type="button" className="btn sm" onClick={() => run(cell)}><Play size={12} />Backtest</button> : null}{own ? <button type="button" className="btn sm ghost" onClick={() => void save(result, use)}><Save size={12} />Save to strategy</button> : null}
        <Pop label="More with this sweep" icon={<MoreHorizontal size={15} />} bare>
          {sid ? item("Validate", () => router.push("/studio/validate")) : null}
          {m.source || exhausted(result) ? null : item("Try more settings", () => void sweepAgain(result, { from_run: job }).then((href) => router.push(href), fail))}
          <hr />{item("One-page report", () => router.push(`/studio/report/${job}`))}{sid ? item("Copy read-only link", link) : null}
          <hr />{pine ? item("Copy as Pine inputs", () => void copyText(pine, "Pine inputs copied")) : null}{m.source ? null : item("Copy as Python", () => void copyText(pythonFor(result), "Python copied"))}
        </Pop>
        <span className="rs-dates num">{m.cells.toLocaleString()} settings {m.source ? `from ${m.source.program}` : `in ${took < 1 ? "under a second" : `${took.toFixed(0)} s`}`}{m.stopped_early ? `, stopped: ${m.stopped_early}` : ""}</span></div>
      <AnswerText result={result} />
      <AnswerTiles result={result} />
    </div>
  );
}
