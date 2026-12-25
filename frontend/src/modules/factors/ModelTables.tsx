"use client";

import { useState } from "react";
import toast from "react-hot-toast";
import { Download, PieChart, Share2 } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { ask, saveFile } from "./api";

const TABLES = [["exposures", "Exposures of every name"], ["covariance", "Covariance of the factors"], ["own", "Each name's own risk"], ["returns", "Daily returns of the factors"]] as const;

/** The risk model's tables as files, and the model itself to Portfolio. */
export function ModelTables({ run }: { run: FeatureRun }) {
  const [at, setAt] = useState<MenuAt | null>(null);
  const send = () => ask<{ said: string }>("POST", "/send", { to: "risk", payload: run.form }).then((got) => toast.success(got.said)).catch((e: Error) => toast.error(e.message));
  return <><button type="button" className="btn sm ghost" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); }}><Share2 size={13} />Use the model</button>
    <PopMenu at={at} onClose={() => setAt(null)} width={240}><MenuItem icon={<PieChart size={14} />} onClick={() => void send()}>In Portfolio</MenuItem><hr />{TABLES.map(([k, text]) => <MenuItem key={k} icon={<Download size={14} />} onClick={() => void saveFile(`/model/${k}`, { payload: run.form }, `${k}.csv`).catch((e: Error) => toast.error(e.message))}>{text}</MenuItem>)}</PopMenu></>;
}
