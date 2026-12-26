"""Runs a Stata .do file or SPSS syntax on a table, line by line, and says of each line what it did or why it cannot be done here."""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from .. import studies
from ..studies.base import Cannot, Frame
from ..studies.regression import read_line
from . import cleaning

QUIET = {"use", "clear", "set", "log", "cd", "ssc", "version", "capture", "cap", "import", "insheet", "save", "export", "exit", "display", "di", "describe", "desc", "browse", "br", "list", "more", "eststo", "esttab", "outreg2", "estout", "graph", "scatter", "twoway", "histogram", "compress", "order", "sort", "gsort", "format", "codebook", "count", "preserve", "restore", "pause", "net", "macro", "timer"}
SPSS = r"(FREQUENCIES|DESCRIPTIVES|T-TEST|ONEWAY|CROSSTABS|CORRELATIONS|NONPAR CORR|NPAR TESTS|RELIABILITY|FACTOR|REGRESSION|LOGISTIC REGRESSION|COMPUTE|SELECT IF|RECODE|VARIABLE LABELS|EXECUTE|GET|DATASET|UNIANOVA|SAVE|OUTPUT|VALUE LABELS)\b"


def _expr(t: str, unit: str | None, time: str | None, f: Frame) -> tuple[str, pd.DataFrame]:
    """A Stata or SPSS expression as one of ours, with the lags it uses made beside the table."""
    d = f.df
    for m in set(re.findall(r"\b([LDF])(\d*)\.(\w+)", t)):
        kind, k, col = m
        if not time:
            raise Cannot("Say xtset or tsset first, so that the row before is known")
        w = cleaning.Work(d, {**f.info})
        cleaning.lag(w, _col(col, f), time, unit, int(k or 1) if kind != "F" else -int(k or 1), "change" if kind == "D" else "lag", f"{kind}{k}_{col}")
        d = w.df
        t = re.sub(rf"\b{kind}{k}\.{col}\b", f"{kind}{k}_{col}".lower(), t)
    t = re.sub(r"\b(ln|LN|Ln)\(", "log(", t)
    t = re.sub(r"\bmissing\((\w+)\)", r"(\1 != \1)", t, flags=re.I)
    t = t.replace("^", "**").replace("<>", "!=").replace("~=", "!=").replace("&", " and ").replace("|", " or ")
    t = re.sub(r"\bAND\b", "and", re.sub(r"\bOR\b", "or", t))
    t = re.sub(r"(?<![<>=!])=(?!=)", "==", t)
    low = {c.lower(): c for c in d}
    t = re.sub(r"(?<![\"'\w.])[A-Za-z_]\w*(?!\w*\s*\()(?![\"'])", lambda m: low.get(m.group(0).lower(), m.group(0)), t)
    return re.sub(r"\b(ABS|SQRT|EXP|LOG|MEAN)\(", lambda m: m.group(0).lower(), t), d


def _col(w: str, f: Frame) -> str:
    low = {c.lower(): c for c in f.df}
    if w.lower() not in low:
        raise Cannot(f"There is no column {w}")
    return low[w.lower()]


def _keep(f: Frame, cond: str, unit: str | None, time: str | None) -> Frame:
    e, d = _expr(cond, unit, time, f)
    hit = cleaning.formula(d, f"where({e}, 1, 0)") == 1
    if not hit.any():
        raise Cannot("No row passes this condition")
    return Frame(f.df[hit.to_numpy()].reset_index(drop=True), f.info)


def run(text: str, f: Frame) -> list[dict[str, Any]]:
    """Each line with what it did: `did`, an `answer`, or `error`. The table of the project is not changed."""
    if len(text) > 200_000:
        raise Cannot("This is too long to run at once")
    return _spss(text, f) if re.search(rf"(?mi)^\s*{SPSS}", text) and re.search(r"\.\s*$", text.strip()) else _stata(text, f)


