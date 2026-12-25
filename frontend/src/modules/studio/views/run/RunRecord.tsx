"use client";

import { useQuery } from "@tanstack/react-query";
import { Copy, Download, RefreshCcw } from "@/kit/icons";
import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import toast from "react-hot-toast";
import { Bars } from "@/charts/Bars";
import { TimeSeries } from "@/charts/TimeSeries";
import { DataTable } from "@/kit/DataTable";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import type { Row } from "@/modules/research/types";
import { Segmented } from "@/workspace/ui";
import { studio } from "../../api";
import { Pop } from "../../chart/Pop";
import { STUDIO_BASE } from "../../base";
import { money } from "../../leads";
import { metaOf } from "../../types";
import { Skipped } from "../BacktestViews";
import "./run.css";

type Meta = { run?: { id?: string }; seconds?: number; engine_version?: string; data_version?: string; fill_model?: string; settings?: { capital?: number; seed?: number; leverage?: number; costs?: { profile?: string } }; universe?: { held?: number };
  spec?: { code?: string; files?: Record<string, string>; entry_long?: string; exit_long?: string; entry_short?: string; exit_short?: string }; logs?: Row[]; plots?: Record<string, { date: string; value: number | null }[]>; usage?: { seconds?: number; memory_mb?: number } };
type Cert = { match: boolean; reproduced_hash: string };

