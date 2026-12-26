"use client";

import { useEffect, useRef, type CSSProperties } from "react";

type Plotly = { react: (el: HTMLElement, data: unknown[], layout: object, config: object) => void; purge: (el: HTMLElement) => void };

/** A surface that can be turned. Its library is loaded when the first one is opened. */
export function Surface({ data, layout, className, style }: { data: Record<string, unknown>; layout: object; className?: string; style?: CSSProperties }) {
  const box = useRef<HTMLDivElement>(null);
  const said = JSON.stringify([data, layout]);
  useEffect(() => {
    const el = box.current!;
    let gone = false, plotly: Plotly | undefined;
    void import("plotly.js-gl3d-dist-min").then((m: { default: Plotly }) => {
      if (gone) return;
      plotly = m.default;
      const [d, l] = JSON.parse(said) as [object, object];
      plotly.react(el, [{ type: "surface", showscale: false, ...d }], { paper_bgcolor: "rgba(0,0,0,0)", font: { color: "#9aa0a6", size: 11 }, margin: { l: 0, r: 0, t: 0, b: 0 }, autosize: true, ...l }, { displayModeBar: false, displaylogo: false, responsive: true, scrollZoom: false });
    });
    return () => { gone = true; plotly?.purge(el); };
  }, [said]);
  return <div ref={box} className={className} style={{ width: "100%", height: 420, ...style }} />;
}
