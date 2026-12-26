import type { ReactNode } from "react";
import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";

export const metadata = { title: "Research · ATLAS" };

/** The app's own letters on the pages a guide or a teacher opens. */
export default function SharedLayout({ children }: { children: ReactNode }) {
  return <div className={`${GeistSans.variable} ${GeistMono.variable}`} style={{ display: "contents" }}>{children}</div>;
}
