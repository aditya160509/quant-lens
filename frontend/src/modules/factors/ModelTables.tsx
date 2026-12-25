"use client";

import { useState } from "react";
import toast from "react-hot-toast";
import { Download } from "@/kit/icons";
import type { FeatureRun } from "@/modules/research/ResearchApp";
import { MenuItem, PopMenu, type MenuAt } from "@/workspace/ui";
import { saveFile } from "./api";

const TABLES = [["exposures", "Exposures of every name"], ["covariance", "Covariance of the factors"], ["own", "Each name's own risk"], ["returns", "Daily returns of the factors"]] as const;

/** The risk model's tables as files. */
export function ModelTables({ run }: { run: FeatureRun }) {
  const [at, setAt] = useState<MenuAt | null>(null);
  return <><button type="button" className="btn sm ghost" aria-haspopup="menu" onClick={(e) => { const r = e.currentTarget.getBoundingClientRect(); setAt({ x: r.left, y: r.bottom + 4 }); }}><Download size={13} />Tables</button>
    <PopMenu at={at} onClose={() => setAt(null)} width={240}>{TABLES.map(([k, text]) => <MenuItem key={k} onClick={() => void saveFile(`/model/${k}`, { payload: run.form }, `${k}.csv`).catch((e: Error) => toast.error(e.message))}>{text}</MenuItem>)}</PopMenu></>;
}
