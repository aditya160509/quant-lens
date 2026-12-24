"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import toast from "react-hot-toast";
import { Distribution } from "@/charts/Distribution";
import { ShieldCheck } from "@/kit/icons";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { FeatureResult } from "@/modules/research/types";
import { studio } from "../../api";
import { Use } from "./Choice";
import { metaOf, paramText } from "./shared";
import "../run/run.css";
import "./choice.css";

type Row = { trial: number; real: number; kept?: number } & Record<string, number>;
type Other = { tests: { key: string; label: string; copies: number }[]; skipped: { test: string; reason: string }[]; rows: Row[]; halves_agree: number | null; costs?: { times: number; setting: Record<string, number>; sharpe: number }[]; names?: { shared: number; own: number; rows: { name: string; setting: Record<string, number>; own: number; shared: number }[] } | null; luck: { best: number; chance: number; copies: number; middle: number; values: number[] } | null };
const ALL = ["double", "fill", "names", "noise", "histories", "shuffled", "flat", "dear", "late", "missed", "starts", "halves", "large"];

/** Runs the same sweep again with every other past; its settings come from memory. */
function RunTests({ result }: { result: FeatureResult }) {
  const router = useRouter(), [busy, setBusy] = useState(false), payload = metaOf(result).run?.payload;
  if (!payload) return null;
  return <button type="button" className="btn sm" disabled={busy} onClick={() => { setBusy(true); void studio<{ job_id: string }>("POST", "/feature/st02/jobs", { payload: { ...payload, tests: ALL } }).then((j) => router.push(`/studio/optimise?run=${j.job_id}`), (e: Error) => { setBusy(false); toast.error(e.message); }); }}><ShieldCheck size={13} />Test on other pasts</button>;
}

const verdict = (row: Row, tests: Other["tests"]) => {
  if (row.real <= 0) return { tone: "down" as const, text: "It lost money on the real past" };
  const worst = tests.filter((t) => t.key !== "shuffled").map((t) => ({ ...t, share: row[t.key] / row.real })).sort((a, b) => a.share - b.share)[0];
  return !worst ? null : worst.share < 0.5 ? { tone: "down" as const, text: `Falls apart: ${worst.label.toLowerCase()}` } : { tone: "up" as const, text: "Holds on every other past" };
};

