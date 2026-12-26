/// <reference lib="webworker" />
/** Python in the browser. One worker holds the notebook's memory; the page sends it cells and shows what comes back. */

const HOME = "https://cdn.jsdelivr.net/pyodide/v0.29.0/full/";
type Py = { runPythonAsync: (c: string, o?: object) => Promise<unknown>; loadPackage: (p: string[]) => Promise<void>; loadPackagesFromImports: (c: string) => Promise<void>; FS: { writeFile: (p: string, d: Uint8Array) => void; mkdirTree: (p: string) => void }; globals: { get: (k: string) => (...a: unknown[]) => { toJs?: (o?: object) => unknown } & string; set: (k: string, v: unknown) => void } };
let py: Py | null = null;
const tell = (m: object) => (self as unknown as DedicatedWorkerGlobalScope).postMessage(m);

const START = `
import ast, base64, io, json, os, sys, traceback, warnings
os.environ["MPLBACKEND"] = "agg"  # a worker has no page to draw on
import numpy as np, pandas as pd
warnings.filterwarnings("ignore", category=DeprecationWarning)
_scope = {"__name__": "__main__", "np": np, "pd": pd}
_made = {}

class _Atlas:
    """atlas.run("two_groups", y="satisfaction", by="gender") runs any study of the lab and keeps it in the project."""
    def run(self, study, table=None, **options):
        from js import XMLHttpRequest
        x = XMLHttpRequest.new(); x.open("POST", _base + "/projects/" + _project + "/runs", False); x.setRequestHeader("Content-Type", "application/json")
        x.send(json.dumps({"study": study, "table": table or _table, "options": options}))
        got = json.loads(x.responseText)
        if x.status != 200: raise ValueError(got.get("detail", "It did not run"))
        return Result(got)
    def alarm(self, test, data, shuffle, times=300, level=0.05):
        """How often your own test cries wolf. test(df) gives a p-value; the shuffled column has nothing left to find. atlas.alarm(my_test, df, "group")"""
        rng, p = np.random.default_rng(0), []
        for _ in range(times):
            p.append(float(test(data.assign(**{shuffle: rng.permutation(data[shuffle].to_numpy())}))))
        p = np.array(p); rate = float(np.mean(p < level)); lo, hi = level - 1.96 * (level * (1 - level) / times) ** .5, level + 1.96 * (level * (1 - level) / times) ** .5
        print(f"With nothing to find it said there was something in {rate:.1%} of {times} tries. {level:.0%} is what it promises. " + ("That is what an honest test does." if lo <= rate <= hi else "It cries wolf too often. Do not trust its p-values here." if rate > hi else "It is shy: it will miss real things."))
        return rate
    def studies(self):
        return pd.DataFrame(json.loads(_studies))

class Result(dict):
    """An answer of the lab. Shown as on its page; r.said, r.facts and r.table(0) read it."""
    @property
    def said(self): return self["answer"]["said"]
    @property
    def facts(self): return {k: v["value"] for k, v in self["answer"]["facts"].items()}
    def table(self, i=0):
        t = self["answer"]["tables"][i]
        return pd.DataFrame([{c["label"] or c["key"]: (r.get(c["key"]) or {}).get("b") if isinstance(r.get(c["key"]), dict) else r.get(c["key"]) for c in t["cols"]} for r in t["rows"]])

_scope["atlas"] = _Atlas()

def _load(path, kinds):
    d = pd.read_csv(path, low_memory=False)
    for c in kinds:
        if c in d: d[c] = pd.to_datetime(d[c], errors="coerce")
    return d

def _names(code):
    """What a cell makes and what it needs from others. A name that starts with _ stays its own."""
    try: tree = ast.parse(code)
    except SyntaxError: return "[[],[]]"
    import builtins
    makes, needs = set(), set()
    def walk(node, own):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
                if hasattr(n, "name") and not own: makes.add(n.name)
                inner = {m.id for m in ast.walk(n) if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Store)} | {a.arg for m in ast.walk(n) if isinstance(m, ast.arguments) for a in [*m.args, *m.kwonlyargs, *m.posonlyargs, *filter(None, [m.vararg, m.kwarg])]}
                needs.update(m.id for m in ast.walk(n) if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Load) and m.id not in inner)
                continue
            if isinstance(n, ast.Name): (makes if isinstance(n.ctx, (ast.Store, ast.Del)) else needs).add(n.id)
            if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name): needs.add(n.target.id)
            if isinstance(n, (ast.Import, ast.ImportFrom)): makes.update((a.asname or a.name).split(".")[0] for a in n.names)
            walk(n, own)
    walk(tree, False)
    made = {m for m in makes if not m.startswith("_")}
    first = {m for m in made if m in needs}
    # A name both made and read counts as needed only when it is read before it is made.
    order = []
    for stmt in tree.body:
        reads = {m.id for m in ast.walk(stmt) if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Load)}
        order.append((reads, {m.id for m in ast.walk(stmt) if isinstance(m, ast.Name) and isinstance(m.ctx, ast.Store)}))
    have, early = set(), set()
    for reads, stores in order:
        early |= (reads & first) - have
        have |= stores
    return json.dumps([sorted(made), sorted((needs - set(dir(builtins)) - made) | early)])

def _html(d, most=60):
    more = "" if len(d) <= most else f"<p>{len(d):,} rows, the first {most} shown</p>"
    return d.head(most).to_html(classes="tbl", border=0, float_format=lambda v: f"{v:,.4g}", na_rep="") + more

def _show(v):
    if v is None: return None
    if isinstance(v, Result): return {"kind": "answer", "run": v["id"], "answer": v["answer"]}
    if isinstance(v, pd.Series): v = v.to_frame(v.name if v.name is not None else "value")
    if isinstance(v, pd.DataFrame): return {"kind": "html", "html": _html(v)}
    if type(v).__module__.startswith("matplotlib"): return None
    if hasattr(v, "_repr_html_"):
        try: return {"kind": "html", "html": v._repr_html_()}
        except Exception: pass
    return {"kind": "text", "text": repr(v)[:20000]}

def _figures():
    if "matplotlib" not in sys.modules: return []
    import matplotlib.pyplot as plt
    out = []
    for n in plt.get_fignums():
        b = io.BytesIO(); plt.figure(n).savefig(b, format="png", dpi=130, bbox_inches="tight"); out.append({"kind": "image", "png": base64.b64encode(b.getvalue()).decode()})
    plt.close("all")
    return out

def _forget(cell):
    for n in _made.pop(cell, []): _scope.pop(n, None)

async def _run(cell, code, kind):
    _forget(cell)
    out, said = [], io.StringIO()
    keep, sys.stdout = sys.stdout, said
    try:
        if kind == "sql":
            import sqlite3
            lines = code.strip().splitlines(); name = lines[0][2:].strip() if lines and lines[0].startswith("--") else ""
            con = sqlite3.connect(":memory:")
            for k, v in list(_scope.items()):
                if isinstance(v, pd.DataFrame) and k in code: v.to_sql(k, con, index=False)
            got = pd.read_sql(code, con)
            if name.isidentifier(): _scope[name] = got; _made[cell] = [name]
            out.append(_show(got))
        else:
            tree = ast.parse(code); last = None
            if tree.body and isinstance(tree.body[-1], ast.Expr): last = ast.Expression(tree.body.pop().value)
            exec(compile(tree, "cell", "exec"), _scope)
            v = eval(compile(last, "cell", "eval"), _scope) if last else None
            _made[cell] = json.loads(_names(code))[0]
            s = _show(v)
            if s: out.append(s)
        out += _figures()
    except BaseException as e:
        line = next((f.lineno for f in reversed(traceback.extract_tb(e.__traceback__)) if f.filename == "cell"), getattr(e, "lineno", None))
        name = type(e).__name__
        text = {"NameError": f"{e}. Is it made in another cell that has not run?", "KeyError": f"There is no column or key {e}", "ModuleNotFoundError": f"{e}. Only packages that run in the browser can be used"}.get(name, f"{name}: {e}")
        out.append({"kind": "error", "text": text, "line": line})
    finally: sys.stdout = keep
    if said.getvalue(): out.insert(0, {"kind": "text", "text": said.getvalue()[:20000]})
    return json.dumps(out, default=str)
`;

