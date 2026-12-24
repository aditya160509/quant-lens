"use client";

import { Fragment, useState, useMemo } from "react";
import { writer, type Fields } from "./columns";
import { DataTable, Empty, FLAG_KEYS, FlagChip, TBar } from "@/kit/DataTable";
import "./tables.css";
import { RegSettingsPopover } from "./table/RegSettingsPopover";
import { buildModel, notesText, regressionLatex, starsFor, statText } from "./table/regression";
import { useRegSettings } from "./table/settings";
import { Check, ChevronRight, Copy, Download, FileDown } from "@/kit/icons";
import { downloadBase64, downloadCsv, downloadText } from "@/charts/export";
import { columns, fmtKey, isNum, isPKey, isTKey, label, num, pTone, pval, rowsOf, toneVar, tstat } from "../format";
import type { Row } from "../types";
import type { ViewProps } from "./types";

// ---------------------------------------------------------------- facts

/** Key figures of a one-row output: headline numbers large, the rest as a compact grid, prose underneath. */
export function Facts({ rows, opts }: Pick<ViewProps, "rows" | "opts">) {
  const row = rowsOf(rows)[0];
  if (!row) return <Empty />;
  if (row.available === false) return <Empty text={String(row.reason ?? row.note ?? row.status ?? "Not available for this configuration.")} />;
  const hero = (opts?.hero as string[] | undefined) ?? [];
  const hide = new Set([...(opts?.hide as string[] | undefined) ?? [], "available"]);
  const entries = Object.entries(row).filter(([k, v]) => !hide.has(k) && v !== null && v !== undefined && !(Array.isArray(v) && !v.length));
  const prose = entries.filter(([, v]) => typeof v === "string" && v.length > 48);
  const heroEntries = entries.filter(([k]) => hero.includes(k));
  const rest = entries.filter((e) => !prose.includes(e) && !heroEntries.includes(e));
  return (
    <div style={{ display: "grid", gap: 16 }}>
      {heroEntries.length ? (
        <div style={{ display: "flex", gap: 28, flexWrap: "wrap" }}>
          {heroEntries.map(([k, v]) => (
            <div key={k}>
              <div className="stat-l">{label(k)}</div>
              <div className="stat-v" style={{ color: isPKey(k) ? toneVar(pTone(v)) : undefined }}>{fmtKey(k, v)}</div>
            </div>
          ))}
        </div>
      ) : null}
      {rest.length ? (
        <dl className="kv">
          {rest.map(([k, v]) => (
            <div key={k}>
              <dt>{label(k)}</dt>
              <dd className={isNum(v) ? "num" : undefined} style={{ color: isPKey(k) ? toneVar(pTone(v)) : undefined }}>
                {FLAG_KEYS.includes(k) ? <FlagChip k={k} v={v} /> : fmtKey(k, v)}
              </dd>
            </div>
          ))}
        </dl>
      ) : null}
      {prose.map(([k, v]) => <p key={k} className="prose">{String(v)}</p>)}
    </div>
  );
}

// ---------------------------------------------------------------- tests

const STAT_KEYS = ["statistic", "f_stat", "sup_f", "chi2_stat", "grs_stat", "mr_statistic", "t_stat", "observed_t", "observed", "fisher_stat", "jarque_bera", "j_stat", "treated_ratio", "post_pre_rmspe_ratio", "real_t_stat", "corrected_t", "condition_number", "alpha_t"];
const P_KEYS = ["p_value", "bootstrap_p_value", "placebo_p_value", "permutation_p_value", "p_value_robust", "fisher_p_value", "j_p_value", "alpha_p", "f_p_value", "one_sided_p_value"];
const NOTE_KEYS = ["verdict", "message", "interpretation", "note", "assessment", "fit_quality", "bias_direction", "description"];

