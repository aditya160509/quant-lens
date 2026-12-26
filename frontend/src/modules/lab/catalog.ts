import { Sigma } from "@/kit/icons";
import { lab, type Page } from "./lab";

export type { Page } from "./lab";

export const metaFor = (id: string, fallbackName = "") => lab().catalog[id] ?? { name: fallbackName, slug: `f${id}`, icon: Sigma, question: "" };

export const featureHref = (id: string) => (id === lab().homeFeature ? lab().root : `${lab().root}/${metaFor(id).slug}`);

export const idFromSlug = (slug: string | undefined): string | null => {
  if (!slug) return null;
  const hit = Object.entries(lab().catalog).find(([, m]) => m.slug === slug);
  if (hit) return hit[0];
  return /^f\d{2}$/.test(slug) ? slug.slice(1) : null;
};

export const pageOf = (featureId: string | null) => {
  if (!featureId) return null;
  const via = lab().merged?.[featureId] ?? "";
  return lab().pages.find((p) => p.features.includes(featureId) || p.features.includes(via)) ?? null;
};
export const pageHref = (p: Page) => (p.slug ? `${lab().root}/${p.slug}` : featureHref(p.features[0]));
export const specialPage = (slug: string | undefined) => lab().pages.find((p) => p.slug && p.slug === slug) ?? null;
