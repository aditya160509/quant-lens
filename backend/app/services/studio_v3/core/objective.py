"""A strategy's own search objective (O-22): `objective.py` with `def objective(result) -> float`, larger is better.

Parent: `Scorer` keeps one sandboxed child alive for a whole sweep and asks it for one number per setting.
Child: `python -I objective.py`, project files on the first stdin line, then one JSON run per line in and one JSON answer per line out.
"""

from __future__ import annotations

import importlib
import importlib.util
import json
import math
import subprocess
import sys
import threading
import traceback
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Self

THIS = Path(__file__)
SCRIPT = "objective.py"


class ObjectiveError(ValueError):
    def __init__(self, message: str, line: int | None = None):
        super().__init__(f"{SCRIPT}{f' line {line}' if line else ''}: {message}")
        self.line = line


class Scorer:
    """`with Scorer(files, days) as score: score(equity, trades, metrics, params)`. Safe to call from several threads."""

    def __init__(self, files: dict[str, str], days: list[str]):
        from . import pycode

        sources = {n: s for n, s in files.items() if n.endswith(".py")}
        if not sources.get(SCRIPT, "").strip():
            raise ObjectiveError("the strategy has no such file; add one with def objective(result)")
        found = pycode.check(sources[SCRIPT], {}, modules={n[:-3] for n in sources}, entry=False)
        if found:
            raise ObjectiveError(found[0]["message"], found[0]["line"])
        self._job, self._lock, self._limits = {"files": sources, "days": days}, threading.Lock(), pycode._limits

    def __enter__(self) -> Self:
        self._child = subprocess.Popen([sys.executable, "-I", str(THIS)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                                       preexec_fn=self._limits, env={"PATH": "/usr/bin:/bin"})  # noqa: PLW1509 the strategy sandbox's own limits
        self._ask(self._job)
        return self

    def __exit__(self, *_) -> None:
        self._child.kill()
        self._child.wait()

    def _ask(self, message: dict) -> float | None:
        with self._lock:
            try:
                self._child.stdin.write(json.dumps(message) + "\n")
                self._child.stdin.flush()
                line = self._child.stdout.readline()
            except (BrokenPipeError, OSError):
                line = ""
        if not line:
            raise ObjectiveError("stopped: it used too much time or memory")
        answer = json.loads(line)
        if answer.get("error"):
            raise ObjectiveError(answer["error"], answer.get("line"))
        return answer.get("value")

    def __call__(self, equity, trades: dict, metrics: dict, params: dict) -> float | None:
        return self._ask({"equity": [float(v) for v in equity], "trades": trades, "metrics": metrics, "params": params})


def _main() -> None:
    import numpy as np
    import pandas as pd

    spec = importlib.util.spec_from_file_location("pyrunner", THIS.with_name("pyrunner.py"))
    pyrunner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pyrunner)
    job = json.loads(sys.stdin.readline())
    sources, modules, out = job["files"], {}, sys.stdout
    builtins = {**pyrunner.SAFE_BUILTINS, "print": lambda *a, **k: None}

    def load(stem):
        if stem not in modules:
            module = modules[stem] = ModuleType(stem)
            module.__dict__.update({"__builtins__": builtins, "math": math})
            exec(compile(sources[stem + ".py"], f"<studio:{stem}.py>", "exec"), module.__dict__)  # noqa: S102 checked by pycode.check
        return modules[stem]

    def guarded_import(name, globals_=None, locals_=None, fromlist=(), level=0):
        fromlist = tuple(fromlist or ())
        if not level and name + ".py" in sources and not any(i == "*" or i.startswith("_") for i in fromlist):
            return load(name)
        if not level and (name in pyrunner.ALLOWED_IMPORTS or name in pyrunner.LAZY_LIBRARY_MODULES
                          or (name.split(".")[0] in pyrunner.ALLOWED_ROOTS and not set(name.split(".")) & {"ctypeslib", "f2py", "distutils", "testing"})):
            return importlib.import_module(name)
        raise ImportError(f"Import '{name}' is not allowed")

    builtins["__import__"] = guarded_import

    def answer(work) -> None:
        try:
            value = work()
            reply = {"value": None if value is None or not math.isfinite(float(value)) else float(value)}
        except BaseException as e:  # noqa: BLE001 the objective's own error goes to the parent
            frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.startswith("<studio:")]
            reply = {"error": f"{type(e).__name__}: {e}"[:500], "line": frames[-1].lineno if frames else getattr(e, "lineno", None)}
        out.write(json.dumps(reply) + "\n")
        out.flush()

    days = pd.to_datetime(job["days"])
    found: dict = {}

    def start():
        found["objective"] = load(SCRIPT[:-3]).__dict__.get("objective")
        if not callable(found["objective"]):
            raise NameError("define def objective(result)")  # noqa: TRY004 a missing name, not a wrong type

    answer(start)
    for raw in sys.stdin:
        run = json.loads(raw)
        equity = pd.Series(np.array(run["equity"]), index=days[: len(run["equity"])], name="equity")
        answer(lambda run=run, equity=equity: found["objective"](SimpleNamespace(equity=equity, returns=equity.pct_change().dropna(), trades=pd.DataFrame(run["trades"]), metrics=run["metrics"], params=run["params"])))


if __name__ == "__main__":
    _main()
