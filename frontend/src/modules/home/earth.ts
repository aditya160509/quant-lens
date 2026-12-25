import type { Scene } from "./stage";

type Three = typeof import("three");
/** Where the opening is: 0 at the top of the page, 1 once the chart has landed. */
export type Trip = { at: number };
/** One candle on the screen, in pixels of the canvas. */
export type Candle = { x: number; wide: number; high: number; low: number; top: number; bottom: number; up: boolean };

const LAT = [-12, 72] as const, COUNT = 22000;
const ease = (v: number) => { const t = Math.min(Math.max(v, 0), 1); return t * t * (3 - 2 * t); };
export const part = (at: number, from: number, to: number) => ease((at - from) / (to - from));

const SKY = /* glsl */ `
precision highp float; varying vec2 vAt; uniform vec3 uEye; uniform mat3 uLook; uniform vec2 uLens; uniform float uTurn, uTime, uDim; uniform sampler2D uLights;
const float PI = 3.14159265;
float hash(vec3 p) { p = fract(p * vec3(443.897, 441.423, 437.195)); p += dot(p, p.yzx + 19.19); return fract((p.x + p.y) * p.z); }
float noise(vec3 p) { vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(mix(hash(i), hash(i + vec3(1,0,0)), f.x), mix(hash(i + vec3(0,1,0)), hash(i + vec3(1,1,0)), f.x), f.y), mix(mix(hash(i + vec3(0,0,1)), hash(i + vec3(1,0,1)), f.x), mix(hash(i + vec3(0,1,1)), hash(i + vec3(1,1,1)), f.x), f.y), f.z); }
float cloud(vec3 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 5; i++) { s += a * noise(p); p = p * 2.07 + 3.1; a *= 0.5; } return s; }
void main() {
  vec3 ray = normalize(uLook * vec3(vAt * uLens, -1.0)), col = vec3(0.0);
  float b = dot(uEye, ray), near = sqrt(max(dot(uEye, uEye) - b * b, 0.0)), hit = b * b - dot(uEye, uEye) + 1.0;
  float side = smoothstep(1.5, 0.0, abs(vAt.x - 0.12));
  if (hit > 0.0 && b < 0.0) {
    vec3 n = uEye + ray * (-b - sqrt(hit)); float face = max(dot(n, -ray), 0.0), lon = atan(n.x, n.z) + uTurn, lat = asin(clamp(n.y, -1.0, 1.0)) * 180.0 / PI;
    vec2 uv = vec2(lon / (2.0 * PI) + 0.5, (lat - (${LAT[0]}.0)) / ${LAT[1] - LAT[0]}.0), dx = dFdx(uv), dy = dFdy(uv); dx.x -= floor(dx.x + 0.5); dy.x -= floor(dy.x + 0.5);
    vec3 map = textureGrad(uLights, uv, dx, dy).rgb, haze = textureGrad(uLights, uv, dx * 14.0, dy * 14.0).rgb;
    float in_ = smoothstep(0.0, 0.03, uv.y) * smoothstep(1.0, 0.94, uv.y), lum = max(map.r - map.b * 0.72, 0.0) * mix(1.0, 0.35 + 1.5 * noise(vec3(uv * vec2(9000.0, 2100.0), 1.0)) * noise(vec3(uv * vec2(3800.0, 890.0), 4.0)) * 2.0, smoothstep(0.0, 0.25, face)), wide = max(haze.r - haze.b * 0.72, 0.0);
    vec3 p = vec3(sin(lon) * cos(lat * PI / 180.0), n.y, cos(lon) * cos(lat * PI / 180.0)); float veil = smoothstep(0.5, 0.74, cloud(p * 6.0 + vec3(uTime * 0.004, 0.0, 0.0)));
    float ground = dot(map, vec3(0.3, 0.5, 0.2)) * 0.5; col = vec3(0.92, 0.97, 1.0) * ground * 0.55 + vec3(0.010, 0.011, 0.013);
    col += in_ * (1.0 - veil * 0.82) * (vec3(1.0, 0.70, 0.40) * pow(lum, 1.35) * 4.6 + vec3(1.0, 0.92, 0.8) * pow(lum, 3.2) * 9.0) * (0.94 + 0.06 * sin(uTime * 3.0 + hash(floor(p * 900.0)) * 40.0));
    col += in_ * vec3(1.0, 0.56, 0.25) * wide * (0.16 + veil * 0.34); col += veil * vec3(0.040, 0.043, 0.049) * (0.4 + face);
    float edge = pow(1.0 - face, 5.0); col = mix(col, col * 0.42, edge) + vec3(0.62, 0.69, 0.80) * (pow(1.0 - face, 9.0) * 0.55 + pow(1.0 - face, 3.0) * 0.045) * (0.3 + side);
  } else {
    float up = max(near - 1.0, 0.0); vec3 q = ray * 230.0, cell = floor(q); float s = hash(cell), d = length(fract(q) - 0.5);
    col += step(0.986, s) * smoothstep(0.32, 0.0, d) * (0.18 + 0.8 * fract(s * 91.7)) * vec3(0.9, 0.95, 1.0) * smoothstep(0.004, 0.06, up);
    col += (vec3(0.80, 0.87, 1.0) * exp(-up * 420.0) * 0.95 + vec3(0.52, 0.60, 0.72) * exp(-up * 95.0) * 0.30 + vec3(0.30, 0.42, 0.36) * exp(-pow((up - 0.0155) * 330.0, 2.0)) * 0.20 + vec3(0.3, 0.34, 0.42) * exp(-up * 22.0) * 0.07) * (0.3 + side);
  }
  col = 1.0 - exp(-col * 1.25); col += (hash(vec3(gl_FragCoord.xy, fract(uTime))) - 0.5) / 160.0;
  gl_FragColor = vec4(mix(vec3(0.0314, 0.0353, 0.0392), max(col, vec3(0.0)), uDim), 1.0);
}`;
const FLY = /* glsl */ `
attribute vec3 aLand; attribute vec4 aSeed; attribute float aUp; uniform mat4 uView; uniform float uTurn, uFly, uTime, uDot, uFade, uWide; varying vec4 vCol;
void main() {
  float c = cos(uTurn), s = sin(uTurn); vec3 g = vec3(position.x * c - position.z * s, position.y, position.x * s + position.z * c);
  vec4 clip = uView * vec4(g * 1.0005, 1.0); vec3 eye = inverse(uView)[3].xyz; vec2 a = clip.xy / max(clip.w, 0.001);
  float t = clamp((uFly * 1.9 - aSeed.x * 0.9), 0.0, 1.0), e = t * t * t * (t * (t * 6.0 - 15.0) + 10.0), arc = sin(e * 3.14159);
  vec2 swirl = vec2(sin(aSeed.y * 40.0 + uTime * 0.7), cos(aSeed.z * 40.0 + uTime * 0.6));
  vec2 at = mix(a, aLand.xy, e) + swirl * arc * vec2(0.10, 0.13) * (0.3 + aSeed.w) + vec2(0.0, arc * 0.24);
  float seen = clip.w > 0.0 && abs(a.x) < 1.25 && abs(a.y) < 1.3 ? 1.0 : 0.0;
  gl_Position = vec4(at, 0.0, 1.0); gl_PointSize = uDot * mix(1.3 + aSeed.w * 1.6, aLand.z, e) * (1.0 + arc * 1.4);
  vec3 gold = vec3(1.0, 0.74, 0.42), end = aUp > 0.5 ? vec3(0.149, 0.651, 0.604) : vec3(0.937, 0.325, 0.314);
  vCol = vec4(mix(gold, end, smoothstep(0.55, 1.0, e)), smoothstep(0.0, 0.05, uFly) * uFade * mix(seen * 0.85, 0.55, e));
}`;
const DOT = /* glsl */ `precision mediump float; varying vec4 vCol; void main() { float d = length(gl_PointCoord - 0.5) * 2.0; gl_FragColor = vec4(vCol.rgb, vCol.a * smoothstep(1.0, 0.45, d)); }`;

