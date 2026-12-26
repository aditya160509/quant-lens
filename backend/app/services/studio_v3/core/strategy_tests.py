"""Sandboxed project runs in a child process: strategy tests and research cells.

Tests: `run(files, file, name)` runs `def test_*()` from test_*.py files; `from studio.testing import bars` gives fake OHLCV.
Cells: `run_cells(files, file, upto, only)` runs the `# %%` cells of one file; `from studio.research import load` gives real bars.
Child: `python -I strategy_tests.py`, JSON on stdin, one JSON line per test or cell on stdout.
"""

import ast
import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path
from types import ModuleType

THIS = Path(__file__)
FIXTURE = "studio.testing"
RESEARCH = "studio.research"
CELL = "# %%"


def cells(source: str) -> list[dict]:
    """`# %%` splits a file into cells; text before the first marker is cell 0. Lines are 1-based and inclusive."""
    lines, starts = source.splitlines(), [0]
    starts += [i for i, line in enumerate(lines) if line.lstrip().startswith(CELL) and i]
    ends = starts[1:] + [len(lines)]
    return [{"index": k, "line": a + 1, "end": max(a + 1, b), "title": lines[a].strip()[len(CELL):].strip() if lines and lines[a].lstrip().startswith(CELL) else ""}
            for k, (a, b) in enumerate(zip(starts, ends, strict=True))]


def run_cells(files: dict[str, str], file: str, upto: int, only: bool = False, symbols: list[str] | None = None) -> dict:
    """Runs cells 0..upto of `file` in one fresh namespace and returns each cell's printout and last value.
    `only` returns just the last cell's output (Run cell); otherwise every cell's (Run above and this).
    shortcut: each request re-runs from the top (no live kernel), so a slow cell above slows every run; keep a kernel when that bites."""
    import numpy as np

    from . import data, pycode

    start = time.perf_counter()
    sources = {n: s for n, s in files.items() if n.endswith(".py")}
    if file not in sources:
        raise KeyError(f"No file {file}")
    parts = cells(sources[file])
    upto = max(0, min(upto, len(parts) - 1))
    problems = pycode.check(sources[file], {}, modules={n[:-3] for n in sources} | {RESEARCH, FIXTURE}, entry=False)
    if problems:
        p = problems[0]
        return {"cells": parts, "outputs": [{"index": upto, "error": p["message"], "error_line": p["line"], "stdout": "", "value": None, "seconds": 0.0}], "seconds": 0.0}
    bars = {}
    for sym in (["SPY"] if symbols is None else symbols)[:5]:
        panel = data.panel([sym], None, None)
        if len(panel.dates):
            bars[sym] = {"dates": [str(d.date()) for d in panel.dates], **{k: [float(v) if np.isfinite(v) else None for v in getattr(panel, k)[:, 0]] for k in ("open", "high", "low", "close", "volume") if hasattr(panel, k)}}
    payload = {"files": sources, "fixture": FIXTURE, "cells": {"file": file, "parts": parts[:upto + 1], "only": only, "bars": bars}}
    outputs = _child(payload, [])
    return {"cells": parts, "outputs": outputs, "seconds": round(time.perf_counter() - start, 3)}


MAX_OUT_ROWS = 20_000


def on_tables(code: str, tables: dict[str, list[dict]]) -> dict:
    """Runs a script on a finished run's tables, in the same sandbox as a cell. `tables["edge"]` is a DataFrame; the last line, or a variable called `out`, is the answer.
    {rows, stdout, error, error_line, seconds}"""
    from . import pycode

    if len(code) > 100_000:
        raise ValueError("The script is over 100 KB")
    problems = pycode.check(code, {}, modules={RESEARCH, FIXTURE}, entry=False)
    if problems:
        return {"rows": [], "stdout": "", "error": problems[0]["message"], "error_line": problems[0]["line"], "seconds": 0.0}
    part = {"index": 0, "line": 1, "end": len(code.splitlines()) or 1}
    got = _child({"files": {"main.py": code}, "fixture": FIXTURE, "cells": {"file": "main.py", "parts": [part], "only": True, "bars": {}, "tables": tables}}, [])
    row = got[0] if got else {"error": "the script stopped", "error_line": None}
    return {"rows": row.get("rows") or [], "stdout": row.get("stdout") or "", "error": row.get("error") or (None if row.get("rows") else "The last line gave no table"), "error_line": row.get("error_line"), "seconds": row.get("seconds") or 0.0}


