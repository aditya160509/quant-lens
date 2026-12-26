"""Every study of the lab, by page. `run` checks the settings and gives the answer; `manifest` is what the page draws its form from."""

from __future__ import annotations

import ast
import re
import warnings
from dataclasses import asdict
from importlib import import_module
from typing import Any

import numpy as np
import pandas as pd

from .base import _HANDED, PAGES, STUDIES, Answer, Cannot, Frame, Study

for _name in ("describe", "compare", "scales", "models", "sample", "regression", "events", "causal", "timeseries", "signals", "combine", "drawn", "asking", "looks"):
    import_module(f"{__name__}.{_name}")

__all__ = ["PAGES", "STUDIES", "Answer", "Cannot", "Frame", "code_with_data", "manifest", "run"]


def manifest() -> list[dict[str, Any]]:
    keep = ("id", "page", "group", "question", "method", "about", "needs_data", "mistakes", "words")
    return [{k: getattr(s, k) for k in keep} | {"inputs": [asdict(i) for i in s.inputs]} for s in STUDIES.values()]


def settings(s: Study, frame: Frame | None, given: dict[str, Any]) -> dict[str, Any]:
    """The settings with their defaults, checked against the data. What is wrong is said in words."""
    out: dict[str, Any] = {}
    for i in s.inputs:
        v = given.get(i.key)
        if v is None or v == "" or v == []:
            v = i.default
        if i.when and out.get(i.when[0]) not in i.when[1]:
            out[i.key] = i.default
            continue
        if v is None or v == []:
            if not i.optional:
                raise Cannot(f"Choose {i.label[0].lower() + i.label[1:]}")
            out[i.key] = [] if i.kind in ("columns", "names") else None
            continue
        if i.kind in ("column", "columns"):
            cols = [v] if i.kind == "column" else list(dict.fromkeys(v if isinstance(v, list) else [v]))
            for c in cols:
                if frame is None or c not in frame.df:
                    raise Cannot(f"The data has no column {c}")
                if i.takes and frame.kind(c) not in i.takes:
                    names = {"number": "numbers", "scale": "an ordered answer", "group": "groups", "yesno": "yes or no", "date": "dates", "text": "text", "id": "names"}
                    raise Cannot(f"{i.label} needs {' or '.join(names[k] for k in i.takes)}. {frame.label(c)} holds {names[frame.kind(c)]}")
            v = cols[0] if i.kind == "column" else cols
        elif i.kind == "number":
            v = float(v)
            if (i.lo is not None and v < i.lo) or (i.hi is not None and v > i.hi):
                raise Cannot(f"{i.label} goes from {i.lo:g} to {i.hi:g}" if i.lo is not None and i.hi is not None else f"{i.label} is out of range")
        elif i.kind == "choice" and str(v) not in [k for k, _ in i.options]:
            raise Cannot(f"{i.label} has no choice {v}")
        elif i.kind == "names":
            v = [str(x).strip().upper() for x in (v if isinstance(v, list) else str(v).replace(",", " ").split())]
        out[i.key] = v
    return out


def code_with_data(id: str, frame: Frame | None, given: dict[str, Any]) -> tuple[dict[str, str], dict[str, pd.DataFrame]]:
    """The scripts of an answer and every file they read, by name, so that they run anywhere."""
    mark = _HANDED.set({})
    try:
        a = run(id, frame, given)
        kept = _HANDED.get() or {}
    finally:
        _HANDED.reset(mark)
    code, head = a["code"], f"{STUDIES[id].question}\n{STUDIES[id].method}\n{a['write']}\n"
    said = "".join(f"# {x}\n" for x in head.splitlines()) + "\n"
    if code and "print(" not in code and "pf.feols" not in code:  # in a notebook the last line shows itself, in a file it must be told to
        *first, last = ast.parse(code).body or [None]
        if isinstance(last, ast.Expr):
            code = "\n".join([*map(ast.unparse, first), f"print({ast.unparse(last)})"])
    if re.search(r"\bdf\b", code) and "read_csv" not in code:
        code = 'import pandas as pd\ndf = pd.read_csv("data.csv")\n' + code
    scripts = {"run.py": said + code + "\n"} if code else {}
    if a["more"].get("stata"):
        scripts["run.do"] = said.replace("# ", "* ") + f'import delimited "data.csv", clear\n{a["more"]["stata"]}\n'
    if a["more"].get("r"):
        scripts["run.R"] = said + f'library(fixest)\ndf <- read.csv("data.csv")\nsummary({a["more"]["r"]})\n'
    tables = {t["id"]: t for t in a["tables"]}
    files = {}
    for name in dict.fromkeys(re.findall(r"""["'](\w+)\.csv""", "".join(scripts.values()))):
        if name in kept:
            files[name] = kept[name]
        elif name in tables:
            files[name] = pd.DataFrame(tables[name]["rows"])
        elif frame is not None:
            files[name] = frame.df
    return scripts, files


def run(id: str, frame: Frame | None, given: dict[str, Any]) -> dict[str, Any]:
    s = STUDIES.get(id)
    if not s:
        raise KeyError(f"There is no study called {id}")
    if s.needs_data and frame is None:
        raise Cannot("Add your data first")
    a = Answer()
    with warnings.catch_warnings(), np.errstate(all="ignore"), pd.option_context("future.no_silent_downcasting", True):
        warnings.simplefilter("ignore")
        try:
            s.run(frame if frame is not None else Frame(pd.DataFrame()), settings(s, frame, given), a)
        except np.linalg.LinAlgError as e:
            raise Cannot("Two of the columns say the same thing, or one never changes, so their effects cannot be told apart") from e
    return a.out()
