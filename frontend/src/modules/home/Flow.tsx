"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { cabinet, core, LABS, light, paper, picture, pipes, printer, raise, reels, still, under, unit } from "./bench";

const GO = ["/screener", "/factors", "/research", "/volatility", "/ml", "/studio"], W = 1320, H = 880, OX = 230, OY = 238, ZOOM = 0.86;

/** Data in, answers out, as one machine at work. Point at an instrument to lift it; the links after it are the same six for a keyboard. */
export function Flow() {
  const view = useRef<HTMLCanvasElement>(null), hold = useRef(-1), router = useRouter();
  useEffect(() => {
    const cv = view.current!, c = cv.getContext("2d")!, calm = matchMedia("(prefers-reduced-motion: reduce)").matches, px = Math.min(devicePixelRatio, 2), lift = LABS.map(() => 0); let frame = 0, last = 0, t = 3, gone = false, off = () => {};
    cv.dataset.font = getComputedStyle(cv).fontFamily;
    const place = (k: CanvasRenderingContext2D, by: [number, number] = [0, 0]) => { k.setTransform(px * ZOOM, 0, 0, px * ZOOM, OX * px, (OY + by[1] * ZOOM) * px); k.lineJoin = "round"; };
    const keep = (draw: (k: CanvasRenderingContext2D) => void) => { const o = document.createElement("canvas"); o.width = W * px; o.height = H * px; o.dataset.font = cv.dataset.font; const k = o.getContext("2d")!; place(k); draw(k); return o; };
    void document.fonts.ready.then(() => {
      if (gone) return; cv.width = W * px; cv.height = H * px; const base = keep(still), body = keep(cabinet), units = LABS.map((_, i) => keep((k) => unit(k, i))), front = keep((k) => { pipes(k); printer(k); });
      const lay = (o: HTMLCanvasElement, by: [number, number] = [0, 0]) => { c.setTransform(1, 0, 0, 1, 0, 0); c.drawImage(o, 0, by[1] * ZOOM * px); };
      const paint = () => {
        const on = hold.current < 0 ? Math.floor(t / 2.6) % 6 : hold.current; c.setTransform(1, 0, 0, 1, 0, 0); c.clearRect(0, 0, cv.width, cv.height); lay(base); place(c); reels(c, t); lay(body); place(c); core(c, t, lift[on]!);
        LABS.forEach((_, i) => { const by = raise(hold.current === i ? lift[i]! : lift[i]! * 0.3); lay(units[i]!, by); place(c, by); picture(c, i, t, lift[i]!); }); lay(front); place(c); light(c, t, on); paper(c, t);
      };
      const step = (now: number) => { const dt = Math.min(Math.max(now - last, 0) / 1000, 0.05); last = now; t += dt; const on = hold.current < 0 ? Math.floor(t / 2.6) % 6 : hold.current; lift.forEach((v, i) => { lift[i] = v + ((i === on ? 1 : 0) - v) * (1 - Math.exp(-dt * 6)); }); paint(); frame = requestAnimationFrame(step); };
      lift[1] = 1; paint(); cv.dataset.ready = ""; if (calm) return;
      const eye = new IntersectionObserver(([e]) => { cancelAnimationFrame(frame); if (e?.isIntersecting) { last = performance.now(); frame = requestAnimationFrame(step); } }); eye.observe(cv); off = () => eye.disconnect();
    });
    const find = (e: PointerEvent) => { const b = cv.getBoundingClientRect(), s = W / b.width; return under(((e.clientX - b.left) * s - OX) / ZOOM, ((e.clientY - b.top) * s - OY) / ZOOM); };
    const move = (e: PointerEvent) => { hold.current = find(e); cv.style.cursor = hold.current < 0 ? "" : "pointer"; }, leave = () => { hold.current = -1; }, press = (e: MouseEvent) => { const i = find(e as PointerEvent); if (i >= 0) router.push(GO[i]!); };
    cv.addEventListener("pointermove", move); cv.addEventListener("pointerleave", leave); cv.addEventListener("click", press);
    return () => { gone = true; off(); cancelAnimationFrame(frame); cv.removeEventListener("pointermove", move); cv.removeEventListener("pointerleave", leave); cv.removeEventListener("click", press); };
  }, [router]);
  return (
    <div className="hm-flow">
      <canvas ref={view} role="img" aria-label="A machine: prices, factors, rates and your own files run in on four reels, the core reads them, six labs work on them, and your portfolio is printed at the end." />
      <nav aria-label="The six labs">{LABS.map((name, i) => <Link key={name} href={GO[i]!} onFocus={() => { hold.current = i; }} onBlur={() => { hold.current = -1; }}>{name}</Link>)}</nav>
    </div>
  );
}