// The output registry loads this file as one lazy bundle of views.
/** Names and number styles for a table from what an output says about its own columns. */
export const written = (fields?: Fields) => (fields ? { labels: Object.fromEntries(Object.entries(fields).map(([k, f]) => [k, f.label])), formats: Object.fromEntries(Object.keys(fields).map((k) => [k, writer(k, fields)])) } : {});
/** The rows of an output, its columns named and written as it says. */
function RowsTable({ rows, spec, opts }: Pick<ViewProps, "rows" | "opts" | "spec">) {
  const own = useMemo(() => written(spec?.fields), [spec?.fields]);
  return <DataTable rows={rows} opts={{ ...own, ...opts }} />;
}
export { RowsTable as DataTable };

export type TestRow = { name: string; stat: number | null; statName: string; p: number | null; note: string | null; flag: boolean | null; row: Row };

export function toTest(name: string, row: Row | undefined): TestRow | null {
  if (!row) return null;
  const statKey = STAT_KEYS.find((k) => isNum(row[k]));
  const pKey = P_KEYS.find((k) => isNum(row[k]));
  const note = NOTE_KEYS.map((k) => row[k]).find((v): v is string => typeof v === "string" && v.length > 0) ?? null;
  const flagVal = ["flag", "weak_identification_flag", "manipulation_detected", "concentrated"].map((k) => row[k]).find((v) => typeof v === "boolean");
  return {
    name: typeof row.test === "string" ? label(row.test) : name,
    stat: statKey ? (row[statKey] as number) : null,
    statName: typeof row.statistic === "string" ? row.statistic : statKey ? label(statKey) : "",
    p: pKey ? (row[pKey] as number) : null,
    note: row.available === false ? String(row.reason ?? row.note ?? "Not available") : note,
    flag: typeof flagVal === "boolean" ? flagVal : null,
    row,
  };
}

function Decision({ p, flag }: { p: number | null; flag: boolean | null }) {
  if (p === null) return flag === null ? <span style={{ color: "var(--text-4)" }}>–</span> : <span className={`chip ${flag ? "warn" : "up"}`}>{flag ? "Flagged" : "Clear"}</span>;
  const cls = p < 0.01 ? "up" : p < 0.05 ? "up" : p < 0.1 ? "warn" : "";
  return <span className={`chip ${cls}`}>{p < 0.01 ? "Reject 1%" : p < 0.05 ? "Reject 5%" : p < 0.1 ? "Reject 10%" : "Not rejected"}</span>;
}

