import { lex, parse, PineError, QUALIFIERS, type Arg, type Node, type Param, type Script } from "./parse.ts";
import { ALIASES, BUILTINS, CONSTANTS, type Builtin, VARIABLES } from "./lib/index.ts";

/** Turns a script into a JavaScript function that is run once a bar.
 *
 *  Every function written in the script has its own memory at each place it is called from (a frame), as in Pine: `$f.h` holds the past of its values, `$f.s` what
 *  the built-in functions remember, `$f.v` its var variables and `$f.c` the frames of the functions it calls. */

export type Problem = { message: string; line: number; col: number; end: number; level: "error" | "warning" };
export type Program = { source: string; version: number; code: string; make: (rt: unknown, lib: Record<string, unknown>) => () => void; warnings: Problem[]; kind: "indicator" | "strategy" | "library"; usesView: boolean; lines: number[] };
export type Mode = { debug?: boolean; profile?: boolean };

type Var = { js: string; past: string | null; kind: "var" | "param" | "loop"; line: number; used: boolean; steady?: boolean };
type Func = { js: string; node: Extract<Node, { t: "func" }>; module: Module };
type Kind = { js: string; fields: string[] };
type Module = { funcs: Map<string, Func[]>; types: Map<string, Kind>; enums: Map<string, { js: string; members: Set<string> }>; libs: Map<string, Module> };
type Scope = { vars: Map<string, Var>; up: Scope | null; fn: boolean; loop: boolean; maybe: boolean };

const near = (name: string, among: Iterable<string>): string => {
  let best = "", score = 3;
  for (const w of among) { if (Math.abs(w.length - name.length) > 2) continue; const d = distance(name.toLowerCase(), w.toLowerCase()); if (d < score) { score = d; best = w; } }
  return best ? `. Did you mean ${best}?` : "";
};
function distance(a: string, b: string): number {
  let row = Array.from({ length: b.length + 1 }, (_, i) => i);
  for (let i = 1; i <= a.length; i++) { const next = [i]; for (let j = 1; j <= b.length; j++) next[j] = Math.min(next[j - 1]! + 1, row[j]! + 1, row[j - 1]! + (a[i - 1] === b[j - 1] ? 0 : 1)); row = next; }
  return row[b.length]!;
}
/** a.b.c as text, when that is all there is. */
export const path = (n: Node): string | null => (n.t === "id" ? n.name : n.t === "dot" ? ((p) => (p ? `${p}.${n.name}` : null))(path(n.obj)) : null);
const bad = (message: string, n: { line: number; col: number; end: number }): never => { throw new PineError(message, n.line, n.col, n.end); };
const CASTS = new Set(["int", "float", "bool", "string", "color", "line", "label", "box", "table", "linefill", "polyline"]);

