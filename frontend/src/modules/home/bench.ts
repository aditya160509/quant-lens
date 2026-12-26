import { MARK } from "@/workspace/Mark";
import { at, face, grey, ground, onFace, onTop, poly, rim, ruler, screw, slab, trace, tube, turned, type Pen, type V } from "./iso";

/** The machine that ATLAS is: four reels of data on the left, a core that reads them, six instruments, and a printer that writes the portfolio. */
export const REELS = ["Prices", "Factors", "Rates", "Your files"], LABS = ["Screener", "Factors", "Research", "Volatility", "ML", "Studio"];
const WEIGHTS = [12, 12, 12, 12, 10, 8, 8, 8, 7, 7, 4], END = 1196, PITCH = 90, FRONT = 52, TOP = 200;
const reel = (i: number): [number, number] => [92 + (i % 2) * 112, 166 - Math.floor(i / 2) * 104], from = (i: number) => 470 + i * PITCH;
const words = (c: Pen, text: string, size: number, tone: number, weight = 500) => { c.font = `${weight} ${size}px ${c.canvas.dataset.font}`; c.textAlign = "center"; c.fillStyle = grey(tone); c.fillText(text, 0, 0); };
const pill = (c: Pen, x: number, y: number, w: number, h: number, r: number) => { c.beginPath(); c.roundRect(x, y, w, h, r); };