/** The Earth at night from NASA's map of its lights. As the trip goes on the camera drops, and the lights leave the ground and become the chart. */
export async function earth(T: Three, renderer: import("three").WebGLRenderer, map: string, trip: Trip, candles: () => Candle[]): Promise<Scene> {
  const lights = await new T.TextureLoader().loadAsync(map); lights.wrapS = T.RepeatWrapping; lights.anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy()); lights.generateMipmaps = true; lights.colorSpace = T.NoColorSpace;
  const camera = new T.PerspectiveCamera(38, 1, 0.001, 20), flat = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1), all = new T.Scene(), START = 0.42;
  const sky = new T.ShaderMaterial({ depthTest: false, depthWrite: false, uniforms: { uEye: { value: new T.Vector3() }, uLook: { value: new T.Matrix3() }, uLens: { value: new T.Vector2() }, uTurn: { value: START }, uTime: { value: 0 }, uDim: { value: 1 }, uLights: { value: lights } }, vertexShader: "varying vec2 vAt; void main() { vAt = position.xy; gl_Position = vec4(position.xy, 0.0, 1.0); }", fragmentShader: SKY });
  const back = new T.Mesh(new T.PlaneGeometry(2, 2), sky); back.frustumCulled = false; all.add(back);

  // Real cities, picked by how bright they are on the map.
  const W = 1536, H = 358, pad = document.createElement("canvas"); pad.width = W; pad.height = H; const ink = pad.getContext("2d", { willReadFrequently: true })!; ink.drawImage(lights.image as HTMLImageElement, 0, 0, W, H);
  const px = ink.getImageData(0, 0, W, H).data, sum = new Float32Array(W * H); let total = 0;
  for (let i = 0; i < W * H; i++) { const lon = ((i % W) / W - 0.5) * 2 * Math.PI, off = Math.abs(Math.atan2(Math.sin(lon - START), Math.cos(lon - START))), v = Math.max(px[i * 4]! - px[i * 4 + 2]! * 0.8 - 26, 0); total += off < 0.75 ? v : 0; sum[i] = total; }
  const place = new Float32Array(COUNT * 3), seed = new Float32Array(COUNT * 4), land = new Float32Array(COUNT * 3), up = new Float32Array(COUNT); let r = 7; const rnd = () => ((r = (r * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < COUNT; i++) {
    const want = rnd() * total; let a = 0, b = W * H - 1; while (a < b) { const m = (a + b) >> 1; if (sum[m]! < want) a = m + 1; else b = m; }
    const lon = (((a % W) + rnd()) / W - 0.5) * 2 * Math.PI, lat = ((LAT[1] - ((Math.floor(a / W) + rnd()) / H) * (LAT[1] - LAT[0])) * Math.PI) / 180;
    place.set([Math.sin(lon) * Math.cos(lat), Math.sin(lat), Math.cos(lon) * Math.cos(lat)], i * 3); seed.set([rnd(), rnd(), rnd(), rnd()], i * 4);
  }
  const cloud = new T.BufferGeometry(); cloud.setAttribute("position", new T.BufferAttribute(place, 3)); cloud.setAttribute("aSeed", new T.BufferAttribute(seed, 4)); cloud.setAttribute("aLand", new T.BufferAttribute(land, 3)); cloud.setAttribute("aUp", new T.BufferAttribute(up, 1));
  const fly = new T.ShaderMaterial({ transparent: true, depthTest: false, depthWrite: false, blending: T.AdditiveBlending, uniforms: { uView: { value: new T.Matrix4() }, uTurn: { value: START }, uFly: { value: 0 }, uTime: { value: 0 }, uDot: { value: 1 }, uFade: { value: 1 }, uWide: { value: 1 } }, vertexShader: FLY, fragmentShader: DOT });
  const points = new T.Points(cloud, fly); points.frustumCulled = false; points.renderOrder = 1; all.add(points);

  let wide = 1, tall = 1, aimed = false; const look = new T.Vector3(), full = new T.Matrix4();
  const aim = () => {
    const list = candles(); if (!list.length) return; const area = list.map((c) => (c.low - c.high) * 1.2 + (c.bottom - c.top) * c.wide), whole = area.reduce((s, v) => s + v, 0); let k = 0, run = area[0]!; r = 11;
    for (let i = 0; i < COUNT; i++) {
      const want = ((i + 0.5) / COUNT) * whole; while (want > run && k < list.length - 1) { k++; run += area[k]!; }
      const c = list[k]!, wick = rnd() < ((c.low - c.high) * 1.2) / area[k]!, x = wick ? c.x : c.x + (rnd() - 0.5) * c.wide, y = wick ? c.high + rnd() * (c.low - c.high) : c.top + rnd() * (c.bottom - c.top);
      land.set([(x / wide) * 2 - 1, 1 - (y / tall) * 2, wick ? 1.3 : 1.9], i * 3); up[i] = c.up ? 1 : 0;
    }
    cloud.getAttribute("aLand").needsUpdate = true; cloud.getAttribute("aUp").needsUpdate = true; aimed = true;
  };
  return {
    size(w, h) { wide = w; tall = h; camera.aspect = w / h; camera.updateProjectionMatrix(); aimed = false; },
    frame(t) {
      const p = trip.at, drop = part(p, 0.02, 0.62), fall = part(p, 0.24, 0.74); if (!aimed && p > 0.1) aim();
      // The camera sits south of what it looks at, and tips from the horizon down to the ground.
      const height = 1.3 - drop * 0.14, south = 0.24 + drop * 0.1; camera.position.set(0, Math.sin(south) * height, Math.cos(south) * height); camera.up.set(0, 1, 0);
      const ahead = 0.8 - drop * 0.42 + south; look.set(0, Math.sin(ahead) * (1.055 - drop * 0.055), Math.cos(ahead) * (1.055 - drop * 0.055)); camera.lookAt(look); camera.updateMatrixWorld();
      const turn = START + t * 0.0035, tan = Math.tan((camera.fov * Math.PI) / 360); sky.uniforms.uEye!.value.copy(camera.position); (sky.uniforms.uLook!.value as import("three").Matrix3).setFromMatrix4(camera.matrixWorld); sky.uniforms.uLens!.value.set(tan * camera.aspect, tan);
      sky.uniforms.uTurn!.value = turn; sky.uniforms.uTime!.value = t; sky.uniforms.uDim!.value = 1 - part(p, 0.4, 0.68);
      fly.uniforms.uView!.value = full.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse); fly.uniforms.uTurn!.value = turn; fly.uniforms.uTime!.value = t; fly.uniforms.uFly!.value = fall; fly.uniforms.uDot!.value = renderer.getPixelRatio(); fly.uniforms.uFade!.value = 1 - part(p, 0.84, 0.95); points.visible = p > 0.2 && p < 0.96;
      renderer.render(all, flat);
    },
    free() { lights.dispose(); cloud.dispose(); sky.dispose(); fly.dispose(); back.geometry.dispose(); },
  };
}