self.onmessage = async (e: MessageEvent) => {
  const m = e.data as { id: number; do: string; base: string; project: string; table: string | null; tables: { id: string; name: string; dates: string[] }[]; studies: string; cell: string; code: string; kind: string };
  try {
    if (m.do === "start") {
      const { loadPyodide } = (await import(/* webpackIgnore: true */ /* turbopackIgnore: true */ `${HOME}pyodide.mjs`)) as { loadPyodide: (o: object) => Promise<Py> };
      py = await loadPyodide({ indexURL: HOME });
      tell({ step: "Loading pandas" });
      await py.loadPackage(["pandas", "sqlite3"]);
      py.globals.set("_base", m.base); py.globals.set("_project", m.project); py.globals.set("_table", m.table); py.globals.set("_studies", m.studies);
      await py.runPythonAsync(START);
      py.FS.mkdirTree("/data");
    }
    if (m.do === "start" || m.do === "data") {
      if (!py) throw new Error("Python has not started");
      for (const [i, t] of m.tables.entries()) {
        tell({ step: `Reading ${t.name}` });
        const res = await fetch(`${m.base}/tables/${t.id}/file?as=csv`);
        if (!res.ok) throw new Error(`${t.name} could not be read`);
        py.FS.writeFile(`/data/${i}.csv`, new Uint8Array(await res.arrayBuffer()));
        py.globals.set("_dates", JSON.stringify(t.dates));
        await py.runPythonAsync(`_scope[${JSON.stringify(t.id === m.table ? "df" : `df${i + 1}`)}] = _load("/data/${i}.csv", json.loads(_dates))`);
      }
      return tell({ id: m.id, ok: true });
    }
    if (!py) throw new Error("Python has not started");
    if (m.do === "names") return tell({ id: m.id, ok: true, value: JSON.parse(py.globals.get("_names")(m.code)) as unknown });
    if (m.do === "forget") { py.globals.get("_forget")(m.cell); return tell({ id: m.id, ok: true }); }
    if (m.kind === "py") await py.loadPackagesFromImports(m.code);
    const out = await (py.globals.get("_run")(m.cell, m.code, m.kind) as unknown as Promise<string>);
    return tell({ id: m.id, ok: true, value: JSON.parse(out) as unknown });
  } catch (x) { return tell({ id: m.id, ok: false, error: x instanceof Error ? x.message.split("\n").at(-2) ?? x.message : String(x) }); }
};
export {};
