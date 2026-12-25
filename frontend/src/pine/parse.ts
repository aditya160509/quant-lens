/** Reads a script in Pine's syntax (versions 5 and 6) into a tree. Written from the language's public manual. */

export type Tok = { k: "num" | "str" | "color" | "id" | "op" | "in" | "out" | "nl" | "eof"; v: string; line: number; col: number; end: number };
export class PineError extends Error {
  readonly line: number; readonly col: number; readonly end: number;
  constructor(message: string, line: number, col = 1, end = col + 1) { super(message); this.name = "PineError"; this.line = line; this.col = col; this.end = end; }
}

export type Arg = { name: string | null; value: Node };
export type Case = { test: Node | null; body: Node[] };
export type Param = { name: string; type: string | null; def: Node | null };
export type Field = { name: string; type: string; def: Node | null; line: number };
type At = { line: number; col: number; end: number };
export type Node = At & (
  | { t: "num"; v: number; int: boolean } | { t: "str"; v: string } | { t: "color"; v: string } | { t: "bool"; v: boolean } | { t: "na" }
  | { t: "id"; name: string } | { t: "dot"; obj: Node; name: string } | { t: "past"; obj: Node; n: Node }
  | { t: "call"; fn: Node; args: Arg[]; types: string[] } | { t: "tuple"; items: Node[] }
  | { t: "un"; op: string; a: Node } | { t: "bin"; op: string; a: Node; b: Node } | { t: "cond"; c: Node; a: Node; b: Node }
  | { t: "decl"; names: string[]; tuple: boolean; keep: "" | "var" | "varip"; type: string | null; value: Node }
  | { t: "set"; target: Node; op: string; value: Node }
  | { t: "if"; c: Node; a: Node[]; b: Node[] | null } | { t: "switch"; on: Node | null; cases: Case[] }
  | { t: "for"; name: string; from: Node; to: Node; by: Node | null; body: Node[] } | { t: "each"; index: string | null; name: string; of: Node; body: Node[] }
  | { t: "while"; c: Node; body: Node[] } | { t: "break" } | { t: "continue" }
  | { t: "func"; name: string; params: Param[]; body: Node[]; method: boolean; shared: boolean }
  | { t: "type"; name: string; fields: Field[]; shared: boolean } | { t: "enum"; name: string; fields: { name: string; title: string | null }[]; shared: boolean }
  | { t: "import"; path: string; as: string }
);
export type Script = { version: number; body: Node[] };

const OPS = ["=>", ":=", "+=", "-=", "*=", "/=", "%=", "==", "!=", "<=", ">=", "+", "-", "*", "/", "%", "<", ">", "=", "?", ":", "(", ")", "[", "]", ",", "."];
const JOINS = new Set(["+", "-", "*", "/", "%", "<", ">", "==", "!=", "<=", ">=", "?", ":", ",", "=", ":=", "+=", "-=", "*=", "/=", "%=", "and", "or", "not", "(", "[", "."]);
const LEADS = new Set(["+", "*", "/", "%", "<", ">", "==", "!=", "<=", ">=", "?", ":", "and", "or", ".", ")", "]", ","]);
const BLOCKS = new Set(["if", "for", "while", "switch", "else"]);
export const QUALIFIERS = new Set(["const", "input", "simple", "series"]);
export const TYPES = new Set(["int", "float", "bool", "string", "color", "line", "label", "box", "table", "linefill", "polyline", "array", "matrix", "map", "chart.point", "footprint", "volume_row"]);
const WORDS = new Set(["if", "else", "for", "while", "switch", "var", "varip", "and", "or", "not", "true", "false", "na", "import", "export", "break", "continue"]);

