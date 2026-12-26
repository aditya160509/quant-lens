"use client";

import dynamic from "next/dynamic";
import { useEffect, useRef } from "react";
import type { FeatureSpec } from "@/modules/research/types";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useTabs } from "./code/tabs";
import { useDesk } from "./desk";
import { AlertBox } from "./AlertBox";
import { Indicators } from "./Indicators";
import { Layouts } from "./Layouts";
import { Numbers } from "./Numbers";
import { Panels } from "./Panels";
import { Replay } from "./Replay";
import { Symbols, takeOver } from "./Symbols";
import "./charts.css";

const Dock = dynamic(() => import("./code/Dock").then((m) => m.Dock), { ssr: false });

export default function ChartPage({ features }: { features: FeatureSpec[] }) {
  useEffect(() => useDesk.setState({ features }), [features]);
  const host = useRef<HTMLDivElement>(null), { theme, registerPalette } = useWorkspace(), dark = theme === "dark";
  useEffect(() => {
    let gone = false, off = () => {}, ws: ReturnType<typeof import("./boot")["open"]> | null = null; const el = host.current!;
    void import("./boot").then((b) => { if (gone) return; ws = b.open(el, dark); off = takeOver(el); const tell = () => { const c = ws!.active; useDesk.setState((s) => ({ symbol: c.symbol, tf: c.timeframe, turn: s.turn + 1 })); }; useDesk.setState({ ws }); ws.on("cell:active", tell); ws.on("state:changed", tell); tell(); if (process.env.NODE_ENV !== "production") (window as unknown as { ws: unknown }).ws = ws; });
    return () => { gone = true; off(); ws?.destroy(); useDesk.setState({ ws: null, bodies: {} }); };
    // the theme is changed in place below
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const ws = useDesk((s) => s.ws);
  useEffect(() => { let off: (() => void) | undefined, on = true; if (ws) void Promise.all([import("./alerts"), import("./marks")]).then(([a, m]) => { if (!on) return; const x = a.watch(), y = m.mark(ws); off = () => { x(); y(); }; }); return () => { on = false; off?.(); }; }, [ws]);
  useEffect(() => { if (ws && host.current) void import("./boot").then((b) => { if (host.current) ws.setTheme(b.theme(host.current, dark) as never); }); }, [ws, dark]);
  useEffect(() => { if (!ws) return; const go = (id: string, label: string, run: () => void, keywords: string[] = []) => ({ id: `chart-${id}`, group: "Chart", label, keywords, run }), show = useDesk.getState().show, panel = (id: string) => () => void import("./scripts").then((m) => m.widget()?.togglePanel(id, true)), type = (id: string) => () => ws.active.setPriceStyle(id);
    registerPalette("charts", [go("ind", "Add an indicator", () => show("indicators")), go("sym", "Change the symbol", () => show("symbols", null, {})), go("cmp", "Compare with", () => show("symbols", null, { compare: true })), go("alert", "New alert", () => show("alert")), go("replay", "Replay", () => show("replay")), go("code", "Open the code editor", () => useDesk.setState({ dock: "editor" }), ["pine", "script"]), go("num", "Numbers", () => show("numbers"), ["table", "csv"]), ...([["list", "Watchlist"], ["about", "Details"], ["alerts", "Alerts"], ["dates", "Calendar"], ["objects", "Object tree"], ["dataWindow", "Data window"]] as const).map(([id, l]) => go(`p-${id}`, l, panel(id))), ...([["candles", "Candles"], ["atlas.hollow", "Hollow candles"], ["bars", "Bars"], ["atlas.hlcbars", "HLC bars"], ["line", "Line"], ["area", "Area"], ["linemarkers", "Line with markers"], ["stepline", "Step line"], ["columns", "Columns"], ["baseline", "Baseline"], ["heikinashi", "Heikin Ashi"], ["atlas.volcandles", "Volume candles"], ["atlas.footprint", "Volume footprint"], ["atlas.tpo", "Time at price"], ["atlas.profile", "Session volume profile"], ["atlas.renko", "Renko"], ["atlas.linebreak", "Line break"], ["atlas.kagi", "Kagi"], ["atlas.pnf", "Point and figure"], ["atlas.range", "Range bars"]] as const).map(([id, l]) => go(`t-${id}`, `Chart type: ${l}`, type(id)))]); return () => registerPalette("charts", []); }, [ws, registerPalette]);
  const dock = useDesk((s) => s.dock === "editor"), side = useTabs((s) => s.side), size = useTabs((s) => s.size), box = useRef<HTMLDivElement>(null);
  const bend = (e: React.PointerEvent) => { const el = e.currentTarget as HTMLElement, b = box.current!.getBoundingClientRect(); el.setPointerCapture(e.pointerId); const mv = (x: PointerEvent) => { const v = side === "right" ? ((b.right - x.clientX) / b.width) * 100 : ((b.bottom - x.clientY) / b.height) * 100; useTabs.setState({ size: { ...useTabs.getState().size, [side]: Math.max(20, Math.min(80, v)) } }); }, up = () => { el.removeEventListener("pointermove", mv); el.removeEventListener("pointerup", up); }; el.addEventListener("pointermove", mv); el.addEventListener("pointerup", up); };
  return <div className="cht" ref={box} data-dock={dock ? side : undefined}><div ref={host} className="cht-main" />{dock ? <><div className="cht-bend" onPointerDown={bend} /><div className="cht-side" style={{ flexBasis: `${size[side]}%` }}><Dock /></div></> : null}<Indicators /><Symbols /><Numbers /><AlertBox /><Panels /><Layouts /><Replay /></div>;
}
