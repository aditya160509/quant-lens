import { studio } from "../api";
import type { DrawingTypeKey } from "@luxalgo/vela";

/** How the chart looks: kept per user, in templates and in shared links. */
export type View = {
  style: string; scale: string; tf: Tf; dw: boolean; blind: boolean; rail: boolean; eq?: boolean; regime?: boolean; auto?: boolean; rank?: boolean;
  heat?: boolean; bubbles?: boolean; profile?: boolean; vol?: boolean; ad?: boolean; tint?: boolean; htf?: "" | "W" | "M"; half?: number;
};
export type Tf = "1d" | "1w" | "1mo";
export type Spread = { sym: string; mode: "ratio" | "diff" };
/** What a chart link carries (`?chart=`). */
export type ChartLink = { sym: string; view: View; compare: string[]; spread: Spread | null; range: { from: number; to: number } | null };
export const TFS: [Tf, string, string][] = [["1d", "D", "Daily bars"], ["1w", "W", "Weekly bars"], ["1mo", "M", "Monthly bars"]];
export const VIEW0: View = { style: "candles", scale: "price", tf: "1d", dw: false, blind: false, rail: true, vol: true };
const VIEW_KEY = "studio:chart:view";
export const readView = (): View => { try { return { ...VIEW0, ...JSON.parse(localStorage.getItem(VIEW_KEY) ?? "{}") }; } catch { return VIEW0; } };
export const encodeLink = (l: ChartLink) => btoa(JSON.stringify(l)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
/** Null for anything that is not a chart link; unknown fields fall back to the defaults. */
export function decodeLink(text: string | null): ChartLink | null {
  if (!text) return null;
  try {
    const l = JSON.parse(atob(text.replace(/-/g, "+").replace(/_/g, "/"))) as Partial<ChartLink>;
    if (typeof l.sym !== "string" || !/^[A-Z0-9.^=-]{1,20}$/.test(l.sym)) return null;
    return { sym: l.sym, view: { ...VIEW0, ...l.view }, compare: (l.compare ?? []).filter((c) => typeof c === "string").slice(0, 6), spread: l.spread ?? null, range: Number.isFinite(l.range?.from) && Number.isFinite(l.range?.to) ? l.range! : null };
  } catch { return null; }
}

// Drawings, view, templates, watchlist and colours mirror to the server, so they follow the user to any browser.
const CHART_KEYS = /^studio:(drawings|chart):/;
let pulled: Promise<void> | null = null;
export const pullChart = () => (pulled ??= studio<{ value: Record<string, string> | null }>("GET", "/build/prefs/chart").then((r) => { try { for (const [k, v] of Object.entries(r.value ?? {})) if (CHART_KEYS.test(k)) localStorage.setItem(k, v); } catch { /* blocked */ } }, () => undefined));
let timer: ReturnType<typeof setTimeout> | undefined;
const push = () => { clearTimeout(timer); timer = setTimeout(() => {
  const out: Record<string, string> = {};
  try { for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i)!; if (CHART_KEYS.test(k)) out[k] = localStorage.getItem(k)!; } } catch { return; }
  void studio("PUT", "/build/prefs/chart", out).catch(() => undefined);
}, 1200); };
export const load = <T,>(key: string, empty: T): T => { try { return (JSON.parse(localStorage.getItem(key) ?? "null") as T) ?? empty; } catch { return empty; } };
/** Saves to this browser at once and to the server shortly after. */
export const store = (key: string, value: unknown) => { try { localStorage.setItem(key, JSON.stringify(value)); push(); } catch { /* blocked or full */ } };
export const saveView = (v: View) => store(VIEW_KEY, v);

/** Drawing tools by group (one flyout each). */
export const TOOL_GROUPS: { id: string; label: string; tools: DrawingTypeKey[] }[] = [
  { id: "lines", label: "Lines", tools: ["trendline", "ray", "extendedline", "infoline", "trendangle", "hline", "hray", "vline", "crossline"] },
  { id: "channels", label: "Channels and pitchforks", tools: ["parallelchannel", "regressionchannel", "disjointchannel", "flattopbottom", "pitchfork", "schiffpitchfork", "modifiedschiffpitchfork", "insidepitchfork"] },
  { id: "fib", label: "Fibonacci and Gann", tools: ["fibretracement", "fibextension", "fibextensiontrend", "fibchannel", "fibfan", "fibspeedfan", "fibtimezones", "trendfibtime", "fibcircles", "fibarcs", "fibwedge", "fibspiral", "gannfan", "gannbox", "gannsquare"] },
  { id: "patterns", label: "Patterns", tools: ["elliottimpulse", "elliottcorrection", "headshoulders", "abcd", "xabcd", "gartley", "bat", "butterfly", "crab", "shark", "cypher", "fairvaluegap", "orderblock", "liquidity"] },
  { id: "shapes", label: "Shapes", tools: ["box", "rotatedrect", "ellipse", "circle", "triangle", "polyline", "path", "arc", "curve", "freehand", "highlighter", "arrow"] },
  { id: "text", label: "Text and marks", tools: ["text", "note", "callout", "comment", "pricenote", "pricelabel", "signpost", "flagmark", "iconstamp", "arrowmarkup", "arrowmarkdown"] },
  { id: "measure", label: "Measure", tools: ["datepricerange", "position", "anchoredvwap", "fixedrangevp"] },
];
/** Alt+key arms a tool while the chart has focus. */
export const TOOL_KEYS: Record<string, DrawingTypeKey> = { KeyT: "trendline", KeyH: "hline", KeyV: "vline", KeyR: "ray", KeyF: "fibretracement", KeyB: "box", KeyC: "parallelchannel", KeyN: "text", KeyP: "position", KeyM: "datepricerange", KeyA: "arrow" };
export const TOOL_NAME: Record<string, string> = { trendline: "Trend line", hline: "Horizontal line", vline: "Vertical line", hray: "Horizontal ray", box: "Rectangle", fibretracement: "Fib retracement", parallelchannel: "Parallel channel", datepricerange: "Date and price range", position: "Position", anchoredvwap: "Anchored VWAP", fixedrangevp: "Volume profile", freehand: "Brush", text: "Text" };
export const toolName = (t: string) => TOOL_NAME[t] ?? t[0]!.toUpperCase() + t.slice(1);
