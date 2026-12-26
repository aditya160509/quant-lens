import type { InCode } from "@/modules/charts/desk";

/** `self.<var> = self.use(ta.Name, input=default, ...)` at the end of Strategy.init (made when missing), plus `from studio import ta`. Null without a Strategy class. */
export function insertUse(code: string, ind: Pick<InCode, "name" | "inputs">): string | null {
  const lines = code.split("\n");
  const cls = lines.findIndex((l) => /^class\s+Strategy\b.*:\s*$/.test(l));
  if (cls < 0) return null;
  const base = ind.name.replace(/([a-z])([A-Z])/g, "$1_$2").toLowerCase();
  let name = base;
  for (let i = 2; new RegExp(`self\\.${name}\\b`).test(code); i++) name = `${base}_${i}`;
  const args = Object.entries(ind.inputs).map(([k, v]) => `, ${k}=${v[0]}`).join("");
  const end = (from: number, indent: number) => { let last = from; for (let i = from + 1; i < lines.length; i++) { const l = lines[i]!; if (!l.trim()) continue; if (l.length - l.trimStart().length <= indent) break; last = i; } return last; };
  const body = lines.slice(cls + 1).find((l) => l.trim()), step = body ? body.length - body.trimStart().length : 4;
  const init = lines.findIndex((l, i) => i > cls && i <= end(cls, 0) && /^\s+def\s+init\s*\(\s*self\b/.test(l));
  const use = `self.${name} = self.use(ta.${ind.name}${args})`;
  if (init >= 0) {
    const pad = lines[init]!.length - lines[init]!.trimStart().length + step;
    lines.splice(end(init, pad - step) + 1, 0, `${" ".repeat(pad)}${use}`);
  } else lines.splice(cls + 1, 0, `${" ".repeat(step)}def init(self, ctx):`, `${" ".repeat(2 * step)}${use}`, "");
  const out = lines.join("\n");
  return /^\s*(from\s+studio\s+import\s+.*\bta\b|import\s+studio\.ta)/m.test(out) ? out : `from studio import ta\n${/^(import|from)\s/.test(out) ? "" : "\n"}${out}`;
}