/** One physical line in words, with whether a bracket is still open at its end. */
function scan(text: string, line: number, out: Tok[], open: number): number {
  let i = 0;
  const put = (k: Tok["k"], v: string, from: number) => out.push({ k, v, line, col: from + 1, end: i + 1 });
  while (i < text.length) {
    const c = text[i]!, from = i;
    if (c === " " || c === "\t" || c === "\r" || c === "\u00a0") { i++; continue; }
    if (c === "/" && text[i + 1] === "/") break;
    if (c === '"' || c === "'") {
      let s = ""; i++;
      while (i < text.length && text[i] !== c) {
        if (text[i] === "\\" && i + 1 < text.length) { const n = text[i + 1]!; s += n === "n" ? "\n" : n === "t" ? "\t" : n; i += 2; } else s += text[i++];
      }
      if (i >= text.length) throw new PineError("This text is not closed", line, from + 1, text.length + 1);
      i++; put("str", s, from); continue;
    }
    if (c === "#") {
      const m = /^#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?/.exec(text.slice(i));
      if (!m) throw new PineError("A colour is # and 6 or 8 digits", line, from + 1);
      i += m[0].length; put("color", m[0].toLowerCase(), from); continue;
    }
    const num = /^(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?/.exec(text.slice(i));
    if (num) { i += num[0].length; put("num", num[0], from); continue; }
    const id = /^[A-Za-z_][A-Za-z0-9_]*/.exec(text.slice(i));
    if (id) { i += id[0].length; put(["and", "or", "not"].includes(id[0]) ? "op" : "id", id[0], from); continue; }
    const op = OPS.find((o) => text.startsWith(o, i));
    if (!op) throw new PineError(`This sign has no meaning here: ${c}`, line, from + 1);
    i += op.length; put("op", op, from);
    if (op === "(" || op === "[") open++; else if (op === ")" || op === "]") open = Math.max(0, open - 1);
  }
  return open;
}

type Line = { indent: number; toks: Tok[] };
/** Whether the line below, set further in, is a block of its own and not the rest of this line. */
function opens({ toks }: Line): boolean {
  const last = toks.at(-1)!, first = toks[0]!;
  if (last.k === "op" && last.v === "=>") return true;
  if (last.k === "op" && JOINS.has(last.v)) return false;
  if (first.k === "id" && (BLOCKS.has(first.v) || ((first.v === "type" || first.v === "enum") && toks[1]?.k === "id") || (first.v === "export" && (toks[1]?.v === "type" || toks[1]?.v === "enum")))) return !(first.v === "else" && toks.length > 1 && toks[1]!.v !== "if");
  let depth = 0;
  for (let i = 0; i < toks.length - 1; i++) {
    const t = toks[i]!; if (t.k !== "op") continue;
    if (t.v === "(" || t.v === "[") depth++; else if (t.v === ")" || t.v === "]") depth--;
    else if (!depth && (t.v === "=" || t.v === ":=" || t.v === "=>") && toks[i + 1]!.k === "id" && BLOCKS.has(toks[i + 1]!.v)) return true;
  }
  return false;
}

/** The whole text in words, lines that belong together joined, and steps in and out marked. */
export function lex(source: string): { toks: Tok[]; version: number } {
  const lines: Line[] = []; let version = 0, open = 0;
  source.split("\n").forEach((text, n) => {
    const v = /^\s*\/\/\s*@version\s*=\s*(\d+)/.exec(text); if (v) version = Number(v[1]);
    const toks: Tok[] = [], was = open; open = scan(text, n + 1, toks, open);
    if (!toks.length) return;
    let indent = 0; for (const c of text) { if (c === " " || c === "\u00a0") indent++; else if (c === "\t") indent += 4 - (indent % 4); else break; }
    const prev = lines.at(-1), first = toks[0]!, last = prev?.toks.at(-1);
    const more = prev && (was > 0 || (last!.k === "op" && last!.v !== "=>" && JOINS.has(last!.v)) || (indent > prev.indent && ((first.k === "op" && LEADS.has(first.v)) || !opens(prev))));
    if (more) prev.toks.push(...toks); else lines.push({ indent, toks });
  });
  if (open) throw new PineError("A bracket is not closed", lines.at(-1)!.toks.at(-1)!.line);
  const toks: Tok[] = [], stack = [lines[0]?.indent ?? 0];
  for (const l of lines) {
    const at = l.toks[0]!, mark = (k: Tok["k"]) => toks.push({ k, v: "", line: at.line, col: 1, end: at.col });
    if (l.indent > stack.at(-1)!) { stack.push(l.indent); mark("in"); }
    while (l.indent < stack.at(-1)!) { stack.pop(); mark("out"); if (l.indent > stack.at(-1)!) throw new PineError("This line is set in by an amount that fits no block above it", at.line, 1, at.col); }
    toks.push(...l.toks); mark("nl");
  }
  const end = toks.at(-1)?.line ?? 1;
  while (stack.length > 1) { stack.pop(); toks.push({ k: "out", v: "", line: end, col: 1, end: 1 }); }
  toks.push({ k: "eof", v: "", line: end, col: 1, end: 1 });
  return { toks, version: version || 6 };
}

const POWER: Record<string, number> = { or: 1, and: 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6 };

export function parse(source: string): Script {
  const { toks, version } = lex(source); let p = 0;
  const peek = (n = 0) => toks[Math.min(p + n, toks.length - 1)]!, next = () => toks[p++]!;
  const is = (v: string, n = 0) => { const t = peek(n); return (t.k === "op" || t.k === "id") && t.v === v; };
  const told = (t: Tok) => (t.k === "nl" || t.k === "eof" ? "the end of the line" : t.k === "in" || t.k === "out" ? "a change of indentation" : `"${t.v}"`);
  const fail = (m: string, t = peek()): never => { throw new PineError(m, t.line, t.col, t.end); };
  const need = (v: string) => (is(v) ? next() : fail(`Expected "${v}" and found ${told(peek())}`));
  const word = (what = "a name") => { const t = peek(); if (t.k !== "id" || WORDS.has(t.v)) fail(`Expected ${what} and found ${told(t)}`); return next().v; };
  const at = (t: Tok): At => ({ line: t.line, col: t.col, end: t.end });
  const over = (a: At): At => { const e = toks[Math.max(0, p - 1)]!; return { line: a.line, col: a.col, end: e.line === a.line ? e.end : a.end }; };

  /** A type, such as series float, array<float>, float[] or a name of the script's own; null and nothing taken when there is none. */
  function type(): string | null {
    const from = p;
    while (peek().k === "id" && QUALIFIERS.has(peek().v) && peek(1).k === "id") next();
    if (peek().k !== "id" || WORDS.has(peek().v)) { p = from; return null; }
    let name = next().v;
    while (is(".") && peek(1).k === "id") { next(); name += `.${next().v}`; }
    if (is("<")) {
      next(); const inner: string[] = [];
      do { const t = type(); if (!t) { p = from; return null; } inner.push(t); } while (is(",") && next());
      if (!is(">")) { p = from; return null; }
      next(); name += `<${inner.join(",")}>`;
    }
    if (is("[") && is("]", 1)) { next(); next(); name = `array<${name}>`; }
    return name;
  }
  /** The type in front of a declared name, taken only when a name and then one of `after` follow it. */
  function typed(after: string[]): string | null {
    const from = p, t = type();
    if (t && peek().k === "id" && !WORDS.has(peek().v) && after.some((a) => is(a, 1))) return t;
    p = from; return null;
  }

  function block(): Node[] {
    if (peek().k !== "nl") return line();
    next();
    if (peek().k !== "in") fail("Expected a block set further in below this line", toks[p - 1]);
    next(); const out: Node[] = [];
    while (peek().k !== "out" && peek().k !== "eof") out.push(...line());
    if (peek().k === "out") next();
    return out;
  }
  function line(): Node[] {
    const out = [statement()];
    while (is(",")) { next(); out.push(statement()); }
    if (peek().k === "nl") next(); else if (peek().k !== "eof" && peek().k !== "out" && toks[p - 1]?.k !== "out" && toks[p - 1]?.k !== "nl") fail(`Unexpected ${told(peek())}`);
    return out;
  }

  function params(): Param[] {
    need("("); const out: Param[] = [];
    while (!is(")")) { const t = typed([",", ")", "="]), name = word("the name of an argument"); let def: Node | null = null; if (is("=")) { next(); def = expr(); } out.push({ name, type: t, def }); if (!is(")")) need(","); }
    next(); return out;
  }
  /** Whether a name here begins a function: a bracket closed again and => after it. */
  function defines(from: number): boolean {
    if (peek(from).k !== "id" || !is("(", from + 1)) return false;
    let depth = 0;
    for (let i = from + 1; ; i++) { const t = peek(i); if (t.k === "nl" || t.k === "eof") return false; if (t.k === "op" && (t.v === "(" || t.v === "[")) depth++; else if (t.k === "op" && (t.v === ")" || t.v === "]") && !--depth) return is("=>", i + 1); }
  }

  function statement(): Node {
    const t = peek(), a = at(t); let shared = false;
    if (is("export")) { next(); shared = true; }
    if (is("import")) {
      next(); let path = ""; while (!is("as") && peek().k !== "nl" && peek().k !== "eof") path += next().v;
      let as = path.split("/").at(-2) ?? path; if (is("as")) { next(); as = word(); }
      return { t: "import", path, as, ...over(a) };
    }
    if (is("type") && peek(1).k === "id" && peek(2).k === "nl") {
      next(); const name = word(), fields: Field[] = []; next();
      if (peek().k !== "in") fail("A type needs its fields below it"); next();
      while (peek().k !== "out" && peek().k !== "eof") { const f = peek(); if (is("varip")) next(); const ty = type(); if (!ty) fail("Expected the type of a field"); const n = word("the name of a field"); let def: Node | null = null; if (is("=")) { next(); def = expr(); } fields.push({ name: n, type: ty!, def, line: f.line }); if (peek().k === "nl") next(); }
      if (peek().k === "out") next();
      return { t: "type", name, fields, shared, ...a };
    }
    if (is("enum") && peek(1).k === "id" && peek(2).k === "nl") {
      next(); const name = word(), fields: { name: string; title: string | null }[] = []; next();
      if (peek().k !== "in") fail("An enum needs its members below it"); next();
      while (peek().k !== "out" && peek().k !== "eof") { const n = word(); let title: string | null = null; if (is("=")) { next(); if (peek().k !== "str") fail("The title of a member is a text"); title = next().v; } fields.push({ name: n, title }); if (peek().k === "nl") next(); }
      if (peek().k === "out") next();
      return { t: "enum", name, fields, shared, ...a };
    }
    const method = is("method") && defines(1); if (method) next();
    if (defines(0)) { const name = next().v, ps = params(); need("=>"); return { t: "func", name, params: ps, method, shared, ...a, body: block() }; }
    if (shared) fail("Only functions, methods, types and enums can be exported");
    if (is("break")) { next(); return { t: "break", ...a }; }
    if (is("continue")) { next(); return { t: "continue", ...a }; }
    let keep: "" | "var" | "varip" = "";
    if ((is("var") || is("varip")) && peek(1).k === "id") keep = next().v as "var" | "varip";
    if (is("[")) {  // [a, b] = f() names several values at once
      let i = 1; while (peek(i).k === "id" && is(",", i + 1)) i += 2;
      if (peek(i).k === "id" && is("]", i + 1) && is("=", i + 2)) {
        next(); const names = [word()]; while (is(",")) { next(); names.push(word()); } next(); next();
        return { t: "decl", names, tuple: true, keep, type: null, value: value(), ...over(a) };
      }
    }
    const ty = typed(["="]);
    if (ty || keep || (peek().k === "id" && !WORDS.has(peek().v) && is("=", 1))) {
      const name = word("the name of a variable"); need("=");
      return { t: "decl", names: [name], tuple: false, keep, type: ty, value: value(), ...over(a) };
    }
    const e = value();
    const op = [":=", "+=", "-=", "*=", "/=", "%="].find((o) => is(o));
    if (op) { if (e.t !== "id" && e.t !== "dot") fail("Only a variable or a field can be given a new value", t); next(); return { t: "set", target: e, op, value: value(), ...over(a) }; }
    return e;
  }

  /** What can stand to the right of an equals sign: an expression, or an if, switch or loop that gives a value. */
  function value(): Node {
    const t = peek(), a = at(t);
    if (is("if")) {
      next(); const c = expr(), yes = block(); let no: Node[] | null = null;
      if (is("else")) { next(); no = is("if") ? [value()] : block(); }
      return { t: "if", c, a: yes, b: no, ...a };
    }
    if (is("switch")) {
      next(); const on = peek().k === "nl" ? null : expr(), cases: Case[] = [];
      if (peek().k === "nl") next(); if (peek().k !== "in") fail("A switch needs its cases below it"); next();
      while (peek().k !== "out" && peek().k !== "eof") { const test = is("=>") ? null : expr(); need("=>"); cases.push({ test, body: block() }); }
      if (peek().k === "out") next();
      return { t: "switch", on, cases, ...a };
    }
    if (is("while")) { next(); const c = expr(); return { t: "while", c, body: block(), ...a }; }
    if (is("for")) {
      next();
      if (is("[")) { next(); const index = word(); need(","); const name = word(); need("]"); need("in"); const of = expr(); return { t: "each", index, name, of, body: block(), ...a }; }
      typed(["=", "in"]); const name = word();
      if (is("in")) { next(); const of = expr(); return { t: "each", index: null, name, of, body: block(), ...a }; }
      need("="); const from = expr(); need("to"); const to = expr(); let by: Node | null = null; if (is("by")) { next(); by = expr(); }
      return { t: "for", name, from, to, by, body: block(), ...a };
    }
    return expr();
  }

  function expr(): Node {
    const a = at(peek()), c = binary(0);
    if (!is("?")) return c;
    next(); const yes = expr(); need(":"); const no = expr();
    return { t: "cond", c, a: yes, b: no, ...over(a) };
  }
  function binary(min: number): Node {
    const a = at(peek()); let left = unary();
    for (;;) { const t = peek(), power = t.k === "op" ? POWER[t.v] : undefined; if (!power || power <= min) return left; next(); const right = binary(power); left = { t: "bin", op: t.v, a: left, b: right, ...over(a) }; }
  }
  function unary(): Node {
    const t = peek(), a = at(t);
    if (t.k === "op" && (t.v === "-" || t.v === "+" || t.v === "not")) { next(); const v = t.v === "not" ? binary(2) : unary(); return { t: "un", op: t.v, a: v, ...over(a) }; }
    return postfix(primary());
  }
  /** `new<float>` in array.new<float>(3): types in angle brackets with a call right after. */
  function generic(): string[] {
    if (!is("<")) return [];
    const from = p; next(); const out: string[] = [];
    do { const t = type(); if (!t) { p = from; return []; } out.push(t); } while (is(",") && next());
    if (!is(">") || !is("(", 1)) { p = from; return []; }
    next(); return out;
  }
  function postfix(e: Node): Node {
    for (;;) {
      const a: At = { line: e.line, col: e.col, end: e.end };
      if (is(".")) { next(); const t = peek(); if (t.k !== "id" && t.k !== "op") fail("Expected a name after the dot"); next(); e = { t: "dot", obj: e, name: t.v, ...over(a) }; continue; }
      const types = generic();
      if (is("(")) {
        next(); const args: Arg[] = [];
        while (!is(")")) { let name: string | null = null; if (peek().k === "id" && is("=", 1)) { name = next().v; next(); } args.push({ name, value: expr() }); if (!is(")")) need(","); }
        next(); e = { t: "call", fn: e, args, types, ...over(a) }; continue;
      }
      if (is("[")) { next(); const n = expr(); need("]"); e = { t: "past", obj: e, n, ...over(a) }; continue; }
      return e;
    }
  }
  function primary(): Node {
    const t = peek(), a = at(t);
    if (t.k === "num") { next(); return { t: "num", v: Number(t.v), int: /^\d+$/.test(t.v), ...a }; }
    if (t.k === "str") { next(); return { t: "str", v: t.v, ...a }; }
    if (t.k === "color") { next(); return { t: "color", v: t.v, ...a }; }
    if (is("(")) { next(); const e = expr(); need(")"); return e; }
    if (is("[")) { next(); const items: Node[] = []; while (!is("]")) { items.push(expr()); if (!is("]")) need(","); } next(); return { t: "tuple", items, ...over(a) }; }
    if (is("true") || is("false")) { next(); return { t: "bool", v: t.v === "true", ...a }; }
    if (is("na") && !is("(", 1)) { next(); return { t: "na", ...a }; }
    if (t.k === "id" && (!WORDS.has(t.v) || t.v === "na")) { next(); return { t: "id", name: t.v, ...a }; }
    return fail(`Expected a value and found ${told(t)}`);
  }

  const body: Node[] = [];
  while (peek().k !== "eof") { if (peek().k === "in") fail("This line is set in without a block above it"); body.push(...line()); }
  return { version, body };
}
