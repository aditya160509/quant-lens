"use client";

import { getDocument, GlobalWorkerOptions, TextLayer, type PDFDocumentProxy } from "pdfjs-dist";
import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, ZoomIn } from "@/kit/icons";
import { BASE } from "../api";
import { Busy, Nothing } from "../parts";

GlobalWorkerOptions.workerSrc = new URL("pdfjs-dist/build/pdf.worker.min.mjs", import.meta.url).toString();

/** A passage the reader marked. `boxes` are shares of the page, so they fit any size. */
export type Mark = { id: string; page: number; text: string; note: string; boxes: [number, number, number, number][] };

export function Reader({ id, marks, onMark, at }: { id: string; marks: Mark[]; onMark: (m: Mark) => void; at: { page: number; n: number } }) {
  const [doc, setDoc] = useState<PDFDocumentProxy | null>(null), [error, setError] = useState(""), [scale, setScale] = useState(1), box = useRef<HTMLDivElement>(null), [width, setWidth] = useState(0), [page, setPage] = useState(1);
  useEffect(() => {
    let off = false; const job = getDocument({ url: `${BASE}/refs/${id}/pdf` });
    job.promise.then((d) => { if (!off) setDoc(d); }, () => { if (!off) setError("The PDF could not be opened."); });
    return () => { off = true; void job.destroy(); };
  }, [id]);
  useEffect(() => { const el = box.current; if (!el) return; const ro = new ResizeObserver(([e]) => setWidth(Math.floor(e?.contentRect.width ?? 0))); ro.observe(el); return () => ro.disconnect(); }, []);
  const go = useCallback((n: number) => box.current?.querySelector(`[data-page="${n}"]`)?.scrollIntoView({ block: "start" }), []);
  useEffect(() => { if (doc && at.n) go(at.page); }, [at, doc, go]);

  const marked = () => {
    const s = window.getSelection(), text = s?.toString().trim() ?? "";
    if (!s || !text || !s.rangeCount) return;
    const el = (s.anchorNode?.parentElement ?? null)?.closest<HTMLElement>("[data-page]");
    if (!el) return;
    const r = el.getBoundingClientRect(), boxes = [...s.getRangeAt(0).getClientRects()].filter((q) => q.width > 2 && q.top >= r.top - 2 && q.bottom <= r.bottom + 2).map((q): [number, number, number, number] => [(q.left - r.left) / r.width, (q.top - r.top) / r.height, q.width / r.width, q.height / r.height]);
    onMark({ id: crypto.randomUUID().slice(0, 8), page: Number(el.dataset.page), text: text.slice(0, 2000), note: "", boxes: boxes.slice(0, 80) });
    s.removeAllRanges();
  };
  if (error) return <Nothing said={error} />;
  return (
    <div className="rs-reader">
      <div className="rs-reader-b"><button type="button" className="btn icon sm ghost" aria-label="Page before" onClick={() => go(page - 1)}><ChevronLeft size={14} /></button><span>{page} of {doc?.numPages ?? ""}</span><button type="button" className="btn icon sm ghost" aria-label="Next page" onClick={() => go(page + 1)}><ChevronRight size={14} /></button>
        <span className="rs-gap" /><button type="button" className="btn sm ghost" onClick={() => setScale(scale >= 1.8 ? 1 : scale + 0.4)}><ZoomIn size={14} />{Math.round(scale * 100)}%</button></div>
      <div className="rs-reader-p" ref={box} onScroll={(e) => { const y = e.currentTarget.scrollTop + 120, all = [...e.currentTarget.querySelectorAll<HTMLElement>("[data-page]")]; setPage(Number(all.findLast((p) => p.offsetTop <= y)?.dataset.page ?? 1)); }}>
        {doc && width ? Array.from({ length: doc.numPages }, (_, i) => <Sheet key={i} doc={doc} n={i + 1} width={(width - 32) * scale} marks={marks.filter((m) => m.page === i + 1)} onSelect={marked} />) : <Busy said="Opening" />}
      </div>
    </div>
  );
}

/** One page, drawn when it comes near. The words lie over the picture so that they can be selected. */
function Sheet({ doc, n, width, marks, onSelect }: { doc: PDFDocumentProxy; n: number; width: number; marks: Mark[]; onSelect: () => void }) {
  const box = useRef<HTMLDivElement>(null), canvas = useRef<HTMLCanvasElement>(null), words = useRef<HTMLDivElement>(null), [near, setNear] = useState(n < 3), [ratio, setRatio] = useState(1.35);
  useEffect(() => { const el = box.current; if (!el) return; const io = new IntersectionObserver(([e]) => { if (e?.isIntersecting) setNear(true); }, { rootMargin: "900px" }); io.observe(el); return () => io.disconnect(); }, []);
  useEffect(() => {
    if (!near) return;
    let stop: (() => void) | undefined, off = false;
    void doc.getPage(n).then((p) => {
      const c = canvas.current, w = words.current;
      if (off || !c || !w) return;
      const view = p.getViewport({ scale: width / p.getViewport({ scale: 1 }).width }), dpr = Math.min(2, window.devicePixelRatio || 1);
      setRatio(view.height / view.width);
      c.width = view.width * dpr; c.height = view.height * dpr;
      const job = p.render({ canvas: c, viewport: view, transform: [dpr, 0, 0, dpr, 0, 0] });
      job.promise.catch(() => undefined);
      w.replaceChildren(); w.style.setProperty("--total-scale-factor", String(view.scale));
      const layer = new TextLayer({ textContentSource: p.streamTextContent(), container: w, viewport: view });
      layer.render().catch(() => undefined);
      stop = () => { job.cancel(); layer.cancel(); };
    });
    return () => { off = true; stop?.(); };
  }, [doc, n, near, width]);
  return (
    <div ref={box} className="rs-sheet" data-page={n} style={{ width, height: width * ratio }} onMouseUp={onSelect}>
      <canvas ref={canvas} aria-hidden />
      {marks.flatMap((m) => m.boxes.map((b, i) => <i key={`${m.id}${i}`} className="rs-mark" style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${b[2] * 100}%`, height: `${b[3] * 100}%` }} />))}
      <div ref={words} className="textLayer" />
    </div>
  );
}