def _records(value) -> list[dict]:
    """A DataFrame, Series, list or dict as plain rows; an index that says something becomes a column."""
    import numpy as np
    import pandas as pd

    if value is None:
        return []
    frame = value if isinstance(value, pd.DataFrame) else value.to_frame(value.name or "value") if isinstance(value, pd.Series) else pd.DataFrame(value if not np.isscalar(value) else [{"value": value}])
    if not isinstance(frame.index, pd.RangeIndex):
        frame = frame.reset_index()
    frame = frame.head(MAX_OUT_ROWS).copy()
    frame.columns = [" ".join(map(str, c)).strip() if isinstance(c, tuple) else str(c) for c in frame.columns]
    for c in frame.columns:
        if pd.api.types.is_datetime64_any_dtype(frame[c]):
            frame[c] = frame[c].dt.strftime("%Y-%m-%d")
        elif isinstance(frame[c].dtype, pd.PeriodDtype | pd.CategoricalDtype):
            frame[c] = frame[c].astype(str)
    clean = lambda v: None if v is None or isinstance(v, float) and not np.isfinite(v) else v.item() if isinstance(v, np.generic) else v if isinstance(v, bool | int | float | str) else str(v)
    return [{k: clean(v) for k, v in r.items()} for r in frame.to_dict("records")]


# --- kernels: a sandboxed cells child kept alive per session, so variables survive between runs -----------------
_kernels: dict[str, dict] = {}
_kernels_lock = threading.Lock()
MAX_KERNELS, IDLE_S = 8, 900


def _bars_payload(symbols: list[str]) -> dict:
    import numpy as np

    from . import data

    bars = {}
    for sym in symbols[:5]:
        panel = data.panel([sym], None, None)
        if len(panel.dates):
            bars[sym] = {"dates": [str(d.date()) for d in panel.dates], **{k: [float(v) if np.isfinite(v) else None for v in getattr(panel, k)[:, 0]] for k in ("open", "high", "low", "close", "volume") if hasattr(panel, k)}}
    return bars


def kernel_reset(key: str) -> None:
    with _kernels_lock:
        k = _kernels.pop(key, None)
    if k:
        k["p"].kill()


def kernel_run(key: str, files: dict[str, str], file: str, indices: list[int], symbols: list[str]) -> dict:
    """Runs the given cells of `file` in the session's live namespace (started on first use, or again after it died,
    idled out or the symbols changed: then `restarted` is true and earlier cells must be re-run by the caller)."""
    from . import pycode

    sources = {n: s for n, s in files.items() if n.endswith(".py")}
    if file not in sources:
        raise KeyError(f"No file {file}")
    parts = cells(sources[file])
    problems = pycode.check(sources[file], {}, modules={n[:-3] for n in sources} | {RESEARCH, FIXTURE}, entry=False)
    if problems:
        p = problems[0]
        return {"cells": parts, "outputs": [{"index": None, "error": p["message"], "error_line": p["line"], "stdout": "", "value": None, "seconds": 0.0}], "restarted": False}
    chosen = [parts[i] for i in dict.fromkeys(indices) if 0 <= i < len(parts)]
    now = time.time()
    with _kernels_lock:
        for name, k in list(_kernels.items()):  # idle, dead or over the cap: stop the oldest
            if now - k["used"] > IDLE_S or k["p"].poll() is not None:
                k["p"].kill(); _kernels.pop(name)
        k = _kernels.get(key)
        if k and k["symbols"] != tuple(symbols):
            k["p"].kill(); _kernels.pop(key); k = None
        restarted = k is None
        if k is None:
            while len(_kernels) >= MAX_KERNELS:
                oldest = min(_kernels, key=lambda n: _kernels[n]["used"])
                _kernels.pop(oldest)["p"].kill()
            from .pycode import limited
            proc = subprocess.Popen(limited(THIS), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                    env={"PATH": "/usr/bin:/bin"})
            proc.stdin.write(json.dumps({"files": sources, "fixture": FIXTURE, "cells": {"kernel": True, "bars": _bars_payload(symbols), "file": file, "parts": [], "only": False}}) + "\n")
            k = _kernels[key] = {"p": proc, "symbols": tuple(symbols), "used": now, "lock": threading.Lock()}
        k["used"] = now
    return {"cells": parts, "outputs": _kernel_call(key, k, {"files": sources, "file": file, "parts": chosen, "only": False}), "restarted": restarted}


