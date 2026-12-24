/** RFC 4180 CSV. Numbers stay numbers; text starting with = + - @ (or tab/CR) gets a leading apostrophe so spreadsheets do not run it as a formula. */
export const csvCell = (v: unknown) => {
  if (typeof v === "number") return Number.isFinite(v) ? String(v) : "";
  if (v == null) return "";
  const t = /^[=+\-@\t\r]/.test(String(v)) ? `'${v}` : String(v);
  return /[",\r\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
};
export const toCsv = (rows: unknown[][]) => rows.map((r) => r.map(csvCell).join(",")).join("\r\n");
