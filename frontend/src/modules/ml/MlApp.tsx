"use client";

import { LabApp } from "@/modules/lab/LabApp";
import "./ml.css";
import { ML_LAB } from "./mlLab";

/** Machine learning runs on the shared lab workspace with its own catalog, API and views. */
export function MlApp() {
  return <LabApp config={ML_LAB} />;
}
