"use client";

import { LabApp } from "@/modules/lab/LabApp";
import { STUDIO_LAB } from "./studioLab";

export function StudioApp() {
  return <LabApp config={STUDIO_LAB} />;
}