def _stata(text: str, f: Frame) -> list[dict[str, Any]]:
    text = re.sub(r"/\*.*?\*/", "", re.sub(r"///[^\n]*\n", " ", text), flags=re.S)
    f, out, unit, time = Frame(f.df, {k: dict(v) for k, v in f.info.items()}), [], None, None
    for raw in text.splitlines():
        line = re.sub(r"(^|\s)//.*$", "", raw).strip()
        if not line or line.startswith("*"):
            continue
        one: dict[str, Any] = {"line": line}
        out.append(one)
        body = re.sub(r"^((qui|quietly|cap|capture|noi|noisily|bysort [^:]+:|by [^:]+:|xi:|eststo[^:]*:)\s*)+", "", line)
        by = re.match(r"by(?:sort)?\s+([^:]+):", line)
        cmd, _, rest = body.partition(" ")
        cmd, rest = cmd.lower().rstrip(","), rest.strip()
        try:
            if re.match(r"(foreach|forvalues|while|program|local|global|if|else|mata|tempvar|\}|merge|append|reshape|collapse)", cmd):
                raise Cannot({"merge": "Join tables on the Data page", "append": "Not done here", "reshape": "Reshape on the Data page, Clean, Shape", "collapse": "Use Days to months on the Data page, or a Python cell"}.get(cmd, "Loops and macros are not run here. Write the lines out, or use a Python cell"))
            if cmd in QUIET:
                one["did"] = "Not needed here"
            elif cmd in ("xtset", "tsset"):
                w = [_col(x, f) for x in rest.split(",")[0].split()]
                unit, time = (w[0], w[1]) if len(w) > 1 else (None, w[0]) if cmd == "tsset" else (w[0], None)
                one["did"] = f"Units are {unit or 'one series'}{f', dates are {time}' if time else ''}"
            elif cmd in ("gen", "generate", "g", "replace") and "=" in rest:
                if by:
                    raise Cannot("by: is not run here. Use lags with xtset, or a Python cell")
                name, _, e = re.sub(r"^(byte|int|long|float|double|str\d*)\s+", "", rest).partition("=")
                e, _, cond = e.partition(" if ")
                name = name.strip()
                if e.strip() == ".":  # Stata's missing
                    got, d = pd.Series(np.nan, index=f.df.index), f.df
                else:
                    expr, d = _expr(e.strip(), unit, time, f)
                    got = cleaning.formula(d, expr)
                if cond:
                    c, d = _expr(cond, unit, time, f)
                    hit = cleaning.formula(d, f"where({c}, 1, 0)") == 1
                    old = f.number(_col(name, f)) if cmd == "replace" else pd.Series(np.nan, index=f.df.index)
                    got = got.where(hit, old)
                key = _col(name, f) if cmd == "replace" else name
                f = Frame(f.df.assign(**{key: got}), {**f.info, key: {"label": f.label(key) if cmd == "replace" else name, "kind": "yesno" if set(got.dropna().unique()) <= {0.0, 1.0} else "number"}})
                one["did"] = f"{key} {'changed' if cmd == 'replace' else 'made'}, {int(got.notna().sum()):,} rows have a value"
            elif cmd in ("keep", "drop"):
                if rest.startswith("if "):
                    before = len(f.df)
                    f = (_keep if cmd == "keep" else _drop)(f, rest[3:], unit, time)
                    one["did"] = f"{before - len(f.df):,} rows left out, {len(f.df):,} stay"
                else:
                    cols = [_col(w, f) for w in rest.split()]
                    f = Frame(f.df[cols] if cmd == "keep" else f.df.drop(columns=cols), f.info)
                    one["did"] = f"{len(f.df.columns)} columns stay"
            elif cmd in ("rename", "ren"):
                a, b = rest.split()[:2]
                a = _col(a, f)
                f = Frame(f.df.rename(columns={a: b}), {(b if k == a else k): v for k, v in f.info.items()})
                one["did"] = f"{a} is now {b}"
            elif cmd in ("label", "la", "lab"):
                if m := re.match(r"(?:var|variable)\s+(\w+)\s+\"([^\"]*)\"", rest):
                    f.info[_col(m.group(1), f)]["label"] = m.group(2)
                one["did"] = "Named"
            elif cmd in ("winsor2", "winsor"):
                cols = [_col(w, f) for w in rest.split(",")[0].split()]
                cut = re.search(r"cuts\((\d+\.?\d*)\s+(\d+\.?\d*)\)", rest)
                share = float(cut.group(1)) / 100 if cut else 0.01
                w = cleaning.Work(f.df, f.info)
                cleaning.trim(w, cols, share)
                f = Frame(w.df if "replace" in rest else f.df.assign(**{f"{c}_w": w.df[c] for c in cols}), {**f.info, **({} if "replace" in rest else {f"{c}_w": {**f.info[c], "label": f"{f.label(c)}, pulled in"} for c in cols})})
                one["did"] = w.said
            else:
                part, call = f, body
                if m := re.search(r"\sif\s+(.+?)(?=,|$)", body):
                    part, call = _keep(f, m.group(1), unit, time), body.replace(m.group(0), "", 1)
                if cmd == "xtreg":
                    if not unit:
                        raise Cannot("Say xtset first, so that the units are known")
                    head, _, opts = call.partition(",")
                    if re.search(r"\bre\b", opts):
                        names = [_col(re.sub(r"^i\.", "", w), part) for w in head.split()[1:]]
                        one["study"], one["options"] = "panel", {"y": names[0], "x": names[1:], "unit": unit, "time": time}
                    else:
                        call = f"{head}, absorb({unit}) {re.sub(r'\bfe\b', '', opts)}"
                part = _with_lags(call, unit, time, part)
                call = re.sub(r"\b([LDF])(\d*)\.(\w+)", lambda m: f"{m.group(1)}{m.group(2)}_{m.group(3)}".lower(), call)
                if "study" not in one:
                    one["study"], one["options"] = read_line(call, part)
                one["answer"] = studies.run(one["study"], part, one["options"])
        except (Cannot, ValueError, KeyError) as e:
            one["error"] = str(e.args[0]) if e.args else "It could not be read"
    return out


