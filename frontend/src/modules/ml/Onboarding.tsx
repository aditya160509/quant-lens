"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Check, X } from "@/kit/icons";
import { useRuns } from "@/modules/lab/api";

const KEY = "ml-onboarding-v1";
const STEPS = [
  { label: "Validate a strategy", href: "/ml/validate", feature: "mlvalidate" },
  { label: "Rank names with Alpha", href: "/ml/alpha", feature: "ml02" },
  { label: "Size for forecast risk", href: "/ml/volatility", feature: "ml03" },
];
type State = { dismissed: boolean };

function load(): State {
  try { const v = JSON.parse(localStorage.getItem(KEY) ?? ""); if (v && typeof v === "object") return { dismissed: Boolean(v.dismissed) }; } catch { /* unavailable */ }
  return { dismissed: false };
}

/** Dismissible 60-second first run; progress persists on this device. */
export function Onboarding() {
  const runs = useRuns((r) => r.runs);
  const [st, setSt] = useState<State | null>(null);
  useEffect(() => { const id = setTimeout(() => setSt(load()), 0); return () => clearTimeout(id); }, []);
  const save = (n: State) => { setSt(n); try { localStorage.setItem(KEY, JSON.stringify(n)); } catch { /* ignore */ } };
  const isDone = (i: number) => runs.some((r) => r.featureId === STEPS[i].feature && r.status === "completed");
  const completed = STEPS.filter((_, i) => isDone(i)).length;
  if (!st || st.dismissed || completed === STEPS.length) return null;
  return (
    <div className="card" style={{ padding: 14, position: "relative", height: "auto", marginTop: 14 }} role="region" aria-label="Quick start">
      <button aria-label="Dismiss quick start" onClick={() => save({ dismissed: true })} style={{ position: "absolute", top: 10, right: 10 }}><X size={14} /></button>
      <div style={{ fontWeight: 600, marginBottom: 2 }}>Your first ML study</div>
      <div style={{ fontSize: 12, color: "var(--text-3)", marginBottom: 8 }}>{completed} of {STEPS.length} done</div>
      <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gap: 6 }}>
        {STEPS.map((s, i) => (
          <li key={s.label} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
            <span style={{ width: 18, height: 18, borderRadius: 9, border: "1px solid var(--accent-line)", display: "grid", placeItems: "center", background: isDone(i) ? "var(--accent)" : "transparent" }}>
              {isDone(i) ? <Check size={11} /> : null}
            </span>
            <Link href={s.href} style={{ color: "var(--text)", textDecoration: isDone(i) ? "line-through" : "none" }}>{i + 1}. {s.label}</Link>
          </li>
        ))}
      </ol>
    </div>
  );
}
