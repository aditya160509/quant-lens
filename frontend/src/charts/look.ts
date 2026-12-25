/** How a reader wants one chart drawn: kept with the card, never part of the result. */
export type LineLook = { color?: string; dash?: "solid" | "dash" | "dot"; width?: number; off?: boolean };
export type Look = { lines?: Record<string, LineLook>; /** Ends of the value axis, and one line across it. */ lo?: number; hi?: number; at?: number };
/** A line as a chart draws it before a reader changes anything. */
export type Drawn = { key: string; label: string; color: string; dash: boolean; width: number };

export const WIDTHS: [number, string][] = [[1, "Thin"], [1.6, "Regular"], [2.4, "Thick"], [3.5, "Heavy"]];
export const DASHES: Record<NonNullable<LineLook["dash"]>, string | undefined> = { solid: undefined, dash: "5 4", dot: "1 4" };

/** Colours that hold up on both themes, from the palette every chart uses. */
export const INKS = ["var(--c1)", "var(--c2)", "var(--c3)", "var(--c4)", "var(--c5)", "var(--c6)", "var(--up)", "var(--down)", "var(--text)", "var(--text-3)"];

/** The unit a chart writes its values in, found from the writer itself: 0.12 shown as "12%" is typed as 12. */
export function typedIn(format: (v: number) => string) {
  const read = (s: string) => Number(s.replace(/[^\d.-]/g, "")), a = read(format(1)), b = read(format(2)), pct = format(2).includes("%") && Math.abs(b - a - 100) < 1e-6;
  return { unit: pct ? "%" : format(2).includes("$") ? "$" : "", show: (v: number) => (pct ? Number((a + (v - 1) * 100).toFixed(4)) : Number(v.toPrecision(8))), value: (t: number) => (pct ? (t - a) / 100 + 1 : t) };
}
