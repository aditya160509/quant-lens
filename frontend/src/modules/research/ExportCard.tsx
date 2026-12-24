"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import toast from "react-hot-toast";
import { X } from "@/kit/icons";
import { download } from "@/charts/export";
import { cardSvg, printSvg, svgBlob } from "@/charts/toSvg";
import { Segmented } from "@/workspace/ui";

const SIZES: [string, string, number, number][] = [["slide", "Slide", 1600, 900], ["half", "Half a page", 1200, 760], ["page", "Page", 1240, 1754], ["square", "Square", 1080, 1080], ["own", "Own size", 0, 0]];
const start = { size: "slide", width: 1600, height: 900, words: 1.25, theme: "light" as "light" | "dark", titled: true };

/** One card at the size, text size and theme of where it is going. */
export function ExportCard({ name, title, onClose, children }: { name: string; title: string; onClose: () => void; children: ReactNode }) {
  const box = useRef<HTMLDialogElement>(null), stage = useRef<HTMLDivElement>(null), [o, setO] = useState(() => { try { return { ...start, ...(JSON.parse(localStorage.getItem("card-export") ?? "{}") as Partial<typeof start>) }; } catch { return start; } });
  const set = (c: Partial<typeof start>) => setO((p) => { const next = { ...p, ...c }; try { localStorage.setItem("card-export", JSON.stringify(next)); } catch { /* storage blocked */ } return next; });
  const known = SIZES.find(([k]) => k === o.size), [w, h] = known && known[2] ? [known[2], known[3]] : [o.width, o.height], inner = Math.round((h > w ? 720 : 1040) / o.words), fits = Math.min(1, (h > w ? 380 : 660) / inner);
  useEffect(() => { box.current?.showModal(); }, []);
  const make = () => cardSvg(stage.current!, { width: w, height: h, title: o.titled ? title : undefined, background: getComputedStyle(stage.current!).getPropertyValue("--panel") });
  const save = async (as: "svg" | "png" | "pdf" | "copy") => {
    const svg = make();
    if (as === "svg") return download(`${name}.svg`, new Blob([svg], { type: "image/svg+xml" }));
    if (as === "pdf") return printSvg(svg, w, h, title);
    const png = await svgBlob(svg, w, h);
    if (!png) return;
    if (as === "png") return download(`${name}.png`, png);
    try { await navigator.clipboard.write([new ClipboardItem({ "image/png": png })]); toast.success("Copied"); } catch { download(`${name}.png`, png); }
  };
  return (
    <dialog ref={box} className="xp" aria-label={`Export ${title}`} onClose={onClose} onClick={(e) => { if (e.target === e.currentTarget) e.currentTarget.close(); }}>
      <header><b>Export {title}</b><button type="button" className="btn sm icon ghost" aria-label="Close" onClick={() => box.current?.close()}><X size={14} /></button></header>
      <div className="xp-body">
        <div className={`xp-view ws-tokens${o.theme === "light" ? " is-light" : ""}`} style={{ aspectRatio: `${w} / ${h}` }}><div style={{ width: inner, zoom: fits }}><div ref={stage} className="xp-stage">{children}</div></div></div>
        <div className="xp-set">
          <label className="cp-line"><span>Size</span><select className="input sm" value={o.size} onChange={(e) => set({ size: e.target.value, ...(e.target.value === "own" ? { width: w, height: h } : {}) })}>{SIZES.map(([k, l, a, b]) => <option key={k} value={k}>{a ? `${l}, ${a} × ${b}` : l}</option>)}</select></label>
          {o.size === "own" ? <label className="cp-line"><span>Width, height</span><span className="cp-two">{(["width", "height"] as const).map((k) => <input key={k} className="input sm num" type="number" min={200} max={6000} aria-label={k} value={o[k]} onChange={(e) => set({ [k]: Math.min(6000, Math.max(200, Number(e.target.value) || 200)) })} />)}</span></label> : null}
          <label className="cp-line"><span>Text size</span><input type="range" className="range" min={0.7} max={2.4} step={0.05} value={o.words} style={{ ["--fill" as string]: `${((o.words - 0.7) / 1.7) * 100}%` }} onChange={(e) => set({ words: Number(e.target.value) })} /></label>
          <div className="cp-line"><span>Colours</span><Segmented label="Colours" value={o.theme} onChange={(theme) => set({ theme })} options={[{ value: "light", label: "Light" }, { value: "dark", label: "Dark" }]} /></div>
          <label className="cp-line"><span>Title</span><input type="checkbox" className="switch" checked={o.titled} onChange={(e) => set({ titled: e.target.checked })} /></label>
          <div className="xp-go">{([["png", "PNG"], ["svg", "SVG"], ["pdf", "PDF"], ["copy", "Copy"]] as const).map(([k, l], i) => <button key={k} type="button" className={`btn sm${i ? "" : " primary"}`} onClick={() => void save(k)}>{l}</button>)}</div>
        </div></div>
    </dialog>
  );
}
