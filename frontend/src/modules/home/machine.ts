/** A wind tunnel drawn as solids in one isometric camera. The far mouth takes in air, the idea hangs in the glass, the fan is nearest. */
type V = [number, number, number];
export type Air = { wind: number; fall: number };
type Pen = CanvasRenderingContext2D;

const C = Math.cos(Math.PI / 6), CZ = 118, GLASS = [176, 440] as const, HALF = 60, HOLD = 292, LIT = "#ffb45e";
export const at = (x: number, y: number, z: number): [number, number] => [(y - x) * C, (x + y) * 0.5 - z];
const grey = (v: number, a = 1) => { const g = Math.max(4, Math.min(255, v)); return `rgba(${g | 0},${(g * 1.01) | 0},${(g * 1.045) | 0},${a})`; };
/** How bright a face is by the way it points: light comes from above and a little from the right. */
const lit = (n: V, base: number) => base * (0.34 + 1.0 * Math.max(0, n[0] * 0.18 + n[1] * 0.5 + n[2] * 0.85)) + 5;

function poly(c: Pen, pts: [number, number][], fill?: string, line?: string, width = 0.8) {
  c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1]))); c.closePath();
  if (fill) { c.fillStyle = fill; c.fill(); }
  if (line) { c.strokeStyle = line; c.lineWidth = width; c.stroke(); }
}
function trace(c: Pen, pts: V[], line: string, width = 0.8) { c.beginPath(); pts.forEach((p, i) => { const q = at(...p); if (i) c.lineTo(...q); else c.moveTo(...q); }); c.strokeStyle = line; c.lineWidth = width; c.stroke(); }
function box(c: Pen, [x0, x1]: [number, number], [y0, y1]: [number, number], [z0, z1]: [number, number], base = 46) {
  poly(c, [at(x0, y1, z0), at(x1, y1, z0), at(x1, y1, z1), at(x0, y1, z1)], grey(lit([0, 1, 0], base)));
  poly(c, [at(x1, y0, z0), at(x1, y1, z0), at(x1, y1, z1), at(x1, y0, z1)], grey(lit([1, 0, 0], base)));
  poly(c, [at(x0, y0, z1), at(x1, y0, z1), at(x1, y1, z1), at(x0, y1, z1)], grey(lit([0, 0, 1], base)));
  trace(c, [[x0, y1, z1], [x1, y1, z1], [x1, y0, z1]], grey(base * 2.6, 0.75));
  trace(c, [[x1, y1, z1], [x1, y1, z0]], grey(base * 1.8, 0.5));
}
const rim = (x: number, r: number, n = 72, y = 0, z = CZ): V[] => Array.from({ length: n + 1 }, (_, i) => [x, y + r * Math.cos((i / n) * 2 * Math.PI), z + r * Math.sin((i / n) * 2 * Math.PI)]);
/** A turned shell through (x, radius) stations, strip by strip. */
function turned(c: Pen, stations: [number, number][], base = 58, y = 0, z = CZ, n = 96) {
  for (let s = 1; s < stations.length; s++) {
    const [x0, r0] = stations[s - 1]!, [x1, r1] = stations[s]!, slope = Math.atan2(r0 - r1, x1 - x0), nx = Math.sin(slope), k = Math.cos(slope);
    for (let i = 0; i < n; i++) {
      const a = (i / n) * 2 * Math.PI, b = ((i + 1.15) / n) * 2 * Math.PI, m = (a + b) / 2, ny = k * Math.cos(m), nz = k * Math.sin(m);
      if (nx + ny + nz * 0.82 <= 0) continue;
      const shine = Math.pow(Math.max(0, ny * 0.45 + nz * 0.89), 26) * 84;
      poly(c, [at(x0, y + r0 * Math.cos(a), z + r0 * Math.sin(a)), at(x1, y + r1 * Math.cos(a), z + r1 * Math.sin(a)), at(x1, y + r1 * Math.cos(b), z + r1 * Math.sin(b)), at(x0, y + r0 * Math.cos(b), z + r0 * Math.sin(b))], grey(lit([nx, ny, nz], base) + shine), grey(lit([nx, ny, nz], base) + shine), 0.6);
    }
  }
}
function face(c: Pen, x: number, outer: number, inner: number, base = 60, y = 0, z = CZ) {
  c.beginPath(); for (const r of inner ? [outer, inner] : [outer]) rim(x, r, 72, y, z).forEach((p, i) => { const q = at(...p); if (i) c.lineTo(...q); else c.moveTo(...q); });
  c.fillStyle = grey(lit([1, 0, 0], base)); c.fill("evenodd"); trace(c, rim(x, outer, 72, y, z), grey(base * 2.5, 0.6)); if (inner) trace(c, rim(x, inner, 72, y, z), grey(base * 1.7, 0.6));
}
function flange(c: Pen, x: number, r: number) {
  turned(c, [[x, r + 9], [x + 9, r + 9]], 48); face(c, x + 9, r + 9, 0, 46);
  for (let i = 0; i < 16; i++) { const a = (i / 16) * 2 * Math.PI, p = at(x + 9, (r + 4.6) * Math.cos(a), CZ + (r + 4.6) * Math.sin(a)); c.beginPath(); c.arc(p[0], p[1], 1.15, 0, 7); c.fillStyle = grey(170, 0.8); c.fill(); }
}
const plate = (c: Pen, x: number, thick: number) => { box(c, [x, x + thick], [-HALF - 14, HALF + 14], [CZ - HALF - 14, CZ + HALF + 14], 40); for (const y of [-1, 1]) for (const z of [-1, 1]) { const p = at(x + thick, y * (HALF + 5), CZ + z * (HALF + 5)); c.beginPath(); c.arc(p[0], p[1], 2, 0, 7); c.fillStyle = grey(150); c.fill(); } };

