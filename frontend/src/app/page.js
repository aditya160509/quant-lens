import { GeistMono } from "geist/font/mono";
import { GeistSans } from "geist/font/sans";
import { Home } from "@/modules/home/Home";

export default function Page() {
  return <div className={`${GeistSans.variable} ${GeistMono.variable}`}><Home /></div>;
}
