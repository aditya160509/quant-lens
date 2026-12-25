"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import toast from "react-hot-toast";
import { Download, FlaskConical, ListFilter, PieChart, Share2, SquareTerminal } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { useStudies } from "@/modules/research/store";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { ask, FACTORS_BASE } from "./api";

type Sent = { href: string; said: string; strategy?: string; upload?: string };
const TO = [["portfolio", "What it buys, to Portfolio", PieChart], ["screener", "What it buys, to the Screener", ListFilter], ["studio", "Its rule, to Studio", SquareTerminal], ["research", "Its scores, to Research", FlaskConical]] as const;

/** Hands the factor to another lab and opens it there. */
export function SendTo({ run, name }: { run: FeatureRun; name: string }) {
  const router = useRouter(), [at, setAt] = useState<MenuAt | null>(null), [busy, setBusy] = useState(false);
  const go = async (to: (typeof TO)[number][0]) => {
    setBusy(true);
    try {
      const got = await ask<Sent>("POST", "/send", { to, name, payload: run.form });
      if (got.strategy) try { localStorage.setItem("studio:strategy", got.strategy); } catch { /* storage blocked: Studio opens on its last one */ }
      if (got.upload) useStudies.getState().setForm("01", (f) => ({ ...f, signal_csv_path: got.upload, signal: "" }), {});
      toast.success(got.said); router.push(got.href);
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  const file = async () => {
    const r = await fetch(`${FACTORS_BASE}/scores`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ to: "portfolio", payload: run.form }) });
    if (!r.ok) return void toast.error(((await r.json().catch(() => ({}))) as { detail?: string }).detail ?? "The scores could not be made");
    const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob()); a.download = `${name || "scores"}.csv`; a.click(); URL.revokeObjectURL(a.href);
  };
  return <><button type="button" className="btn sm ghost" aria-haspopup="menu" disabled={busy} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); }}><Share2 size={13} />{busy ? "Sending…" : "Send"}</button>
    <PopMenu at={at} onClose={() => setAt(null)} width={250}>{TO.map(([k, text, Icon]) => <MenuItem key={k} icon={<Icon size={14} />} onClick={() => void go(k)}>{text}</MenuItem>)}<hr /><MenuItem icon={<Download size={14} />} onClick={() => void file()}>Scores as a file</MenuItem></PopMenu></>;
}
