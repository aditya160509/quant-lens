"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { X } from "@/kit/icons";
import { STUDIO_BASE } from "@/modules/studio/base";
import { EMPTY, searchTickers, useCards, useDo, useOverview, usePanel, useSaved, useSeries, type Doc, type Guard, type Holding, type Saved } from "../api";
import { Pick, pct } from "../views/parts";
import { Dialog } from "./Dialog";
import { useMeasures } from "./Measures";
import { Record } from "./Record";
import { TickerField } from "./TickerField";

const name = (ref: string) => ref.replace(/_/g, "-"), plain = (h: Holding) => !/^[spxF]:/.test(h.ref);
/** A number as it is typed. It is read when the field is left, so half a number is never saved. */
function Num({ value, times = 1, label, onChange, placeholder = "", unit }: { value: number | null | undefined; times?: number; label: string; onChange: (v: number | null) => void; placeholder?: string; unit?: string }) {
  const shown = value === null || value === undefined ? "" : String(Number((value * times).toFixed(times === 1 ? 6 : 2))), [text, setText] = useState<string | null>(null);
  const take = () => { if (text === null) return; const v = Number(text.replace(/[,$%\s]/g, "")); if (text.trim() === "") onChange(null); else if (Number.isFinite(v)) onChange(v / times); setText(null); };
  return <label className="pf-num"><input className="input sm num" inputMode="decimal" aria-label={label} placeholder={placeholder} value={text ?? shown} onChange={(e) => setText(e.target.value)} onBlur={take} onKeyDown={(e) => { if (e.key === "Enter") take(); }} />{unit ? <span>{unit}</span> : null}</label>;
}

const LIMITS: [Exclude<keyof Guard, "own">, string, "%" | ""][] = [["holding", "Largest holding", "%"], ["group", "Largest group", "%"], ["vol", "Volatility a year", "%"], ["loss", "Daily loss, 1 day in 20", "%"], ["fall", "Below its highest value", "%"], ["beta", "Market beta", ""]];

export function Editor() {
  const { panel, open } = usePanel();
  if (panel?.kind !== "edit") return null;
  return <Form key={panel.id ?? "new"} id={panel.id} start={panel.start} onClose={() => open(null)} />;
}

