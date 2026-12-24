"use client";

import { Code2, Download, Maximize2, Minimize2, Play, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { MAX_HEIGHT, SANDBOX, lockPage, readMessage, themeOf } from "./lockedPage";

const libs = new Map<string, Promise<string>>();
const lib = (name: string) => { if (!libs.has(name)) libs.set(name, fetch(`/studio-lib/${name}`).then((r) => { if (!r.ok) throw new Error(`Could not load ${name}`); return r.text(); }).catch((e) => { libs.delete(name); throw e; })); return libs.get(name)!; };

/** One HTML page from results.py or report.html, in a frame that can draw and nothing else. */
export function HtmlPage({ title, html, height, wants, symbols, onOpen }: { title: string; html: string; height: number | null; wants: string[]; symbols: ReadonlySet<string>; onOpen?: (symbol: string, date: string) => void }) {
  const root = useRef<HTMLElement>(null), frame = useRef<HTMLIFrameElement>(null), theme = useRef<Record<string, string>>({});
  const [doc, setDoc] = useState<string | null>(null);
  const [tall, setTall] = useState(height ?? 360);
  const [mode, setMode] = useState<"page" | "source" | "stopped">("page");
  const [full, setFull] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const wanted = wants.join();

  useEffect(() => {
    let live = true;
    theme.current = themeOf(root.current!);
    Promise.all(wanted ? wanted.split(",").map(lib) : []).then((code) => { if (live) { setError(null); setDoc(lockPage(html, theme.current, code)); } }, (e: Error) => live && setError(e.message));
    return () => { live = false; };
  }, [html, wanted]);

  useEffect(() => {
    const listen = (e: MessageEvent) => {
      if (!frame.current || e.source !== frame.current.contentWindow) return;
      const m = readMessage(e.data, symbols);
      if (m?.type === "size" && height === null) setTall(m.height);
      if (m?.type === "open") onOpen?.(m.symbol, m.date);
    };
    window.addEventListener("message", listen);
    const ws = root.current!.closest(".ws-tokens, .ws");
    const watch = new MutationObserver(() => frame.current?.contentWindow?.postMessage({ type: "theme", vars: themeOf(root.current!) }, "*"));
    if (ws) watch.observe(ws, { attributes: true, attributeFilter: ["class", "style", "data-theme"] });
    const change = () => setFull(document.fullscreenElement === root.current);
    document.addEventListener("fullscreenchange", change);
    return () => { window.removeEventListener("message", listen); document.removeEventListener("fullscreenchange", change); watch.disconnect(); };
  }, [symbols, height, onOpen]);

  const save = () => {
    const url = URL.createObjectURL(new Blob([doc ?? ""], { type: "text/html" }));
    Object.assign(document.createElement("a"), { href: url, download: `${title.replace(/[^\w-]+/g, "_") || "page"}.html` }).click();
    URL.revokeObjectURL(url);
  };
  const tool = (label: string, icon: React.ReactNode, act: () => void, pressed?: boolean) => <button type="button" className="btn sm ghost" aria-label={label} title={label} aria-pressed={pressed} onClick={act}>{icon}</button>;
  return (
    <section ref={root} className="dv-html" data-full={full || undefined}>
      <header>
        <b>{title}</b>
        {tool(mode === "source" ? "Show page" : "Show source", <Code2 size={14} />, () => setMode(mode === "source" ? "page" : "source"), mode === "source")}
        {mode === "stopped" ? tool("Start page", <Play size={14} />, () => setMode("page")) : tool("Stop page", <Square size={13} />, () => setMode("stopped"))}
        {tool("Download .html", <Download size={14} />, save)}
        {tool(full ? "Leave full screen" : "Full screen", full ? <Minimize2 size={14} /> : <Maximize2 size={14} />, () => void (full ? document.exitFullscreen() : root.current?.requestFullscreen()))}
      </header>
      {error ? <p className="bd-find error"><b>Not drawn</b>{error}</p> : mode === "source" ? <pre>{html}</pre> : mode === "stopped" ? <p className="dv-empty">Stopped</p>
        : doc ? <iframe ref={frame} title={title} srcDoc={doc} sandbox={SANDBOX} referrerPolicy="no-referrer" style={{ height: full ? undefined : Math.min(tall, MAX_HEIGHT) }} /> : null}
    </section>
  );
}
