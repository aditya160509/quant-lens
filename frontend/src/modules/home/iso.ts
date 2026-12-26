/** Solids drawn in one isometric camera, with light from above. Both machines on the home page are made of these. */
export type V = [number, number, number];
export type Pen = CanvasRenderingContext2D;

const C = Math.cos(Math.PI / 6);
export const CZ = 118;
export const at = (x: number, y: number, z: number): [number, number] => [(y - x) * C, (x + y) * 0.5 - z];
export const grey = (v: number, a = 1) => { const g = Math.max(4, Math.min(255, v)); return `rgba(${g | 0},${(g * 1.01) | 0},${(g * 1.045) | 0},${a})`; };
/** How bright a face is by the way it points: light comes from above and a little from the right. */
export const lit = (n: V, base: number) => base * (0.34 + 1.0 * Math.max(0, n[0] * 0.18 + n[1] * 0.5 + n[2] * 0.85)) + 5;

export function poly(c: Pen, pts: [number, number][], fill?: string, line?: string, width = 0.8) {
  c.beginPath(); pts.forEach((p, i) => (i ? c.lineTo(p[0], p[1]) : c.moveTo(p[0], p[1]))); c.closePath();
  if (fill) { c.fillStyle = fill; c.fill(); }
  if (line) { c.strokeStyle = line; c.lineWidth = width; c.stroke(); }
}
export function trace(c: Pen, pts: V[], line: string, width = 0.8) { c.beginPath(); pts.forEach((p, i) => { const q = at(...p); if (i) c.lineTo(...q); else c.moveTo(...q); }); c.strokeStyle = line; c.lineWidth = width; c.stroke(); }
export function box(c: Pen, [x0, x1]: [number, number], [y0, y1]: [number, number], [z0, z1]: [number, number], base = 46) {
  poly(c, [at(x0, y1, z0), at(x1, y1, z0), at(x1, y1, z1), at(x0, y1, z1)], grey(lit([0, 1, 0], base)));
  poly(c, [at(x1, y0, z0), at(x1, y1, z0), at(x1, y1, z1), at(x1, y0, z1)], grey(lit([1, 0, 0], base)));
  poly(c, [at(x0, y0, z1), at(x1, y0, z1), at(x1, y1, z1), at(x0, y1, z1)], grey(lit([0, 0, 1], base)));
  trace(c, [[x0, y1, z1], [x1, y1, z1], [x1, y0, z1]], grey(base * 2.6, 0.75));
  trace(c, [[x1, y1, z1], [x1, y1, z0]], grey(base * 1.8, 0.5));
}
export const rim = (x: number, r: number, n = 72, y = 0, z = CZ): V[] => Array.from({ length: n + 1 }, (_, i) => [x, y + r * Math.cos((i / n) * 2 * Math.PI), z + r * Math.sin((i / n) * 2 * Math.PI)]);
/** A turned shell through (x, radius) stations, strip by strip. */
export function turned(c: Pen, stations: [number, number][], base = 58, y = 0, z = CZ, n = 96) {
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
export function face(c: Pen, x: number, outer: number, inner: number, base = 60, y = 0, z = CZ) {
  c.beginPath(); for (const r of inner ? [outer, inner] : [outer]) rim(x, r, 72, y, z).forEach((p, i) => { const q = at(...p); if (i) c.lineTo(...q); else c.moveTo(...q); });
  c.fillStyle = grey(lit([1, 0, 0], base)); c.fill("evenodd"); trace(c, rim(x, outer, 72, y, z), grey(base * 2.5, 0.6)); if (inner) trace(c, rim(x, inner, 72, y, z), grey(base * 1.7, 0.6));
}
/** A block with rounded upright edges, lit from above, with a fine line where its top turns over. */
export function slab(c: Pen, [x0, x1]: [number, number], [y0, y1]: [number, number], [z0, z1]: [number, number], r = 8, base = 46) {
  const ring: [number, number, number, number][] = [], turn = (cx: number, cy: number, from: number) => { for (let i = 0; i <= 7; i++) { const a = from + (i / 7) * (Math.PI / 2); ring.push([cx + r * Math.cos(a), cy + r * Math.sin(a), Math.cos(a), Math.sin(a)]); } };
  turn(x1 - r, y1 - r, 0); turn(x0 + r, y1 - r, Math.PI / 2); turn(x0 + r, y0 + r, Math.PI); turn(x1 - r, y0 + r, Math.PI * 1.5);
  ring.forEach((p, i) => {
    const q = ring[(i + 1) % ring.length]!, nx = (p[2] + q[2]) / 2, ny = (p[3] + q[3]) / 2; if (nx + ny <= 0.02) return;
    const a = at(p[0], p[1], z1), b = at(q[0], q[1], z0), g = c.createLinearGradient(0, Math.min(a[1], b[1]), 0, Math.max(a[1], b[1])), v = lit([nx, ny, 0], base); g.addColorStop(0, grey(v * 1.22)); g.addColorStop(0.5, grey(v)); g.addColorStop(1, grey(v * 0.72));
    c.strokeStyle = g; c.lineWidth = 0.7; poly(c, [at(p[0], p[1], z0), at(q[0], q[1], z0), at(q[0], q[1], z1), a], undefined); c.fillStyle = g; c.fill(); c.stroke();
  });
  const top = ring.map((p) => at(p[0], p[1], z1)), l = at(x0, y0, z1), m = at(x1, y1, z1), g = c.createLinearGradient(...l, ...m), v = lit([0, 0, 1], base); g.addColorStop(0, grey(v * 1.2)); g.addColorStop(1, grey(v * 0.86));
  poly(c, top); c.fillStyle = g; c.fill(); c.strokeStyle = grey(base * 2.7, 0.7); c.lineWidth = 0.9; c.stroke();
  if (z1 - z0 > 6 && r > 3) poly(c, ring.map((p) => at(p[0] - p[2] * 2.4, p[1] - p[3] * 2.4, z1)), undefined, grey(base * 1.5, 0.45), 0.7);
}
/** The soft dark a thing leaves on what it stands on. */
export function ground(c: Pen, [x0, x1]: [number, number], [y0, y1]: [number, number], z = 0, soft = 26) { c.save(); c.shadowColor = "rgba(0,0,0,0.85)"; c.shadowBlur = soft * 1.6; poly(c, [at(x0, y0, z), at(x1 + 5, y0 + 6, z), at(x1 + 5, y1 + 8, z), at(x0, y1 + 8, z)], "rgba(0,0,0,0.5)"); c.restore(); }
/** Draws flat on a face that looks at us from the left: across is along the bench, down is down. */
export function onFace(c: Pen, x: number, y: number, z: number, draw: () => void) { c.save(); const p = at(x, y, z); c.transform(C, 0.5, 0, 1, p[0], p[1]); draw(); c.restore(); }
/** The same on a face that looks up. */
export function onTop(c: Pen, x: number, y: number, z: number, draw: () => void) { c.save(); const p = at(x, y, z); c.transform(C, 0.5, -C, 0.5, p[0], p[1]); draw(); c.restore(); }
export const screw = (c: Pen, p: [number, number], r = 1.7) => { c.beginPath(); c.arc(p[0], p[1], r + 1, 0, 7); c.fillStyle = "rgba(0,0,0,0.45)"; c.fill(); c.beginPath(); c.arc(p[0], p[1], r, 0, 7); c.fillStyle = grey(150); c.fill(); c.beginPath(); c.arc(p[0] - 0.4, p[1] - 0.5, r * 0.45, 0, 7); c.fillStyle = grey(235); c.fill(); };
/** A strip of ruler along the bench, every fifth mark longer. */
export function ruler(c: Pen, x: number, y0: number, y1: number, z: number, step = 8) { for (let y = y0, i = 0; y <= y1; y += step, i++) trace(c, [[x, y, z], [x - (i % 5 ? 4 : 8), y, z]], grey(i % 5 ? 92 : 150, 0.8), 0.8); }
/** A cable or pipe through these points, round and lit along its back. */
export function tube(c: Pen, pts: V[], r = 3.4, base = 60) { const run = (w: number, col: string, dy = 0) => { c.beginPath(); pts.map((p) => at(...p)).forEach((q, i, all) => { if (!i) c.moveTo(q[0], q[1] + dy); else if (i < all.length - 1) c.arcTo(q[0], q[1] + dy, all[i + 1]![0], all[i + 1]![1] + dy, 14); else c.lineTo(q[0], q[1] + dy); }); c.strokeStyle = col; c.lineWidth = w; c.lineCap = "round"; c.lineJoin = "round"; c.stroke(); }; run(r * 2 + 1.6, "rgba(4,5,6,0.9)"); run(r * 2, grey(base * 0.55)); run(r * 1.2, grey(base), -r * 0.3); run(r * 0.4, grey(base * 2.6, 0.8), -r * 0.55); }