def _kernel_call(key: str, k: dict, req: dict) -> list[dict]:
    from .pycode import TIMEOUT_S

    out: list[dict] = []
    with k["lock"]:
        timer = threading.Timer(TIMEOUT_S, k["p"].kill)
        timer.start()
        try:
            k["p"].stdin.write(json.dumps(req) + "\n"); k["p"].stdin.flush()
            for line in k["p"].stdout:
                row = json.loads(line)
                if row.get("done"):
                    return out
                out.append(row)
        except (BrokenPipeError, json.JSONDecodeError, OSError):
            pass
        finally:
            timer.cancel()
    kernel_reset(key)  # the child died or timed out: the next call starts a fresh one
    out.append({"index": None, "stdout": "", "value": None, "error": f"The kernel stopped (time limit {TIMEOUT_S} s of CPU, or it crashed); run again to restart it", "error_line": None, "seconds": 0.0})
    return out


def discover(source: str) -> list[tuple[str, int]]:
    return [(n.name, n.lineno) for n in ast.parse(source).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")]


def run(files: dict[str, str], file: str | None = None, name: str | None = None) -> dict:
    from . import pycode

    start = time.perf_counter()
    sources = {n: s for n, s in files.items() if n.endswith(".py")}
    modules = {n[:-3] for n in sources} | {FIXTURE}
    rows, todo = [], []
    problems = {f: pycode.check(s, {}, modules=modules, entry=False) for f, s in sources.items()}
    bad = next(((f, p[0]) for f, p in problems.items() if p), None)
    for test_file in sorted(n for n in sources if Path(n).name.startswith("test_") and (file is None or n == file)):
        try:
            tests = [t for t in discover(sources[test_file]) if name is None or t[0] == name]
        except SyntaxError as e:
            rows.append({"file": test_file, "name": "<module>", "line": e.lineno or 1, "status": "error", "seconds": 0.0, "message": f"Syntax: {e.msg}", "error_line": e.lineno or 1})
            continue
        for test, line in tests:
            if bad:
                rows.append({"file": test_file, "name": test, "line": line, "status": "error", "seconds": 0.0,
                             "message": f"{bad[0]}: {bad[1]['message']}", "error_line": bad[1]["line"] if bad[0] == test_file else None})
            else:
                todo.append((test_file, test, line))
    if todo:
        rows += _child({"files": sources, "tests": todo, "fixture": FIXTURE}, todo)
    return {"tests": rows, "seconds": round(time.perf_counter() - start, 3)}


def _child(payload: dict, todo: list) -> list[dict]:
    from .pycode import TIMEOUT_S, limited

    out: list[dict] = []
    try:
        p = subprocess.run(limited(THIS), input=json.dumps(payload), capture_output=True, text=True, timeout=TIMEOUT_S,
                           env={"PATH": "/usr/bin:/bin"}, check=False)
        stdout, stderr = p.stdout, p.stderr
    except subprocess.TimeoutExpired as e:
        stdout, stderr = (e.stdout.decode() if isinstance(e.stdout, bytes) else e.stdout) or "", f"Stopped after {TIMEOUT_S} s"
    for line in stdout.splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    if not todo and not out:  # a cells run that died before its first cell finished
        out.append({"index": None, "stdout": "", "value": None, "error": (stderr.strip().splitlines() or ["the cell process died"])[-1], "error_line": None, "seconds": 0.0})
    seen = {(r.get("file"), r.get("name")) for r in out}
    for f, n, line in todo:  # the child died or timed out before reaching these
        if (f, n) not in seen:
            out.append({"file": f, "name": n, "line": line, "status": "error", "seconds": 0.0,
                        "message": (stderr.strip().splitlines() or ["the test process died"])[-1], "error_line": None})
    return out


def _cases(*rows):
    """A test run once for each row: @cases((1, 2), (3, 4)) above def test_sum(a, b)."""
    def mark(fn):
        fn.cases = rows
        return fn

    return mark


def _bars(n=100, seed=0, symbol="TEST", kind="random"):
    """Made-up prices: random, trend, crash (a third lost halfway), gap (a jump halfway), flat, chop (up and down in turn)."""
    import numpy as np

    rng = np.random.default_rng(seed)
    if kind not in ("random", "trend", "crash", "gap", "flat", "chop"):
        raise ValueError(f"bars has no kind {kind!r}")
    moves = rng.normal(0, 0.01, n)
    if kind == "trend":
        moves = moves * 0.3 + 0.003
    elif kind == "flat":
        moves = moves * 0.0
    elif kind == "chop":
        moves = np.where(np.arange(n) % 2, 0.02, -0.02)
    elif kind in ("crash", "gap"):
        moves[n // 2] = -0.4 if kind == "crash" else 0.2
    close = 100 * np.exp(np.cumsum(moves))
    open_ = np.r_[close[0], close[:-1]]
    if kind == "gap":
        open_[n // 2] = close[n // 2]  # the jump is over before the day begins
    high = np.maximum(open_, close) * (1 + rng.uniform(0, 0.005, n))
    low = np.minimum(open_, close) * (1 - rng.uniform(0, 0.005, n))
    return {"open": open_, "high": high, "low": low, "close": close, "volume": rng.integers(1_000, 100_000, n).astype(float)}


def _child_main() -> None:
    spec = importlib.util.spec_from_file_location("pyrunner", THIS.with_name("pyrunner.py"))
    pyrunner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pyrunner)
    payload = json.loads(sys.stdin.readline())  # one line: a kernel keeps reading requests after it
    sources, fixture = payload["files"], payload["fixture"]
    builtins = {**pyrunner.SAFE_BUILTINS, "AssertionError": AssertionError}
    cache: dict[str, ModuleType] = {}
    libs: dict = {}

    def load(stem: str) -> ModuleType:
        if stem not in cache:
            module = cache[stem] = ModuleType(stem)
            module.__dict__.update({"__builtins__": builtins, "math": pyrunner.math})
            try:
                exec(compile(sources[stem + ".py"], f"<studio:{stem}.py>", "exec"), module.__dict__)  # noqa: S102 checked by pycode.check
            except BaseException:
                del cache[stem]
                raise
        return cache[stem]

    def guarded_import(name, globals_=None, locals_=None, fromlist=(), level=0):
        fromlist = tuple(fromlist or ())
        if not level and name == fixture:
            module = ModuleType(name)
            module.bars, module.cases = _bars, _cases
            return module
        if not level and name + ".py" in sources and not any(i == "*" or i.startswith("_") for i in fromlist):
            return load(name)
        if not level and (name in pyrunner.ALLOWED_IMPORTS or name in pyrunner.LAZY_LIBRARY_MODULES or name.split(".")[0] in pyrunner.ALLOWED_ROOTS
                          and not set(name.split(".")) & {"ctypeslib", "f2py", "distutils", "testing"}):
            return libs.setdefault(name, __import__("importlib").import_module(name))
        raise ImportError(f"Import '{name}' is not allowed; allowed: {', '.join(pyrunner.ALLOWED_IMPORTS)} and saved project modules")

    if payload.get("cells"):
        _cells_main(payload["cells"], sources, builtins, guarded_import, pyrunner)
        return
    builtins["__import__"] = guarded_import
    loaded: dict[str, ModuleType | BaseException] = {}
    for file, test, line in payload["tests"]:
        t0 = time.perf_counter()
        row = {"file": file, "name": test, "line": line, "status": "passed", "seconds": 0.0}
        try:
            if file not in loaded:
                try:
                    loaded[file] = load(file[:-3])
                except BaseException as e:  # noqa: BLE001 a failing import fails each test of the file
                    loaded[file] = e
            if isinstance(loaded[file], BaseException):
                raise loaded[file]
            fn = loaded[file].__dict__[test]
            row["cases"] = len(getattr(fn, "cases", ())) or None
            for at in getattr(fn, "cases", ((),)):
                try:
                    fn(*(at if isinstance(at, tuple) else (at,)))
                except BaseException as e:
                    if at != ():
                        e.args = (f"With {', '.join(map(repr, at)) if isinstance(at, tuple) else repr(at)}: {e}" if str(e) else f"With {at!r}",)
                    raise
        except BaseException as e:  # noqa: BLE001 report to the parent
            frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.startswith("<studio:")]
            row["status"] = "failed" if isinstance(e, AssertionError) else "error"
            row["error_line"] = frames[-1].lineno if frames else None
            text = str(e)
            if isinstance(e, AssertionError) and not text and frames:
                text = frames[-1].line or (sources.get(frames[-1].filename[8:-1], "").splitlines() or [""])[frames[-1].lineno - 1].strip()
            row["message"] = (text if isinstance(e, AssertionError) else f"{type(e).__name__}: {text}")[:1024]
        row["seconds"] = round(time.perf_counter() - t0, 4)
        sys.stdout.write(json.dumps(row) + "\n")
        sys.stdout.flush()


def _cells_main(job: dict, sources: dict, builtins: dict, guarded_import, pyrunner) -> None:
    import numpy as np
    import pandas as pd

    def load_bars(symbol: str = "") -> "pd.DataFrame":
        name = symbol or next(iter(job["bars"]), "")
        if name not in job["bars"]:
            raise KeyError(f"{name or 'No symbol'} is not loaded; pick it in the cell bar (loaded: {', '.join(job['bars']) or 'none'})")
        b = job["bars"][name]
        return pd.DataFrame({k: np.array(v, dtype=float) for k, v in b.items() if k != "dates"}, index=pd.to_datetime(b["dates"]))

    plots: list[dict] = []

    def plot(data, name: str | None = None) -> None:
        """Draw a Series, DataFrame or list under the cell (up to 2,000 points, evenly thinned)."""
        frame = data.to_frame(name or data.name or "value") if isinstance(data, pd.Series) else pd.DataFrame(data) if not isinstance(data, pd.DataFrame) else data
        frame = frame.select_dtypes("number").iloc[:, :8]
        if frame.empty:
            raise ValueError("plot() needs numbers")
        frame = frame.iloc[:: max(1, len(frame) // 2000)]
        x = [str(i)[:10] for i in frame.index]
        plots.append({"name": name or ", ".join(map(str, frame.columns)), "x": x,
                      "series": {str(c): [None if not np.isfinite(v) else float(v) for v in frame[c].to_numpy(dtype=float)] for c in frame.columns}})

    def sql(query: str) -> "pd.DataFrame":
        """SQL over every DataFrame in the notebook plus `bars` (symbol, date, open, high, low, close, volume of the loaded symbols)."""
        import sqlite3

        con = sqlite3.connect(":memory:")
        try:
            long = [load_bars(sym).rename_axis("date").reset_index().assign(symbol=sym) for sym in job["bars"]]
            if long:
                pd.concat(long).assign(date=lambda f: f["date"].dt.strftime("%Y-%m-%d")).to_sql("bars", con, index=False)
            for key, value in namespace.items():
                if isinstance(value, pd.DataFrame) and key.isidentifier() and not key.startswith("_"):
                    value.reset_index().to_sql(key, con, index=False, if_exists="replace")
            return pd.read_sql_query(query, con)
        finally:
            con.close()

    def cell_import(name, globals_=None, locals_=None, fromlist=(), level=0):
        if not level and name == RESEARCH:
            module = ModuleType(name)
            module.load, module.sql, module.plot = load_bars, sql, plot
            return module
        return guarded_import(name, globals_, locals_, fromlist, level)

    builtins["__import__"] = cell_import
    builtins["print"] = print
    namespace = {"__builtins__": builtins, "__name__": "__cells__", "math": pyrunner.math}
    if job.get("tables") is not None:
        namespace.update(tables={k: pd.DataFrame(v) for k, v in job["tables"].items()}, pd=pd, np=np)
    real_stdout = sys.stdout
    if job.get("chart"):  # a script for the chart: its words come from the chart's kit, and what it drew goes out after it ran
        spec = importlib.util.spec_from_file_location("kit", job["chart"]["kit"])
        kit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kit)
        sheet = kit.fill_in(namespace, job["chart"])
        _run_parts(job, sources, namespace, plots, pyrunner, real_stdout)
        real_stdout.write(json.dumps(kit.answer(sheet)) + "\n")
        return
    if job.get("kernel"):  # stay alive: each stdin line runs some cells in the same namespace, then prints {"done": true}
        for raw in sys.stdin:
            req = json.loads(raw)
            sources.clear(); sources.update(req["files"])
            _run_parts({**job, **req}, sources, namespace, plots, pyrunner, real_stdout)
            real_stdout.write('{"done": true}\n'); real_stdout.flush()
        return
    _run_parts(job, sources, namespace, plots, pyrunner, real_stdout)


def _run_parts(job: dict, sources: dict, namespace: dict, plots: list, pyrunner, real_stdout) -> None:
    lines = sources[job["file"]].splitlines()
    last = len(job["parts"]) - 1
    for part in job["parts"]:
        t0, buf = time.perf_counter(), io.StringIO()
        row = {"index": part["index"], "line": part["line"], "stdout": "", "value": None, "error": None, "error_line": None}
        plots.clear()
        try:
            tree = ast.parse("\n".join(lines[part["line"] - 1:part["end"]]))
            ast.increment_lineno(tree, part["line"] - 1)
            tail = tree.body.pop() if tree.body and isinstance(tree.body[-1], ast.Expr) else None
            with contextlib.redirect_stdout(buf):
                exec(compile(tree, f"<studio:{job['file']}>", "exec"), namespace)  # noqa: S102 checked by pycode.check
                value = None
                if tail is not None:
                    value = eval(compile(ast.Expression(tail.value), f"<studio:{job['file']}>", "eval"), namespace)
                    row["value"] = pyrunner._debug_value(value) if value is not None else None
                    if row["value"] is None and value is not None:
                        row["value"] = repr(value)[:2000]
                if job.get("tables") is not None:
                    row["rows"] = _records(value if value is not None else namespace.get("out"))
        except BaseException as e:  # noqa: BLE001 report the failing line
            frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.startswith("<studio:")]
            row["error"] = f"{type(e).__name__}: {e}"[:1024]
            row["error_line"] = frames[-1].lineno if frames else getattr(e, "lineno", None)
        row["stdout"] = buf.getvalue()[-20_000:]
        row["plots"] = list(plots)
        row["seconds"] = round(time.perf_counter() - t0, 4)
        if not job["only"] or part["index"] == last or row["error"]:
            real_stdout.write(json.dumps(row) + "\n")
            real_stdout.flush()
        if row["error"]:
            break


if __name__ == "__main__":
    _child_main()
