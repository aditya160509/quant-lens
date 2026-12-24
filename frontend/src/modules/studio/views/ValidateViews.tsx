"use client";

import type { ViewProps } from "@/modules/research/outputs/types";

type Tile = { test: string; name: string; status: "pass" | "fail" | "skipped"; value: number | null; threshold: string; finding: string; reason: string; weight: number };
const TONE = { pass: "var(--up)", fail: "var(--down)", skipped: "var(--text-4)" };

export function Tiles({ result }: ViewProps) {
  const tiles = (result.meta as unknown as { tiles?: Tile[] }).tiles ?? [];
  return (
    <div className="vt">
      {tiles.map((t) => (
        <div key={t.test} className="vt-tile" style={{ ["--tone" as string]: TONE[t.status] }}>
          <b>{t.name}</b>
          <span className="vt-status">{t.status}</span>
          <p>{t.status === "skipped" ? t.reason : t.finding}</p>
          {t.threshold ? <i>{t.threshold}</i> : null}
        </div>
      ))}
    </div>
  );
}
