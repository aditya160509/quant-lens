import type { BufferGeometry, Group, Material, Mesh, Object3D, WebGLRenderer } from "three";
import type { Scene } from "./stage";

type Three = typeof import("three");
export type Storm = { from: string; day: number[]; close: number[] };
/** What the reader has set: which storm blows, how hard (0 to 1), and how far the idea fell in it (0 to 1, below nought for a gain). */
export type Set = { storm: number; wind: number; fall: number };

const Y = 1.18, GLASS = [1.76, 4.4] as const, HOLD = 2.92, HALF = 0.6, RIBBONS = 96, STEPS = 150, DAYS = 9;
/** How wide the air is at each place along the machine. */
const REACH = /* glsl */ `float reach(float x) { return x < 1.6 ? 1.05 + pow(max(0.0, 1.6 - x) / 1.6, 1.7) : x > 4.48 ? 1.0 + min((x - 4.48) / 2.0, 1.0) * 0.6 + max(0.0, x - 6.6) * 0.3 : 1.0; }`;
const AIR = /* glsl */ `
attribute vec4 aLine; uniform sampler2D uPath; uniform float uDay, uSpan, uWind, uFall, uTime, uThin; uniform vec2 uView; varying float vAlpha, vMove, vAcross; ${REACH}
vec3 at(float x) {
  vec2 day = texture2D(uPath, vec2((uDay - x * ${DAYS}.0) / uSpan, 0.5)).rg; float r = reach(x), near = exp(-pow((x - ${HOLD}) / 0.58, 2.0)), core = exp(-dot(aLine.xy, aLine.xy) / 0.09), wake = x > ${HOLD + 0.2} ? min((x - ${HOLD + 0.2}) / 0.8, 1.0) * uWind * (0.15 + uFall) * core : 0.0;
  float in_ = smoothstep(1.2, 2.0, x) * smoothstep(4.7, 4.1, x);
  return vec3(x, ${Y} + aLine.x * r * (1.0 - in_ * 0.22) + day.r * (0.05 + 0.17 * in_) + sign(aLine.x) * near * core * 0.13 + cos(x * 5.5 - uTime * 6.0 + aLine.z * 12.0) * wake * 0.2,
    aLine.y * r * (1.0 - in_ * 0.1) + sign(aLine.y) * near * core * 0.1 + sin(x * 4.6 - uTime * 5.0 + aLine.z * 6.0) * wake * 0.2);
}
void main() {
  float x = mix(-1.9, 8.4, position.x); mat4 m = projectionMatrix * modelViewMatrix; vec4 a = m * vec4(at(x), 1.0), b = m * vec4(at(x + 0.03), 1.0);
  vec2 way = normalize((b.xy / b.w - a.xy / a.w) * uView + 1e-5), side = vec2(-way.y, way.x); a.xy += side * position.y * uThin * (0.7 + aLine.w * 0.9) / uView * a.w; gl_Position = a;
  float run = fract(x * (0.16 + aLine.w * 0.1) - uTime * (0.10 + uWind * 0.62) * (0.7 + aLine.w * 0.6) + aLine.z), in_ = smoothstep(1.7, 2.0, x) * smoothstep(4.45, 4.2, x);
  vAlpha = (pow(run, 2.4) * smoothstep(1.0, 0.985, run) * (0.30 + uWind * 0.30) + in_ * 0.045) * smoothstep(-1.9, -0.4, x) * smoothstep(8.4, 6.7, x) * mix(0.45, 1.0, in_);
  vMove = texture2D(uPath, vec2((uDay - x * ${DAYS}.0) / uSpan, 0.5)).g; vAcross = position.y;
}`;
const INK = /* glsl */ `precision highp float; varying float vAlpha, vMove, vAcross; void main() { vec3 c = mix(vec3(0.86, 0.90, 0.96), vMove < 0.0 ? vec3(1.0, 0.24, 0.20) : vec3(0.16, 0.85, 0.74), smoothstep(0.1, 0.34, abs(vMove))); gl_FragColor = vec4(c * (1.0 + abs(vMove) * 1.6), vAlpha * smoothstep(1.0, 0.2, abs(vAcross))); }`;