export function compile(source: string, library: (path: string) => string | null = () => null, mode: Mode = {}): Program {
  const script = parse(source), warnings: Problem[] = [], old = script.version < 5; let ids = 0, kind: Program["kind"] = "indicator", usesView = false;
  const head: string[] = [], lines = new Set<number>(), builtins = new Map<string, string>();
  const warn = (message: string, n: { line: number; col: number; end: number }) => warnings.push({ message, line: n.line, col: n.col, end: n.end, level: "warning" });
  const imported = new Map<string, Module>();
  if (/^\s*$/.test(source)) throw new PineError("The script is empty", 1);

  /** The code of one script: the main one or a library. */
  function translate(tree: Script, main: boolean): { module: Module; body: string } {
    const version = tree.version, module: Module = { funcs: new Map(), types: new Map(), enums: new Map(), libs: new Map() };
    const looked = new Set<string>(); // names whose past is asked for: x[1]
    walk(tree.body, (n) => { if (n.t === "past" && n.obj.t === "id") looked.add(n.obj.name); });
    const root: Scope = { vars: new Map(), up: null, fn: false, loop: false, maybe: false };
    let frame = "$g", slots = { h: 0, s: 0, v: 0, c: 0 }; const roots = slots;

    const builtin = (name: string) => { let js = builtins.get(name); if (!js) { js = `b${builtins.size}`; builtins.set(name, js); } return js; };
    const find = (s: Scope | null, name: string): Var | null => { for (; s; s = s.up) { const v = s.vars.get(name); if (v) return v; } return null; };
    /** Names given a new value anywhere, which therefore can change from bar to bar. */
    const moved = new Set<string>(); walk(tree.body, (n) => { if (n.t === "set" && n.target.t === "id") moved.add(n.target.name); });
    /** A value that is the same on every bar: a setting, a fact about the symbol, or something worked out from those. A choice made by it is made once, so what it picks still runs on every bar. */
    const steady = (n: Node, s: Scope): boolean => {
      const same = (k: string) => CONSTANTS[k] !== undefined || /^(const|simple|input)\b/.test(VARIABLES[k]?.gives ?? "");
      switch (n.t) {
        case "num": case "str": case "color": case "bool": case "na": return true; case "id": return find(s, n.name)?.steady ?? same(n.name); case "dot": { const k = path(n); return !!k && (same(k) || module.enums.has(k.split(".")[0]!)); }
        case "un": return steady(n.a, s); case "bin": return steady(n.a, s) && steady(n.b, s); case "cond": return steady(n.c, s) && steady(n.a, s) && steady(n.b, s);
        case "call": { const k = path(n.fn) ?? ""; return /^input(\.|$)/.test(k) || (/^(math\.(?!random|sum)|str\.|timeframe\.in_seconds|int$|float$|bool$|string$)/.test(k) && n.args.every((a) => steady(a.value, s))); } default: return false;
      }
    };
    const inner = (up: Scope, more: Partial<Scope> = {}): Scope => ({ vars: new Map(), up, fn: up.fn, loop: up.loop, maybe: up.maybe, ...more });
    const known = (s: Scope | null): string[] => { const out: string[] = []; for (; s; s = s.up) out.push(...s.vars.keys()); return [...out, ...module.funcs.keys(), ...Object.keys(VARIABLES), ...Object.keys(BUILTINS)]; };
    const past = () => `$h(${frame},${slots.h++})`;

    function declare(s: Scope, name: string, n: Node, keep: string): Var {
      if (s.vars.has(name)) bad(`${name} is already there. Use := to give it a new value`, n);
      if (module.funcs.has(name) && !s.up) bad(`${name} is the name of a function here`, n);
      const id = ++ids, v: Var = { js: keep ? `${frame}.v[${slots.v++}]` : `${name}_${id}`, past: looked.has(name) ? past() : null, kind: "var", line: n.line, used: false };
      if (!keep && !s.up) head.push(`let ${v.js};`); // a value of the script itself is seen by its functions
      s.vars.set(name, v); return v;
    }

    // --- expressions ---
    function ex(n: Node, s: Scope): string {
      switch (n.t) {
        case "num": return n.int ? String(n.v) : Number.isInteger(n.v) ? `${n.v}` : String(n.v);
        case "str": case "color": return JSON.stringify(n.v);
        case "bool": return String(n.v);
        case "na": return "NaN";
        case "id": {
          const v = find(s, n.name); if (v) { v.used = true; return v.js; }
          if (CONSTANTS[n.name] !== undefined) return JSON.stringify(CONSTANTS[n.name]);
          if (VARIABLES[n.name]) return VARIABLES[n.name]!.js;
          if (old && ALIASES[n.name] && !BUILTINS[ALIASES[n.name]!]) return ex({ ...n, name: ALIASES[n.name]! }, s);
          if (module.funcs.has(n.name) || BUILTINS[n.name]) return bad(`${n.name} is a function and needs brackets`, n);
          return bad(`${n.name} is not known here${near(n.name, known(s))}`, n);
        }
        case "dot": return dot(n, s);
        case "past": return before(n, s);
        case "un": return n.op === "not" ? `(!${ex(n.a, s)})` : `(${n.op}${ex(n.a, s)})`;
        case "bin": return binary(n, s);
        case "cond": { const m = steady(n.c, s) ? {} : { maybe: true }; return `(${ex(n.c, s)}?${ex(n.a, inner(s, m))}:${ex(n.b, inner(s, m))})`; }
        case "tuple": return `[${n.items.map((i) => ex(i, s)).join(",")}]`;
        case "call": return call(n, s);
        case "if": case "switch": case "for": case "each": case "while": return bad("Give this a name first: it can only stand to the right of an equals sign", n);
        default: return bad("This is not a value", n);
      }
    }
    function binary(n: Extract<Node, { t: "bin" }>, s: Scope): string {
      const a = ex(n.a, s);
      if (n.op === "and" || n.op === "or") { const b = ex(n.b, version >= 6 && !steady(n.a, s) ? inner(s, { maybe: true }) : s); return version >= 6 ? `(!!${a}${n.op === "and" ? "&&" : "||"}!!${b})` : `$${n.op}(${a},${b})`; } // before version 6 both sides always ran
      const b = ex(n.b, s);
      if (n.op === "==") return `(${a}===${b})`;
      if (n.op === "!=") return `$ne(${a},${b})`;
      if (n.op === "/" && version < 6 && whole(n.a) && whole(n.b)) return `Math.trunc(${a}/${b})`;
      return `(${a}${n.op}${b})`;
    }
    const whole = (n: Node): boolean => n.t === "num" ? n.int : n.t === "un" ? whole(n.a) : n.t === "bin" && ["+", "-", "*", "/"].includes(n.op) ? whole(n.a) && whole(n.b) : false;

    function dot(n: Extract<Node, { t: "dot" }>, s: Scope): string {
      const p = path(n), first = p?.split(".")[0];
      if (p && !find(s, first!)) {
        if (CONSTANTS[p] !== undefined) return JSON.stringify(CONSTANTS[p]);
        if (VARIABLES[p]) { if (p.startsWith("chart.left") || p.startsWith("chart.right")) usesView = true; return VARIABLES[p]!.js; }
        const lib = module.libs.get(first!), parts = p.split("."), e = (lib ?? module).enums.get(lib ? parts[1]! : first!), member = parts.at(-1)!;
        if (e) return e.members.has(member) ? `${e.js}[${JSON.stringify(member)}]` : bad(`${p} is not one of its members${near(member, e.members)}`, n);
        if (BUILTINS[p]) return bad(`${p} is a function and needs brackets`, n);
        if (n.obj.t === "id" && !VARIABLES[first!] && [...Object.keys(BUILTINS), ...Object.keys(VARIABLES), ...Object.keys(CONSTANTS)].some((k) => k.startsWith(`${first}.`))) return bad(`${p} is not known${near(p, [...Object.keys(VARIABLES), ...Object.keys(CONSTANTS), ...Object.keys(BUILTINS)].filter((k) => k.startsWith(`${first}.`)))}`, n);
      }
      return `$o(${ex(n.obj, s)}).${field(n.name)}`;
    }
    const field = (name: string) => `f_${name}`;

    /** x[n]: the value n bars ago. Prices are read from their columns; what is worked out remembers itself. */
    function before(n: Extract<Node, { t: "past" }>, s: Scope): string {
      const by = ex(n.n, s), p = path(n.obj), v = p && n.obj.t === "id" ? find(s, p) : null;
      if (v?.past) { v.used = true; return `${v.past}.get(${by})`; }
      if (p && !find(s, p.split(".")[0]!) && VARIABLES[p]?.column) return `$.at(${VARIABLES[p]!.column},${by})`;
      if (n.obj.t === "num" || n.obj.t === "str") return bad("A fixed value has no past", n);
      return `${past()}.put(${ex(n.obj, s)}).get(${by})`;
    }

    // --- calls ---
    /** The arguments of a call in the order the function names them; what is left out is undefined. */
    function bind(names: string[], args: Arg[], s: Scope, n: Node, called: string, lazy = -1): string[] {
      const out: (string | undefined)[] = [], rest = names.at(-1) === "..."; let k = 0, named = false;
      for (const a of args) {
        let i = k;
        if (a.name !== null) { named = true; i = names.indexOf(a.name); if (i < 0) { if (a.name === "transp" || old) continue; bad(`${called} has no argument called ${a.name}${near(a.name, names)}`, a.value); } if (out[i] !== undefined) bad(`${a.name} is given twice`, a.value); }
        else { if (named) bad("Arguments without a name come first", a.value); if (i >= names.length && !rest) bad(`${called} takes ${names.length === 1 ? "one argument" : `at most ${names.length} arguments`}`, a.value); k++; }
        out[i] = i === lazy ? `()=>${ex(a.value, s)}` : ex(a.value, s);
      }
      while (out.length && out.at(-1) === undefined) out.pop();
      return Array.from(out, (x) => x ?? "void 0");
    }

    function call(n: Extract<Node, { t: "call" }>, s: Scope): string {
      const p = path(n.fn), first = p?.split(".")[0], local = first ? find(s, first) : null;
      if (p && !local) {
        // functions, types and libraries of the script
        const lib = p.includes(".") ? module.libs.get(first!) : undefined, home = lib ?? module, name = lib ? p.slice(first!.length + 1) : p;
        const own = home.funcs.get(name)?.filter((f) => !lib || f.node.shared); if (own?.length) return written(own, n, s, p);
        const made = /^(.+)\.(new|copy)$/.exec(name), type = made && home.types.get(made[1]!);
        if (type) return made![2] === "new" ? `${type.js}(${bind(type.fields, n.args, s, n, p).join(",")})` : `$copy(${ex(n.args[0]!.value, s)})`;
        const real = BUILTINS[p] ? p : old && ALIASES[p] && BUILTINS[ALIASES[p]!] ? ALIASES[p]! : null;
        if (real) return standard(real, BUILTINS[real]!, n, s);
        if (lib) return bad(`${first} shares no function called ${name}${near(name, lib.funcs.keys())}`, n.fn);
        if (n.fn.t === "id" || [...Object.keys(BUILTINS)].some((k) => k.startsWith(`${first}.`))) if (!VARIABLES[first!]) return bad(`There is no function called ${p}${near(p, known(s))}`, n.fn);
      }
      if (n.fn.t !== "dot") return bad("This cannot be called", n);
      // a method: value.name(...)
      const name = n.fn.name, obj = ex(n.fn.obj, s), mine = [...(module.funcs.get(name) ?? []), ...[...module.libs.values()].flatMap((l) => l.funcs.get(name)?.filter((f) => f.node.shared) ?? [])].filter((f) => f.node.method);
      const args = [{ name: null, value: { t: "raw", js: "$x" } as unknown as Node }, ...n.args];
      const rawEx = (list: Arg[], names: string[], called: string) => bind(names, list.slice(1), s, n, called);
      const options = mine.map((f) => ({ test: f.node.params[0]?.type ?? "", js: `${f.js}($c(${frame},${slots.c++}),$x${tail(rawEx(args, f.node.params.slice(1).map((q) => q.name), name))})`, n: f.node.params.length }));
      const kinds = Object.keys(BUILTINS).filter((k) => k.endsWith(`.${name}`) && METHODS.has(k.slice(0, -name.length - 1)));
      if (!options.length && !kinds.length) return bad(`There is no method called ${name}${near(name, [...module.funcs.keys(), ...Object.keys(BUILTINS).filter((k) => METHODS.has(k.split(".")[0]!)).map((k) => k.split(".")[1]!)])}`, n.fn);
      const branches = [...options.map((o) => `${typeTest(o.test)}?${o.js}`), ...kinds.flatMap((k) => { try { const b = BUILTINS[k]!; return [`$k($x)==="${k.slice(0, -name.length - 1)}"?${builtin(k)}(${b.raw ? `$,[$x,${n.args.filter((a) => !a.name).map((a) => ex(a.value, s)).join(",")}],{${n.args.filter((a) => a.name).map((a) => `${a.name}:${ex(a.value, s)}`).join(",")}}` : `${b.state ? `$s(${frame},${slots.s++}),` : ""}${b.rt ? "$," : ""}$x${tail(rawEx(args, b.names.slice(1), k))}`})`]; } catch (e) { if (kinds.length + options.length === 1) throw e; return []; } })];
      return `(($x)=>${branches.join(":")}:$none($x,${JSON.stringify(name)}))(${obj})`;
    }
    const tail = (a: string[]) => (a.length ? `,${a.join(",")}` : "");
    const plain = (t: string) => { let x = t.trim(); for (const q of QUALIFIERS) if (x.startsWith(`${q} `)) x = x.slice(q.length + 1); return x; };
    function typeTest(t: string): string {
      const x = plain(t).replace(/<.*$/, "");
      if (!x) return "true"; if (x === "int" || x === "float") return 'typeof $x==="number"'; if (x === "bool") return 'typeof $x==="boolean"'; if (x === "string" || x === "color") return `$k($x)==="${x}"`;
      const user = module.types.get(x) ?? [...module.libs.values()].map((l) => l.types.get(x.split(".").at(-1)!)).find(Boolean); return user ? `$x?.$t===${user.js}` : `$k($x)===${JSON.stringify(x)}`;
    }
    function written(list: Func[], n: Extract<Node, { t: "call" }>, s: Scope, called: string): string {
      const fits = (f: Func) => n.args.length <= f.node.params.length && f.node.params.filter((q) => !q.def).length <= n.args.length && n.args.every((a) => !a.name || f.node.params.some((q) => q.name === a.name));
      const f = list.find(fits) ?? list[0]!, need = f.node.params.filter((q) => !q.def);
      const args = bind(f.node.params.map((q) => q.name), n.args, s, n, called);
      need.forEach((q) => { const i = f.node.params.indexOf(q); if (args[i] === undefined || args[i] === "void 0") bad(`${called} needs ${q.name}`, n); });
      if (f.node.line === n.line && f.node.name === called) bad("A function cannot call itself in Pine", n);
      return `${f.js}($c(${frame},${slots.c++})${tail(args)})`;
    }

    function standard(name: string, b: Builtin, n: Extract<Node, { t: "call" }>, s: Scope): string {
      if (name === "indicator" || name === "strategy") { if (!main) return "0"; kind = name; }
      if (name === "library") { if (main) kind = "library"; return "0"; }
      if (b.top && (s.up || s.fn)) bad(`${name} can only be called from the outermost level of the script`, n);
      if (b.state && s.maybe && !b.pure) warn(`${name} should run on every bar. Work it out above and use the result here`, n);
      if (b.raw && !old) for (const q of n.args) if (q.name && !b.names.includes(q.name) && !OTHER.has(q.name)) bad(`${name} has no argument called ${q.name}${near(q.name, b.names)}`, q.value);
      if (b.raw) return `${builtin(name)}($,[${n.args.filter((a) => !a.name).map((a) => ex(a.value, s)).join(",")}],{${n.args.filter((a) => a.name).map((a) => `${a.name}:${ex(a.value, s)}`).join(",")}}${b.site ? `,${site(n)}` : ""})`;
      const lazy = b.lazy ?? -1, sets = [b.names, ...(b.also ?? [])], fits = (names: string[]) => names.at(-1) === "..." || (n.args.length <= names.length && n.args.every((a) => !a.name || names.includes(a.name)));
      const count = n.args.length, k = Math.max(0, sets.findIndex((q) => fits(q) && count >= (q === b.names ? b.least : q.length)));
      const args = bind(sets[k]!, old ? n.args.filter((a) => !a.name || sets[k]!.includes(a.name)) : n.args, s, n, name, lazy);
      if (count < (k ? sets[k]!.length : b.least)) bad(`${name} needs ${sets[k]![count] ?? "more arguments"}. It is written ${name}(${sets[0]!.join(", ")})`, n);
      const types = b.types && n.types.length ? [JSON.stringify(n.types)] : b.types ? ["null"] : [];
      return `${builtin(name)}(${[...(b.state ? [`$s(${frame},${slots.s++})`] : []), ...(b.rt ? ["$"] : []), ...(b.site ? [site(n)] : []), ...types, ...(k ? [...sets[0]!.filter((q) => !sets[k]!.includes(q) && sets[0]!.indexOf(q) < sets[0]!.indexOf(sets[k]![0]!)).map(() => "void 0"), ...args] : args)].join(",")})`;
    }
    /** Where a call stands, and the name of its first argument, which a source input needs. */
    const site = (n: Node) => { const a = n.t === "call" ? n.args.find((q) => q.name === null || q.name === "defval") : undefined; return JSON.stringify(`${n.line}:${n.col}|${(a && path(a.value)) ?? ""}`); };

    // --- statements ---
    /** Lines of code for a block. The value of its last line goes to `to` when there is one. */
    function block(body: Node[], s: Scope, to: string | null): string {
      return body.map((n, i) => statement(n, s, i === body.length - 1 ? to : null)).join("\n");
    }
    const mark = (n: Node, s: Scope): string => {
      lines.add(n.line);
      if (mode.debug && main) { const seen = new Map<string, string>(); for (let q: Scope | null = s; q; q = q.up) for (const [k, v] of q.vars) if (!seen.has(k)) seen.set(k, v.js); return `$.stop(${n.line},()=>({${[...seen].map(([k, js]) => `${JSON.stringify(k)}:${js}`).join(",")}}));`; }
      return mode.profile && main ? `$.lap(${n.line});` : `$.line=${n.line};`;
    };
    const keep = (v: Var) => (v.past ? `${v.past}.put(${v.js});` : "");

    function statement(n: Node, s: Scope, to: string | null): string {
      const m = mark(n, s), give = (js: string) => (to ? `${to}=${js};` : "");
      switch (n.t) {
        case "decl": return m + declaration(n, s, to);
        case "set": {
          if (n.target.t === "id") {
            const v = find(s, n.target.name); if (!v) return bad(`${n.target.name} is not known here. A new variable is made with =`, n.target);
            if (v.kind === "param") bad(`${n.target.name} is an argument and cannot be changed. Copy it to a variable first`, n.target);
            if (s.fn && root.vars.get(n.target.name) === v) bad("A function cannot change a variable of the script", n.target);
            const old_ = v.js, set = (js: string) => `${v.js}=${n.op === ":=" ? js : `(${old_}${n.op[0]}${js})`};${keep(v)}${give(v.js)}`;
            return m + into(n.value, s, set);
          }
          const t = n.target as Extract<Node, { t: "dot" }>, ref = `$o(${ex(t.obj, s)}).${field(t.name)}`;
          return m + into(n.value, s, (js) => `${ref}${n.op}${js};`.replace(":=", "=") + give(ref));
        }
        case "if": case "switch": case "for": case "each": case "while": return m + flow(n, s, to);
        case "break": return `${m}break;`; case "continue": return `${m}continue;`;
        case "func": case "type": case "enum": case "import": return s.up ? bad("This belongs at the outermost level of the script", n) : "";
        default: return `${m}${to ? `${to}=` : ""}${ex(n, s)};`;
      }
    }
    /** Hands the code of a value to `use`, after the lines an if, switch or loop needs first. */
    function into(v: Node, s: Scope, use: (js: string) => string): string {
      if (!["if", "switch", "for", "each", "while"].includes(v.t)) return use(ex(v, s));
      const r = `r${++ids}`; return `let ${r}=NaN;${flow(v, s, r)}${use(r)}`;
    }
    function declaration(n: Extract<Node, { t: "decl" }>, s: Scope, to: string | null): string {
      const empty = n.value.t === "na" && n.type && !/^(int|float)$/.test(plain(n.type)) ? "null" : null; // a missing thing that is no number
      if (n.tuple) {
        const r = `r${++ids}`; let code = into(n.value, s, (js) => `const ${r}=$t(${js},${n.names.length});`);
        n.names.forEach((name, i) => { const v = declare(s, name === "_" ? `_${ids + 1}` : name, n, n.keep); v.used = true; code += `${s.up && !n.keep ? "let " : ""}${v.js}=${r}[${i}];${keep(v)}`; });
        return code;
      }
      const name = n.names[0]!;
      if (n.keep) {
        const slot = slots.v, code = into(n.value, s, (js) => `\0=${empty ?? js};`), v = declare(s, name, n, n.keep); void slot;
        return `if(${v.js}===void 0){${code.replace("\0", v.js)}if(${v.js}===void 0)${v.js}=null;}${keep(v)}${to ? `${to}=${v.js};` : ""}`;
      }
      let code = into(n.value, s, (js) => `\0${empty ?? js};`); const v = declare(s, name, n, ""); v.steady = !moved.has(name) && steady(n.value, s);
      code = code.replace("\0", `${s.up ? "let " : ""}${v.js}=`);
      return code + keep(v) + (to ? `${to}=${v.js};` : "");
    }
    function flow(n: Node, s: Scope, to: string | null): string {
      const maybe = (n.t === "if" && steady(n.c, s)) || (n.t === "switch" && (n.on ? steady(n.on, s) : n.cases.every((c) => !c.test || steady(c.test, s)))) ? {} : { maybe: true };
      if (n.t === "if") return `if(${ex(n.c, s)}){${block(n.a, inner(s, maybe), to)}}${n.b ? `else{${block(n.b, inner(s, maybe), to)}}` : ""}`;
      if (n.t === "switch") {
        const on = `q${++ids}`; let code = n.on ? `const ${on}=${ex(n.on, s)};` : "", otherwise = "";
        const parts = n.cases.flatMap((c) => { const body = `{${block(c.body, inner(s, maybe), to)}}`; if (!c.test) { otherwise = body; return []; } return [`if(${n.on ? `${on}===${ex(c.test, s)}` : ex(c.test, s)})${body}`]; });
        code += parts.join("else ") + (otherwise ? (parts.length ? `else${otherwise}` : otherwise) : ""); return n.on ? `{${code}}` : code;
      }
      const body = inner(s, { loop: true, maybe: true }), turn = "$.turn();";
      if (n.t === "while") return `while(${ex(n.c, s)}){${turn}${block(n.body, body, to)}}`;
      if (n.t === "for") {
        const k = ++ids, v: Var = { js: `${n.name}_${k}`, past: null, kind: "loop", line: n.line, used: true }; body.vars.set(n.name, v);
        const end = ex(n.to, s), by = n.by ? `Math.abs(${ex(n.by, s)})||1` : "1";
        return `{const a${k}=${ex(n.from, s)},s${k}=${by};let e${k}=${end};const u${k}=a${k}<=e${k};for(let i${k}=a${k};u${k}?i${k}<=e${k}:i${k}>=e${k};i${k}+=u${k}?s${k}:-s${k}){${turn}let ${v.js}=i${k};${block(n.body, body, to)}${version >= 6 && !/^-?\d+$/.test(end) ? `\ne${k}=${end};` : ""}}}`;
      }
      if (n.t === "each") {
        const k = ++ids, v: Var = { js: `${n.name}_${k}`, past: null, kind: "loop", line: n.line, used: true }; body.vars.set(n.name, v);
        if (n.index) body.vars.set(n.index, { ...v, js: `${n.index}_i${k}` });
        return `for(const e${k} of $each(${ex(n.of, s)})){${turn}${n.index ? `let ${n.index}_i${k}=e${k}[0];` : ""}let ${v.js}=e${k}[1];${block(n.body, body, to)}}`;
      }
      return bad("This is not a block", n);
    }

    function func(f: Func): string {
      const n = f.node, was = { frame, slots }; frame = "$f"; slots = { h: 0, s: 0, v: 0, c: 0 };
      const s = inner(root, { fn: true, maybe: false }); let first = "";
      n.params.forEach((q: Param) => { const v: Var = { js: `${q.name}_${++ids}`, past: looked.has(q.name) ? past() : null, kind: "param", line: n.line, used: false }; if (q.def) first += `if(${v.js}===void 0)${v.js}=${ex(q.def, root)};`; s.vars.set(q.name, v); if (v.past) first += `${v.past}.put(${v.js});`; });
      const code = `function ${f.js}($f${n.params.map((q) => `,${s.vars.get(q.name)!.js}`).join("")}){${mode.debug && main ? `$.enter(${JSON.stringify(n.name)});` : ""}let $r=NaN;${first}${block(n.body, inner(s), "$r")}${mode.debug && main ? "$.leave();" : ""}return $r;}`;
      ({ frame, slots } = was); return code;
    }

    // names first, so that a function can be called above the line that writes it and a type can hold another
    for (const n of tree.body) {
      if (n.t === "import") {
        let m = imported.get(n.path);
        if (!m) { const text = library(n.path); if (text === null) bad(`There is no library called ${n.path} among your scripts`, n); const t = translate(parse(text!), false); m = t.module; imported.set(n.path, m); head.push(t.body); }
        module.libs.set(n.as, m);
      }
      if (n.t === "func") { const f: Func = { js: `${n.name}_${++ids}`, node: n, module }; module.funcs.set(n.name, [...(module.funcs.get(n.name) ?? []), f]); }
      if (n.t === "type") module.types.set(n.name, { js: `T_${n.name}_${++ids}`, fields: n.fields.map((f) => f.name) });
      if (n.t === "enum") { const js = `E_${n.name}_${++ids}`; module.enums.set(n.name, { js, members: new Set(n.fields.map((f) => f.name)) }); head.push(`const ${js}=$enum(${JSON.stringify(n.fields.map((f) => [f.name, f.title ?? f.name]))});`); }
    }
    const later: string[] = [];
    for (const n of tree.body) if (n.t === "type") {
      const t = module.types.get(n.name)!, def = (f: { type: string; def: Node | null }) => (f.def && f.def.t !== "na" ? ex(f.def, root) : ["int", "float"].includes(plain(f.type)) ? "NaN" : plain(f.type) === "bool" ? "false" : "null");
      later.push(`function ${t.js}(${n.fields.map((f) => f.name).map((f) => `a_${f}`).join(",")}){return {$t:${t.js},$n:${JSON.stringify(n.name)},${n.fields.map((f) => `${field(f.name)}:a_${f.name}===void 0?${def(f)}:a_${f.name}`).join(",")}};}`);
    }
    head.push(...later);
    const codes: string[] = [];
    for (const n of tree.body) {
      if (n.t === "func") { const f = module.funcs.get(n.name)!.find((q) => q.node === n)!; head.push(func(f)); }
      else codes.push(statement(n, root, null));
    }
    void roots;
    if (main) for (const [name, v] of root.vars) if (!v.used && !name.startsWith("_") && !looked.has(name)) warn(`${name} is never used`, { line: v.line, col: 1, end: 1 });
    return { module, body: main ? codes.filter(Boolean).join("\n") : "" };
  }

  const { body } = translate(script, true);
  if (!script.body.some((n) => n.t === "call" && ["indicator", "strategy", "library", "study"].includes(path(n.fn) ?? ""))) warn("The script does not say what it is. Begin with indicator(\"Name\") or strategy(\"Name\")", { line: 1, col: 1, end: 1 });
  const code = `"use strict";const {$h,$s,$c,$and,$or,$ne,$o,$t,$k,$each,$copy,$enum,$none}=$.kit;const $g=$.frame;\n${[...builtins].map(([k, js]) => `const ${js}=$L[${JSON.stringify(k)}];`).join("")}\n${head.join("\n")}\nreturn function(){\n${body}\n};`;
  return { source, version: script.version, code, make: new Function("$", "$L", code) as Program["make"], warnings, kind, usesView, lines: [...lines].sort((a, b) => a - b) };
}
/** Names of the second way to write line.new, label.new, box.new and fill, and one argument Pine has dropped. */
const OTHER = new Set(["first_point", "second_point", "point", "top_left", "bottom_right", "plot1", "plot2", "top_value", "bottom_value", "top_color", "bottom_color", "transp"]);
const METHODS = new Set(["array", "matrix", "map", "line", "label", "box", "table", "linefill", "polyline", "str", "chart.point"]);

/** Visits every part of a tree. */
export function walk(nodes: Node | Node[] | null | undefined, see: (n: Node) => void): void {
  if (!nodes) return;
  if (Array.isArray(nodes)) { nodes.forEach((n) => walk(n, see)); return; }
  see(nodes);
  for (const v of Object.values(nodes)) {
    if (Array.isArray(v)) v.forEach((x) => { if (x && typeof x === "object") { if ("t" in x) walk(x as Node, see); else for (const y of Object.values(x as object)) if (y && typeof y === "object") { if (Array.isArray(y)) y.forEach((z) => z && typeof z === "object" && "t" in z && walk(z as Node, see)); else if ("t" in y) walk(y as Node, see); } } });
    else if (v && typeof v === "object" && "t" in v) walk(v as Node, see);
  }
}

/** Every problem of a script without running it: the first error that stops it, and the warnings of one that compiles. */
export function check(source: string, library?: (path: string) => string | null): Problem[] {
  try { return compile(source, library).warnings; }
  catch (e) { if (e instanceof PineError) return [{ message: e.message, line: e.line, col: e.col, end: e.end, level: "error" }]; throw e; }
}
export { lex };
