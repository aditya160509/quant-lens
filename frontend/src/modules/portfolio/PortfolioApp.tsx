"use client";

import { useEffect } from "react";
import { ResearchApp } from "@/modules/research/ResearchApp";
import "@/modules/studio/studio.css";
import { Editor } from "./edit/Editor";
import { DropAnywhere, Import } from "./edit/Import";
import { MakeLine } from "./edit/MakeLine";
import { Palette } from "./Palette";
import { Presets } from "./edit/Presets";
import { Measures } from "./edit/Measures";
import { useActive, useDo } from "./api";
import { useSlices } from "./card";
import { Follow } from "./Picker";
import { PORTFOLIO_LAB } from "./portfolioLab";
import { purse } from "./views/parts";
import "./portfolio.css";

export function PortfolioApp() {
  const hide = useSlices((s) => s.hide);
  purse.hidden = hide;
  return <><Keys /><Follow /><ResearchApp key={hide ? "shares" : "money"} config={PORTFOLIO_LAB} /><Editor /><Import /><Measures /><MakeLine /><Presets /><Palette /><DropAnywhere /></>;
}

/** Ctrl Z takes back the last change to the open portfolio and Ctrl Shift Z brings it back, unless the reader is typing. */
function Keys() {
  const act = useDo(), id = useActive((s) => s.id);
  useEffect(() => {
    const key = (e: KeyboardEvent) => { const el = e.target as HTMLElement; if (!(e.ctrlKey || e.metaKey) || e.key.toLowerCase() !== "z" || !id || location.pathname !== "/portfolio" || el.closest("input, textarea, select, [contenteditable]")) return; e.preventDefault(); void (e.shiftKey ? act.redo(id) : act.undo(id)); };
    window.addEventListener("keydown", key);
    return () => window.removeEventListener("keydown", key);
  }, [act, id]);
  return null;
}