/** The bench, the deck, the core, the rack and the printer: all that never moves. */
export function still(c: Pen) {
  const g = c.createRadialGradient(330, 420, 40, 330, 420, 760); g.addColorStop(0, "rgba(255,255,255,0.055)"); g.addColorStop(1, "rgba(255,255,255,0)"); c.fillStyle = g; c.fillRect(-500, -500, 1900, 1700);
  for (const y of [30, 390, 780, END - 60]) for (const x of [-120, 104]) { slab(c, [x, x + 40], [y, y + 34], [-58, -26], 6, 24); }
  slab(c, [-156, 172], [0, END], [-30, -10], 18, 22); slab(c, [-150, 166], [6, END - 6], [-10, 0], 16, 32);
  poly(c, [at(-138, 18, 0), at(-138, END - 18, 0), at(154, END - 18, 0), at(154, 18, 0)], undefined, grey(14, 0.9), 1.4); poly(c, [at(-138, 18, -1), at(-138, END - 18, -1), at(154, END - 18, -1), at(154, 18, -1)], undefined, grey(96, 0.35), 0.7);
  for (const y of [28, END / 2, END - 28]) for (const x of [-128, 144]) screw(c, at(x, y, 0), 2.1);
  ruler(c, 140, 60, END - 330, 0); slab(c, [84, 118], [70, 196], [0, 3], 4, 46); for (const y of [76, 190]) screw(c, at(101, y, 3), 1.2); for (let i = 0; i < 3; i++) trace(c, [[94 + i * 7, 88, 3], [94 + i * 7, 176 - i * 22, 3]], grey(120, 0.7), 1);

  ground(c, [-104, 34], [32, 270]); ground(c, [-104, 50], [292, 436]); ground(c, [-104, 66], [454, 1016]); ground(c, [-104, FRONT], [1036, 1170]);

  // The tape deck.
  slab(c, [-104, 34], [32, 270], [0, 222], 12, 44); slab(c, [-60, 0], [58, 112], [222, 228], 4, 34); for (let i = 0; i < 6; i++) onTop(c, -60, 180 + i * 11, 222, () => { pill(c, 0, 0, 5, 56, 2.5); c.fillStyle = "rgba(0,0,0,0.6)"; c.fill(); });
  onFace(c, 34, 42, 212, () => { pill(c, 0, 0, 218, 202, 8); c.strokeStyle = grey(20, 0.9); c.lineWidth = 1.4; c.stroke(); pill(c, 1, 1, 218, 202, 8); c.strokeStyle = grey(130, 0.22); c.lineWidth = 0.7; c.stroke(); });
  for (const y of [50, 252]) for (const z of [18, 204]) screw(c, at(34, y, z), 1.7);
  REELS.forEach((name, i) => { const [y, z] = reel(i); face(c, 34, 45, 0, 20, y, z); trace(c, rim(34, 45, 72, y, z), grey(120, 0.5), 1); onFace(c, 34, y, z - 56, () => words(c, name, 12.5, 205)); });
  for (const z of [186, 160, 82, 56]) { turned(c, [[34, 5], [46, 5]], 90, 259, z, 40); face(c, 46, 5, 0, 120, 259, z); }

}
export function cabinet(c: Pen) {
  slab(c, [-104, 50], [292, 436], [0, 262], 14, 52); slab(c, [-70, 10], [326, 402], [262, 268], 8, 40); for (let i = 0; i < 7; i++) onTop(c, -60, 336 + i * 9, 268, () => { pill(c, 0, 0, 4.4, 60, 2.2); c.fillStyle = "rgba(0,0,0,0.62)"; c.fill(); });
  for (const y of [308, 420]) for (const z of [14, 250]) screw(c, at(50, y, z), 1.8);
  turned(c, [[50, 57], [57, 57], [59, 55]], 88, 364, 164, 96); face(c, 59, 55, 46, 92, 364, 164); face(c, 50.5, 46, 0, 9, 364, 164);
  onFace(c, 50, 364, 78, () => { c.letterSpacing = "3px"; words(c, "ATLAS", 17, 232, 600); c.letterSpacing = "0px"; }); for (let i = 0; i < 5; i++) onFace(c, 50, 330, 54 - i * 7, () => { pill(c, 0, 0, 68, 3, 1.5); c.fillStyle = "rgba(0,0,0,0.55)"; c.fill(); });

  // The rack, and what each instrument plugs into.
  slab(c, [-104, 66], [454, 1016], [0, 40], 10, 38); LABS.forEach((_, i) => { const y = from(i); poly(c, [at(-84, y - 1, 40), at(-84, y + 81, 40), at(54, y + 81, 40), at(54, y - 1, 40)], grey(9), grey(80, 0.4), 0.8); onFace(c, 66, y + 40, 24, () => { pill(c, -26, -4, 52, 8, 4); c.fillStyle = grey(14); c.fill(); c.strokeStyle = grey(96, 0.5); c.lineWidth = 0.7; c.stroke(); }); });
}
/** One instrument without its picture. */
export function unit(c: Pen, i: number) {
  const y = from(i), y1 = y + 80; slab(c, [-82, FRONT], [y, y1], [38, TOP], 7, 50); slab(c, [-46, 8], [y + 28, y + 52], [TOP, TOP + 5], 4, 40); slab(c, [-38, 0], [y + 34, y + 46], [TOP + 5, TOP + 13], 4, 62);
  for (const dy of [7, 73]) for (const z of [46, TOP - 8]) screw(c, at(FRONT, y + dy, z), 1.4);
  onFace(c, FRONT, y + 10, TOP - 14, () => { pill(c, 0, 0, 60, 66, 6); c.fillStyle = grey(6); c.fill(); c.strokeStyle = grey(130, 0.4); c.lineWidth = 0.8; c.stroke(); pill(c, -2.5, -2.5, 65, 71, 8); c.strokeStyle = grey(18, 0.9); c.lineWidth = 1.6; c.stroke(); });
  onFace(c, FRONT, y + 40, 98, () => words(c, LABS[i]!, 13.5, 225)); turned(c, [[FRONT, 9], [FRONT + 6, 8.4]], 84, y + 20, 68, 36); face(c, FRONT + 6, 8.4, 0, 96, y + 20, 68);
}
/** The printer comes last, being nearest. */
export function printer(c: Pen) {
  slab(c, [-104, FRONT], [1036, 1170], [0, 118], 12, 48); slab(c, [-78, 22], [1054, 1152], [118, 126], 8, 40); for (let i = 0; i < 9; i++) onTop(c, -66, 1064 + i * 9.4, 126, () => { pill(c, 0, 0, 4.2, 74, 2.1); c.fillStyle = "rgba(0,0,0,0.6)"; c.fill(); });
  for (const y of [1050, 1156]) for (const z of [12, 106]) screw(c, at(FRONT, y, z), 1.6); onFace(c, FRONT, 1103, 92, () => words(c, "Your portfolio", 14, 235, 560));
  onFace(c, FRONT, 1050, 78, () => { pill(c, 0, 0, 106, 9, 4.5); c.fillStyle = "#020203"; c.fill(); c.strokeStyle = grey(150, 0.5); c.lineWidth = 0.8; c.stroke(); });
}
const PIPE: V[] = [[50, 392, 16], [96, 392, 16], [96, 1100, 16], [FRONT, 1100, 16]];
export function pipes(c: Pen) {
  LABS.forEach((_, i) => tube(c, [[96, from(i) + 40, 16], [66, from(i) + 40, 20]], 2.6, 54)); tube(c, PIPE, 4, 62);
  for (let i = 0; i < 6; i++) { const p = at(96, from(i) + 40, 16); c.beginPath(); c.arc(p[0], p[1], 6.4, 0, 7); c.fillStyle = grey(66); c.fill(); c.strokeStyle = grey(160, 0.7); c.lineWidth = 0.9; c.stroke(); screw(c, p, 1.6); }
}

