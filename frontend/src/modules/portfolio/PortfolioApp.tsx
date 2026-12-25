"use client";

import { ResearchApp } from "@/modules/research/ResearchApp";
import "@/modules/studio/studio.css";
import { Editor } from "./edit/Editor";
import { DropAnywhere, Import } from "./edit/Import";
import { Measures } from "./edit/Measures";
import { Follow } from "./Picker";
import { PORTFOLIO_LAB } from "./portfolioLab";
import "./portfolio.css";

export function PortfolioApp() {
  return <><Follow /><ResearchApp config={PORTFOLIO_LAB} /><Editor /><Import /><Measures /><DropAnywhere /></>;
}
