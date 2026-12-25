"use client";

import { useMemo } from "react";
import { createPortal } from "react-dom";
import { useQuery } from "@tanstack/react-query";
import { X } from "@/kit/icons";
import { getBars } from "./api";
import { parse } from "./bricks";
import { desk, useDesk } from "./desk";
import { answers } from "./engine";
import { ours } from "./provider";
import { onChart } from "./scripts";
import { price } from "./Watchlist";

/** The chart as a table: every bar with its prices and the value of each script line, to read or to take away. */
export function Numbers() {
  const open = useDesk((s) => s.open === "numbers"), ws = useDesk((s) => s.ws), cell = ws?.active, symbol = cell ? parse(cell.symbol).name : "", tf = cell?.timeframe ?? "1D", bars = useQuery({ queryKey: ["charts", "numbers", symbol, tf], enabled: open && !!symbol, queryFn: () => getBars(symbol, ours(tf), { limit: 5000 }) }).data;
  const lines = useMemo(() => (open ? onChart().flatMap((h) => { const a = answers.get(h.id)?.answer; return a?.ok === true ? a.drawn.series.filter((s) => s.points && s.visible !== false && !String(s.title).endsWith(" joined")).map((s) => ({ name: `${a.short || a.title} ${s.title}`, by: new Map((s.points as { time: number; value: number | null }[]).map((p) => [p.time, p.value])) })) : []; }) : []), [open, bars]); if (!open) return null; // eslint-disable-line react-hooks/exhaustive-deps
  const day = (t: number) => new Date(t).toISOString().slice(0, 16).replace("T", " ").replace(" 00:00", ""), close = () => desk().show(null), csv = () => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([[["time", "open", "high", "low", "close", "volume", ...lines.map((l) => JSON.stringify(l.name))].join(","), ...(bars ?? []).map((b) => [new Date(b.time).toISOString(), b.open, b.high, b.low, b.close, b.volume ?? "", ...lines.map((l) => l.by.get(b.time) ?? "")].join(","))].join("\n")], { type: "text/csv" })); a.download = `${symbol} ${tf}.csv`; a.click(); };
  return createPortal(<div className="cht-veil" onMouseDown={(e) => e.target === e.currentTarget && close()}><div className="cht-window cht-numbers" role="dialog" aria-label="Numbers" tabIndex={-1} ref={(e) => e?.focus()} onKeyDown={(e) => e.key === "Escape" && close()}><header><h3>{symbol}</h3><button type="button" className="btn" onClick={csv}>Download</button><button type="button" className="icon-btn" aria-label="Close" onClick={close}><X size={15} /></button></header><div><table><thead><tr>{["Time", "Open", "High", "Low", "Close", "Volume", ...lines.map((l) => l.name)].map((h, i) => <th key={`${h}${i}`}>{h}</th>)}</tr></thead><tbody>{[...(bars ?? [])].reverse().slice(0, 600).map((b) => <tr key={b.time}><td>{day(b.time)}</td><td>{price(b.open)}</td><td>{price(b.high)}</td><td>{price(b.low)}</td><td>{price(b.close)}</td><td>{b.volume?.toLocaleString("en-US")}</td>{lines.map((l, i) => <td key={i}>{price(l.by.get(b.time))}</td>)}</tr>)}</tbody></table></div></div></div>, document.querySelector(".ws") ?? document.body);
}
