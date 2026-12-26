import type { Cell, Coef } from "./api";

/** A value as a table prints it. The server has the same rules for print (`show` in figures.py). */
export function show(v: Cell, as: string): string {
  if (v === null || v === undefined || v === "") return "";
  if (typeof v === "string") return v;
  if (typeof v === "boolean") return v ? "Yes" : "No";
  if (typeof v === "object") return show(v.b, "g");
  const fix = (dp: number) => v.toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp }).replace(/^-(?=[0.,]*$)/, "");
  if (as === "p") return v < 0.001 ? "< .001" : v.toFixed(3).replace(/^0/, "");
  if (as === "n") return fix(0);
  if (as === "pct") return `${(v * 100).toFixed(1)}%`;
  if (as === "pct0") return `${(v * 100).toFixed(0)}%`;
  const a = Math.abs(v);
  if (/^f\d$/.test(as)) return fix(Number(as[1]));
  // A small number is not written as nothing.
  if (/^d\d$/.test(as) && (a === 0 || a >= 0.5 * 10 ** -Number(as[1]))) return fix(Number(as[1]));
  return a === 0 ? "0" : a >= 10_000 ? fix(0) : a >= 0.0001 ? fix(Math.min(7, Math.max(0, 2 - Math.floor(Math.log10(a))))) : v.toExponential(2);
}

/** How a column of a table is written: every row with the same decimals, enough of them that its largest number shows three figures. */
export function columnForm(rows: Record<string, Cell>[], key: string, as: string): string {
  if (!/^d\d$/.test(as)) return as;
  const top = Math.max(0, ...rows.map((r) => (typeof r[key] === "number" && !r._as ? Math.abs(r[key]) : 0)));
  return `f${top > 0 && top < 1 ? Math.min(7, Math.max(Number(as[1]), 2 - Math.floor(Math.log10(top)))) : as[1]}`;
}

export const stars = (p: number | null | undefined) => (p === null || p === undefined ? "" : p < 0.001 ? "***" : p < 0.01 ? "**" : p < 0.05 ? "*" : "");
export const isCoef = (v: Cell): v is Coef => typeof v === "object" && v !== null;
export const coefText = (v: number | null | undefined, id = "") => (v === null || v === undefined ? "" : show(v, id === "corr" ? "d2" : v === 0 || (Math.abs(v) >= 0.01 && Math.abs(v) < 100) ? "d3" : "g"));

export const KIND_NAMES = { number: "Number", scale: "Ordered answer", group: "Groups", yesno: "Yes or no", date: "Date", text: "Text", id: "Name of the row" } as const;

export function ago(at: number): string {
  const s = Date.now() / 1000 - at;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86_400) return `${Math.floor(s / 3600)} h ago`;
  if (s < 86_400 * 7) return `${Math.floor(s / 86_400)} d ago`;
  return new Date(at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}