/** A wind tunnel whose air is the market: every stream of it follows the real daily prices of the storm, and the idea has to fly in it. */
export async function tunnel(T: Three, renderer: WebGLRenderer, storms: Storm[], set: Set, told: (day: string, move: number) => void): Promise<Scene> {
  const [{ EffectComposer }, { RenderPass }, { UnrealBloomPass }, { OutputPass }, { RoundedBoxGeometry }] = await Promise.all([import("three/addons/postprocessing/EffectComposer.js"), import("three/addons/postprocessing/RenderPass.js"), import("three/addons/postprocessing/UnrealBloomPass.js"), import("three/addons/postprocessing/OutputPass.js"), import("three/addons/geometries/RoundedBoxGeometry.js")]);
  const scene = new T.Scene(), camera = new T.PerspectiveCamera(24, 1, 0.1, 60), trash: { dispose(): void }[] = [], keep = <X extends { dispose(): void }>(x: X) => (trash.push(x), x);
  scene.background = new T.Color(0.0102, 0.0107, 0.0113); scene.fog = new T.Fog(scene.background, 16.5, 26); renderer.toneMapping = T.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.05; renderer.shadowMap.enabled = true; renderer.shadowMap.type = T.PCFShadowMap;

  // A dark studio: one long soft box overhead, a strip behind, a faint one in front. Metal shows only what is around it.
  const studio = new T.Scene(), lamp = (w: number, h: number, at: [number, number, number], power: number) => { const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(power, power * 1.01, power * 1.05), side: T.DoubleSide })); m.position.set(...at); m.lookAt(0, 0, 0); studio.add(m); };
  studio.background = new T.Color(0.012, 0.013, 0.015); lamp(10, 1.6, [0, 7, -2.4], 10); lamp(12, 0.6, [0, 3.4, 8], 12); lamp(3.4, 5, [9, 3, -3], 2.6); lamp(2, 6, [-9, 3, -5], 3); lamp(16, 1.2, [0, 0.9, -9], 1.1);
  const pm = new T.PMREMGenerator(renderer); scene.environment = keep(pm.fromScene(studio, 0.03)).texture; pm.dispose();
  const metal = (color: string, rough = 0.36, shine = 0.92) => keep(new T.MeshStandardMaterial({ color, metalness: shine, roughness: rough, side: T.DoubleSide }));
  const shell = metal("#7a7e85", 0.33), dark = metal("#34363a", 0.46), steel = metal("#b4b8be", 0.22), bench = metal("#1b1c1f", 0.62, 0.7), hole = keep(new T.MeshBasicMaterial({ color: "#030304" }));
  const put = (g: BufferGeometry, m: Material, at: [number, number, number] = [0, 0, 0], into: Object3D = scene): Mesh => { const o = new T.Mesh(keep(g), m); o.position.set(...at); o.castShadow = o.receiveShadow = true; into.add(o); return o; };
  const box = (x: [number, number], y: [number, number], z: [number, number], m: Material, round = 0.02) => put(new RoundedBoxGeometry(x[1] - x[0], y[1] - y[0], z[1] - z[0], 3, round), m, [(x[0] + x[1]) / 2, (y[0] + y[1]) / 2, (z[0] + z[1]) / 2]);
  /** A shell turned on a lathe through (x, radius) stations, with a wall. */
  const turned = (line: [number, number][], m: Material, wall = 0.035) => { const curve = new T.SplineCurve(line.map(([x, r]) => new T.Vector2(r, x))).getPoints(line.length * 7), inside = [...curve].reverse().map((p) => new T.Vector2(Math.max(p.x - wall, 0.001), p.y)), o = put(new T.LatheGeometry([...curve, ...inside, curve[0]!], 128), m, [0, Y, 0]); o.rotation.z = -Math.PI / 2; return o; };
  const many = (g: BufferGeometry, m: Material, spots: [number, number, number][], turn?: (o: Object3D) => void) => { const o = new T.InstancedMesh(keep(g), m, spots.length), one = new T.Object3D(); spots.forEach((p, i) => { one.position.set(...p); turn?.(one); one.updateMatrix(); o.setMatrixAt(i, one.matrix); }); o.castShadow = true; scene.add(o); trash.push(o); };
  const ring = (x: number, r: number, wide = 0.09) => { const s = new T.Shape().absarc(0, 0, r + 0.09, 0, Math.PI * 2), h = new T.Path().absarc(0, 0, r - 0.03, 0, Math.PI * 2); s.holes.push(h); const o = put(new T.ExtrudeGeometry(s, { depth: wide, bevelSize: 0.008, bevelThickness: 0.008, bevelSegments: 2, curveSegments: 96 }), shell, [x, Y, 0]); o.rotation.y = Math.PI / 2; many(new T.CylinderGeometry(0.018, 0.018, 0.03, 6), steel, Array.from({ length: 20 }, (_, i) => { const a = (i / 20) * Math.PI * 2; return [x + wide + 0.02, Y + Math.sin(a) * (r + 0.045), Math.cos(a) * (r + 0.045)]; }), (p) => { p.rotation.z = Math.PI / 2; }); };
  const frame = (x: number) => { const a = HALF + 0.14, s = new T.Shape([[-a, -a], [a, -a], [a, a], [-a, a]].map(([u, v]) => new T.Vector2(u, v))), h = new T.Path().absarc(0, 0, HALF - 0.03, 0, Math.PI * 2); s.holes.push(h); const o = put(new T.ExtrudeGeometry(s, { depth: 0.1, bevelSize: 0.012, bevelThickness: 0.012, bevelSegments: 2, curveSegments: 64 }), dark, [x, Y, 0]); o.rotation.y = Math.PI / 2; many(new T.CylinderGeometry(0.03, 0.03, 0.03, 20), steel, [-1, 1].flatMap((u) => [-1, 1].map((v): [number, number, number] => [x + 0.12, Y + u * (HALF + 0.06), v * (HALF + 0.06)])), (p) => { p.rotation.z = Math.PI / 2; }); };

  box([-0.3, 7.1], [-0.2, 0], [-1.75, 1.2], bench, 0.05); box([-0.22, 7.02], [-0.42, -0.22], [-1.65, 1.1], hole, 0.02);
  many(new T.CircleGeometry(0.02, 12), hole, Array.from({ length: 34 * 14 }, (_, i) => [0.02 + (i % 34) * 0.205, 0.002, -1.6 + Math.floor(i / 34) * 0.205]), (p) => { p.rotation.x = -Math.PI / 2; });
  for (const z of [-0.52, 0.52]) box([-0.1, 6.9], [0, 0.07], [z - 0.05, z + 0.05], steel, 0.012);
  for (const [x, h] of [[0.35, 0.34], [1.3, 0.56], [4.92, 0.6], [6.3, 0.3]] as const) { box([x, x + 0.2], [0.07, 0.18], [-0.6, 0.6], dark); box([x + 0.05, x + 0.15], [0.16, h], [-0.42, 0.42], dark); }
  turned([[-0.12, 1.2], [-0.1, 1.25], [0, 1.18], [0.15, 1.045], [0.35, 0.94], [0.6, 0.885], [0.86, 0.87]], shell); ring(0.84, 0.87); turned([[0.93, 0.87], [1.15, 0.82], [1.38, 0.7], [1.55, 0.62], [1.68, 0.58]], shell); frame(1.64);
  frame(4.4); ring(4.5, 0.56); turned([[4.6, 0.56], [4.85, 0.61], [5.2, 0.75], [5.5, 0.86], [5.68, 0.9]], shell); ring(5.66, 0.9); turned([[5.76, 0.97], [5.8, 1.02], [5.9, 1.035], [6.4, 1.035], [6.5, 1.01], [6.54, 0.98]], dark, 0.1);
  for (const x of [5.96, 6.14, 6.32]) { const o = put(new T.TorusGeometry(1.036, 0.012, 8, 128), steel, [x, Y, 0]); o.rotation.y = Math.PI / 2; }
  many(new T.CylinderGeometry(0.052, 0.052, 0.12, 6, 1, true), dark, Array.from({ length: 121 }, (_, i): [number, number, number] => { const row = Math.floor(i / 11) - 5, col = (i % 11) - 5; return [1.6, Y + row * 0.092, (col + (row & 1) * 0.5) * 0.106]; }).filter(([, y, z]) => Math.hypot(y - Y, z) < 0.54), (p) => { p.rotation.z = Math.PI / 2; });

  // The glass, its corner rods, and the floor of the room.
  const glass = keep(new T.MeshPhysicalMaterial({ color: "#dfe8f2", metalness: 0, roughness: 0.03, transparent: true, opacity: 0.035, envMapIntensity: 6, side: T.DoubleSide, depthWrite: false })), long = GLASS[1] - GLASS[0], middle = (GLASS[0] + GLASS[1]) / 2;
  for (const [y, z, w] of [[0, HALF, 0], [HALF, 0, 1], [0, -HALF, 0]] as const) { const o = put(new T.PlaneGeometry(long, HALF * 2), glass, [middle, Y + y, z]); if (w) o.rotation.x = Math.PI / 2; o.castShadow = false; o.renderOrder = 5; }
  box([GLASS[0], GLASS[1]], [Y - HALF - 0.04, Y - HALF], [-HALF, HALF], dark, 0.01); for (const y of [-1, 1]) for (const z of [-1, 1]) box([GLASS[0], GLASS[1]], [Y + y * HALF - 0.014, Y + y * HALF + 0.014], [z * HALF - 0.014, z * HALF + 0.014], steel, 0.006);

  const fan: Group = new T.Group(); fan.position.set(6.3, Y, 0); scene.add(fan); const blade = new T.PlaneGeometry(0.42, 0.74, 6, 10), v = blade.getAttribute("position");
  for (let i = 0; i < v.count; i++) { const out = v.getY(i) + 0.37, w = 0.55 + out * 0.75, twist = 1.05 - out * 0.75, across = v.getX(i) * w; v.setXYZ(i, Math.sin(twist) * across, out + 0.17, Math.cos(twist) * across + out * 0.05); } blade.computeVertexNormals();
  for (let i = 0; i < 11; i++) { const o = put(blade, shell, [0, 0, 0], fan); o.rotation.x = (i / 11) * Math.PI * 2; }
  const hub = put(new T.SphereGeometry(0.21, 48, 32), steel, [0.04, 0, 0], fan); hub.scale.x = 1.5; for (const r of [0.34, 0.5, 0.66, 0.82, 0.95]) { const o = put(new T.TorusGeometry(r, 0.007, 6, 96), steel, [6.6, Y, 0]); o.rotation.y = Math.PI / 2; } for (let i = 0; i < 6; i++) { const o = put(new T.CylinderGeometry(0.008, 0.008, 0.98, 8), steel, [6.6, Y + Math.cos((i / 6) * Math.PI * 2) * 0.49, Math.sin((i / 6) * Math.PI * 2) * 0.49]); o.rotation.x = (i / 6) * Math.PI * 2; }

  box([2.3, 4.1], [0, 0.2], [-1.56, -1.08], dark, 0.04); box([2.45, 3.35], [0.196, 0.204], [-1.36, -1.28], hole, 0.003); const lever = new T.Group(); lever.position.set(2.5, 0.2, -1.32); scene.add(lever); put(new T.CylinderGeometry(0.018, 0.018, 0.3, 16), steel, [0, 0.15, 0], lever); put(new T.SphereGeometry(0.065, 32, 24), steel, [0, 0.33, 0], lever);
  put(new T.CylinderGeometry(0.19, 0.2, 0.06, 64), steel, [3.74, 0.23, -1.32]); put(new T.CylinderGeometry(0.165, 0.165, 0.064, 64), hole, [3.74, 0.231, -1.32]); const hand = new T.Group(); hand.position.set(3.74, 0.27, -1.32); scene.add(hand); put(new T.BoxGeometry(0.13, 0.006, 0.01), keep(new T.MeshBasicMaterial({ color: "#ffffff" })), [0.06, 0, 0], hand);

  // The idea: one folded sheet, the only thing with colour.
  const dart = new T.Group(); dart.position.set(HOLD, Y, 0); scene.add(dart); const fold = new T.BufferGeometry(); const n = [-0.72, 0.02, 0], l = [0.5, 0.1, -0.5], r = [0.5, 0.1, 0.5], a = [0.5, 0, -0.025], b = [0.5, 0, 0.025], k = [0.5, -0.25, 0];
  fold.setAttribute("position", new T.Float32BufferAttribute([n, l, a, n, b, r, n, a, k, n, k, b].flat(), 3)); fold.computeVertexNormals(); const paper = keep(new T.MeshStandardMaterial({ color: "#ff9a3c", emissive: "#ff7a1a", emissiveIntensity: 0.62, roughness: 0.55, side: T.DoubleSide })); put(fold, paper, [0, 0, 0], dart);
  const post = put(new T.CylinderGeometry(0.014, 0.014, 0.6, 12), steel, [HOLD, Y - 0.3, 0]); put(new T.CylinderGeometry(0.11, 0.13, 0.05, 40), dark, [HOLD, Y - HALF + 0.025, 0]); const warm = new T.PointLight("#ff9a3c", 0.55, 2.2); dart.add(warm);
  const sun = new T.DirectionalLight("#ffffff", 1.5); sun.position.set(2, 7, -4.5); sun.target.position.set(3.3, 0, 0); sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 5; sun.shadow.bias = -0.0004; sun.shadow.normalBias = 0.03; Object.assign(sun.shadow.camera, { left: -4.6, right: 4.6, top: 3.4, bottom: -3.4, near: 1, far: 14 }); scene.add(sun, sun.target);

  // Each storm's prices, set level at both ends so they can run round: how far off the straight line, and the day's own move.
  const paths = storms.map(({ close }) => { const N = 512, d = new Float32Array(N * 4), log = close.map((c) => Math.log(c / close[0]!)), end = log[log.length - 1]!, off = log.map((q, i) => q - (end * i) / (log.length - 1)), most = Math.max(...off.map(Math.abs)); for (let i = 0; i < N; i++) { const p = (i / N) * (close.length - 1), j = Math.floor(p), f = p - j; d[i * 4] = (off[j]! * (1 - f) + (off[j + 1] ?? 0) * f) / most; d[i * 4 + 1] = Math.max(-1, Math.min(1, (close[Math.min(j + 1, close.length - 1)]! / close[j]! - 1) / 0.1)); } const t = keep(new T.DataTexture(d, N, 1, T.RGBAFormat, T.FloatType)); t.wrapS = T.RepeatWrapping; t.needsUpdate = true; return t; });
  const strip = keep(new T.InstancedBufferGeometry()), base: number[] = [], index: number[] = [], lines: number[] = []; for (let i = 0; i <= STEPS; i++) base.push(i / STEPS, -1, 0, i / STEPS, 1, 0); for (let i = 0; i < STEPS; i++) index.push(i * 2, i * 2 + 1, i * 2 + 2, i * 2 + 1, i * 2 + 3, i * 2 + 2);
  for (let i = 0; i < RIBBONS; i++) { const q = i * 2.39996, w = Math.sqrt((i + 3) / (RIBBONS + 3)) * 0.52; lines.push(w * Math.sin(q), w * Math.cos(q), (i * 0.618) % 1, (i * 0.377) % 1); }
  strip.setAttribute("position", new T.Float32BufferAttribute(base, 3)); strip.setAttribute("aLine", new T.InstancedBufferAttribute(new Float32Array(lines), 4)); strip.setIndex(index); strip.instanceCount = RIBBONS;
  const air = keep(new T.ShaderMaterial({ vertexShader: AIR, fragmentShader: INK, transparent: true, depthWrite: false, blending: T.AdditiveBlending, side: T.DoubleSide, uniforms: { uPath: { value: paths[0] }, uDay: { value: 0 }, uSpan: { value: 1 }, uWind: { value: 0.2 }, uFall: { value: 0 }, uTime: { value: 0 }, uThin: { value: 1.25 }, uView: { value: new T.Vector2(1, 1) } } })), wind = new T.Mesh(strip, air); wind.frustumCulled = false; wind.renderOrder = 2; scene.add(wind);

  const target = keep(new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4 })), composer = new EffectComposer(renderer, target), bloom = new UnrealBloomPass(new T.Vector2(4, 4), 0.34, 0.6, 0.82); composer.renderTarget1.samples = 0; /* only the other one is drawn into, so only it needs smooth edges */ composer.addPass(new RenderPass(scene, camera)); composer.addPass(bloom); composer.addPass(new OutputPass());
  const now = { wind: 0.2, fall: 0, storm: -1, day: 0, jolt: 0, said: -1, x: 0, y: 0 }, hover = { x: 0, y: 0 }, move = (e: PointerEvent) => { hover.x = e.clientX / innerWidth - 0.5; hover.y = e.clientY / innerHeight - 0.5; }; addEventListener("pointermove", move, { passive: true });
  return {
    size(w, h) { const p = renderer.getPixelRatio(); composer.setPixelRatio(p); composer.setSize(w, h); camera.aspect = w / h; camera.fov = 24 * Math.max(1, 1.62 / camera.aspect); camera.updateProjectionMatrix(); air.uniforms.uView!.value.set(w, h); },
    frame(t, dt) {
      const soft = dt ? 1 - Math.exp(-dt * 1.7) : 1, s = storms[set.storm]!, span = s.close.length - 1; if (now.storm !== set.storm) { now.storm = set.storm; now.day = HOLD * DAYS; now.said = -1; air.uniforms.uPath!.value = paths[set.storm]; air.uniforms.uSpan!.value = span; }
      now.wind += (set.wind - now.wind) * soft; now.fall += (set.fall - now.fall) * soft; now.day += dt * Math.max(2.4, span / 38);
      const day = Math.floor((((now.day - HOLD * DAYS) % span) + span) % span), today = s.close[day + 1]! / s.close[day]! - 1; if (day !== now.said) { now.said = day; told(new Date(Date.parse(s.from) + s.day[day + 1]! * 864e5).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }), today); }
      now.jolt += (today * 7 - now.jolt) * (dt ? 1 - Math.exp(-dt * 7) : 1); const bad = Math.max(now.fall, 0), good = Math.max(-now.fall, 0), shake = bad * now.wind;
      dart.rotation.z = bad * 0.72 - good * 0.42 - now.jolt * 0.5 + Math.sin(t * 9.1) * shake * 0.09; dart.rotation.x = bad * 0.42 + Math.sin(t * 7.3) * shake * 0.2 + Math.sin(t * 0.8) * 0.04; dart.position.y = Y + 0.05 - bad * 0.26 + good * 0.2 + now.jolt * 0.1 + Math.sin(t * 1.1) * 0.012; post.scale.y = (dart.position.y - (Y - HALF)) / 0.6; post.position.y = (dart.position.y + Y - HALF) / 2;
      fan.rotation.x -= dt * (1 + now.wind * 11); lever.position.x = 2.52 + now.wind * 0.78; lever.rotation.z = (0.5 - now.wind) * 0.5; hand.rotation.y = 3.8 - now.wind * 4.4 + Math.sin(t * 11) * now.wind * 0.02;
      Object.assign(air.uniforms.uDay!, { value: now.day }); air.uniforms.uWind!.value = now.wind; air.uniforms.uFall!.value = bad; air.uniforms.uTime!.value = t;
      now.x += (hover.x - now.x) * soft; now.y += (hover.y - now.y) * soft; const around = 0.86 + now.x * 0.22 + Math.sin(t * 0.13) * 0.035, high = 0.5 + now.y * 0.1; camera.position.set(3.35 + Math.sin(around) * Math.cos(high) * 15.6, 0.7 + Math.sin(high) * 15.6, -Math.cos(around) * Math.cos(high) * 15.6); camera.lookAt(3.25, 0.98, -0.1); composer.render(dt);
    },
    free() { removeEventListener("pointermove", move); composer.dispose(); bloom.dispose(); for (const x of trash) x.dispose(); },
  };
}
