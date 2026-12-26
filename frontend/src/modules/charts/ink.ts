let probe: CanvasRenderingContext2D | null = null;
/** A theme colour as #rrggbb (the browser gives lab(), the chart library wants hex). Read on the chart's own element, where the colours live. */
export const cv = (n: string, el: Element = document.body) => {
  probe ??= document.createElement("canvas").getContext("2d", { willReadFrequently: true });
  const v = getComputedStyle(el).getPropertyValue(n).trim(); if (!probe || !v) return "";
  probe.clearRect(0, 0, 1, 1); probe.fillStyle = v; probe.fillRect(0, 0, 1, 1);
  const [r, g, b] = probe.getImageData(0, 0, 1, 1).data; return `#${[r, g, b].map((x) => x!.toString(16).padStart(2, "0")).join("")}`;
};
/** A colour with two hex digits of opacity. */
export const tint = (c: string, a: string) => (/^#[0-9a-f]{6}$/i.test(c) ? c + a : c);
