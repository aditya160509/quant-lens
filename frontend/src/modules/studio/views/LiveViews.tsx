"use client";

import { DatePick } from "@/kit/DatePick";
import { useState } from "react";
import toast from "react-hot-toast";
import { isNum, pct } from "@/modules/research/format";
import type { ViewProps } from "@/modules/research/outputs/types";
import { studio } from "../api";
import { Skipped } from "./BacktestViews";

type Forward = { status: string; from: string; to?: string | null; backdated: boolean; reason?: string; days?: number; return?: number; expected?: number; band?: number; drift?: boolean; drift_from?: string | null;
  stop_below?: number; stopped?: boolean; live_sharpe?: number | null; backtest_sharpe?: number; drawdown_odds?: { at_backtest: number; at_half: number } };
type LiveMeta = { as_of: string; stale: boolean; stale_days: number; orders: string; forward: Forward | null; channels: string[]; strategy?: { id: string | null; version: number | null; name: string };
  reconcile: { matched?: number; model?: number; real?: number; same_share?: number | null; avg_fill_bps?: number | null; skipped?: number; extra?: number } };
const meta = (r: ViewProps["result"]) => r.meta as unknown as LiveMeta;

/** Today's orders as plain text to paste into a broker. */
export function Orders({ result }: ViewProps) {
  const m = meta(result);
  if (!m.orders) return <Skipped reason={`no entries or exits on ${m.as_of}`} />;
  return (
    <div style={{ display: "grid", gap: 8 }}>
      {m.stale ? <p className="bd-find error">The data is {m.stale_days} days old.</p> : null}
      <pre className="bd-code" style={{ margin: 0 }}>{m.orders}</pre>
      <button className="btn sm" style={{ justifySelf: "start" }} onClick={() => void navigator.clipboard.writeText(m.orders).then(() => toast.success("Copied"))}>Copy orders</button>
    </div>
  );
}

/** Freeze a version to paper; paper since the freeze against the backtest's band. */
export function Paper({ result }: ViewProps) {
  const m = meta(result);
  const f = m.forward;
  const [from, setFrom] = useState("");
  const [busy, setBusy] = useState(false);
  const sid = m.strategy?.id;
  const [stop, setStop] = useState(""), [why, setWhy] = useState("");
  const freeze = () => {
    if (!sid) return;
    setBusy(true);
    void studio("POST", `/strategies/${sid}/freeze`, { version: m.strategy?.version, as_of: from || null, why })
      .then(() => { setStop(""); toast.success("Frozen. Run again to see paper."); }, (e: Error & { status?: number }) => (e.status === 409 ? setStop(e.message) : toast.error(e.message))).finally(() => setBusy(false));
  };
  return (
    <div style={{ display: "grid", gap: 10 }}>
      {f?.status === "ok" ? (
        <div className="rs">
          {f.stopped ? <p className="bd-find error">Below the stop, {pct(f.stop_below, 1)}.</p> : f.drift ? <p className="bd-find warning">Outside its band since {f.drift_from}.</p> : null}
          <dl className="rs-tiles">
            <div><dt>Paper return</dt><dd className="num" data-tone={f.drift ? "down" : undefined}>{pct(f.return, 1)}</dd></div>
            <div><dt>Expected</dt><dd className="num">{pct(f.expected, 1)} ± {pct(f.band, 1)}</dd></div>
            {isNum(f.stop_below) ? <div><dt>Stop below</dt><dd className="num">{pct(f.stop_below, 1)}</dd></div> : null}
            <div><dt>Sharpe on paper</dt><dd className="num">{isNum(f.live_sharpe) ? f.live_sharpe.toFixed(2) : "–"}</dd></div>
            <div><dt>Sharpe tested</dt><dd className="num">{isNum(f.backtest_sharpe) ? f.backtest_sharpe.toFixed(2) : "–"}</dd></div>
            {f.drawdown_odds ? <div title={`${pct(f.drawdown_odds.at_half, 0)} if the edge is half of what was tested`}><dt>Chance of this fall</dt><dd className="num">{pct(f.drawdown_odds.at_backtest, 0)}</dd></div> : null}
            <div><dt>Since</dt><dd className="num">{f.from}{f.backdated ? ", backdated" : ""}</dd></div>
          </dl>
        </div>
      ) : f ? <Skipped reason={f.reason ?? "waiting"} /> : <Skipped reason="not frozen to paper" />}
      {stop ? <label className="bd-find warning"><b>{stop}</b><input className="input" aria-label="Why it should start anyway" value={why} onChange={(e) => setWhy(e.target.value)} /></label> : null}
      <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <DatePick label="Backdate start" empty="From today" value={from} onChange={setFrom} />
        <button type="button" className="btn" disabled={busy || !sid} onClick={freeze}>{busy ? "Freezing…" : `Freeze v${m.strategy?.version ?? ""} to paper`}</button>
        {f && !f.to && sid ? <button className="btn ghost" onClick={() => { if (window.confirm("Stop paper and close its paper positions?")) void studio("POST", `/strategies/${sid}/paper/stop`, { version: m.strategy?.version }).then(() => toast.success("Paper stopped. Run again to see the final record."), (e) => toast.error(e instanceof Error ? e.message : "Failed")); }}>Stop and flatten</button> : null}
        {sid ? <a className="btn ghost" href={`/studio/build/${sid}?ui=dev&debug=${m.as_of}`}>Debug {m.as_of} in Build</a> : null}
      </div>
    </div>
  );
}