const glow = (c: Pen, p: [number, number], r: number, a: number) => { const g = c.createRadialGradient(p[0], p[1], 0, p[0], p[1], r); g.addColorStop(0, `rgba(255,255,255,${a})`); g.addColorStop(0.25, `rgba(226,236,255,${a * 0.45})`); g.addColorStop(1, "rgba(226,236,255,0)"); c.fillStyle = g; c.beginPath(); c.arc(p[0], p[1], r, 0, 7); c.fill(); };
export function reels(c: Pen, t: number) {
  REELS.forEach((_, i) => {
    const [y, z] = reel(i), a = t * (0.9 + i * 0.13) + i, X = 41, pack = 26 + 5 * Math.sin(t * 0.05 + i), p = (r: number, q: number) => at(X, y + r * Math.cos(q), z + r * Math.sin(q));
    turned(c, [[34, 37], [X, 37]], 74, y, z, 60); face(c, X, 37, 0, 64, y, z);
    for (let k = 0; k < 3; k++) { const m = a + (k / 3) * Math.PI * 2, pts: [number, number][] = []; for (let s = 0; s <= 12; s++) pts.push(p(31, m - 0.72 + (s / 12) * 1.44)); for (let s = 12; s >= 0; s--) pts.push(p(14, m - 0.5 + (s / 12))); poly(c, pts, grey(13), grey(150, 0.45), 0.7); c.save(); poly(c, pts); c.clip(); poly(c, rim(X, pack, 40, y, z).map((v) => at(...v)), grey(40)); for (let r = 14; r < pack; r += 2.4) trace(c, rim(X, r, 40, y, z), grey(74, 0.5), 0.5); c.restore(); }
    turned(c, [[X, 9], [X + 6, 8]], 110, y, z, 30); face(c, X + 6, 8, 0, 130, y, z); for (let k = 0; k < 3; k++) { const q = a + (k / 3) * Math.PI * 2, e = at(X + 6, y + 4.4 * Math.cos(q), z + 4.4 * Math.sin(q)); c.beginPath(); c.arc(e[0], e[1], 1.1, 0, 7); c.fillStyle = "#050607"; c.fill(); }
    // The tape goes over its roller and into the core.
    const zr = [186, 160, 82, 56][i]!, way: V[] = [[43, y + 22, z + (zr > z ? 30 : -30)], [43, 259, zr + 6], [43, 300, zr + 6]]; trace(c, way, grey(150, 0.75), 2.2); const u = (t * 0.55 + i * 0.27) % 1, s = u < 0.75 ? 0 : 1, k = s ? (u - 0.75) / 0.25 : u / 0.75, A = way[s]!, B = way[s + 1]!; glow(c, at(A[0], A[1] + (B[1] - A[1]) * k, A[2] + (B[2] - A[2]) * k), 11, 0.8);
  });
}
/** The mark turns the light round itself while it reads. */
export function core(c: Pen, t: number, busy: number) {
  for (let i = 0; i < 48; i++) { const q = (i / 48) * Math.PI * 2, lag = (((q + t * 1.3) / (Math.PI * 2)) % 1 + 1) % 1, a = at(51, 364 + 41 * Math.cos(q), 164 + 41 * Math.sin(q)), b = at(51, 364 + (i % 4 ? 37 : 34) * Math.cos(q), 164 + (i % 4 ? 37 : 34) * Math.sin(q)); c.beginPath(); c.moveTo(...a); c.lineTo(...b); c.strokeStyle = grey(70 + 185 * Math.pow(1 - lag, 5), 0.9); c.lineWidth = 1.3; c.stroke(); }
  glow(c, at(51, 364, 164), 46, 0.16 + busy * 0.12); onFace(c, 51, 364, 164, () => { c.scale(2.05, 2.05); c.translate(-12, -12); c.fillStyle = "#fff"; for (const d of MARK) c.fill(new Path2D(d)); });
}
/** What each lab does, small on its own glass. */
export function picture(c: Pen, i: number, t: number, on: number) {
  const ink = (v: number) => `rgba(${210 + on * 45},${222 + on * 33},240,${v * (0.5 + on * 0.5)})`;
  onFace(c, FRONT, from(i) + 10, TOP - 14, () => {
    pill(c, 0, 0, 60, 66, 6); c.clip(); const g = c.createLinearGradient(0, 0, 0, 66); g.addColorStop(0, `rgba(170,200,255,${0.05 + on * 0.14})`); g.addColorStop(1, "rgba(170,200,255,0.01)"); c.fillStyle = g; c.fillRect(0, 0, 60, 66); c.lineWidth = 1.4; c.lineCap = "round"; c.lineJoin = "round"; c.strokeStyle = ink(0.95); c.fillStyle = ink(0.9);
    if (i === 0) for (let k = 0; k < 6; k++) { const keep = (k * 7 + Math.floor(t * 0.7)) % 3 === 0; c.fillStyle = ink(keep ? 1 : 0.24); pill(c, 9, 9 + k * 8.6, 5, 3.4, 1.7); c.fill(); pill(c, 18, 9 + k * 8.6, (keep ? 32 : 20 + ((k * 5) % 9)), 3.4, 1.7); c.fill(); }
    if (i === 1) for (let k = 0; k < 5; k++) { const h = 9 + k * 8 + 4 * Math.sin(t * 1.1 + k * 1.4); c.fillStyle = ink(0.3 + k * 0.17); pill(c, 9 + k * 9, 57 - h, 6, h, 1.6); c.fill(); }
    if (i === 2) { c.beginPath(); for (let u = 0; u <= 46; u += 2) { const v = 54 - 40 * Math.exp(-(((u - 23) / 9) ** 2)); if (u) c.lineTo(7 + u, v); else c.moveTo(7 + u, v); } c.stroke(); const u = 40 + 5 * Math.sin(t * 0.8); c.setLineDash([2.5, 3]); c.beginPath(); c.moveTo(u, 10); c.lineTo(u, 56); c.stroke(); c.setLineDash([]); c.beginPath(); c.arc(u, 10, 2.4, 0, 7); c.fill(); }
    if (i === 3) for (let k = 0; k < 3; k++) { c.strokeStyle = ink([0.95, 0.45, 0.2][k]!); c.beginPath(); for (let u = 0; u <= 60; u += 1.5) { const v = 33 + (15 - k * 4) * Math.sin(u * 0.19 - t * (1.7 - k * 0.3)) * (0.35 + 0.65 * Math.abs(Math.sin(u * 0.045 + t * 0.32))); if (u) c.lineTo(u, v); else c.moveTo(u, v); } c.stroke(); }
    if (i === 4) { const N: [number, number][] = [[10, 18], [10, 48], [30, 10], [30, 33], [30, 56], [50, 33]], E: [number, number][] = [[0, 2], [0, 3], [1, 3], [1, 4], [2, 5], [3, 5], [4, 5], [0, 4], [1, 2]]; E.forEach(([a, b], k) => { c.strokeStyle = ink(0.18 + 0.7 * Math.max(0, Math.sin(t * 1.6 - k * 0.8))); c.lineWidth = 1; c.beginPath(); c.moveTo(...N[a]!); c.lineTo(...N[b]!); c.stroke(); }); for (const p of N) { c.beginPath(); c.arc(p[0], p[1], 3.2, 0, 7); c.fill(); } }
    if (i === 5) for (let k = 0; k < 6; k++) { const m = 38 - k * 3.6 + 5 * Math.sin(k * 2.1 + Math.floor(t * 0.8 + k * 0.2)), up = (k * 3 + 1) % 4 !== 0; c.fillStyle = c.strokeStyle = up ? `rgba(64,200,150,${0.6 + on * 0.4})` : `rgba(240,86,92,${0.6 + on * 0.4})`; c.lineWidth = 1; c.beginPath(); c.moveTo(10 + k * 8, m - 10); c.lineTo(10 + k * 8, m + 11); c.stroke(); c.fillRect(7.6 + k * 8, m - 6, 4.8, 12); }
    const s = c.createLinearGradient(0, 0, 60, 40); s.addColorStop(0.2, "rgba(255,255,255,0)"); s.addColorStop(0.3, "rgba(255,255,255,0.09)"); s.addColorStop(0.46, "rgba(255,255,255,0.05)"); s.addColorStop(0.47, "rgba(255,255,255,0)"); c.fillStyle = s; c.fillRect(0, 0, 60, 66);
  });
  const lamp = at(FRONT, from(i) + 58, 68); c.beginPath(); c.arc(lamp[0], lamp[1], 2.6, 0, 7); c.fillStyle = on > 0.05 ? "#fff" : grey(58); c.fill(); if (on > 0.05) glow(c, lamp, 15 * on, 0.85);
  const q = -0.9 + on * 1.9, k = at(FRONT + 6, from(i) + 20 + 6.4 * Math.cos(q), 68 + 6.4 * Math.sin(q)); c.beginPath(); c.moveTo(...at(FRONT + 6, from(i) + 20, 68)); c.lineTo(...k); c.strokeStyle = "#fff"; c.lineWidth = 1.4; c.stroke();
}
export function light(c: Pen, t: number, on: number) {
  const run = (a: number, b: number, u: number) => glow(c, at(96, a + (b - a) * u, 18), 15, 0.75 * Math.sin(Math.PI * u) ** 0.4); const stop = on < 0 ? 1100 : from(on) + 40;
  for (let k = 0; k < 3; k++) { const u = (t * 0.22 + k / 3) % 1; run(392, stop, u); if (on >= 0) run(stop, 1100, (u + 0.5) % 1); }
}
/** The strip that comes out: one bar for each holding, as heavy as it is. */
export function paper(c: Pen, t: number) {
  const way = (s: number): V => (s < 34 ? [FRONT + s * 0.5, 0, 73 - s * 0.62] : s < 74 ? [FRONT + 17 + (s - 34) * 0.62, 0, 52 - (s - 34) * 1.2 + Math.max(0, s - 60) * 0.5] : [FRONT + 41.8 + (s - 74), 0, 9.5 - Math.min(s - 74, 14) * 0.6 + Math.max(0, s - 128) * 0.35]), A = 1058, B = 1148, LONG = 148, edge = (y: number) => Array.from({ length: 50 }, (_, i) => { const p = way((i / 49) * LONG); return at(p[0], y, p[2]); });
  const g = c.createLinearGradient(...at(FRONT, A, 73), ...at(FRONT + 116, B, 0)); g.addColorStop(0, "#8e9094"); g.addColorStop(0.18, "#d9dadc"); g.addColorStop(0.45, "#f6f6f4"); g.addColorStop(1, "#dfdfdd"); c.save(); c.shadowColor = "rgba(255,255,255,0.18)"; c.shadowBlur = 26; poly(c, [...edge(A), ...edge(B).reverse()], undefined); c.fillStyle = g; c.fill(); c.restore();
  const shift = (t * 5) % 13; for (let i = -1; i < 12; i++) { const s = i * 13 + shift, n = WEIGHTS[(((i - Math.floor((t * 5) / 13)) % 11) + 11) % 11]!; if (s < 2 || s > LONG - 6) continue; const a = way(s), b = way(s + 5.4), fade = Math.min(1, (s - 2) / 10); poly(c, [at(a[0], A + 10, a[2]), at(a[0], A + 10 + n * 5.4, a[2]), at(b[0], A + 10 + n * 5.4, b[2]), at(b[0], A + 10, b[2])], `rgba(18,19,22,${(n === 8 && i % 11 === 3 ? 0.95 : 0.78) * fade})`); }
}
export const raise = (on: number): [number, number] => [0, -on * 24];
/** Which instrument is under a point, or -1. */
export function under(px: number, py: number) {
  for (let i = 5; i >= 0; i--) { const y = from(i), shape = [at(FRONT, y, 40), at(FRONT, y + 80, 40), at(-82, y + 80, TOP + 24), at(-82, y, TOP + 24), at(FRONT, y, TOP + 24)]; let inside = false; for (let a = 0, b = shape.length - 1; a < shape.length; b = a++) { const [ax, ay] = shape[a]!, [bx, by] = shape[b]!; if (ay > py !== by > py && px < ((bx - ax) * (py - ay)) / (by - ay) + ax) inside = !inside; } if (inside) return i; }
  return -1;
}
