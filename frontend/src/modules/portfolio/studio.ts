import { STUDIO_BASE } from "@/modules/studio/base";
import { useStudies } from "@/modules/research/store";
import { call, EMPTY, type Saved } from "./api";

type Named = { id: string; name: string };
const saved = () => fetch(`${STUDIO_BASE}/strategies`).then((r) => (r.ok ? r.json() : { strategies: [] })).then((d: { strategies: Named[] }) => d.strategies);

/** Strategies become a portfolio in equal parts. Gives back where it opens. */
export async function combineStrategies(ids: string[]): Promise<string> {
  const names = new Map((await saved()).map((s) => [s.id, s.name])), part = 1 / ids.length, title = ids.map((id) => names.get(id) ?? id).join(", ");
  const p = await call<Saved>("POST", "/portfolios", { ...EMPTY, name: title.length > 80 ? `${title.slice(0, 77)}…` : title, holdings: ids.map((id) => ({ ref: `s:${id}`, weight: part, target: part, group: "", account: "" })) });
  return `/portfolio/construct?p=${p.id}`;
}

/** Opens Studio's Validate on the heaviest strategy with the others held beside it, at these weights. */
export async function validateSet(parts: { id: string; weight: number }[]): Promise<string> {
  const list = [...parts].sort((a, b) => b.weight - a.weight), on = new Set(list.map((p) => p.id)), rest = (await saved()).filter((s) => !on.has(s.id)).map((s) => s.id);
  try {
    localStorage.setItem("studio:strategy", list[0].id);
    localStorage.setItem("studio:try:set", JSON.stringify({ off: rest, method: "fixed", weights: Object.fromEntries(list.map((p) => [p.id, p.weight])) }));
  } catch { /* storage blocked: Validate opens with its own choice */ }
  const { forms, setForm } = useStudies.getState();
  if (forms.st03) setForm("st03", (cur) => ({ ...cur, strategy_id: list[0].id }), {});  // one not opened yet starts from the note above
  return "/studio/validate?tab=compare";
}
