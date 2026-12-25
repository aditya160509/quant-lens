import type { WebGLRenderer } from "three";

type Three = typeof import("three");
export type Scene = { frame: (seconds: number, step: number) => void; size?: (width: number, height: number) => void; free?: () => void };

/** Runs a 3D scene on a canvas: loads Three.js only when the canvas is near, rests off the screen, and draws once for people who ask for less motion. */
export function stage(canvas: HTMLCanvasElement, make: (T: Three, renderer: WebGLRenderer) => Scene | Promise<Scene>, { near = "60%", sharp = 1.5, smooth = true } = {}) {
  let gone = false, raf = 0, last = 0, clock = 0, scene: Scene | undefined, renderer: WebGLRenderer | undefined, shown = false, late = 0;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fit = () => { if (!renderer) return; const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); scene?.size?.(w, h); if (calm) scene?.frame(6, 0); };
  const tick = (now: number) => {
    const step = Math.min(Math.max(now - last, 0) / 1000, 0.05); last = now; clock += step; scene!.frame(clock, step);
    // A slow machine gets fewer pixels, not fewer frames.
    late = step > 0.03 ? late + 1 : Math.max(0, late - 1); if (late > 45 && renderer!.getPixelRatio() > 0.8) { late = 0; renderer!.setPixelRatio(renderer!.getPixelRatio() * 0.8); fit(); }
    raf = requestAnimationFrame(tick);
  };
  const go = () => { cancelAnimationFrame(raf); if (scene && shown && !calm) { last = performance.now(); raf = requestAnimationFrame(tick); } };
  const start = async () => {
    if (!document.createElement("canvas").getContext("webgl2")) return;
    const T = await import("three"); if (gone) return;
    try { renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: smooth, powerPreference: "high-performance" }); } catch { return; }
    renderer.setPixelRatio(Math.min(devicePixelRatio, sharp)); scene = await make(T, renderer); if (gone) { scene.free?.(); renderer.dispose(); return; }
    fit(); scene.frame(clock, 0); canvas.dataset.ready = ""; go();
  };
  const view = new IntersectionObserver(([e]) => { shown = Boolean(e?.isIntersecting); go(); }), box = new ResizeObserver(fit);
  const first = new IntersectionObserver(([e]) => { if (e?.isIntersecting) { first.disconnect(); void start(); } }, { rootMargin: `${near} 0px` });
  first.observe(canvas); view.observe(canvas); box.observe(canvas);
  return () => { gone = true; cancelAnimationFrame(raf); first.disconnect(); view.disconnect(); box.disconnect(); scene?.free?.(); renderer?.dispose(); };
}
