import { readFile } from "node:fs/promises";
import { join } from "node:path";

/** The drawing libraries a custom results page may ask for, from our own install: a locked page has no network to fetch them from. */
const LIBS: Record<string, string> = { d3: "d3/dist/d3.min.js", plotly: "plotly.js-dist-min/plotly.min.js" };

export const dynamic = "force-static";
export const dynamicParams = false;
export const generateStaticParams = () => Object.keys(LIBS).map((name) => ({ name }));

export async function GET(_: Request, { params }: { params: Promise<{ name: string }> }) {
  const file = LIBS[(await params).name];
  if (!file) return new Response("Not found", { status: 404 });
  return new Response(await readFile(join(process.cwd(), "node_modules", file), "utf8"), { headers: { "content-type": "text/javascript; charset=utf-8", "cache-control": "public, max-age=86400" } });
}