/** The chosen setting, and then every tested one, on pasts that did not happen. */
export function OtherPasts({ result }: ViewProps) {
  const m = metaOf(result), other = (m as unknown as { pasts?: Other | null }).pasts, use = m.plateau.status === "plateau" ? m.plateau.centre : m.plateau.best, [all, setAll] = useState(false);
  if (!other?.tests.length) return <div className="rs-bar"><RunTests result={result} />{other?.skipped.map((s) => <span key={s.test} className="bd-meta">{s.test}: {s.reason}</span>)}</div>;
  const row = other.rows.find((r) => use && m.parameters.every((n) => r[n] === use[n])) ?? other.rows[0], say = verdict(row, other.tests);
  const spread = other.tests.flatMap((t) => [row[t.key], row[`${t.key}_low`]]), lo = Math.min(0, ...spread), hi = Math.max(row.real, ...spread, 0.1), x = (v: number) => `${((v - lo) / (hi - lo)) * 100}%`;
  const rows = all ? other.rows : other.rows.slice(0, 8), q = (v: number, real: number) => (real > 0 ? Math.min(9, Math.max(1, Math.ceil(Math.min(1, Math.max(0, v / real)) * 9))) : 1);
  return (
    <div className="rs">
      {say ? <p className="ch-say" data-tone={say.tone}>{say.text}</p> : null}
      <table className="ch-rows ch-pasts"><thead><tr><th scope="col">Past</th><th scope="col">Sharpe</th><th scope="col" aria-label="Against the real past" /><th scope="col">Near worst</th><th scope="col">Kept</th></tr></thead><tbody>
        <tr data-on><th scope="row">Real</th><td>{row.real.toFixed(2)}</td><td className="ch-strip"><b style={{ left: x(row.real) }} /></td><td /><td /></tr>
        {other.tests.map((t) => <tr key={t.key}><th scope="row" title={t.copies > 1 ? `Middle of ${t.copies}` : undefined}>{t.label}</th><td>{row[t.key].toFixed(2)}</td>
          <td className="ch-strip"><i data-half style={{ left: x(Math.min(row[`${t.key}_low`], row[t.key])), right: `calc(100% - ${x(row[t.key])})` }} /><u style={{ left: x(row.real) }} /><b style={{ left: x(row[t.key]) }} /></td>
          <td>{t.copies > 1 ? row[`${t.key}_low`].toFixed(2) : ""}</td><td data-tone={t.key !== "shuffled" && row.real > 0 && row[t.key] / row.real < 0.5 ? "down" : undefined}>{row.real > 0 && t.key !== "shuffled" ? pct(Math.max(0, row[t.key] / row.real), 0) : ""}</td></tr>)}
        {other.skipped.map((s) => <tr key={s.test}><th scope="row">{s.test}</th><td colSpan={4} className="ch-none">{s.reason}</td></tr>)}
      </tbody></table>
      {other.luck ? <div>
        <h4>{other.luck.chance >= 0.05 ? `${pct(other.luck.chance, 0)} of the same searches on shuffled days did as well` : "The same search on shuffled days rarely did as well"}</h4>
        <Distribution values={other.luck.values} height={150} xLabel="Best Sharpe" format={(v) => v.toFixed(2)} observed={other.luck.best} observedLabel="Real past" />
      </div> : null}
      {other.costs?.length || other.names ? <div className="rs-two">
        {other.costs?.length ? <section><h4>Best setting as costs rise</h4><table className="ch-rows"><tbody>
          <tr><th scope="row">As set</th><td className="ch-set">{use ? paramText(use) : "–"}</td><td>{row.real.toFixed(2)}</td></tr>
          {other.costs.map((c) => <tr key={c.times}><th scope="row">{c.times} times</th><td className="ch-set">{paramText(c.setting)}</td><td>{c.sharpe.toFixed(2)}</td></tr>)}</tbody></table></section> : null}
        {other.names ? <section><h4>{other.names.own > other.names.shared + 0.1 ? "Each name wants its own setting" : "One setting for every name is as good"}</h4><table className="ch-rows"><thead><tr><th scope="col">Name</th><th scope="col" className="ch-set">Own setting</th><th scope="col">Own</th><th scope="col">Shared</th></tr></thead>
          <tbody>{other.names.rows.map((r) => <tr key={r.name}><th scope="row">{r.name}</th><td className="ch-set">{paramText(r.setting)}</td><td>{r.own.toFixed(2)}</td><td>{r.shared.toFixed(2)}</td></tr>)}</tbody>
          <tfoot><tr data-on><th scope="row">Average</th><td /><td>{other.names.own.toFixed(2)}</td><td>{other.names.shared.toFixed(2)}</td></tr></tfoot></table></section> : null}
      </div> : null}
      {other.rows.some((r) => isNum(r.kept)) ? <div className="rs-scroll"><table className="ch-rows ch-picks ch-heat">
        <thead><tr><th scope="col">Setting</th><th scope="col">Real</th>{other.tests.map((t) => <th key={t.key} scope="col">{t.label}</th>)}<th scope="col">Kept</th><th scope="col" aria-label="Use it" /></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.trial}><th scope="row" className="ch-set">{paramText(Object.fromEntries(m.parameters.map((n) => [n, r[n]])))}</th><td>{r.real.toFixed(2)}</td>
          {other.tests.map((t) => <td key={t.key}><span className="num" data-strong={q(r[t.key], r.real) >= 6} style={{ background: `var(--q${q(r[t.key], r.real)})` }}>{r[t.key].toFixed(2)}</span></td>)}
          <td>{isNum(r.kept) ? pct(r.kept, 0) : "–"}</td><td><Use result={result} setting={Object.fromEntries(m.parameters.map((n) => [n, r[n]]))} /></td></tr>)}</tbody></table></div> : null}
      {other.rows.length > 8 ? <div className="rs-bar"><button type="button" className="btn sm ghost" onClick={() => setAll(!all)}>{all ? "Show the best eight" : `Show all ${other.rows.length}`}</button></div> : null}
    </div>
  );
}
