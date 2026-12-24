"use client";

import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import toast from "react-hot-toast";
import { create } from "zustand";
import { createJSONStorage, persist } from "zustand/middleware";
import { useRuns } from "@/modules/research/api";
import { studio } from "../../api";
import type { SweepRow } from "./Sweeps";
import { paramText } from "./shared";

const useWanted = create<{ on: boolean }>()(persist(() => ({ on: false }), { name: "studio-notify", storage: createJSONStorage(() => localStorage), version: 1 }));
const allowed = () => typeof Notification !== "undefined" && Notification.permission === "granted";
/** Whether a finished sweep may knock from outside the tab. The browser is only asked when this is switched on. */
export function useNotify() {
  const on = useWanted((s) => s.on) && allowed();
  return { on, toggle: () => {
    if (on) { useWanted.setState({ on: false }); return; }
    if (typeof Notification === "undefined") { toast.error("This browser has no notifications"); return; }
    void Notification.requestPermission().then((p) => { useWanted.setState({ on: p === "granted" }); if (p !== "granted") toast.error("The browser is set to block notifications from this page"); });
  } };
}

/** The answer of a finished sweep in one line. */
export const answerOf = (r: Pick<SweepRow, "setting" | "score" | "goal" | "unseen_sharpe">) => (r.setting ? `${paramText(r.setting)}: ${r.goal ?? "score"} ${r.score?.toFixed(2) ?? "–"}${r.unseen_sharpe === null ? "" : `, unseen Sharpe ${r.unseen_sharpe.toFixed(2)}`}` : "No setting stands out");

/** Says when a sweep started here has ended, wherever in Studio the reader is by then: outside the tab when it is hidden and that was asked for, on the page otherwise. */
export function SweepNotice() {
  const runs = useRuns((s) => s.runs), seen = useRef<Map<string, string> | null>(null), router = useRouter();
  useEffect(() => {
    const mine = runs.filter((r) => r.featureId === "st02"), before = seen.current;
    seen.current = new Map(mine.map((r) => [r.jobId, r.status]));
    if (!before) return;
    for (const r of mine) {
      if ((r.status !== "completed" && r.status !== "failed") || !["queued", "running"].includes(before.get(r.jobId) ?? "")) continue;
      const href = `/studio/optimise?run=${r.jobId}`, sid = r.payload?.strategy_id, reading = !document.hidden && location.pathname + location.search.replace(/&tab=.*/, "") === href;
      void (async () => {
        const row = r.status === "completed" && typeof sid === "string" ? (await studio<{ sweeps: SweepRow[] }>("GET", `/strategies/${sid}/sweeps`).catch(() => null))?.sweeps.find((x) => x.job_id === r.jobId) : undefined;
        const title = r.status === "failed" ? "The sweep failed" : "Sweep finished", body = row ? answerOf(row) : r.headline ?? "";
        if (document.hidden && useWanted.getState().on && allowed()) { const n = new Notification(title, { body, tag: r.jobId }); n.onclick = () => { window.focus(); router.push(href); n.close(); }; }
        else if (!reading) toast((t) => <button type="button" className="sw-toast" onClick={() => { toast.dismiss(t.id); router.push(href); }}><b>{title}</b>{body ? <span>{body}</span> : null}</button>, { duration: 8000, id: r.jobId });
      })();
    }
  }, [runs, router]);
  return null;
}
