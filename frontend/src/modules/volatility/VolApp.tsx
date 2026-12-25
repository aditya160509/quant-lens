"use client";

import { ResearchApp } from "@/modules/research/ResearchApp";
import "@/modules/studio/studio.css";
import "@/modules/studio/chart/chart.css";
import "@/modules/portfolio/portfolio.css";
import "@/modules/factors/factors.css";
import { Common } from "./Common";
import { Palette } from "./Palette";
import { VOL_LAB } from "./volLab";
import "./volatility.css";

export const VolApp = () => <><ResearchApp config={VOL_LAB} /><Common /><Palette /></>;