def _drop(f: Frame, cond: str, unit: str | None, time: str | None) -> Frame:
    e, d = _expr(cond, unit, time, f)
    hit = cleaning.formula(d, f"where({e}, 1, 0)") == 1
    if hit.all():
        raise Cannot("This would leave no row")
    return Frame(f.df[~hit.to_numpy()].reset_index(drop=True), f.info)


def _with_lags(call: str, unit: str | None, time: str | None, f: Frame) -> Frame:
    if not re.search(r"\b[LDF]\d*\.\w", call):
        return f
    _, d = _expr(" + ".join(m.group(0) for m in re.finditer(r"\b[LDF]\d*\.\w+", call)), unit, time, f)
    return Frame(d, {**f.info, **{c: {"label": c.replace("_", "."), "kind": "number"} for c in d if c not in f.info}})


def _spss(text: str, f: Frame) -> list[dict[str, Any]]:
    f, out = Frame(f.df, {k: dict(v) for k, v in f.info.items()}), []
    for raw in re.split(r"\.\s*(?:\n|$)", re.sub(r"(?m)^\s*\*.*?\.\s*$", "", text)):
        line = " ".join(raw.split())
        if not line:
            continue
        one: dict[str, Any] = {"line": line[:300]}
        out.append(one)
        up = line.upper()
        after = lambda k: (m.group(1).split() if (m := re.search(rf"/?{k}\s*=?\s*([^/]+)", line, re.I)) else [])  # noqa: E731
        cols = lambda ws: [_col(re.sub(r"\(.*", "", w), f) for w in ws if w.upper() not in ("ALL", "BY", "WITH") and not w.startswith("(")]  # noqa: E731
        try:
            s: tuple[str, dict[str, Any]] | None = None
            if up.startswith(("EXECUTE", "GET", "DATASET", "SAVE", "OUTPUT", "VALUE LABELS")):
                one["did"] = "Not needed here"
            elif up.startswith("FREQUENCIES"):
                for c in cols(after("VARIABLES")):
                    out.append({"line": f"Frequencies of {f.label(c)}", "study": "answers", "options": {"col": c}, "answer": studies.run("answers", f, {"col": c})})
                one["did"] = "One table for each"
            elif up.startswith("DESCRIPTIVES"):
                s = "first_table", {"cols": cols(after("VARIABLES")), "corr": False}
            elif up.startswith("T-TEST"):
                if "PAIRS" in up:
                    a, b = re.split(r"\sWITH\s", " ".join(after("PAIRS")), flags=re.I)
                    s = "before_after", {"before": cols(a.split())[0], "after": cols(b.split())[0]}
                elif "TESTVAL" in up:
                    s = "one_value", {"cols": cols(after("VARIABLES")), "value": float(after("TESTVAL")[0])}
                else:
                    s = "two_groups", {"by": cols(after("GROUPS")[:1])[0], "y": cols(after("VARIABLES"))[0]}
            elif up.startswith(("ONEWAY", "UNIANOVA")):
                y, _, g = re.sub(r"^\w+\s+", "", line).partition(" BY " if " BY " in line else " by ")
                s = "more_groups", {"y": cols(y.split())[0], "by": cols(g.split("/")[0].split())[0]}
            elif up.startswith("CROSSTABS"):
                a, b = re.split(r"\sBY\s", " ".join(after("TABLES")), flags=re.I)
                s = "two_answers", {"row": cols(a.split())[0], "col": cols(b.split())[0]}
            elif up.startswith(("CORRELATIONS", "NONPAR CORR")):
                s = "together", {"cols": cols(after("VARIABLES")), "how": "spearman" if up.startswith("NON") else "pearson"}
            elif up.startswith("RELIABILITY"):
                s = "reliability", {"cols": cols(after("VARIABLES"))}
            elif up.startswith("FACTOR"):
                s = "factors_found", {"cols": cols(after("VARIABLES")), "turn": "promax" if "PROMAX" in up else "varimax"}
            elif up.startswith("LOGISTIC"):
                s = "yes_no", {"y": cols(after("VARIABLES"))[0], "x": cols([w for w in after("METHOD") if w.upper() != "ENTER"]), "kind": "logit"}
            elif up.startswith("REGRESSION"):
                x = cols([w for w in after("METHOD") if w.upper() not in ("ENTER", "=ENTER")])
                s = "regression", {"y": cols(after("DEPENDENT"))[0], "x": x[:1], "controls": x[1:], "errors": "plain", "steps": False}
            elif up.startswith("NPAR TESTS"):
                k = next((k for k in ("M-W", "K-W", "WILCOXON") if k in up), None)
                if not k:
                    raise Cannot("Of these, Mann-Whitney, Kruskal-Wallis and Wilcoxon are run here")
                a, b = re.split(r"\s(?:BY|WITH)\s", " ".join(after(k)), flags=re.I)
                s = ("before_after_ranks", {"before": cols(a.split())[0], "after": cols(b.split())[0]}) if k == "WILCOXON" else ("two_groups_ranks" if k == "M-W" else "more_groups_ranks", {"y": cols(a.split())[0], "by": cols(b.split())[0]})
            elif up.startswith("COMPUTE"):
                name, _, e = line[8:].partition("=")
                e = re.sub(r"MEAN\(([^)]*)\)", lambda m: "((" + "+".join(x.strip() for x in m.group(1).split(",")) + f")/{len(m.group(1).split(','))})", e, flags=re.I)
                expr, d = _expr(e.strip(), None, None, f)
                got, name = cleaning.formula(d, expr), name.strip()
                f = Frame(f.df.assign(**{name: got}), {**f.info, name: {"label": name, "kind": "number"}})
                one["did"] = f"{name} made"
            elif up.startswith("SELECT IF"):
                before = len(f.df)
                f = _keep(f, line[9:].strip().strip("()"), None, None)
                one["did"] = f"{before - len(f.df):,} rows left out"
            elif up.startswith("RECODE"):
                m = re.match(r"RECODE\s+(\w+)\s*((?:\([^)]*\)\s*)+)(?:INTO\s+(\w+))?", line, re.I)
                if not m:
                    raise Cannot("This RECODE could not be read")
                c = _col(m.group(1), f)
                to = {float(a): float(b) for a, b in re.findall(r"\(\s*(-?[\d.]+)\s*=\s*(-?[\d.]+)\s*\)", m.group(2))}
                key = m.group(3) or c
                f = Frame(f.df.assign(**{key: f.number(c).map(lambda v: to.get(v, v))}), {**f.info, key: {"label": key, "kind": f.kind(c)}})
                one["did"] = f"{key}: {', '.join(f'{a:g} to {b:g}' for a, b in to.items())}"
            elif up.startswith("VARIABLE LABELS"):
                for c, q in re.findall(r"(\w+)\s+['\"]([^'\"]+)['\"]", line[15:]):
                    f.info[_col(c, f)]["label"] = q
                one["did"] = "Named"
            else:
                raise Cannot("This command is not run here")
            if s:
                one["study"], one["options"] = s
                one["answer"] = studies.run(s[0], f, s[1])
        except (Cannot, ValueError, KeyError, IndexError) as e:
            one["error"] = str(e.args[0]) if isinstance(e, Cannot) else "This line could not be read"
    return out
