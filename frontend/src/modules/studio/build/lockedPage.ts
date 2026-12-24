/** Turns a strategy's own HTML into a page that can run scripts but reach nothing: no network, no Studio, no navigation. */

/** Scripts only. Never add allow-same-origin: with scripts it lets the page take its own lock off. */
export const SANDBOX = "allow-scripts";
export const MAX_HEIGHT = 4000;
const CSP = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; connect-src 'none'; form-action 'none'; base-uri 'none'; frame-src 'none'";
const TOKENS = ["--bg", "--panel", "--line", "--line-2", "--text", "--text-2", "--text-3", "--accent", "--up", "--down", "--warn", "--s1", "--s2", "--s3", "--s4", "--s5", "--s6", "--font", "--code"];

/** Studio's colours and font as they are now, so a page matches the theme it opens in. */
export function themeOf(el: Element): Record<string, string> {
  const css = getComputedStyle(el), dark = !el.closest(".is-light");
  return { ...Object.fromEntries(TOKENS.map((k) => [k, css.getPropertyValue(k).trim()]).filter(([, v]) => v)), "color-scheme": dark ? "dark" : "light" };
}

const HOST = `(() => {
  const root = document.documentElement, say = (m) => parent.postMessage(m, "*");
  const paint = (t) => { for (const k in t) root.style.setProperty(k, t[k]); };
  window.studio = { open: (symbol, date) => say({ type: "open", symbol: String(symbol), date: String(date).slice(0, 10) }) };
  addEventListener("message", (e) => { if (e.source === parent && e.data && e.data.type === "theme") { paint(e.data.vars); dispatchEvent(new Event("themechange")); } });
  addEventListener("DOMContentLoaded", () => { const size = () => say({ type: "size", height: Math.ceil(document.body.getBoundingClientRect().bottom) }); new ResizeObserver(size).observe(document.body); size(); });
})();`;

export function lockPage(html: string, theme: Record<string, string> = {}, libs: string[] = []): string {
  const doc = new DOMParser().parseFromString(html, "text/html");
  doc.querySelectorAll("meta[http-equiv], base, link").forEach((n) => n.remove());
  const meta = doc.createElement("meta");
  meta.setAttribute("http-equiv", "Content-Security-Policy");
  meta.setAttribute("content", CSP);
  const style = doc.createElement("style");
  style.textContent = `:root{${Object.entries(theme).map(([k, v]) => `${k}:${v.replace(/[;{}<]/g, "")}`).join(";")}}body{margin:0;color:var(--text);font:13px/1.5 var(--font,system-ui)}`;
  const scripts = [HOST, ...libs].map((code) => { const s = doc.createElement("script"); s.textContent = code.replace(/<\/script/gi, "<\\/script").replace(/<!--/g, "<\\!--"); return s; });
  doc.head.prepend(meta, style, ...scripts);
  return `<!doctype html>\n${doc.documentElement.outerHTML}`;
}

export type PageMessage = { type: "size"; height: number } | { type: "open"; symbol: string; date: string };
/** The only two things a page may say. Anything else, or anything malformed, is null. */
export function readMessage(data: unknown, symbols: ReadonlySet<string>): PageMessage | null {
  const m = data as Record<string, unknown> | null;
  if (typeof m !== "object" || !m) return null;
  if (m.type === "size" && typeof m.height === "number" && Number.isFinite(m.height)) return { type: "size", height: Math.max(80, Math.min(m.height, MAX_HEIGHT)) };
  if (m.type === "open" && typeof m.symbol === "string" && symbols.has(m.symbol) && typeof m.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(m.date)) return { type: "open", symbol: m.symbol, date: m.date };
  return null;
}
