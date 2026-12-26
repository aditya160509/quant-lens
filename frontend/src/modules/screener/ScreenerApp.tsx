"use client";

import { LabApp } from "@/modules/lab/LabApp";
import { SCREENER_LAB } from "./screenerLab";
import { UrlState } from "./UrlState";

export function ScreenerApp() {
  return (
    <>
      <UrlState />
      <LabApp config={SCREENER_LAB} />
    </>
  );
}
