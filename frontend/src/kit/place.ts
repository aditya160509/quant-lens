/** Puts a floating layer against what opened it: under it or, where there is more room, over it, and never past the window's edge. */
export function place(from: DOMRect, layer: HTMLElement, { end = false, up = false, gap = 6 }: { end?: boolean; up?: boolean; gap?: number } = {}) {
  const pad = 8, left = end ? from.right - layer.offsetWidth : from.left, below = innerHeight - from.bottom - gap - pad, above = from.top - gap - pad;
  const over = up || (layer.scrollHeight > below && above > below);
  Object.assign(layer.style, {
    left: `${Math.max(pad, Math.min(left, innerWidth - layer.offsetWidth - pad))}px`,
    ...(over ? { top: "auto", bottom: `${innerHeight - from.top + gap}px`, maxHeight: `${above}px` } : { top: `${from.bottom + gap}px`, bottom: "auto", maxHeight: `${below}px` }),
    transformOrigin: `${over ? "bottom" : "top"} ${end ? "right" : "left"}`,
  });
}

/** A layer drawn outside the menu it was opened from still belongs to it: a press in it does not close that menu. */
export const floating = (t: EventTarget | null) => t instanceof Element && t.closest("[data-float]") !== null;
