"use client";

import { useEffect, useRef, type ReactNode } from "react";

const VERT = `#version 300 es
in vec2 p; void main(){ gl_Position = vec4(p, 0., 1.); }`;
// A slab of glass over a photograph. Its rim is a lens, so the picture bends and splits into colours there; its face is frosted; the light on its edge comes from the star in the picture.
const FRAG = `#version 300 es
precision highp float;
uniform sampler2D img; uniform vec2 size, pic, at; uniform vec4 slab; uniform float round_, drift, px;
out vec4 o;
const vec2 STAR = vec2(.271, .30);
vec2 cover(vec2 q){ float s = max(size.x / pic.x, size.y * 1.16 / pic.y); vec2 d = pic * s; return (q + (d - size) * vec2(.5, drift)) / d; }
vec3 look(vec2 q, float lod){ return textureLod(img, cover(q), lod).rgb; }
float box(vec2 q, vec2 h, float r){ vec2 d = abs(q) - h + r; return length(max(d, 0.)) + min(max(d.x, d.y), 0.) - r; }
float rnd(vec2 q){ return fract(sin(dot(q, vec2(12.9898, 78.233))) * 43758.5453); }
void main(){
  vec2 q = vec2(gl_FragCoord.x, size.y * px - gl_FragCoord.y) / px, c = slab.xy + slab.zw * .5, h = slab.zw * .5;
  float d = box(q - c, h, round_);
  vec3 back = look(q, 0.);
  vec2 star = vec2(STAR * pic * max(size.x / pic.x, size.y * 1.16 / pic.y) - (pic * max(size.x / pic.x, size.y * 1.16 / pic.y) - size) * vec2(.5, drift));
  if (d > 0.) { o = vec4(back * (1. - .55 * exp(-d / 46.)), 1.); return; }
  vec2 e = vec2(1., 0.), n = normalize(vec2(box(q + e.xy - c, h, round_) - box(q - e.xy - c, h, round_), box(q + e.yx - c, h, round_) - box(q - e.yx - c, h, round_)) + 1e-5);
  float rim = clamp(1. + d / 46., 0., 1.), bend = pow(rim, 2.6) * 92.;
  vec3 a = vec3(0.); float w = 0.;
  float spin = rnd(gl_FragCoord.xy) * 6.283, soft = mix(20., 2.5, smoothstep(.25, .95, rim));
  for (int i = 0; i < 18; i++) {
    float r = sqrt((float(i) + .5) / 18.) * soft, t = float(i) * 2.39996 + spin; vec2 s = q + vec2(cos(t), sin(t)) * r;
    a += vec3(look(s - n * bend * .86, 2.).r, look(s - n * bend, 2.).g, look(s - n * bend * 1.16, 2.).b); w += 1.;
  }
  a /= w;
  vec2 to = normalize(star - q), hand = at - q;
  float lit = pow(max(dot(n, to), 0.), 3.), edge = smoothstep(-2.4, -.4, d), glow = exp(-dot(hand, hand) / 60000.);
  a = mix(a * .34, a * .95, smoothstep(.35, 1., rim)) + vec3(.012, .018, .034);
  a += edge * (vec3(.75, .88, 1.) * lit * 1.1 + vec3(.16, .2, .28)) + pow(rim, 7.) * lit * vec3(.32, .42, .55);
  a += glow * vec3(.022, .032, .055) + edge * glow * .35;
  a += (rnd(gl_FragCoord.xy + 7.) - .5) * .012;
  o = vec4(a, 1.);
}`;

/** A section over `picture`, with its first `[data-slab]` element made of glass. Without WebGL the slab is plain dark. */
export function Glass({ picture, children, className = "" }: { picture: string; children: ReactNode; className?: string }) {
  const box = useRef<HTMLElement>(null), view = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = box.current, cv = view.current, gl = cv?.getContext("webgl2", { antialias: false, alpha: false }), slab = el?.querySelector<HTMLElement>("[data-slab]");
    if (!el || !cv || !gl || !slab) return;
    const make = (kind: number, text: string) => { const s = gl.createShader(kind)!; gl.shaderSource(s, text); gl.compileShader(s); return s; };
    const prog = gl.createProgram(); gl.attachShader(prog, make(gl.VERTEX_SHADER, VERT)); gl.attachShader(prog, make(gl.FRAGMENT_SHADER, FRAG)); gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog); gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.bindAttribLocation(prog, 0, "p"); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const u = (k: string) => gl.getUniformLocation(prog, k), at = { size: u("size"), pic: u("pic"), hand: u("at"), slab: u("slab"), round: u("round_"), drift: u("drift"), px: u("px") };
    const img = new Image(), hand = { x: -9999, y: -9999 }, still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0, ready = false, seen = false;
    const draw = () => {
      frame = 0;
      if (!ready || !seen) return;
      const r = el.getBoundingClientRect(), s = slab.getBoundingClientRect(), px = Math.min(devicePixelRatio, 2, 2560 / r.width);
      const w = Math.round(r.width * px), h = Math.round(r.height * px);
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; gl.viewport(0, 0, w, h); }
      gl.uniform2f(at.size, r.width, r.height); gl.uniform2f(at.pic, img.naturalWidth, img.naturalHeight); gl.uniform2f(at.hand, hand.x - r.left, hand.y - r.top);
      gl.uniform4f(at.slab, s.left - r.left, s.top - r.top, s.width, s.height); gl.uniform1f(at.round, parseFloat(getComputedStyle(slab).borderRadius) || 28); gl.uniform1f(at.px, px);
      gl.uniform1f(at.drift, still ? 0.5 : Math.min(Math.max(1 - (r.top + r.height) / (innerHeight + r.height), 0), 1));
      gl.drawArrays(gl.TRIANGLES, 0, 3); el.dataset.glass = "on";
    };
    const ask = () => { frame ||= requestAnimationFrame(draw); }, move = (e: PointerEvent) => { hand.x = e.clientX; hand.y = e.clientY; ask(); };
    img.onload = () => {
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, img); gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      ready = true; ask();
    };
    const near = new IntersectionObserver(([e]) => { seen = Boolean(e?.isIntersecting); if (seen && !img.src) img.src = picture; ask(); }, { rootMargin: "300px" }), size = new ResizeObserver(ask);
    near.observe(el); size.observe(slab); size.observe(el);
    addEventListener("scroll", ask, { passive: true }); el.addEventListener("pointermove", move);
    return () => { near.disconnect(); size.disconnect(); removeEventListener("scroll", ask); el.removeEventListener("pointermove", move); cancelAnimationFrame(frame); };
  }, [picture]);
  return <section ref={box} className={`hm-glass ${className}`}><canvas ref={view} aria-hidden />{children}</section>;
}
