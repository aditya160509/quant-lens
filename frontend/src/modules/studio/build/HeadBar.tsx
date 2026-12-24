"use client";

import { useEffect, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";

/** Page controls in the workspace header, so Build has one bar, not two; phones keep them on the page. */
export function HeadBar({ children }: { children: ReactNode }) {
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useEffect(() => { if (!matchMedia("(max-width: 760px)").matches) setSlot(document.getElementById("ws-slot")); }, []);
  return slot ? createPortal(<div className="dv-bar in-head">{children}</div>, slot) : <div className="dv-bar">{children}</div>;
}
