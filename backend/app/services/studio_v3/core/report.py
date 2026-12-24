"""A strategy's own results page (EX-53, EX-54, EX-55): `results.py` builds blocks from the finished run, `report.html` is a free-form page.

Parent: `build(...)` hands the finished run to a child process with the strategy's sandbox and limits, and returns plain JSON the front end draws.
Child: `python -I report.py <run.npz>`, project files on stdin, one JSON line on stdout. The page can read the run but never change it.
"""

from __future__ import annotations

import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path
from types import MappingProxyType, ModuleType

THIS = Path(__file__)
SCRIPT, PAGE = "results.py", "report.html"
MAX_ITEMS, MAX_ROWS, MAX_POINTS, MAX_PAGES, MAX_PAGE_BYTES, TIMEOUT_S = 60, 5_000, 2_000, 5, 2_000_000, 20
FORMATS = ("number", "integer", "percent", "money", "ratio")


# --- parent ------------------------------------------------------------------------------------------------------


def wanted(files: dict[str, str]) -> bool:
    return bool(files.get(SCRIPT, "").strip() or files.get(PAGE, "").strip())


def build(files: dict[str, str], *, dates, symbols, bars: dict, equity, gross, benchmark, exposure: dict, trades: list[dict], orders: list[dict], metrics: dict, params: dict, about: dict) -> dict:
    """{"items": [...], "error": {message, line, file} | None, "notes": [text or None per trade]}. A failing page never fails the run."""
    import numpy as np

    from . import pycode

    out: dict = {"items": [], "error": None, "notes": None}
    known = list(symbols)
    days = [str(d.date()) for d in dates]
    if files.get(SCRIPT, "").strip():
        sources = {n: s for n, s in files.items() if n.endswith(".py")}
        found = pycode.check(sources[SCRIPT], {}, modules={n[:-3] for n in sources}, entry=False)
        if found:
            return {**out, "error": {"message": found[0]["message"], "line": found[0]["line"], "file": SCRIPT}}
        job = {"files": sources, "days": days, "symbols": list(symbols), "trades": trades, "orders": orders, "metrics": metrics, "params": params, "about": about}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "run.npz"
            np.savez(path, equity=equity, gross=gross, **({} if benchmark is None else {"benchmark": benchmark}), **{f"x_{k}": v for k, v in exposure.items()}, **{f"b_{k}": v for k, v in bars.items()})
            try:
                p = subprocess.run([sys.executable, "-I", str(THIS), str(path)], input=json.dumps(job, default=str), capture_output=True, text=True, timeout=TIMEOUT_S,
                                   preexec_fn=pycode._limits, cwd=folder, env={"PATH": "/usr/bin:/bin"}, check=False)
                out = json.loads(p.stdout.strip().splitlines()[-1]) if p.stdout.strip() else {**out, "error": {"message": (p.stderr.strip().splitlines() or ["the page stopped"])[-1][:500], "line": None, "file": SCRIPT}}
            except subprocess.TimeoutExpired:
                out["error"] = {"message": f"Stopped after {TIMEOUT_S} s", "line": None, "file": SCRIPT}
    page = files.get(PAGE, "")
    if page.strip():
        step = max(1, len(days) // MAX_POINTS)
        data = {"about": about, "metrics": metrics, "params": params, "trades": trades[:MAX_ROWS],
                "equity": [{"date": days[i], "strategy": _num(equity[i]), "benchmark": None if benchmark is None else _num(benchmark[i])} for i in range(0, len(days), step)]}
        # "</" would close the script block the data sits in.
        text = page.replace("{{ result_json }}", json.dumps(data, default=str, allow_nan=False).replace("</", "<\\/"))
        if len(text.encode()) > MAX_PAGE_BYTES:
            out["error"] = out["error"] or {"message": f"{PAGE} is over {MAX_PAGE_BYTES // 1_000_000} MB with its data", "line": None, "file": PAGE}
        else:
            out["items"].append({"kind": "html", "title": "Page", "tab": "Page", "html": text, "height": None, "libs": []})
    return {**out, "symbols": known}


# --- child -------------------------------------------------------------------------------------------------------


class Result:
    """The finished run, read-only."""

    def __init__(self, job: dict, z):
        import pandas as pd

        self._z, self._job = z, job
        self.dates = pd.to_datetime(job["days"])
        self.symbols = tuple(job["symbols"])
        self.equity = pd.Series(z["equity"], index=self.dates, name="equity")
        self.gross_equity = pd.Series(z["gross"], index=self.dates, name="gross_equity")
        self.returns = self.equity.pct_change().dropna().rename("returns")
        self.benchmark = pd.Series(z["benchmark"], index=self.dates, name="benchmark") if "benchmark" in z else None
        self.exposure = pd.DataFrame({k[2:]: z[k] for k in z.files if k.startswith("x_")}, index=self.dates)
        self.trades = pd.DataFrame(job["trades"])
        self.orders = pd.DataFrame(job["orders"])
        for frame, columns in ((self.trades, ("entry_date", "exit_date", "signal_date")), (self.orders, ("date", "signal_date"))):
            for column in columns:
                if column in frame:
                    frame[column] = pd.to_datetime(frame[column])
        self.metrics, self.params, self.about = (MappingProxyType(job[k]) for k in ("metrics", "params", "about"))

    def bars(self, symbol):
        """Daily open, high, low, close and volume of one name."""
        import pandas as pd

        if symbol not in self.symbols:
            raise KeyError(f"{symbol} was not in this run")
        n = self.symbols.index(symbol)
        return pd.DataFrame({k: self._z[f"b_{k}"][:, n] for k in ("open", "high", "low", "close", "volume")}, index=self.dates).dropna(subset=["close"])

    @property
    def positions(self):
        """Value held in each name at each close, one column per symbol."""
        import numpy as np
        import pandas as pd

        held = np.zeros((len(self.dates), len(self.symbols)))
        close = np.nan_to_num(self._z["b_close"])
        for t in self.trades.itertuples():
            a, b, n = self.dates.get_loc(t.entry_date), self.dates.get_loc(t.exit_date) + (t.exit_reason == "open at end"), self.symbols.index(t.symbol)
            held[a:b, n] += t.shares * (1 if t.side == "long" else -1)
        return pd.DataFrame(held * close, index=self.dates, columns=list(self.symbols))


def _num(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def _nat(value) -> bool:
    return str(value) == "NaT"


def _text(value) -> str:
    return str(value.date()) if hasattr(value, "date") and callable(value.date) else str(value)


def _cell(value):
    if value is None or isinstance(value, (bool, str)):
        return value[:500] if isinstance(value, str) else value
    if hasattr(value, "date") and callable(value.date):
        return None if _nat(value) else str(value.date())
    number = _num(value)
    return number if number is not None or isinstance(value, float) or hasattr(value, "dtype") else str(value)[:500]


class _Tab:
    def __init__(self, report, name):
        self._report, self._name, self._before = report, name, None

    def __enter__(self):
        self._before, self._report._tab = self._report._tab, self._name

    def __exit__(self, *_):
        self._report._tab = self._before


class Report:
    """What the page shows, in the order it is called."""

    def __init__(self):
        self._items: list[dict] = []
        self._tab = "Page"

    def _add(self, kind, title, **body):
        if len(self._items) >= MAX_ITEMS:
            raise ValueError(f"A page holds at most {MAX_ITEMS} blocks")
        self._items.append({"kind": kind, "title": str(title)[:120], "tab": self._tab, **body})

    def tab(self, name):
        """`with report.tab("Risk"):` puts the blocks inside it on their own tab."""
        return _Tab(self, str(name)[:40])

    def metric(self, title, value, fmt="number", good=None, note=""):
        """One figure. fmt: number, integer, percent, money or ratio. good="high" or "low" colours it by sign."""
        if fmt not in FORMATS:
            raise ValueError(f"fmt is one of {', '.join(FORMATS)}")
        if good not in (None, "high", "low"):
            raise ValueError('good is "high", "low" or None')
        self._add("metric", title, value=_num(value) if not isinstance(value, str) else value[:80], fmt=fmt, good=good, note=str(note)[:300])

    def text(self, title, body):
        self._add("text", title, body=str(body)[:5000])

    def table(self, title, data):
        """A DataFrame, Series or list of dicts. A named or non-default index becomes the first columns."""
        import pandas as pd

        frame = data.to_frame() if isinstance(data, pd.Series) else pd.DataFrame(data)
        if frame.index.name or frame.index.names != [None] or not isinstance(frame.index, pd.RangeIndex):
            frame = frame.reset_index()
        names = [" ".join(map(_text, c)).strip() if isinstance(c, tuple) else _text(c) for c in frame.columns][:40]
        rows = [dict(zip(names, map(_cell, row), strict=False)) for row in frame.head(MAX_ROWS).itertuples(index=False, name=None)]
        self._add("table", title, rows=rows, total=len(frame))

    def _series(self, data):
        import pandas as pd

        if isinstance(data, dict):
            frame = pd.DataFrame({str(k): v for k, v in data.items() if v is not None})
        else:
            frame = data.to_frame(str(data.name or "value")) if isinstance(data, pd.Series) else pd.DataFrame(data)
        if frame.empty or not frame.shape[1]:
            raise ValueError("There is nothing to draw")
        return frame.iloc[:, :12]

    def plot(self, title, data, *, rebase=None, area=False, percent=False):
        """Lines over time or any ordered index: a Series, a DataFrame, or {"name": Series}. rebase=100 starts every line at 100."""
        frame = self._series(data)
        if rebase is not None:
            frame = frame / frame.bfill().iloc[0] * float(rebase)
        keep = sorted({*range(0, len(frame), max(1, len(frame) // MAX_POINTS)), len(frame) - 1})
        frame = frame.iloc[keep]
        names = [_text(c) for c in frame.columns]
        self._add("plot", title, x=[_text(i) for i in frame.index], series=[{"name": n, "values": [_num(v) for v in frame.iloc[:, k]]} for k, n in enumerate(names)],
                  area=bool(area), percent=bool(percent), dated=bool(hasattr(frame.index, "year")))

    def bar(self, title, data, *, percent=False):
        """One bar per row of a Series or {label: value}."""
        import pandas as pd

        series = pd.Series(data)
        if len(series) > 200:
            raise ValueError("bar draws at most 200 bars; use plot or histogram")
        self._add("bar", title, bars=[{"label": " ".join(map(_text, k)) if isinstance(k, tuple) else _text(k), "value": _num(v)} for k, v in series.items()], percent=bool(percent))

    def histogram(self, title, values, *, percent=False):
        import numpy as np

        clean = np.asarray(values, dtype=float).ravel()
        clean = clean[np.isfinite(clean)]
        if len(clean) > 20_000:
            clean = np.sort(clean)[:: len(clean) // 10_000]
        self._add("histogram", title, values=clean.tolist(), percent=bool(percent))

    def scatter(self, title, x, y, *, labels=None, x_label="x", y_label="y"):
        points = [{"x": _num(a), "y": _num(b), "label": _text(c)} for a, b, c in zip(x, y, labels if labels is not None else [""] * len(x), strict=True)]
        points = [p for p in points if p["x"] is not None and p["y"] is not None]
        self._add("scatter", title, points=points[:: max(1, len(points) // MAX_ROWS)], x_label=str(x_label)[:60], y_label=str(y_label)[:60])

    def heatmap(self, title, data, *, percent=False, centered=True):
        """A DataFrame drawn as coloured cells; a daily or monthly return Series becomes years by months."""
        import pandas as pd

        if isinstance(data, pd.Series):
            monthly = (1 + data).resample("ME").prod() - 1
            data, percent = monthly.groupby([monthly.index.year, monthly.index.month]).first().unstack(), True
            data.columns = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][: len(data.columns)] if len(data.columns) == 12 else data.columns
        if data.shape[0] * data.shape[1] > 10_000:
            raise ValueError("heatmap draws at most 10,000 cells")
        self._add("heatmap", title, rows=[_text(i) for i in data.index], cols=[_text(c) for c in data.columns], values=[[_num(v) for v in row] for row in data.to_numpy()], percent=bool(percent), centered=bool(centered))

    def html(self, title, html, *, height=None, libs=()):
        """A page of your own in a locked frame: scripts run, nothing leaves it. libs may name "d3" or "plotly"."""
        if sum(i["kind"] == "html" for i in self._items) >= MAX_PAGES:
            raise ValueError(f"A run holds at most {MAX_PAGES} HTML pages")
        if len(str(html).encode()) > MAX_PAGE_BYTES:
            raise ValueError(f"A page is at most {MAX_PAGE_BYTES // 1_000_000} MB")
        libs = [libs] if isinstance(libs, str) else list(libs)
        if set(libs) - {"d3", "plotly"}:
            raise ValueError('libs may name "d3" and "plotly"')
        self._add("html", title, html=str(html), height=None if height is None else max(100, min(int(height), 4000)), libs=libs)


def _main() -> None:
    import numpy as np

    spec = importlib.util.spec_from_file_location("pyrunner", THIS.with_name("pyrunner.py"))
    pyrunner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pyrunner)
    job = json.loads(sys.stdin.read())
    with np.load(sys.argv[1], allow_pickle=False) as z:
        arrays = _Arrays({k: z[k] for k in z.files})
    sources, modules = job["files"], {}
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
        roots = set(name.split("."))
        if not level and (name in pyrunner.ALLOWED_IMPORTS or name in pyrunner.LAZY_LIBRARY_MODULES
                          or (name.split(".")[0] in pyrunner.ALLOWED_ROOTS and not roots & {"ctypeslib", "f2py", "distutils", "testing"})):
            return importlib.import_module(name)
        raise ImportError(f"Import '{name}' is not allowed; allowed: {', '.join(pyrunner.ALLOWED_IMPORTS)} and saved project modules")

    builtins["__import__"] = guarded_import
    report, notes, error = Report(), None, None
    try:
        page = load(SCRIPT[:-3]).__dict__
        if not callable(page.get("on_finish")) and not callable(page.get("on_trade")):
            raise NameError("define def on_finish(result, report)")  # noqa: TRY004 a missing name, not a wrong type
        if callable(page.get("on_trade")):
            notes = []
            for trade in job["trades"]:
                note = page["on_trade"](dict(trade))
                notes.append(None if note is None else str(note)[:200])
        if callable(page.get("on_finish")):
            page["on_finish"](Result(job, arrays), report)
    except BaseException as e:  # noqa: BLE001 the page's own error, shown beside whatever it drew first
        frames = [f for f in traceback.extract_tb(e.__traceback__) if f.filename.startswith("<studio:")]
        error = {"message": f"{type(e).__name__}: {e}"[:1000], "line": frames[-1].lineno if frames else getattr(e, "lineno", None), "file": frames[-1].filename[8:-1] if frames else SCRIPT}
    sys.stdout.write(json.dumps({"items": report._items, "error": error, "notes": notes}, allow_nan=False))


class _Arrays(dict):
    @property
    def files(self):
        return list(self)


if __name__ == "__main__":
    _main()
