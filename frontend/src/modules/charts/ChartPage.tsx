"use client";

import { useEffect, useRef } from "react";
import { useWorkspace } from "@/workspace/WorkspaceShell";
import { useDesk } from "./desk";
import { AlertBox } from "./AlertBox";
import { Indicators } from "./Indicators";
import { Layouts } from "./Layouts";
import { Panels } from "./Panels";
import { Replay } from "./Replay";
import "./charts.css";

export default function ChartPage() {
  const host = useRef<HTMLDivElement>(null), { theme } = useWorkspace(), dark = theme === "dark";
  useEffect(() => {
    let gone = false, ws: ReturnType<typeof import("./boot")["open"]> | null = null; const el = host.current!;
    void import("./boot").then((b) => { if (gone) return; ws = b.open(el, dark); const tell = () => { const c = ws!.active; useDesk.setState((s) => ({ symbol: c.symbol, tf: c.timeframe, turn: s.turn + 1 })); }; useDesk.setState({ ws }); ws.on("cell:active", tell); ws.on("state:changed", tell); tell(); if (process.env.NODE_ENV !== "production") (window as unknown as { ws: unknown }).ws = ws; });
    return () => { gone = true; ws?.destroy(); useDesk.setState({ ws: null, bodies: {} }); };
    // the theme is changed in place below
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const ws = useDesk((s) => s.ws);
  useEffect(() => { let off: (() => void) | undefined, on = true; if (ws) void Promise.all([import("./alerts"), import("./marks")]).then(([a, m]) => { if (!on) return; const x = a.watch(), y = m.mark(ws); off = () => { x(); y(); }; }); return () => { on = false; off?.(); }; }, [ws]);
  useEffect(() => { if (ws && host.current) void import("./boot").then((b) => { if (host.current) ws.setTheme(b.theme(host.current, dark) as never); }); }, [ws, dark]);
  return <div className="cht"><div ref={host} className="cht-main" /><Indicators /><AlertBox /><Panels /><Layouts /><Replay /></div>;
}
