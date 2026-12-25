"use client";

import { useEffect, type RefObject } from "react";

/** Liquid glass: the rim of the element bends what is behind it, the way a thick lens does. Browsers that cannot do it keep the plain blurred glass from the stylesheet. */
export function useGlass(box: RefObject<HTMLElement | null>, { rim = 26, bend = 46, round = 22, blur = 3 } = {}) {
  useEffect(() => {
    const el = box.current; if (!el || !("userAgentData" in navigator) || matchMedia("(prefers-reduced-transparency: reduce)").matches) return; // only Chromium runs SVG filters on a backdrop
    const id = `glass-${Math.random().toString(36).slice(2, 8)}`, holder = document.createElement("div"); holder.style.cssText = "position:absolute;width:0;height:0;overflow:hidden"; holder.ariaHidden = "true"; document.body.append(holder);
    const draw = () => {
      const w = el.offsetWidth, h = el.offsetHeight; if (!w || !h) return; const c = document.createElement("canvas"); c.width = w; c.height = h; const k = c.getContext("2d")!, map = k.createImageData(w, h);
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        const px = x + 0.5 - w / 2, py = y + 0.5 - h / 2, qx = Math.abs(px) - w / 2 + round, qy = Math.abs(py) - h / 2 + round, corner = qx > 0 && qy > 0, deep = -(Math.min(Math.max(qx, qy), 0) + Math.hypot(Math.max(qx, 0), Math.max(qy, 0)) - round);
        const t = Math.min(Math.max(1 - deep / rim, 0), 1), force = t * t * t, l = Math.hypot(qx, qy) || 1, nx = corner ? (qx / l) * Math.sign(px) : qx > qy ? Math.sign(px) : 0, ny = corner ? (qy / l) * Math.sign(py) : qx > qy ? 0 : Math.sign(py), i = (y * w + x) * 4;
        map.data[i] = 128 - nx * force * 127; map.data[i + 1] = 128 - ny * force * 127; map.data[i + 2] = 128; map.data[i + 3] = 255;
      }
      k.putImageData(map, 0, 0);
      // Red bends a little less than blue, as in real glass.
      const one = (name: string, by: number, keep: string) => `<feDisplacementMap in="soft" in2="map" scale="${by}" xChannelSelector="R" yChannelSelector="G" result="${name}0"/><feColorMatrix in="${name}0" values="${keep}" result="${name}"/>`;
      holder.innerHTML = `<svg width="0" height="0"><filter id="${id}" x="0" y="0" width="${w}" height="${h}" filterUnits="userSpaceOnUse" color-interpolation-filters="sRGB"><feImage href="${c.toDataURL()}" x="0" y="0" width="${w}" height="${h}" result="map"/><feGaussianBlur in="SourceGraphic" stdDeviation="${blur}" result="soft"/>${one("r", bend * 0.88, "1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0")}${one("g", bend, "0 0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1 0")}${one("b", bend * 1.12, "0 0 0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0 1 0")}<feBlend in="r" in2="g" mode="screen" result="rg"/><feBlend in="rg" in2="b" mode="screen"/></filter></svg>`;
      el.style.backdropFilter = `url(#${id}) saturate(1.35) brightness(1.08)`;
    };
    const size = new ResizeObserver(draw); size.observe(el); return () => { size.disconnect(); holder.remove(); el.style.backdropFilter = ""; };
  }, [box, rim, bend, round, blur]);
}