/** Everything behind the air. */
export function back(c: Pen) {
  const glow = c.createRadialGradient(-240, 330, 20, -240, 330, 560); glow.addColorStop(0, "rgba(255,255,255,0.05)"); glow.addColorStop(1, "rgba(255,255,255,0)"); c.fillStyle = glow; c.fillRect(-900, -400, 1500, 1200);
  for (const [x, y] of [[0, 132], [320, 132], [646, 132], [646, -96]] as const) box(c, [x, x + 34], [y, y + 26], [-66, -30], 30);
  box(c, [-30, 708], [-118, 172], [-32, -12], 20); box(c, [-24, 702], [-112, 166], [-12, 0], 25);
  for (let x = -6; x < 700; x += 20) for (let y = -96; y < 160; y += 20) { const p = at(x, y, 0); c.beginPath(); c.ellipse(p[0], p[1], 1.9, 1.1, 0, 0, 7); c.fillStyle = "rgba(6,7,8,0.9)"; c.fill(); }
  for (const y of [-52, 52]) box(c, [-10, 690], [y - 5, y + 5], [0, 7], 44);
  for (const x of [30, 128, 488, 634]) { box(c, [x, x + 20], [-58, 58], [7, 20], 34); box(c, [x + 4, x + 16], [-44, 44], [20, x === 128 || x === 488 ? 58 : 40], 28); }
  turned(c, [[-15, 119], [-14, 122.5], [-11, 124], [-7, 122.6], [0, 117.5], [7, 111], [15, 104.6], [24, 99], [35, 94.4], [48, 90.8], [64, 88.2], [84, 87]], 42); flange(c, 84, 87);
  turned(c, [[93, 87], [104, 85.4], [116, 81.6], [127, 76], [138, 69.8], [149, 64], [158, 60], [166, 57.6]], 40); plate(c, 164, 12);
  const [a, b] = GLASS, lo = CZ - HALF, hi = CZ + HALF;
  poly(c, [at(a, -HALF, lo), at(b, -HALF, lo), at(b, HALF, lo), at(a, HALF, lo)], grey(17)); poly(c, [at(a, -HALF, lo), at(b, -HALF, lo), at(b, -HALF, hi), at(a, -HALF, hi)], grey(12));
  const mouth = c.createLinearGradient(...at(a, HALF, lo), ...at(a, -HALF, hi)); mouth.addColorStop(0, grey(8)); mouth.addColorStop(1, grey(30));
  c.beginPath(); rim(a, HALF - 6).forEach((p, i) => { const q = at(...p); if (i) c.lineTo(...q); else c.moveTo(...q); }); c.fillStyle = mouth; c.fill();
  for (let y = -48; y <= 48; y += 12) for (let z = -48; z <= 48; z += 12) if (y * y + z * z < 2400) trace(c, rim(a, 5.4, 6, y, CZ + z), grey(92, 0.5), 0.6);
  for (let x = a + 24; x < b; x += 24) trace(c, [[x, HALF, lo], [x, -HALF, lo], [x, -HALF, hi]], "rgba(255,255,255,0.05)");
  turned(c, [[HOLD, 0]], 0); box(c, [HOLD - 13, HOLD + 13], [-13, 13], [lo, lo + 5], 74);
}
/** Everything in front of the air: glass, the way out, the fan's shell and the desk of controls. */
export function front(c: Pen) {
  const [a, b] = GLASS, lo = CZ - HALF, hi = CZ + HALF, side = [at(a, HALF, lo), at(b, HALF, lo), at(b, HALF, hi), at(a, HALF, hi)], lid = [at(a, -HALF, hi), at(b, -HALF, hi), at(b, HALF, hi), at(a, HALF, hi)];
  const g = c.createLinearGradient(...at(b, HALF, lo), ...at(a, HALF, hi)); g.addColorStop(0, "rgba(255,255,255,0.015)"); g.addColorStop(0.46, "rgba(255,255,255,0.02)"); g.addColorStop(0.5, "rgba(255,255,255,0.11)"); g.addColorStop(0.62, "rgba(255,255,255,0.07)"); g.addColorStop(0.66, "rgba(255,255,255,0.015)"); g.addColorStop(1, "rgba(255,255,255,0.05)");
  poly(c, side, undefined); c.fillStyle = g; c.fill(); poly(c, lid, "rgba(255,255,255,0.045)");
  trace(c, [[a, -HALF, hi], [b, -HALF, hi]], "rgba(255,255,255,0.3)"); trace(c, [[a, HALF, lo], [b, HALF, lo]], "rgba(255,255,255,0.4)", 1.4); trace(c, [[a, HALF, hi], [b, HALF, hi]], "rgba(255,255,255,0.75)", 1.4);
  for (const x of [a + 72, a + 144]) { trace(c, [[x, HALF, lo], [x, HALF, hi], [x, -HALF, hi]], "rgba(255,255,255,0.13)"); }
  plate(c, 440, 12); flange(c, 452, 56);
  turned(c, [[461, 56], [476, 59], [494, 65], [514, 72.5], [534, 80], [552, 86], [568, 90]], 40); flange(c, 568, 90);
  turned(c, [[577, 96], [579, 100], [584, 103], [644, 103], [649, 101], [652, 98]], 48); trace(c, rim(600, 103.4), grey(16, 0.9), 2.4); trace(c, rim(628, 103.4), grey(16, 0.9), 2.4); face(c, 652, 98, 88, 62);
  c.beginPath(); rim(651, 88).forEach((p, i) => { const q = at(...p); if (i) c.lineTo(...q); else c.moveTo(...q); }); const well = c.createLinearGradient(...at(651, 88, CZ), ...at(651, -88, CZ)); well.addColorStop(0, grey(6)); well.addColorStop(1, grey(26)); c.fillStyle = well; c.fill();
  box(c, [212, 372], [104, 152], [0, 26], 36); poly(c, [at(212, 152, 5), at(372, 152, 5), at(372, 152, 21), at(212, 152, 21)], "rgba(0,0,0,0.28)"); box(c, [226, 306], [121, 131], [26, 28], 20);
}
const GAUGE = [342, 128, 26] as const;
/** What moves: the fan, its guard, the lever and the needle. */
export function moving(c: Pen, turn: number, { wind }: Air) {
  for (let i = 0; i < 9; i++) {
    const a = turn + (i / 9) * 2 * Math.PI, w = 0.36, p = (r: number, d: number, x: number): [number, number] => at(x, r * Math.cos(a + d), CZ + r * Math.sin(a + d)), n = Math.sin(a + 0.7);
    poly(c, [p(18, -0.4, 648), p(50, -0.06, 650), p(85, 0.02, 650), p(85, w, 642), p(52, w + 0.06, 642), p(18, 0.42, 642)], grey(50 + 34 * n), grey(150, 0.35), 0.7);
  }
  turned(c, [[644, 21], [652, 20.4], [658, 18], [664, 13.5], [668, 8], [670, 3]], 84); face(c, 670, 3, 0, 120);
  for (const r of [34, 52, 70, 86]) trace(c, rim(660, r), grey(120, 0.5), 0.9);
  for (let i = 0; i < 3; i++) { const a = (i / 3) * 2 * Math.PI + 0.5; trace(c, [[660, 20 * Math.cos(a), CZ + 20 * Math.sin(a)], [652, 96 * Math.cos(a), CZ + 96 * Math.sin(a)]], grey(170, 0.8), 2.2); }
  const x = 234 + wind * 64, foot = at(x, 126, 28), top = at(x + 5, 126, 58); c.lineCap = "round"; c.beginPath(); c.moveTo(...foot); c.lineTo(...top); c.strokeStyle = grey(168); c.lineWidth = 3.4; c.stroke();
  const ball = c.createRadialGradient(top[0] + 2, top[1] - 3, 0.5, top[0], top[1], 7.5); ball.addColorStop(0, grey(250)); ball.addColorStop(0.4, grey(150)); ball.addColorStop(1, grey(40)); c.beginPath(); c.arc(top[0], top[1], 7, 0, 7); c.fillStyle = ball; c.fill();
  const dial = (r: number, t: number) => at(GAUGE[0] + r * Math.cos(t), GAUGE[1] + r * Math.sin(t), GAUGE[2] + 5), ring = (r: number) => Array.from({ length: 49 }, (_, i) => dial(r, (i / 48) * 2 * Math.PI));
  poly(c, ring(20).map(([u, v]) => [u, v + 5]), grey(34)); poly(c, ring(20), grey(84), grey(190, 0.7)); poly(c, ring(16.5), grey(14)); for (let i = 0; i <= 10; i++) { const t = 2.5 + (i / 10) * 4.4; c.beginPath(); c.moveTo(...dial(15, t)); c.lineTo(...dial(12, t)); c.strokeStyle = grey(200, 0.8); c.lineWidth = 0.9; c.stroke(); }
  c.beginPath(); c.moveTo(...dial(0, 0)); c.lineTo(...dial(13.5, 2.5 + wind * 4.4)); c.strokeStyle = grey(255); c.lineWidth = 1.6; c.stroke();
}
/** The idea: a paper dart on a post, the one lit thing. It noses up and drops as the strategy falls, and shakes with the wind. */
export function idea(c: Pen, t: number, { wind, fall }: Air) {
  const bad = Math.max(0, fall), shake = bad * wind, up = -bad * 0.95 + Math.sin(t * 9.1) * shake * 0.14 + Math.sin(t * 1.3) * 0.02 - Math.min(0, fall) * 0.5, roll = Math.sin(t * 7.3 + 1) * shake * 0.3 + Math.sin(t * 0.9) * 0.03 + bad * 0.42, z0 = CZ + 8 - bad * 34 - Math.min(0, fall) * 26 + Math.sin(t * 11.7) * shake * 3.4;
  const turn = ([x, y, z]: V): V => { const y1 = y * Math.cos(roll) - z * Math.sin(roll), z1 = y * Math.sin(roll) + z * Math.cos(roll); return [HOLD + x * Math.cos(up) + z1 * Math.sin(up), y1, z0 - x * Math.sin(up) + z1 * Math.cos(up)]; };
  const nose = turn([-66, 0, 2]), left = turn([46, -50, 8]), right = turn([46, 50, 8]), mid = turn([46, 0, 0]), keel = turn([46, 0, -23]);
  trace(c, [[HOLD, 0, CZ - HALF + 5], [HOLD, 0, z0 - 6]], grey(150), 2.6);
  c.save(); c.shadowColor = "rgba(255,164,74,0.55)"; c.shadowBlur = 34;
  poly(c, [at(...nose), at(...left), at(...mid)], "#d98a3a"); c.restore();
  poly(c, [at(...nose), at(...mid), at(...keel)], "#8f5420"); poly(c, [at(...nose), at(...mid), at(...right)], LIT); trace(c, [nose, right, mid, nose, left, mid], "rgba(255,236,208,0.9)", 0.9);
}
export type Puff = { y: number; z: number; x: number; v: number; s: number };
export const puffs = (n: number): Puff[] => Array.from({ length: n }, (_, i) => { const a = i * 2.39996, r = Math.sqrt((i + 0.5) / n) * 50; return { y: r * Math.cos(a), z: r * Math.sin(a), x: ((i * 137.5) % 1060) - 190, v: 0.75 + ((i * 7) % 10) / 20, s: (i * 1.7) % 6.28 }; });
const reach = (x: number) => (x < 160 ? 1.05 + Math.pow(Math.max(0, 160 - x) / 160, 1.7) * 1.0 : x > 448 ? 1 + Math.min((x - 448) / 200, 1) * 0.6 + Math.max(0, x - 658) * 0.0035 : 1);
/** One line of smoke, cut to the stretch of the tunnel being painted. */
export function smoke(c: Pen, list: Puff[], from: number, to: number, t: number, { wind, fall }: Air) {
  const long = 46 + wind * 150, bad = Math.max(0, fall); c.lineCap = "round";
  for (const p of list) {
    const parts = 16;
    for (let k = 0; k < parts; k++) {
      const x0 = p.x - (k / parts) * long, x1 = p.x - ((k + 1) / parts) * long; if (x0 > to || x1 < from) continue;
      const spot = (x: number): [number, number] => { const r = reach(x), near = Math.exp(-(((x - HOLD) / 58) ** 2)), core = Math.exp(-((p.y * p.y + p.z * p.z) / 900)), wake = x > HOLD + 20 ? Math.min((x - HOLD - 20) / 70, 1) * wind * (0.12 + bad) * core * (x > 640 ? 0.35 : 1) : 0; return at(x, p.y * r + (p.y >= 0 ? 1 : -1) * near * core * 11 + Math.sin(x * 0.045 - t * 5 + p.s) * wake * 25, CZ + p.z * r + (p.z >= 0 ? 1 : -1) * near * core * 15 + Math.cos(x * 0.055 - t * 6 + p.s * 2) * wake * 25); };
      const ends = Math.min(1, (x0 + 190) / 130) * Math.min(1, Math.max(0, (850 - x0) / 190)), alpha = (1 - k / parts) * (x0 > from && from > 100 && to < 500 ? 0.34 + wind * 0.4 : 0.14 + wind * 0.2) * Math.max(0, ends); if (alpha < 0.01) continue;
      c.beginPath(); c.moveTo(...spot(x0)); c.lineTo(...spot(x1)); c.strokeStyle = `rgba(232,236,242,${alpha.toFixed(3)})`; c.lineWidth = 1.15; c.stroke();
    }
  }
}
