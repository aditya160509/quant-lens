"use client";

import { CircleCheck, CircleDashed, CircleX } from "lucide-react";
import type { Compiled } from "../api";
import type { DevPreview } from "./devTypes";

export type Check = { ok: boolean | null; label: string; detail: string; go?: string };
/** What to look at before trusting a run: compile, look-ahead, signals, exits, inputs. `ok` is null while it is not known. */
export function checksFor(compiled: Compiled | null, prev: DevPreview | null, symbol: string, years: number): Check[] {
  const found = compiled?.findings ?? [], errors = found.filter((f) => f.severity === "error").length, ok = prev?.status === "ok", rp = prev?.repaint, n = prev?.trades?.length ?? 0;
  const exit = found.find((f) => f.role.startsWith("exit_")), inputs = found.filter((f) => f.role === "params"), broken = prev?.invariants?.count ?? 0;
  return [
    { ok: compiled ? errors === 0 : null, label: "Compiles", detail: errors ? `${errors} error${errors === 1 ? "" : "s"}` : compiled ? `${compiled.ms ?? 0} ms` : "Checking" },
    { ok: ok && rp ? rp.changed === 0 : null, label: "No look-ahead", detail: rp ? (rp.changed ? `Signals changed at ${rp.changed} of ${rp.cuts} cuts: ${rp.dates.join(", ")}` : `Same signals at ${rp.cuts} history cuts`) : "Needs a preview" },
    { ok: ok ? n > 0 : null, label: "Signals fire", detail: ok ? `${n} trade${n === 1 ? "" : "s"} on ${symbol}, ${years} years` : prev?.reason ?? "Needs a preview" },
    { ok: ok && n >= 5 ? true : null, label: "Enough trades here", detail: !ok ? "Needs a preview" : n >= 5 ? `${n} on one name` : `${n}: judge it on the full universe` },
    { ok: !exit, label: "Every entry has an exit", detail: exit?.message ?? "Stop, target or rule set", go: "exits" },
    { ok: !inputs.length, label: "Inputs used", detail: inputs.map((f) => f.token).join(", ") || (compiled?.complexity ? `All used, ${compiled.complexity.degrees_of_freedom} to tune` : "All used"), go: "params" },
    ...(broken ? [{ ok: false, label: "Invariants hold", detail: `Broken on ${broken} bar${broken === 1 ? "" : "s"}; Validate will fail` }] : []),
  ];
}

/** The checks beside the strategy read back in words. */
export function Checks({ checks, compiled }: { checks: Check[]; compiled: Compiled | null }) {
  const go = (id: string) => document.getElementById(`bd-${id}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  return (
    <div className="ck">
      <ul>{checks.map((c) => (
        <li key={c.label} data-ok={c.ok ?? undefined}>
          {c.ok === null ? <CircleDashed size={15} aria-label="Not known yet" /> : c.ok ? <CircleCheck size={15} aria-label="Passed" /> : <CircleX size={15} aria-label="Failed" />}
          <b>{c.label}</b>{c.go && c.ok === false ? <button type="button" className="bd-link" onClick={() => go(c.go!)}>{c.detail}</button> : <span>{c.detail}</span>}
        </li>))}</ul>
      {compiled?.description ? <p className="bd-desc">{compiled.description}</p> : null}
      {compiled?.next_sessions?.length ? <p className="dv-scope" title={compiled.next_sessions.join("\n")}>Next {compiled.next_sessions.slice(0, 3).map((d) => new Date(`${d}T12:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" })).join(", ")}</p> : null}
    </div>
  );
}
