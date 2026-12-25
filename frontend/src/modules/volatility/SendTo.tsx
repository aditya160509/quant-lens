"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import toast from "react-hot-toast";
import { Share2 } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { ask, payloadOf } from "./api";

const LISTS = [["loud", "Loud for themselves"], ["quiet", "Quiet for themselves"], ["all", "All that pass my limits"]] as const;

/** Keeps the names of the Screen page as a universe of the Screener and opens it there. */
export function SendTo({ run }: { run: FeatureRun }) {
  const router = useRouter(), [at, setAt] = useState<MenuAt | null>(null), [busy, setBusy] = useState(false);
  const go = async (pick: string, said: string) => {
    setBusy(true);
    try { const got = await ask<{ href: string; said: string }>("POST", "/send", { pick, name: `${said}, ${new Date().toISOString().slice(0, 10)}`, payload: payloadOf(run.form) }); toast.success(got.said); router.push(got.href); } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  return <><button type="button" className="btn sm ghost" aria-haspopup="menu" disabled={busy} onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); }}><Share2 size={13} />{busy ? "Sending…" : "To the Screener"}</button>
    <PopMenu at={at} onClose={() => setAt(null)} width={230}>{LISTS.map(([k, t]) => <MenuItem key={k} onClick={() => void go(k, t)}>{t}</MenuItem>)}</PopMenu></>;
}
