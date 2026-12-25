/** The answer to a sum typed as words: + - * / ^, brackets, k and m after a number, "12% of 5000" and "5000 + 3%". Null when it is no sum. */
export function sum(text: string): number | null {
  const s = text.toLowerCase().replace(/^=/, "").replace(/[$€£₹]/g, "").replace(/(\d),(?=\d{2,3}(\D|$))/g, "$1").replace(/\bof\b/g, "*").replace(/[x×](?=\s*[\d(.])/g, "*").replace(/÷/g, "/");
  const parts = s.match(/\d+\.?\d*|\.\d+|[-+*/^()%]|[km]\b|\S/g) ?? [];
  if (parts.length < 2 || !parts.some((p) => /^[-+*/^%]$/.test(p)) || !parts.some((p) => /\d/.test(p))) return null;
  let at = 0;
  const bad = (): never => { throw new Error("no sum"); }, eat = (p: string) => parts[at] === p && ++at > 0;
  /** A value, and whether it was written as a percentage. */
  type V = [number, boolean];
  const atom = (): V => {
    let v = 0;
    if (eat("(")) { v = add()[0]; if (!eat(")")) bad(); } else if (/^[\d.]/.test(parts[at] ?? "")) { v = Number(parts[at++]); if (eat("k")) v *= 1e3; else if (eat("m")) v *= 1e6; } else bad();
    return eat("%") ? [v / 100, true] : [v, false];
  };
  const power = (): V => { const a = atom(); return eat("^") ? [a[0] ** sign()[0], false] : a; };
  const sign = (): V => { if (eat("-")) { const [v, p] = sign(); return [-v, p]; } return eat("+") ? sign() : power(); };
  const times = (): V => { let a = sign(); for (;;) { if (eat("*")) a = [a[0] * sign()[0], false]; else if (eat("/")) a = [a[0] / sign()[0], false]; else return a; } };
  // a percentage added to a plain number is a percentage of it, as on a desk calculator
  function add(): V { let a = times(); for (;;) { const up = eat("+"); if (!up && !eat("-")) return a; const b = times(), step = b[1] && !a[1] ? a[0] * b[0] : b[0]; a = [up ? a[0] + step : a[0] - step, a[1] && b[1]]; } }
  try { const [v] = add(); return at === parts.length && Number.isFinite(v) ? Number(v.toPrecision(12)) : null; } catch { return null; }
}