/** Everything that fixes this result, and two things to do with it: run it again to the same numbers, or take a copy to change. */
export function RunRecord({ result }: ViewProps) {
  const m = metaOf(result), x = result.meta as unknown as Meta, router = useRouter();
  const [cert, setCert] = useState<Cert | "busy" | null>(null);
  const reproduce = () => { setCert("busy"); void studio<Cert>("POST", `/jobs/${x.run?.id}/reproduce`).then(setCert, (e: Error) => { setCert(null); toast.error(e.message); }); };
  const copy = () => void studio<{ id: string }>("POST", `/strategies/${m.strategy.id}/duplicate`).then((s) => router.push(`/studio/build/${s.id}`), (e: Error) => toast.error(e.message));
  const rows: [string, string | undefined][] = [
    ["Strategy", `${m.strategy.name}${m.strategy.version ? ` v${m.strategy.version}` : ", unsaved draft"}`], ["Sessions", `${m.period[0]} to ${m.period[1]}`], ["Names", x.universe?.held?.toLocaleString()], ["Capital", isNum(x.settings?.capital) ? `$${x.settings.capital.toLocaleString()}` : undefined],
    ["Leverage cap", isNum(x.settings?.leverage) ? `${x.settings.leverage}×` : undefined], ["Fill", ({ next_open: "Next open", next_close: "Next close", next_average: "Next day's average", same_close: "Same close" } as Record<string, string>)[x.fill_model ?? ""]], ["Costs", x.settings?.costs?.profile], ["Seed", x.settings?.seed?.toString()],
    ["Engine", x.engine_version], ["Data", x.data_version], ["Took", isNum(x.seconds) ? `${x.seconds.toFixed(1)} s` : undefined], ["Memory", isNum(x.usage?.memory_mb) ? `${Math.round(x.usage.memory_mb)} MB` : undefined], ["Run hash", m.run_hash], ["Result hash", m.result_hash],
  ];
  return (
    <div className="rs">
      <div className="rs-bar">
        {x.run?.id ? <button type="button" className="btn sm" disabled={cert === "busy"} onClick={reproduce}><RefreshCcw size={12} />{cert === "busy" ? "Running again" : "Reproduce"}</button> : null}
        {m.strategy.id ? <button type="button" className="btn sm" onClick={copy}><Copy size={12} />Duplicate and edit</button> : null}
        {x.run?.id ? <Pop label="Download" icon={<Download size={12} />} text="Download"><a role="menuitem" href={`${STUDIO_BASE}/jobs/${x.run.id}/workbook.xlsx`} download>Excel, every output</a><a role="menuitem" href={`${STUDIO_BASE}/jobs/${x.run.id}/python.zip`} download>Python, for quantstats and pyfolio</a></Pop> : null}
        {cert && cert !== "busy" ? <span role="status" className={`chip ${cert.match ? "up" : "down"}`}>{cert.match ? "Same result" : `Different result, ${cert.reproduced_hash}`}</span> : null}
      </div>
      <dl className="rs-kv">{rows.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl>
    </div>
  );
}

const STATES: Record<string, string> = { filled: "Filled", partial: "Partly filled", rejected: "Refused", cancelled: "Cancelled" };
/** What became of the orders: how many filled, and why the rest did not. */
export function OrderOutcomes({ rows, result }: ViewProps) {
  const m = metaOf(result);
  const counts = useMemo(() => Object.entries(STATES).map(([k, label]) => ({ label, value: rows.filter((r) => r.state === k).length })).filter((b) => b.value), [rows]);
  const reasons = useMemo(() => { const by = new Map<string, number>(); for (const r of rows) if (r.state === "rejected" || r.state === "cancelled" || r.state === "partial") by.set(String(r.note || "not said"), (by.get(String(r.note || "not said")) ?? 0) + 1); return [...by].map(([reason, orders]) => ({ reason, orders })).sort((a, b) => b.orders - a.orders); }, [rows]);
  if (!rows.length) return m.unfilled ? <p className="st-skip" role="status">{m.unfilled.toLocaleString()} orders did not fill</p> : <Skipped reason="rule strategies fill at market; order by order records need a Python strategy" />;
  return (
    <div className="rs">
      <dl className="rs-tiles">{counts.map((c) => <div key={c.label}><dt>{c.label}</dt><dd className="num">{c.value.toLocaleString()}</dd></div>)}</dl>
      {reasons.length ? <DataTable rows={reasons} opts={{ maxHeight: 180 }} /> : null}
      <DataTable rows={rows} opts={{ max: 20_000, maxHeight: 380, viewKey: "studio-orders" }} />
    </div>
  );
}

/** The code or rules that ran, with what they printed and plotted. */
export function RunCode({ result }: ViewProps) {
  const x = result.meta as unknown as Meta, spec = x.spec ?? {}, logs = x.logs ?? [], plots = Object.entries(x.plots ?? {}).filter(([, p]) => p.some((v) => v.value !== null));
  const files: [string, string][] = spec.code?.trim() ? [["main.py", spec.code], ...Object.entries(spec.files ?? {})] : [["Rules", [["Buy when", spec.entry_long], ["Sell when", spec.exit_long], ["Short when", spec.entry_short], ["Cover when", spec.exit_short]].filter(([, r]) => r?.trim()).map(([k, r]) => `${k}\n  ${r}`).join("\n\n")], ...Object.entries(spec.files ?? {})];
  const tabs = [...files.map(([f]) => f), ...(logs.length ? ["Logs"] : []), ...(plots.length ? ["Plots"] : [])];
  const [tab, setTab] = useState(tabs[0]);
  const shown = files.find(([f]) => f === tab);
  return (
    <div className="rs">
      {tabs.length > 1 ? <div className="rs-bar"><Segmented label="Show" value={tab} onChange={(v) => setTab(v)} options={tabs.map((t) => ({ value: t, label: t }))} /></div> : null}
      {shown ? <pre className="rs-code">{shown[1]}</pre> : null}
      {tab === "Logs" ? <DataTable rows={logs} opts={{ max: 5000, maxHeight: 420, viewKey: "studio-run-logs" }} /> : null}
      {tab === "Plots" ? plots.map(([name, points]) => <TimeSeries key={name} height={180} data={points} series={[{ key: "value", label: name, color: "var(--accent)" }]} />) : null}
    </div>
  );
}

type Drivers = { sectors: Row[]; sector_weights: Row[]; sector_reason: string | null; factors: { factor: string; beta: number; t: number; yearly: number }[]; alpha: number | null; alpha_t: number | null; r2: number | null; rolling: Row[]; factor_reason: string | null };
const NAMES: Record<string, string> = { "Mkt-RF": "Market", SMB: "Small size", HML: "Value", RMW: "Profitability", CMA: "Low investment", Mom: "Momentum" };
/** How much of the return came from known factors and from sectors, and how much is left over. */
export function Drivers({ result }: ViewProps) {
  const job = (result.meta as unknown as Meta).run?.id, [view, setView] = useState("factors");
  const q = useQuery({ queryKey: ["studio", "drivers", job], enabled: !!job, staleTime: Infinity, retry: false, queryFn: () => studio<Drivers>("GET", `/jobs/${job}/drivers`) });
  if (q.error) return <Skipped reason={(q.error as Error).message} />;
  if (!q.data) return <div aria-busy="true" style={{ minHeight: 260 }} />;
  const d = q.data, sectors = d.sector_weights[0] ? Object.keys(d.sector_weights[0]).filter((k) => k !== "date") : [];
  return (
    <div className="rs">
      <div className="rs-bar"><Segmented label="Show" value={view} onChange={(v) => setView(v)} options={[{ value: "factors", label: "Factors" }, { value: "sectors", label: "Sectors" }]} /></div>
      {view === "factors" ? d.factor_reason ? <Skipped reason={d.factor_reason} /> : <>
        <dl className="rs-tiles">
          <div title="Yearly return the factors do not explain"><dt>Left over</dt><dd className="num" data-tone={(d.alpha ?? 0) >= 0 ? "up" : "down"}>{pct(d.alpha, 1)}</dd></div>
          <div title="Newey-West, 5 lags; beyond 2 is unlikely to be chance"><dt>Its t-statistic</dt><dd className="num">{d.alpha_t?.toFixed(2) ?? "–"}</dd></div>
          <div title="Share of daily moves the factors explain"><dt>Explained</dt><dd className="num">{pct(d.r2, 0)}</dd></div>
        </dl>
        <Bars height={200} format={(v) => pct(v, 1)} yLabel="Return a year" bars={d.factors.map((f) => ({ label: NAMES[f.factor] ?? f.factor, value: f.yearly, detail: [["Exposure", f.beta.toFixed(2)], ["t-statistic", f.t.toFixed(1)]] }))} />
        {d.rolling.length > 1 ? <TimeSeries height={220} data={d.rolling} format={(v) => v.toFixed(1)} refLines={[{ y: 0 }]} yLabel="Exposure over the last year" series={d.factors.map((f, i) => ({ key: f.factor, label: NAMES[f.factor] ?? f.factor, color: `var(--c${(i % 8) + 1})` }))} /> : null}
      </> : d.sector_reason ? <Skipped reason={d.sector_reason} /> : <>
        <Bars height={200} format={money} bars={d.sectors.map((s) => ({ label: String(s.sector), value: Number(s.pnl), detail: [["Trades", String(s.trades)], ["Average weight", pct(s.weight, 0)]] }))} />
        <TimeSeries height={220} data={d.sector_weights} format={(v) => pct(v, 0)} yLabel="Share of the account" series={sectors.map((s, i) => ({ key: s, label: s, color: `var(--c${(i % 8) + 1})` }))} />
      </>}
    </div>
  );
}
