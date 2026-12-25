import type { Material, Mesh, WebGLRenderer } from "three";
import type { Scene } from "./stage";

type Three = typeof import("three");
export type Tile = { name: string; icon: SVGElement };
const LEVELS = [0, 1.78, 3.3] as const;
const DATA: [number, number][] = [[-2.25, 0.82], [-0.75, 0.82], [0.75, 0.82], [2.25, 0.82]], LABS: [number, number][] = [[-3.1, 0], [-1.86, 0], [-0.62, 0], [0.62, 0], [1.86, 0], [3.1, 0]];

/** ATLAS as three sheets of glass: data below, the labs in the middle, your portfolio on top, and light going up through them. Pointing at a lab lights its own path. */
export async function layers(T: Three, renderer: WebGLRenderer, canvas: HTMLCanvasElement, tiles: Tile[], core: SVGElement, font: string, open: (lab: number) => void): Promise<Scene> {
  const { RoundedBoxGeometry } = await import("three/addons/geometries/RoundedBoxGeometry.js"), scene = new T.Scene(), camera = new T.PerspectiveCamera(22.5, 1, 0.1, 60), trash: { dispose(): void }[] = [], keep = <X extends { dispose(): void }>(x: X) => (trash.push(x), x);
  renderer.toneMapping = T.ACESFilmicToneMapping; renderer.setClearColor(0, 0);
  const studio = new T.Scene(), lamp = (w: number, h: number, at: [number, number, number], power: number) => { const m = new T.Mesh(new T.PlaneGeometry(w, h), new T.MeshBasicMaterial({ color: new T.Color(power, power, power * 1.04), side: T.DoubleSide })); m.position.set(...at); m.lookAt(0, 0, 0); studio.add(m); };
  studio.background = new T.Color(0.02, 0.021, 0.024); lamp(6, 2.4, [-3, 8, -5], 7); lamp(10, 0.8, [0, 2.5, -9], 8); lamp(2, 5, [9, 3, 2], 2.4); lamp(3, 3, [-8, 5, 4], 1.4); const pm = new T.PMREMGenerator(renderer); scene.environment = keep(pm.fromScene(studio, 0.02)).texture; pm.dispose();

  const picture = async (svg: SVGElement, colour: string) => { const copy = svg.cloneNode(true) as SVGElement; copy.setAttribute("xmlns", "http://www.w3.org/2000/svg"); copy.setAttribute("width", "160"); copy.setAttribute("height", "160"); copy.setAttribute("color", colour); const img = new Image(); img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(new XMLSerializer().serializeToString(copy))}`; await img.decode().catch(() => undefined); return img; };
  /** The icon and name, engraved on the top of a tile. */
  const print = async (tile: Tile, w: number, d: number) => {
    const c = document.createElement("canvas"); c.width = 640; c.height = Math.round((640 * d) / w); const k = c.getContext("2d")!, img = await picture(tile.icon, "#ffffff"); let size = 92; k.font = `500 ${size}px ${font}`; while (k.measureText(tile.name).width > 470 && size > 30) { size -= 2; k.font = `500 ${size}px ${font}`; }
    const long = k.measureText(tile.name).width, x = (640 - long - 104) / 2; k.fillStyle = "#fff"; k.textBaseline = "middle"; k.globalAlpha = 0.9; if (img.width) k.drawImage(img, x, c.height / 2 - 39, 78, 78); k.globalAlpha = 1; k.fillText(tile.name, x + 104, c.height / 2 + 3); const t = keep(new T.CanvasTexture(c)); t.colorSpace = T.SRGBColorSpace; t.anisotropy = renderer.capabilities.getMaxAnisotropy(); return t;
  };
  const flat = (w: number, d: number, r: number) => { const a = w / 2, b = d / 2, s = new T.Shape(); s.moveTo(-a + r, -b); s.lineTo(a - r, -b); s.absarc(a - r, -b + r, r, -Math.PI / 2, 0); s.lineTo(a, b - r); s.absarc(a - r, b - r, r, 0, Math.PI / 2); s.lineTo(-a + r, b); s.absarc(-a + r, b - r, r, Math.PI / 2, Math.PI); s.lineTo(-a, -b + r); s.absarc(-a + r, -b + r, r, Math.PI, Math.PI * 1.5); return s; };
  const put = (g: import("three").BufferGeometry, m: Material, at: [number, number, number], order = 0): Mesh => { const o = new T.Mesh(keep(g), m); o.position.set(...at); o.renderOrder = order; scene.add(o); return o; };
  const sheet = (w: number, d: number, y: number, order: number) => {
    const s = flat(w, d, 0.34), face = put(new T.ExtrudeGeometry(s, { depth: 0.07, bevelSize: 0.018, bevelThickness: 0.018, bevelSegments: 4, curveSegments: 24 }), keep(new T.MeshPhysicalMaterial({ color: "#15171a", metalness: 0.1, roughness: 0.2, transparent: true, opacity: 0.5, clearcoat: 1, clearcoatRoughness: 0.08, envMapIntensity: 2.6, depthWrite: false })), [0, y - 0.09, 0], order); face.rotation.x = -Math.PI / 2;
    const rim = new T.Line(keep(new T.BufferGeometry().setFromPoints(s.getPoints(24).map((p) => new T.Vector3(p.x, 0, p.y)))), keep(new T.ShaderMaterial({ transparent: true, depthWrite: false, vertexShader: "varying vec3 v; void main() { v = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }", fragmentShader: `varying vec3 v; void main() { float k = smoothstep(3.6, -3.6, v.x * 0.6 + v.z); gl_FragColor = vec4(vec3(1.0), 0.2 + 0.8 * k * k); }` }))); rim.position.y = y + 0.002; rim.renderOrder = order + 1; scene.add(rim);
  };
  sheet(6.6, 2.9, LEVELS[0], 0); sheet(7.7, 1.36, LEVELS[1], 10); sheet(3.3, 1.5, LEVELS[2], 20);

  const made: { body: Mesh; ink: Mesh; glow: number }[] = [], tile = async (t: Tile, x: number, y: number, z: number, w: number, d: number, order: number) => {
    const body = put(new RoundedBoxGeometry(w, 0.16, d, 5, 0.07), keep(new T.MeshPhysicalMaterial({ color: "#34373c", metalness: 0.5, roughness: 0.3, clearcoat: 0.6, clearcoatRoughness: 0.25, envMapIntensity: 1.7, emissive: "#ffffff", emissiveIntensity: 0 })), [x, y + 0.09, z], order + 3);
    const ink = put(new T.PlaneGeometry(w * 0.96, d * 0.96), keep(new T.MeshBasicMaterial({ map: await print(t, w, d), transparent: true, opacity: 0.86, depthWrite: false, toneMapped: false })), [x, y + 0.173, z], order + 4); ink.rotation.x = -Math.PI / 2; made.push({ body, ink, glow: 0 });
  };
  await Promise.all(DATA.map(([x, z], i) => tile(tiles[i]!, x, LEVELS[0], z, 1.36, 0.72, 0)));
  const from = made.length; for (const [i, [x, z]] of LABS.entries()) await tile(tiles[4 + i]!, x, LEVELS[1], z, 1.12, 0.74, 10); await tile(tiles[10]!, 0, LEVELS[2], 0, 2.3, 0.94, 20);
  // The heart: the mark itself, on the sheet where the data comes in.
  const heart: [number, number, number] = [0, LEVELS[0] + 0.16, -0.62]; put(new RoundedBoxGeometry(0.92, 0.3, 0.92, 6, 0.14), keep(new T.MeshPhysicalMaterial({ color: "#2b2d31", metalness: 0.7, roughness: 0.22, clearcoat: 1, envMapIntensity: 1.7 })), heart, 3); const logo = keep(new T.CanvasTexture(await (async () => { const c = document.createElement("canvas"); c.width = c.height = 256; const img = await picture(core, "#ffffff"); if (img.width) c.getContext("2d")!.drawImage(img, 16, 16, 224, 224); return c; })())); logo.colorSpace = T.SRGBColorSpace; logo.anisotropy = 8; const face = put(new T.PlaneGeometry(0.62, 0.62), keep(new T.MeshBasicMaterial({ map: logo, transparent: true, depthWrite: false, toneMapped: false })), [0, LEVELS[0] + 0.316, -0.62], 4); face.rotation.x = -Math.PI / 2;

  const wires: { m: import("three").ShaderMaterial; lab: number; glow: number }[] = [], wire = (a: [number, number, number], b: [number, number, number], lab: number, at: number, order: number) => {
    const A = new T.Vector3(...a), B = new T.Vector3(...b), rise = b[1] - a[1], mid = a[1] + rise * 0.5, curve = Math.abs(rise) < 0.3 ? new T.CatmullRomCurve3([A, new T.Vector3(a[0], a[1], (a[2] + b[2]) / 2), new T.Vector3((a[0] + b[0]) / 2, a[1], (a[2] + b[2]) / 2 - 0.05), B], false, "catmullrom", 0.35) : new T.CubicBezierCurve3(A, new T.Vector3(a[0], mid + rise * 0.18, a[2]), new T.Vector3(b[0], mid - rise * 0.18, b[2]), B);
    const m = keep(new T.ShaderMaterial({ transparent: true, depthWrite: false, blending: T.AdditiveBlending, uniforms: { uTime: { value: 0 }, uAt: { value: at }, uGlow: { value: 0.5 }, uSoft: { value: 1 } }, vertexShader: "varying float u; void main() { u = uv.x; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }", fragmentShader: "varying float u; uniform float uTime, uAt, uGlow, uSoft; void main() { float r = fract(uTime * 0.13 - uAt) * 1.0, h = r * 3.4 - u, p = smoothstep(0.0, 0.07, h) * exp(-h * 6.0); gl_FragColor = vec4(vec3(0.92, 0.95, 1.0), ((0.16 + 0.24 * uGlow) * step(0.5, uSoft) + p * (0.5 + 0.9 * uGlow)) * uSoft); }" })); put(new T.TubeGeometry(curve, 60, 0.011, 8), m, [0, 0, 0], order); const halo = keep(m.clone()); halo.uniforms.uSoft!.value = 0.16; halo.uniforms.uTime = m.uniforms.uTime!; halo.uniforms.uGlow = m.uniforms.uGlow!; put(new T.TubeGeometry(curve, 60, 0.055, 8), halo, [0, 0, 0], order); wires.push({ m, lab, glow: 0.5 });
  };
  DATA.forEach(([x, z], i) => wire([x, LEVELS[0] + 0.06, z - 0.3], [x * 0.16, LEVELS[0] + 0.1, -0.2], -1, i * 0.03, 2));
  LABS.forEach(([x, z], i) => { wire([x * 0.14, LEVELS[0] + 0.3, -0.62], [x, LEVELS[1] - 0.06, z], i, 0.26 + i * 0.025, 5); wire([x, LEVELS[1] + 0.1, z - 0.42], [x * 0.3, LEVELS[2] - 0.08, -0.1], i, 0.56 + i * 0.025, 12); });
  const key = new T.DirectionalLight("#ffffff", 1.1); key.position.set(-4, 8, -2); scene.add(key);

  // A still box round each lab takes the pointer, so a tile can rise without slipping away from it.
  const unseen = keep(new T.MeshBasicMaterial()); let on = -1; const at = new T.Vector2(9, 9), ray = new T.Raycaster(), lean = { x: 0, y: 0 }, want = { x: 0, y: 0 }, bodies = LABS.map(([x, z]) => { const o = put(new T.BoxGeometry(1.2, 0.34, 0.86), unseen, [x, LEVELS[1] + 0.13, z]); o.visible = false; return o; });
  const move = (e: PointerEvent) => { const b = canvas.getBoundingClientRect(); at.set(((e.clientX - b.left) / b.width) * 2 - 1, 1 - ((e.clientY - b.top) / b.height) * 2); want.x = at.x; want.y = at.y; ray.setFromCamera(at, camera); on = bodies.indexOf(ray.intersectObjects(bodies)[0]?.object as Mesh); canvas.style.cursor = on < 0 ? "" : "pointer"; }, leave = () => { on = -1; want.x = want.y = 0; }, press = () => { if (on >= 0) open(on); };
  canvas.addEventListener("pointermove", move); canvas.addEventListener("pointerleave", leave); canvas.addEventListener("click", press);
  return {
    size(w, h) { camera.aspect = w / h; camera.fov = 22.5 * Math.max(1, 1.7 / camera.aspect); camera.updateProjectionMatrix(); },
    frame(t, dt) {
      const soft = dt ? 1 - Math.exp(-dt * 5) : 1, slow = dt ? 1 - Math.exp(-dt * 2) : 1; lean.x += (want.x - lean.x) * slow; lean.y += (want.y - lean.y) * slow;
      for (const w of wires) { w.glow += ((on < 0 ? 0.5 : w.lab === on || w.lab < 0 ? 1 : 0) - w.glow) * soft; w.m.uniforms.uGlow!.value = w.glow; w.m.uniforms.uTime!.value = t; }
      for (const [i, m] of made.entries()) { const lab = i - from, lit = on >= 0 && lab === on ? 1 : 0; m.glow += (lit - m.glow) * soft; (m.body.material as import("three").MeshPhysicalMaterial).emissiveIntensity = m.glow * 0.03; const y = (i < from ? LEVELS[0] : lab < 6 ? LEVELS[1] : LEVELS[2]) + 0.09 + m.glow * 0.1; m.body.position.y = y; m.ink.position.y = y + 0.083; (m.ink.material as import("three").MeshBasicMaterial).opacity = on >= 0 && lab >= 0 && lab < 6 && !lit ? 0.42 : 0.9; }
      const a = 0.3 + lean.x * 0.16 + Math.sin(t * 0.16) * 0.05, b = 0.6 - lean.y * 0.07; camera.position.set(Math.sin(a) * Math.cos(b) * 17, 1.5 + Math.sin(b) * 17, Math.cos(a) * Math.cos(b) * 17); camera.lookAt(0, 1.32, 0.1); renderer.render(scene, camera);
    },
    free() { canvas.removeEventListener("pointermove", move); canvas.removeEventListener("pointerleave", leave); canvas.removeEventListener("click", press); for (const x of trash) x.dispose(); },
  };
}
