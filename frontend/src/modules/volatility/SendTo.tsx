"use client";

import { useRouter } from "next/navigation";
import { createElement, useState } from "react";
import toast from "react-hot-toast";
import { ListFilter, PieChart, Share2, SquareTerminal } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { ask, payloadOf } from "./api";

type Sent = { href: string; said: string; strategy?: string };
const TO = {
  voscreen: [["screener", "loud", "Loud for themselves, to the Screener", ListFilter], ["screener", "quiet", "Quiet for themselves, to the Screener", ListFilter], ["screener", "all", "All that pass my limits, to the Screener", ListFilter]],
  vosize: [["studio", "loud", "The rule, to Studio", SquareTerminal], ["portfolio", "loud", "What it made, to Portfolio", PieChart]],
} as const;

/** Hands the names of Screen or the rule of Size to another lab and opens it there. */
export function SendTo({ run, page }: { run: FeatureRun; page: string }) {
  const router = useRouter(), [at, setAt] = useState<MenuAt | null>(null), [busy, setBusy] = useState(false), list = TO[page as keyof typeof TO];
  if (!list) return null;
  const go = async ([to, pick, said]: (typeof TO)[keyof typeof TO][number]) => {
    setBusy(true);
    try {
      const got = await ask<Sent>("POST", "/send", { to, pick, name: `${said.split(",")[0]}, ${new Date().toISOString().slice(0, 10)}`, payload: payloadOf(run.form) });
      if (got.strategy) try { localStorage.setItem("studio:strategy", got.strategy); } catch { /* storage blocked: Studio opens on its last one */ }
      toast.success(got.said); router.push(got.href);
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  return <><button type="button" className="btn sm ghost" aria-haspopup="menu" disabled={busy} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); }}><Share2 size={13} />{busy ? "Sending…" : "Send"}</button>
    <PopMenu at={at} onClose={() => setAt(null)} width={290}>{list.map((x) => <MenuItem key={x[2]} icon={createElement(x[3], { size: 14 })} onClick={() => void go(x)}>{x[2]}</MenuItem>)}</PopMenu></>;
}
