"use client";

import { ResearchApp } from "@/modules/research/ResearchApp";
import "@/modules/studio/studio.css";
import { Editor } from "./edit/Editor";
import { DropAnywhere, Import } from "./edit/Import";
import { MakeLine } from "./edit/MakeLine";
import { Measures } from "./edit/Measures";
import { useSlices } from "./card";
import { Follow } from "./Picker";
import { PORTFOLIO_LAB } from "./portfolioLab";
import { purse } from "./views/parts";
import "./portfolio.css";

export function PortfolioApp() {
  const hide = useSlices((s) => s.hide);
  purse.hidden = hide;
  return <><Follow /><ResearchApp key={hide ? "shares" : "money"} config={PORTFOLIO_LAB} /><Editor /><Import /><Measures /><MakeLine /><DropAnywhere /></>;
}
