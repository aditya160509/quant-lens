"use client";

import { ResearchApp } from "@/modules/research/ResearchApp";
import "@/modules/studio/studio.css";
import "@/modules/studio/chart/chart.css";
import "@/modules/portfolio/portfolio.css";
import { Common } from "./EveryPage";
import { FACTORS_LAB } from "./factorsLab";
import { Palette } from "./Palette";
import "./factors.css";

export const FactorsApp = () => <><ResearchApp config={FACTORS_LAB} /><Common /><Palette /></>;