/** Many hypothesis tests in one table: statistic, p-value, decision; click a row for every detail. */
export function TestsTable({ result, keys, feature }: ViewProps) {
  const [open, setOpen] = useState<number | null>(null);
  const tests = keys.flatMap((k) => {
    const title = feature.outputs.find((o) => o.key === k)?.title ?? label(k);
    const rows = rowsOf(result.tables?.[k] ?? result.charts?.[k]);
    if (rows.length > 1 && rows.every((r) => typeof r.test === "string")) return rows.map((r) => toTest(title, r));
    return [toTest(title, rows[0])];
  }).filter((t): t is TestRow => t !== null);
  if (!tests.length) return <Empty />;
  return (
    <table className="tbl">
      <thead><tr><th style={{ width: 22 }} /><th>Test</th><th className="r">Statistic</th><th className="r">p-value</th><th>Decision</th></tr></thead>
      <tbody>
        {tests.map((t, i) => (
          <Fragment key={i}>
            <tr onClick={() => setOpen(open === i ? null : i)} style={{ cursor: "pointer" }} aria-expanded={open === i}>
              <td style={{ paddingRight: 0 }}><ChevronRight size={13} style={{ color: "var(--text-3)", transform: open === i ? "rotate(90deg)" : "none", transition: "transform .15s" }} /></td>
              <td className="strong" style={{ whiteSpace: "normal" }}>
                {t.name}
                {t.statName && t.statName.length > 18 ? <div className="stat-s">{t.statName}</div> : null}
              </td>
              <td className="r num">{t.stat === null ? "–" : num(t.stat, 3)}</td>
              <td className="r num" style={{ color: toneVar(pTone(t.p)) }}>{pval(t.p)}</td>
              <td><Decision p={t.p} flag={t.flag} /></td>
            </tr>
            {open === i ? (
              <tr className="dim">
                <td />
                <td colSpan={4} style={{ whiteSpace: "normal", padding: "10px 12px 14px" }}>
                  {t.note ? <p className="prose" style={{ marginBottom: 10 }}>{t.note}</p> : null}
                  <Facts rows={[Object.fromEntries(Object.entries(t.row).filter(([k]) => !NOTE_KEYS.includes(k) && k !== "test"))]} />
                </td>
              </tr>
            ) : null}
          </Fragment>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------- regressions

/** Journal-style regression table driven by persisted publication settings (statistic, stars, terms, GOF, layout). */
export function RegressionTable({ rows, scope = "regression" }: Pick<ViewProps, "rows"> & { scope?: string }) {
  const s = useRegSettings(scope);
  const [copied, setCopied] = useState(false);
  if (!rows.length) return <Empty />;
  if (rows[0].available === false) return <Empty text={String(rows[0].reason ?? "Not available.")} />;
  const m = buildModel(rows, s);
  const stacked = s.layout === "stacked";
  const showStat = s.stat !== "none";
  const statHead = s.stat === "se" ? "SE" : s.stat === "t" ? "t-stat" : s.stat === "p" ? "p" : "95% CI";
  const tex = regressionLatex(m, s);
  return (
    <div className="dt rt">
      <div className="dt-bar">
        <button className="btn sm ghost" onClick={() => { void navigator.clipboard.writeText(tex); setCopied(true); setTimeout(() => setCopied(false), 1400); }}>
          {copied ? <Check size={12} /> : <Copy size={12} />}{copied ? "Copied" : "LaTeX"}
        </button>
        <button className="btn sm ghost" onClick={() => downloadText(tex, `${scope}.tex`, "application/x-tex")}><Download size={12} />.tex</button>
        <RegSettingsPopover scope={scope} rows={rows} />
      </div>
      {s.title ? <div style={{ fontWeight: 600, padding: "0 12px 6px" }}>{s.title}</div> : null}
      <table className="tbl">
        <thead>
          <tr><th>{label(m.labelKey)}</th><th className="r">Estimate</th>{showStat && !stacked ? <th className="r">{statHead}</th> : null}{m.extra.map((k) => <th key={k} className="r">{label(k)}</th>)}</tr>
        </thead>
        <tbody>
          {m.terms.map((x) => {
            const sig = x.p !== null && x.p < 0.05;
            const st = statText(x, s);
            return (
              <tr key={x.key}>
                <td className="strong">{x.name}</td>
                <td className="r num" style={{ color: sig && x.est !== null ? (x.est > 0 ? "var(--up)" : "var(--down)") : "var(--text)", fontWeight: 500 }}>
                  {num(x.est, 4)}<sup style={{ color: "var(--text-3)", marginLeft: 1 }}>{starsFor(x.p, s)}</sup>
                  {stacked && showStat ? <span className="rt-stat">{st}</span> : null}
                </td>
                {showStat && !stacked ? <td className="r num">{st || "–"}</td> : null}
                {m.extra.map((k) => <td key={k} className="r num">{fmtKey(k, rows[m.terms.indexOf(x)]?.[k])}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
      {m.gof.length ? (
        <div style={{ display: "flex", flexWrap: "wrap", gap: "4px 16px", padding: "10px 12px 2px", fontSize: 12, color: "var(--text-3)" }}>
          {m.gof.map((g) => <span key={g.k}>{g.name} <span className="num" style={{ color: "var(--text-2)" }}>{fmtKey(g.k, g.v)}</span></span>)}
        </div>
      ) : null}
      <div style={{ padding: "6px 12px 0", fontSize: 11.5, color: "var(--text-3)" }}>{notesText(s)}</div>
    </div>
  );
}

/** Rows compared on their t-statistics, e.g. placebo series or asset classes. */
export function TStatTable({ rows, opts }: Pick<ViewProps, "rows" | "opts">) {
  if (!rows.length) return <Empty />;
  const r0 = rows[0];
  const lab = (opts?.label as string | undefined) ?? ["series", "asset_class", "window", "placebo", "market", "portfolio", "covariate"].find((k) => k in r0) ?? Object.keys(r0)[0];
  const t = ["t_stat", "statistic", "post_ic_t"].find((k) => k in r0);
  const p = ["p_value", "p_value_robust"].find((k) => k in r0);
  const valueKeys = Object.keys(r0).filter((k) => ![lab, t, p].includes(k) && rows.some((r) => isNum(r[k]) || typeof r[k] === "boolean")).slice(0, 3);
  const notes = Object.keys(r0).filter((k) => ![lab].includes(k) && typeof r0[k] === "string" && (r0[k] as string).length > 20);
  return (
    <table className="tbl">
      <thead><tr><th>{label(lab)}</th>{valueKeys.map((k) => <th key={k} className="r">{label(k)}</th>)}{t ? <th>t-stat</th> : null}{p ? <th className="r">p</th> : null}</tr></thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={i}>
            <td className="strong" style={{ whiteSpace: "normal" }}>{fmtKey("", r[lab])}{notes.map((k) => r[k] ? <div key={k} className="stat-s">{String(r[k])}</div> : null)}</td>
            {valueKeys.map((k) => <td key={k} className="r num">{FLAG_KEYS.includes(k) ? <FlagChip k={k} v={r[k]} /> : fmtKey(k, r[k])}</td>)}
            {t ? <td>{isNum(r[t]) ? <TBar t={r[t] as number} /> : "–"}</td> : null}
            {p ? <td className="r num" style={{ color: toneVar(pTone(r[p])) }}>{pval(r[p])}</td> : null}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

// ---------------------------------------------------------------- report cards

export function ReportCard({ rows }: Pick<ViewProps, "rows">) {
  const [open, setOpen] = useState<number | null>(null);
  if (!rows.length) return <Empty />;
  const red = rows.filter((r) => r.flag === "red").length;
  return (
    <div>
      <div style={{ display: "flex", gap: 8, padding: "0 2px 10px" }}>
        <span className={`chip ${red ? "down" : "up"}`}>{red} flagged</span>
        <span className="chip">{rows.length - red} clear</span>
      </div>
      <div style={{ display: "grid", gap: 6 }}>
        {[...rows].sort((a, b) => (a.flag === "red" ? -1 : 0) - (b.flag === "red" ? -1 : 0)).map((r, i) => {
          const bad = r.flag === "red";
          const amber = r.flag === "amber";
          const c = bad ? "var(--down)" : amber ? "var(--warn)" : "var(--up)";
          return (
            <button key={i} onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i}
              style={{ textAlign: "left", display: "grid", gridTemplateColumns: "18px 1fr auto", gap: 12, alignItems: "start", padding: "10px 12px", borderRadius: 10, background: bad ? "var(--down-soft)" : "var(--panel-2)", boxShadow: "inset 0 0 0 1px var(--line)" }}>
              <span style={{ marginTop: 4, width: 10, height: 10, borderRadius: 3, background: c }} />
              <span>
                <span style={{ display: "block", fontWeight: 550, color: "var(--text)" }}>{String(r.test)}</span>
                <span style={{ display: "block", color: "var(--text-2)", fontSize: 12.5, marginTop: 2 }}>{String(r.explanation ?? "")}</span>
                {bad || open === i ? <span style={{ display: "block", marginTop: 6, color: bad ? "var(--text)" : "var(--text-3)", fontSize: 12.5 }}><b style={{ fontWeight: 600 }}>Fix: </b>{String(r.recommendation ?? "")}</span> : null}
              </span>
              <span style={{ textAlign: "right" }}>
                <span className="num" style={{ display: "block", color: "var(--text)" }}>{num(r.statistic, 3)}</span>
                <span className="num" style={{ display: "block", color: "var(--text-3)", fontSize: 11 }}>{isNum(r.p_value_or_threshold) ? `p ${pval(r.p_value_or_threshold)}` : String(r.p_value_or_threshold ?? "")}</span>
              </span>
            </button>
          );
        })}
      </div>
    </div>
  );
}

export function Scorecard({ rows }: Pick<ViewProps, "rows">) {
  if (!rows.length) return <Empty />;
  const passed = rows.filter((r) => r.pass === true).length;
  return (
    <div style={{ display: "grid", gap: 14 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
        <svg width={56} height={56} viewBox="0 0 56 56" aria-hidden>
          <circle cx={28} cy={28} r={23} fill="none" stroke="var(--grid)" strokeWidth={6} />
          <circle cx={28} cy={28} r={23} fill="none" stroke={passed === rows.length ? "var(--up)" : passed >= rows.length / 2 ? "var(--warn)" : "var(--down)"} strokeWidth={6}
            strokeDasharray={`${(passed / rows.length) * 144.5} 144.5`} strokeLinecap="round" transform="rotate(-90 28 28)" />
          <text x={28} y={28} dy="0.35em" textAnchor="middle" fontSize={14} fontWeight={600} fill="var(--text)" style={{ fontFamily: "var(--mono)" }}>{passed}/{rows.length}</text>
        </svg>
        <div>
          <div style={{ fontWeight: 600 }}>{passed} of {rows.length} placebos passed</div>
          <div className="stat-s">A real effect should beat every fake version of itself.</div>
        </div>
      </div>
      <div style={{ display: "grid", gap: 6 }}>
        {rows.map((r, i) => (
          <div key={i} style={{ display: "grid", gridTemplateColumns: "20px 1fr auto", gap: 10, alignItems: "center", padding: "9px 12px", borderRadius: 10, background: "var(--panel-2)", boxShadow: "inset 0 0 0 1px var(--line)" }}>
            <span style={{ display: "grid", placeItems: "center", width: 18, height: 18, borderRadius: 6, background: r.pass ? "var(--up-soft)" : "var(--down-soft)", color: r.pass ? "var(--up)" : "var(--down)", fontSize: 11, fontWeight: 700 }}>{r.pass ? "✓" : "✕"}</span>
            <span>
              <span style={{ display: "block", fontWeight: 550, color: "var(--text)" }}>{label(r.placebo)}</span>
              <span style={{ display: "block", color: "var(--text-3)", fontSize: 12 }}>{String(r.criterion ?? "")}</span>
            </span>
            <span style={{ textAlign: "right" }}>
              <span className="num" style={{ display: "block" }}>{tstat(r.statistic)}</span>
              {isNum(r.p_value) ? <span className="num" style={{ display: "block", fontSize: 11, color: "var(--text-3)" }}>p {pval(r.p_value)}</span> : null}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------- publication table

export function PublicationTable({ rows, result }: Pick<ViewProps, "rows" | "result">) {
  if (!rows.length) return <Empty />;
  const cols = Object.keys(rows[0]).filter((k) => !["row", "kind"].includes(k));
  const title = typeof result.meta.table_title === "string" ? result.meta.table_title : "Cross-sectional return predictability";
  const firstStat = rows.findIndex((r) => r.kind === "stat");
  return (
    <div style={{ padding: "18px 22px 22px", borderRadius: 10, background: "var(--bg)", boxShadow: "inset 0 0 0 1px var(--line)" }}>
      <div style={{ textAlign: "center", fontFamily: "Georgia, 'Times New Roman', serif", fontSize: 15, marginBottom: 2 }}>Table 1</div>
      <div style={{ textAlign: "center", fontFamily: "Georgia, 'Times New Roman', serif", fontSize: 15, fontStyle: "italic", marginBottom: 14 }}>{title}</div>
      <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: "Georgia, 'Times New Roman', serif", fontSize: 14, fontVariantNumeric: "tabular-nums" }}>
        <thead>
          <tr style={{ borderTop: "1.5px solid var(--text)", borderBottom: "0.75px solid var(--text)" }}>
            <th />
            {cols.map((c) => <th key={c} style={{ padding: "7px 10px", fontWeight: 400, textAlign: "center" }}>{c}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} style={{ borderTop: i === firstStat ? "0.75px solid var(--text)" : undefined, borderBottom: i === rows.length - 1 ? "1.5px solid var(--text)" : undefined }}>
              <td style={{ padding: r.kind === "se" ? "0 10px 6px" : "6px 10px 1px", color: "var(--text)" }}>{String(r.row ?? "")}</td>
              {cols.map((c) => (
                <td key={c} style={{ padding: r.kind === "se" ? "0 10px 6px" : "6px 10px 1px", textAlign: "center", color: r.kind === "se" ? "var(--text-2)" : "var(--text)" }}>{String(r[c] ?? "")}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <p style={{ marginTop: 10, fontFamily: "Georgia, serif", fontSize: 12, color: "var(--text-3)" }}>Standard errors in parentheses. *** p&lt;0.01, ** p&lt;0.05, * p&lt;0.1.</p>
    </div>
  );
}

// ---------------------------------------------------------------- exports

export function Latex({ rows, spec }: Pick<ViewProps, "rows" | "spec">) {
  const [copied, setCopied] = useState<number | null>(null);
  const items = rows.filter((r) => typeof r.latex === "string");
  if (!items.length) return <Empty />;
  return (
    <div style={{ display: "grid", gap: 10 }}>
      {items.map((r, i) => {
        const tex = String(r.latex);
        const name = String(r.table ?? spec?.key ?? `table_${i + 1}`);
        return (
          <div key={i} style={{ borderRadius: 10, overflow: "hidden", boxShadow: "inset 0 0 0 1px var(--line)", background: "var(--bg)" }}>
            <div style={{ display: "flex", alignItems: "center", gap: 6, padding: "6px 6px 6px 12px", borderBottom: "1px solid var(--line)" }}>
              <span className="num" style={{ color: "var(--text-2)" }}>{name}.tex</span>
              <button className="btn sm ghost" style={{ marginLeft: "auto" }} onClick={() => { void navigator.clipboard.writeText(tex); setCopied(i); setTimeout(() => setCopied(null), 1400); }}>
                {copied === i ? <Check size={12} /> : <Copy size={12} />}{copied === i ? "Copied" : "Copy"}
              </button>
              <button className="btn sm ghost" onClick={() => downloadText(tex, `${name}.tex`, "application/x-tex")}><Download size={12} />Download</button>
            </div>
            <pre className="num" style={{ margin: 0, padding: 14, maxHeight: 300, overflow: "auto", fontSize: 11.5, lineHeight: 1.65, color: "var(--text-2)" }}>{tex}</pre>
          </div>
        );
      })}
    </div>
  );
}

export function CsvExport({ rows }: Pick<ViewProps, "rows">) {
  if (!rows.length) return <Empty />;
  return (
    <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
      {rows.map((r, i) => {
        const name = String(r.name ?? r.table ?? `table_${i + 1}`);
        return (
          <button key={i} className="btn" onClick={() => (typeof r.csv === "string" ? downloadText(r.csv, `${name}.csv`, "text/csv") : downloadCsv(rows, name))}>
            <FileDown size={14} />{label(name)}<span className="num" style={{ color: "var(--text-3)" }}>.csv</span>
          </button>
        );
      })}
    </div>
  );
}

export function PdfExport({ rows, result }: Pick<ViewProps, "rows" | "result">) {
  const row = rows[0];
  const b64 = typeof result.meta.pdf_base64 === "string" ? result.meta.pdf_base64 : null;
  if (!b64) return <Empty text="The PDF is not available for this run." />;
  const name = String(row?.filename ?? "research_table.pdf");
  return (
    <button className="btn" onClick={() => downloadBase64(b64, name, "application/pdf")}>
      <FileDown size={14} />{name}{isNum(row?.bytes) ? <span className="num" style={{ color: "var(--text-3)" }}>{Math.round((row.bytes as number) / 1024)} KB</span> : null}
    </button>
  );
}

export function Prose({ rows }: Pick<ViewProps, "rows">) {
  const row = rows[0];
  if (!row) return <Empty />;
  const text = ["summary", "headline", "message", "verdict", "statement", "assessment", "explanation"].map((k) => row[k]).find((v): v is string => typeof v === "string");
  const rest = Object.fromEntries(Object.entries(row).filter(([, v]) => v !== text));
  return (
    <div style={{ display: "grid", gap: 14 }}>
      {text ? <p style={{ fontSize: 14, lineHeight: 1.6, color: "var(--text)", maxWidth: "70ch" }}>{text}</p> : null}
      {Object.keys(rest).length ? <Facts rows={[rest]} /> : null}
    </div>
  );
}
