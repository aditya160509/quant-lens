"use client";

import Image, { type StaticImageData } from "next/image";
import { useEffect, useRef } from "react";

const SIZE = 216, RIM = 40;
/** How far each point of a round lens pushes what is under it, as a picture the browser can read. */
function rim() {
  const c = document.createElement("canvas"); c.width = c.height = SIZE; const k = c.getContext("2d")!, map = k.createImageData(SIZE, SIZE), R = SIZE / 2;
  for (let y = 0; y < SIZE; y++) for (let x = 0; x < SIZE; x++) { const u = x + 0.5 - R, v = y + 0.5 - R, d = Math.hypot(u, v), t = Math.min(Math.max((d - (R - RIM)) / RIM, 0), 1), f = t * t * t, i = (y * SIZE + x) * 4; map.data[i] = 128 - (u / (d || 1)) * f * 127; map.data[i + 1] = 128 - (v / (d || 1)) * f * 127; map.data[i + 2] = 128; map.data[i + 3] = 255; }
  k.putImageData(map, 0, 0); return c.toDataURL();
}

/** A piece of the real app under a drop of glass. The drop rests where the answer is, and follows the pointer. */
export function Lens({ src, alt, at, zoom = 1.45, sizes }: { src: StaticImageData; alt: string; at: [number, number]; zoom?: number; sizes: string }) {
  const box = useRef<HTMLDivElement>(null), drop = useRef<HTMLDivElement>(null), copy = useRef<HTMLDivElement>(null), bend = useRef<SVGSVGElement>(null);
  useEffect(() => {
    const el = box.current!, calm = matchMedia("(prefers-reduced-motion: reduce)").matches, id = `lens-${src.width}-${src.height}-${Math.round(at[0] * 100)}`; let raf = 0, now = { x: at[0], y: at[1] }, want: { x: number; y: number } | null = null, t = 0;
    const push = (n: string, by: number, keep: string) => `<feDisplacementMap in="SourceGraphic" in2="map" scale="${by}" xChannelSelector="R" yChannelSelector="G" result="${n}0"/><feColorMatrix in="${n}0" values="${keep}" result="${n}"/>`;
    bend.current!.innerHTML = `<filter id="${id}" x="0" y="0" width="${SIZE}" height="${SIZE}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB"><feImage href="${rim()}" x="0" y="0" width="${SIZE}" height="${SIZE}" result="map"/>${push("r", 25, "1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0")}${push("g", 27, "0 0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1 0")}${push("b", 29, "0 0 0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0 1 0")}<feBlend in="r" in2="g" mode="screen" result="rg"/><feBlend in="rg" in2="b" mode="screen"/></filter>`;
    copy.current!.parentElement!.style.filter = `url(#${id})`;
    const draw = () => { const w = el.clientWidth, h = el.clientHeight, x = now.x * w, y = now.y * h; drop.current!.style.transform = `translate(${x - SIZE / 2}px, ${y - SIZE / 2}px)`; copy.current!.style.cssText = `width:${w}px;height:${h}px;transform:translate(${SIZE / 2 - x * zoom}px, ${SIZE / 2 - y * zoom}px) scale(${zoom})`; };
    const step = () => { t += 0.016; const to = want ?? { x: at[0] + Math.sin(t * 0.42) * 0.035, y: at[1] + Math.sin(t * 0.31 + 1) * 0.03 }, k = want ? 0.16 : 0.03; now = { x: now.x + (to.x - now.x) * k, y: now.y + (to.y - now.y) * k }; draw(); raf = requestAnimationFrame(step); };
    const move = (e: PointerEvent) => { const b = el.getBoundingClientRect(); want = { x: (e.clientX - b.left) / b.width, y: (e.clientY - b.top) / b.height }; }, leave = () => { want = null; };
    draw(); const size = new ResizeObserver(draw), eye = new IntersectionObserver(([e]) => { cancelAnimationFrame(raf); if (e?.isIntersecting && !calm) raf = requestAnimationFrame(step); }); size.observe(el); eye.observe(el); if (!calm) { el.addEventListener("pointermove", move); el.addEventListener("pointerleave", leave); }
    return () => { cancelAnimationFrame(raf); size.disconnect(); eye.disconnect(); el.removeEventListener("pointermove", move); el.removeEventListener("pointerleave", leave); };
  }, [at, zoom, src]);
  return (
    <div className="hm-lens" ref={box} style={{ aspectRatio: `${src.width} / ${src.height}` }}>
      <Image src={src} alt={alt} sizes={sizes} quality={90} /><svg ref={bend} width="0" height="0" aria-hidden />
      <div className="drop" ref={drop} aria-hidden><div className="in"><div className="bend"><div ref={copy}><Image src={src} alt="" sizes={sizes} quality={90} /></div></div></div></div>
    </div>
  );
}