function Form({ id, start, onClose }: { id: string | null; start?: Partial<Doc>; onClose: () => void }) {
  const saved = useSaved(id), look = useOverview(id), cards = useCards().data ?? [], series = useSeries().data ?? [], mine = useMeasures(), act = useDo(), factors = useQuery({ queryKey: ["portfolio-tickers", "F:"], queryFn: () => searchTickers("F:", 100), staleTime: Infinity }).data ?? [];
  const strategies = useQuery({ queryKey: ["portfolio-strategies"], staleTime: 60_000, retry: false, queryFn: () => fetch(`${STUDIO_BASE}/strategies`).then((r) => (r.ok ? r.json() : { strategies: [] })).then((d: { strategies?: { id: string; name: string }[] }) => d.strategies ?? []) }).data ?? [];
  const [doc, setDoc] = useState<Doc | null>(id ? null : { ...EMPTY, ...start }), [busy, setBusy] = useState(false), [tab, setTab] = useState<"holdings" | "limits" | "trades">("holdings");
  useEffect(() => { if (saved.data && !doc) setDoc(structuredClone(saved.data)); }, [saved.data, doc]);
  const worth = useMemo(() => new Map(((look.data?.tables.holdings ?? []) as { ref: string; value: number; weight: number; name: string }[]).map((r) => [r.ref, r])), [look.data]);
  if (!doc) return <Dialog title="Edit portfolio" onClose={onClose} foot={null}><div className="skel" style={{ height: 240 }} /></Dialog>;
  const byWeight = doc.holdings.some((h) => h.weight !== null && h.weight !== undefined), names = saved.data?.names ?? {};
  const label = (h: Holding) => names[h.ref] ?? worth.get(h.ref)?.name ?? (h.ref.startsWith("s:") ? strategies.find((s) => s.id === h.ref.slice(2))?.name : h.ref.startsWith("p:") ? cards.find((c) => c.id === h.ref.slice(2))?.name : h.ref.startsWith("x:") ? series.find((s) => s.id === h.ref.slice(2))?.name : factors.find((f) => f.symbol === h.ref)?.name) ?? name(h.ref);
  const set = (i: number, part: Partial<Holding>) => setDoc({ ...doc, holdings: doc.holdings.map((h, j) => (j === i ? { ...h, ...part } : h)) });
  const add = (ref: string) => { if (!doc.holdings.some((h) => h.ref === ref)) setDoc({ ...doc, holdings: [...doc.holdings, { ref, group: "", account: "", ...(byWeight ? { weight: 0 } : ref.includes(":") ? { amount: 10_000 } : { shares: 0 }) }] }); };
  const basis = (to: string) => {
    if ((to === "weight") === byWeight) return;
    const total = look.data ? Number((look.data.summary_cards?.[0] as { value: number })?.value) : doc.value;
    setDoc(to === "weight" ? { ...doc, value: Math.max(1, Math.round(total || doc.value)), holdings: doc.holdings.map((h) => ({ ...h, weight: Number((worth.get(h.ref)?.weight ?? 1 / Math.max(doc.holdings.length, 1)).toFixed(6)), shares: null, amount: null })) }
      : { ...doc, cash: Math.round(doc.value * (1 - sum)), holdings: doc.holdings.map((h) => ({ ...h, amount: (h.weight ?? 0) * doc.value, weight: null, shares: null })) });
  };
  const sum = doc.holdings.reduce((s, h) => s + (h.weight ?? 0), 0), aim = doc.holdings.some((h) => h.target !== null && h.target !== undefined) ? doc.holdings.reduce((s, h) => s + (h.target ?? 0), 0) : null, accounts = doc.holdings.some((h) => h.account), groups = [...new Set(doc.holdings.map((h) => h.group).filter(Boolean))];
  const others = [...strategies.map((s) => [`s:${s.id}`, s.name, "Strategies"]), ...cards.filter((c) => c.id !== id).map((c) => [`p:${c.id}`, c.name, "Portfolios"]), ...series.map((s) => [`x:${s.id}`, s.name, "Own series"])].filter(([r]) => !doc.holdings.some((h) => h.ref === r));
  const save = async () => {
    setBusy(true);
    const body = { ...doc, name: doc.name.trim() || "Portfolio", holdings: doc.holdings.map((h) => ({ ...h, group: h.group.trim(), account: h.account.trim() })) };
    const ok = id && saved.data ? await act.edit(saved.data as Saved, body) : await act.create(body);
    setBusy(false);
    if (ok) onClose();
  };
  const targets = (f: (h: Holding) => number | null) => setDoc({ ...doc, holdings: doc.holdings.map((h) => { const v = f(h); return { ...h, target: v === null ? null : Number(v.toFixed(6)) }; }) });
  return (
    <Dialog wide title={id ? "Edit portfolio" : "New portfolio"} onClose={onClose} foot={<><button type="button" className="btn" onClick={onClose}>Cancel</button><button type="button" className="btn primary" disabled={busy || !doc.holdings.length} onClick={() => void save()}>{busy ? "Saving" : "Save"}</button></>}>
      <div className="pf-form">
        <label className="field"><span>Name</span><input className="input" autoFocus={!id} maxLength={80} value={doc.name} onChange={(e) => setDoc({ ...doc, name: e.target.value })} /></label>
        <label className="field"><span>Compare with</span><select className="input" value={doc.benchmark} onChange={(e) => setDoc({ ...doc, benchmark: e.target.value })}>{[...new Set([doc.benchmark, "SPY", "VTI", "QQQ", "AGG", "EFA"])].filter((b) => !/^[pF]:/.test(b)).map((b) => <option key={b} value={b}>{name(b)}</option>)}{cards.filter((c) => c.id !== id).map((c) => <option key={c.id} value={`p:${c.id}`}>{c.name}</option>)}{factors.length ? <optgroup label="Factors">{factors.map((f) => <option key={f.symbol} value={f.symbol}>{f.name}</option>)}</optgroup> : null}</select></label>
      </div>
      <Pick<"holdings" | "limits" | "trades"> label="Part" value={tab} options={[["holdings", "Holdings"], ["limits", "Limits"], ...(doc.trades.length ? [["trades", "Trades"] as ["trades", string]] : [])]} onChange={setTab} />
      {tab === "limits" ? <div className="pf-form pf-limits">{LIMITS.map(([k, text, unit]) => <label key={k} className="field"><span>{text}</span><Num label={text} value={doc.limits[k]} times={unit ? 100 : 1} unit={unit} placeholder="Off" onChange={(v) => setDoc({ ...doc, limits: { ...doc.limits, [k]: v } })} /></label>)}
        {(mine.data?.measures ?? []).map((m) => <label key={m.name} className="field"><span>{`${m.name}, ${m.better === "less" ? "at most" : "at least"}`}</span><Num label={m.name} value={doc.limits.own?.[m.name]} times={m.unit === "pct" ? 100 : 1} unit={m.unit === "pct" ? "%" : undefined} placeholder="Off" onChange={(v) => { const own = { ...doc.limits.own }; if (v === null) delete own[m.name]; else own[m.name] = v; setDoc({ ...doc, limits: { ...doc.limits, own } }); }} /></label>)}
        <label className="field"><span>A holding may drift from its target by</span><Num label="Band" value={doc.limits.band} times={100} unit="points" onChange={(v) => setDoc({ ...doc, limits: { ...doc.limits, band: v && v > 0 ? v : 0.05 } })} /></label></div>
        : tab === "trades" ? <>{saved.data && id ? <Record saved={saved.data} onChanged={() => setDoc(null)} /> : null}<div className="rs-scroll pf-tall"><table className="ch-rows"><thead><tr><th scope="col">Date</th><th scope="col" className="ch-set">What</th><th scope="col" className="ch-set">Holding</th><th scope="col">Shares</th><th scope="col">Price</th><th scope="col">Amount</th><th scope="col">Split since</th><th scope="col" /></tr></thead>
          <tbody>{doc.trades.map((t, i) => <tr key={t.id || i}><th scope="row">{t.date}</th><td className="ch-set">{t.kind}</td><td className="ch-set">{t.ref ? name(t.ref) : ""}</td><td>{t.shares || ""}</td><td>{t.price ? t.price.toFixed(2) : ""}</td><td>{t.amount.toFixed(2)}</td><td>{t.shares ? <Num label={`Split of ${t.ref}`} value={t.split} onChange={(v) => setDoc({ ...doc, trades: doc.trades.map((x, j) => (j === i ? { ...x, split: v && v > 0 ? v : 1 } : x)) })} /> : null}</td><td><button type="button" className="icon-btn" aria-label="Remove trade" onClick={() => setDoc({ ...doc, trades: doc.trades.filter((_, j) => j !== i) })}><X size={12} /></button></td></tr>)}</tbody></table></div></>
        : <>
          <div className="pf-top"><Pick label="Kept by" value={byWeight ? "weight" : "shares"} options={[["shares", "Shares"], ["weight", "Weights"]]} onChange={basis} />
            {byWeight ? <label className="pf-inline">Worth<Num label="Worth" value={doc.value} unit="$" onChange={(v) => setDoc({ ...doc, value: v && v > 0 ? v : doc.value })} /></label> : <label className="pf-inline">Cash<Num label="Cash" value={doc.cash} unit="$" onChange={(v) => setDoc({ ...doc, cash: v ?? 0 })} /></label>}</div>
          <div className="rs-scroll pf-tall"><table className="ch-rows pf-edit"><thead><tr><th scope="col">Holding</th><th scope="col">{byWeight ? "Weight, %" : "Shares"}</th>{byWeight ? null : <th scope="col">Paid a share</th>}<th scope="col">Target, %</th><th scope="col" className="ch-set">Group</th>{accounts ? <th scope="col" className="ch-set">Account</th> : null}<th scope="col" className="ch-set">Tags</th><th scope="col" className="ch-set">Orders may</th><th scope="col" /></tr></thead>
            <tbody>{doc.holdings.map((h, i) => { const n = label(h); return <tr key={`${h.ref}|${h.account}|${i}`}><th scope="row" title={n}>{n}</th>
              <td>{byWeight ? <Num label={`Weight of ${n}`} value={h.weight} times={100} onChange={(v) => set(i, { weight: v ?? 0 })} /> : plain(h) && h.amount == null ? <Num label={`Shares of ${n}`} value={h.shares} onChange={(v) => set(i, { shares: v ?? 0 })} /> : <Num label={`Money in ${n}`} unit="$" value={h.amount ?? (worth.get(h.ref) ? Math.round(worth.get(h.ref)!.value) : null)} onChange={(v) => set(i, { amount: v ?? 0, shares: null })} />}</td>
              {byWeight ? null : <td>{plain(h) ? <Num label={`Cost of ${n}`} value={h.cost} onChange={(v) => set(i, { cost: v })} /> : null}</td>}
              <td><Num label={`Target of ${n}`} value={h.target} times={100} onChange={(v) => set(i, { target: v })} /></td>
              <td className="ch-set"><input className="input sm" list="pf-groups" aria-label={`Group of ${n}`} value={h.group} onChange={(e) => set(i, { group: e.target.value })} /></td>
              {accounts ? <td className="ch-set"><input className="input sm" aria-label={`Account of ${n}`} value={h.account} onChange={(e) => set(i, { account: e.target.value })} /></td> : null}
              <td className="ch-set"><input className="input sm" aria-label={`Tags of ${n}`} defaultValue={(h.tags ?? []).join(", ")} onBlur={(e) => set(i, { tags: [...new Set(e.target.value.split(",").map((t) => t.trim()).filter(Boolean))].slice(0, 20) })} /></td>
              <td className="ch-set"><select className="input sm" aria-label={`What orders may do with ${n}`} value={h.rule ?? ""} onChange={(e) => set(i, { rule: e.target.value as Holding["rule"] })}><option value="">Buy and sell</option><option value="never_sell">Only buy</option><option value="never_buy">Only sell</option><option value="leave">Leave it alone</option></select></td>
              <td><button type="button" className="icon-btn" aria-label={`Remove ${n}`} onClick={() => setDoc({ ...doc, holdings: doc.holdings.filter((_, j) => j !== i) })}><X size={12} /></button></td></tr>; })}</tbody>
            {byWeight || aim !== null ? <tfoot><tr><th scope="row">Total</th><td data-tone={byWeight && sum > 1.0001 ? "down" : undefined}>{byWeight ? pct(sum, 1) : ""}</td>{byWeight ? null : <td />}<td data-tone={aim !== null && aim > 1.0001 ? "down" : undefined}>{aim === null ? "" : pct(aim, 1)}</td><td /></tr></tfoot> : null}</table></div>
          <datalist id="pf-groups">{groups.map((g) => <option key={g} value={g} />)}</datalist>
          <div className="pf-foot"><TickerField label="Add a ticker" onPick={add} />
            {others.length ? <select className="input sm" aria-label="Add something else" value="" onChange={(e) => { if (e.target.value) add(e.target.value); }}><option value="">Add something else…</option>{[...new Set(others.map(([, , k]) => k))].map((k) => <optgroup key={k} label={k}>{others.filter((o) => o[2] === k).map(([r, n]) => <option key={r} value={r}>{n}</option>)}</optgroup>)}</select> : null}
            <span className="pf-btns"><button type="button" className="btn sm ghost" disabled={!doc.holdings.length} onClick={() => targets(() => 1 / doc.holdings.length)}>Equal targets</button><button type="button" className="btn sm ghost" disabled={!worth.size && !byWeight} onClick={() => targets((h) => (byWeight ? h.weight ?? 0 : worth.get(h.ref)?.weight ?? 0))}>Targets as held</button>{accounts || !doc.holdings.length ? null : <button type="button" className="btn sm ghost" onClick={() => setDoc({ ...doc, holdings: doc.holdings.map((h) => ({ ...h, account: "Main" })) })}>Accounts</button>}</span></div>
          {doc.holdings.some((h) => h.ref.startsWith("s:")) ? <table className="ch-rows pf-edit"><thead><tr><th scope="col">Strategy</th><th scope="col">Counts from</th><th scope="col">Aim at volatility, %</th><th scope="col">On</th></tr></thead><tbody>{doc.holdings.map((h, i) => h.ref.startsWith("s:") ? <tr key={h.ref}><th scope="row">{label(h)}</th><td><input className="input sm" type="date" aria-label={`Start of ${label(h)}`} value={h.start ?? ""} onChange={(e) => set(i, { start: e.target.value || null })} /></td><td><Num label={`Volatility of ${label(h)}`} value={h.vol} times={100} placeholder="Off" onChange={(v) => set(i, { vol: v })} /></td><td><input type="checkbox" className="switch" aria-label={`${label(h)} on`} checked={!h.off} onChange={(e) => set(i, { off: !e.target.checked })} /></td></tr> : null)}</tbody></table> : null}
        </>}
    </Dialog>
  );
}
