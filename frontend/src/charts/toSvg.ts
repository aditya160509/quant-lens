/** A drawn card as one SVG: its charts as they are, and its words, table lines and swatches as real text and shapes, so it stays sharp at any size and can be edited. */
import { serializeSvg } from "./export";

const esc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
const clear = (c: string) => !c || c === "transparent" || /,\s*0\)$|\/\s*0\)$/.test(c);
/** Any CSS colour as one every program reads. */
const paint = (() => { let ctx: CanvasRenderingContext2D | null = null; return (c: string) => { ctx ??= Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true }); if (!ctx) return { fill: c, a: 1 }; ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data; return { fill: `rgb(${r},${g},${b})`, a: Number((a / 255).toFixed(3)) }; }; })();

export function cardSvg(root: HTMLElement, { width, height, title, background }: { width: number; height: number; title?: string; background: string }): string {
  const box = root.getBoundingClientRect(), out: string[] = [], pad = Math.round(Math.min(width, height) * 0.035), roomy = (width - pad * 2) / box.width, head = title ? 34 * roomy : 0, zoom = Math.min(roomy, (height - pad * 2 - head) / box.height);
  const at = (r: DOMRect) => ({ x: r.left - box.left, y: r.top - box.top });
  const walk = (el: Element) => {
    const css = getComputedStyle(el);
    if (css.display === "none" || css.visibility === "hidden" || Number(css.opacity) === 0) return;
    const r = el.getBoundingClientRect(), p = at(r);
    if (el instanceof SVGSVGElement) {
      if (r.width < 1) return;
      const inner = serializeSvg(el).replace(/<rect width="100%" height="100%"[^>]*\/?>(<\/rect>)?/, "");  // the card's own background shows through
      out.push(`<g transform="translate(${p.x},${p.y})" color="${paint(css.color).fill}">${inner.replace(/^<svg /, `<svg x="0" y="0" overflow="visible" `)}</g>`);
      return;
    }
    if (!clear(css.backgroundColor) && el !== root && r.width && r.height) { const c = paint(css.backgroundColor); if (c.a > 0) out.push(`<rect x="${p.x}" y="${p.y}" width="${r.width}" height="${r.height}" rx="${Math.min(parseFloat(css.borderTopLeftRadius) || 0, r.height / 2)}" fill="${c.fill}" fill-opacity="${c.a}"/>`); }
    for (const [side, y] of [["borderTopWidth", p.y], ["borderBottomWidth", p.y + r.height]] as const) { const w = parseFloat(css[side]); if (w > 0 && css.borderTopStyle !== "none" && !(el instanceof HTMLSelectElement)) { const c = paint(side === "borderTopWidth" ? css.borderTopColor : css.borderBottomColor); if (c.a > 0) out.push(`<line x1="${p.x}" x2="${p.x + r.width}" y1="${y}" y2="${y}" stroke="${c.fill}" stroke-opacity="${c.a}" stroke-width="${w}"/>`); } }
    for (const n of el.childNodes) {
      if (n instanceof Element) walk(n);
      else if (n.nodeType === Node.TEXT_NODE && n.textContent?.trim()) {
        const range = document.createRange(), c = paint(css.color), size = parseFloat(css.fontSize), text = n.textContent;
        // One line of text for each line on screen.
        let from = 0, top: number | null = null;
        const put = (a: number, b: number) => { const said = text.slice(a, b).replace(/\s+/g, " ").trim(); if (!said) return; range.setStart(n, a); range.setEnd(n, b); const q = range.getBoundingClientRect(), w = at(q); out.push(`<text x="${w.x}" y="${w.y + q.height / 2}" dy="0.35em" font-size="${size}" font-weight="${css.fontWeight}" fill="${c.fill}" fill-opacity="${c.a}" font-family="${esc(css.fontFamily)}">${esc(said)}</text>`); };
        for (let i = 0; i < text.length; i++) { if (!text[i].trim()) continue; range.setStart(n, i); range.setEnd(n, i + 1); const y = range.getBoundingClientRect().top; if (top !== null && Math.abs(y - top) > size * 0.6) { put(from, i); from = i; } top = y; }
        put(from, text.length);
      }
    }
  };
  walk(root);
  const css = getComputedStyle(root), bg = paint(background), ink = paint(css.color), left = (width - box.width * zoom) / 2;
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}"><rect width="${width}" height="${height}" fill="${bg.fill}"/>${title ? `<text x="${pad}" y="${pad + head * 0.42}" font-size="${17 * zoom}" font-weight="600" fill="${ink.fill}" font-family="${esc(css.fontFamily)}">${esc(title)}</text>` : ""}<g transform="translate(${left},${pad + head}) scale(${zoom})">${out.join("")}</g></svg>`;
}

/** The SVG as a picture. */
export async function svgBlob(svg: string, width: number, height: number, scale = 2): Promise<Blob | null> {
  const img = new Image(), canvas = document.createElement("canvas");
  img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  await img.decode();
  canvas.width = Math.round(width * scale); canvas.height = Math.round(height * scale);
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
  return new Promise((r) => canvas.toBlob(r, "image/png"));
}
/** Opens the browser's print dialog on a page of exactly this size, where it is saved as a PDF. */
export function printSvg(svg: string, width: number, height: number, name: string) {
  const frame = document.createElement("iframe");
  Object.assign(frame.style, { position: "fixed", width: "0", height: "0", border: "0" });
  frame.srcdoc = `<!doctype html><title>${esc(name)}</title><style>@page{size:${width}px ${height}px;margin:0}body{margin:0}svg{display:block;width:100vw;height:auto}</style>${svg}`;
  frame.onload = () => { frame.contentWindow?.focus(); frame.contentWindow?.print(); setTimeout(() => frame.remove(), 60_000); };
  document.body.append(frame);
}