/** Alert channels (Apprise URLs: mailto://, tgram://, ntfy://, json://) and a test send. */
export function Alerts({ result }: ViewProps) {
  const m = meta(result);
  const sid = m.strategy?.id;
  const [urls, setUrls] = useState("");
  const save = () => sid && void studio("PUT", `/strategies/${sid}/channels`, { urls: urls.split(/\s+/) }).then(() => toast.success("Saved"), (e) => toast.error(e instanceof Error ? e.message : "Failed"));
  const test = () => sid && void studio<{ sent: { channel: string; ok: boolean; error: string | null }[] }>("POST", `/strategies/${sid}/test-alert`)
    .then((r) => r.sent.length ? r.sent.forEach((s) => (s.ok ? toast.success(`${s.channel} sent`) : toast.error(`${s.channel}: ${s.error}`))) : toast.error("No channels"), (e) => toast.error(e instanceof Error ? e.message : "Failed"));
  return (
    <div style={{ display: "grid", gap: 8 }}>
      <p className="bd-find"><b>Channels</b>{m.channels.length ? m.channels.join(", ") : "None"}</p>
      <textarea className="input" rows={2} aria-label="Channel URLs" placeholder="tgram://bot/chat  mailto://user:pass@gmail.com" value={urls} onChange={(e) => setUrls(e.target.value)} />
      <div style={{ display: "flex", gap: 8 }}>
        <button className="btn sm" disabled={!sid || !urls.trim()} onClick={save}>Save channels</button>
        <button className="btn sm" disabled={!sid} onClick={test}>Send test</button>
      </div>
    </div>
  );
}

/** Real trades against the strategy's. */
export function Reconcile({ result }: ViewProps) {
  const r = meta(result).reconcile;
  if (!r?.real) return <Skipped reason="paste real trades (date,symbol,side,price) in settings" />;
  return <div className="rs"><dl className="rs-tiles">{([["Taken", pct(r.same_share ?? 0, 0)], ["Trades taken", `${r.matched} of ${r.model}`], ["Skipped", String(r.skipped)], ["Extra", String(r.extra)], ["Fill against the test", isNum(r.avg_fill_bps) ? `${r.avg_fill_bps.toFixed(0)} bps` : "–"]] as const).map(([k, v]) => <div key={k}><dt>{k}</dt><dd className="num">{v}</dd></div>)}</dl></div>;
}
