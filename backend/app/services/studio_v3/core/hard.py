"""Harder tests: rules that must hold on made-up prices, small faults put in the code to see whether its tests notice, what a strategy reads, and what every strategy of a project must have."""

from __future__ import annotations

import ast
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import backtest as B
from . import compile as C
from . import data, engine, formula, own, strategy_tests
from . import validate as V
from .spec import Settings, Strategy

WORLDS = {"shuffled": "Real days in random order", "trend": "Long trends", "crash": "Falls of a third in a day", "gaps": "Opens far from the last close", "flat": "Prices that hardly move"}


def _world(prep, kind: str, rng: np.random.Generator):
    if kind in ("shuffled", "trend"):
        return V.planted(prep, rng, 0.004 if kind == "trend" else 0.0)
    base = V.planted(prep, rng)
    bars, shape = dict(base.sig_bars), base.sig_bars["close"].shape
    if kind == "flat":
        for k in ("open", "high", "low", "close"):
            first = np.where(np.isfinite(bars["close"]).any(0), 50.0, np.nan)
            bars[k] = np.where(np.isfinite(bars[k]), first * (1 + (bars[k] / bars["close"] - 1) * 0.001), np.nan)
    else:
        hit = rng.random(shape) < (1 / 250 if kind == "crash" else 1 / 20)
        jump = np.where(hit, 0.67 if kind == "crash" else np.exp(rng.normal(0, 0.08, shape)), 1.0)
        level = np.cumprod(jump, 0)
        for k in ("open", "high", "low", "close"):
            bars[k] = bars[k] * level
    made = base.sig_bars.like(bars)
    return B.replace(base, sig_bars=made, panel=V._panel_from(base.panel, made))


def _broken(spec: Strategy, settings: Settings, prep, r: engine.Result) -> list[dict]:
    """The rules that must hold on any prices at all, and where they did not."""
    out, p, t = [], prep.panel, r.trades
    say = lambda rule, bar, detail: out.append({"rule": rule, "date": str(p.dates[int(bar)].date()), "detail": detail})
    if (bad := ~np.isfinite(r.equity)).any():
        say("The account always has a value", np.argmax(bad), "It is not a number")
        return out
    if (r.equity <= 0).any() and settings.leverage <= 1:
        say("Without borrowing the account cannot go below zero", np.argmax(r.equity <= 0), f"{r.equity.min():,.0f}")
    cap = max(1.0, settings.leverage)
    over = r.gross_exposure > cap * 1.35 + 0.02  # held names can drift above what was bought
    if over.any() and not (t[:, engine.T_DIR] < 0).any():
        say(f"Never more than {cap:.0%} in the market", np.argmax(over), f"{r.gross_exposure.max():.0%}")
    if (most := spec.sizing.max_positions) and not spec.code.strip() and r.positions.max() > most:
        say(f"Never more than {most} positions", np.argmax(r.positions > most), f"{int(r.positions.max())}")
    if not len(t):
        return out
    late = t[:, engine.T_EXIT_BAR] < t[:, engine.T_ENTRY_BAR]
    if late.any():
        say("Nothing is sold before it is bought", t[late][0, engine.T_EXIT_BAR], p.symbols[int(t[late][0, engine.T_SYM])])
    early = t[:, engine.T_ENTRY_BAR] <= t[:, engine.T_SIGNAL_BAR]
    if early.any() and settings.fill == "next_open":
        say("A fill comes after its signal", t[early][0, engine.T_ENTRY_BAR], p.symbols[int(t[early][0, engine.T_SYM])])
    stop = spec.exits.stop
    if stop and not spec.code.strip():
        lost = -t[:, engine.T_DIR] * (t[:, engine.T_EXIT_PX] / t[:, engine.T_ENTRY_PX] - 1)
        k, e = t[:, engine.T_SYM].astype(int), t[:, engine.T_EXIT_BAR].astype(int)
        opened = -t[:, engine.T_DIR] * (p.open[e, k] / t[:, engine.T_ENTRY_PX] - 1)  # a gap goes past any stop
        ran = (lost > np.maximum(stop, opened) * 1.05 + 0.03) & (t[:, engine.T_REASON] != engine.R_OPEN)
        if ran.any():
            i = int(np.argmax(ran))
            say(f"A stop at {stop:.0%} ends the trade there", e[i], f"{p.symbols[k[i]]} lost {lost[i]:.0%}")
    return out


def random_prices(spec: Strategy, settings: Settings, each: int = 4) -> dict:
    """The strategy on made-up prices of five kinds. It may lose money there; it may not break its own rules, crash, or read ahead."""
    prep, rows = B.prepare(settings.model_copy(update={"symbols": settings.symbols[:20], "top_n": min(settings.top_n, 20)})), []
    for kind, name in WORLDS.items():
        found: dict[str, dict] = {}
        trades = 0
        for k in range(each):
            world = _world(prep, kind, np.random.default_rng([settings.seed, k, len(kind)]))
            try:
                r = B.simulate(spec, world, settings)
                broken = _broken(spec, settings, world, r)
                trades += len(r.trades)
                if k == 0 and not spec.code.strip() and B.repaint_check(spec, world, cuts=12)["changed"]:
                    broken.append({"rule": "It decides the same with later prices hidden", "date": None, "detail": "A signal changed"})
            except Exception as e:  # noqa: BLE001 a crash on odd prices is what this looks for
                broken = [{"rule": "It runs on any prices", "date": None, "detail": f"{str(e)[:200]}{f', line {e.line}' if getattr(e, 'line', None) else ''}"}]
            for b in broken:
                found.setdefault(b["rule"], b | {"times": 0})["times"] += 1
        rows.append({"kind": kind, "name": name, "runs": each, "trades": trades, "broken": list(found.values())})
    return {"worlds": rows, "ok": not any(r["broken"] for r in rows)}


# Faults on purpose ---------------------------------------------------------------------------------------------------------

_FLIP = {ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt, ast.Eq: ast.NotEq, ast.NotEq: ast.Eq}
_SUM = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult}
_SIGN = {ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==", ast.NotEq: "!=", ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.And: "and", ast.Or: "or"}


def _faults(code: str) -> list[tuple[int, str, str]]:
    """(line, what was changed, the changed code) for every small fault that can be made."""
    out, places = [], []
    for i, n in enumerate(ast.walk(ast.parse(code))):
        if isinstance(n, ast.Compare) and type(n.ops[0]) in _FLIP or isinstance(n, ast.BoolOp | ast.If) or isinstance(n, ast.BinOp) and type(n.op) in _SUM or isinstance(n, ast.Return) and n.value is not None or isinstance(n, ast.Constant) and type(n.value) in (int, float) and hasattr(n, "lineno"):
            places.append(i)
    for i in places:
        tree = ast.parse(code)
        n = next(x for k, x in enumerate(ast.walk(tree)) if k == i)
        line = n.lineno
        if isinstance(n, ast.Compare):
            a, b = type(n.ops[0]), _FLIP[type(n.ops[0])]
            n.ops[0], what = b(), f"{_SIGN[a]} became {_SIGN[b]}"
        elif isinstance(n, ast.BoolOp):
            a, b = type(n.op), ast.Or if isinstance(n.op, ast.And) else ast.And
            n.op, what = b(), f"{_SIGN[a]} became {_SIGN[b]}"
        elif isinstance(n, ast.BinOp):
            a, b = type(n.op), _SUM[type(n.op)]
            n.op, what = b(), f"{_SIGN[a]} became {_SIGN[b]}"
        elif isinstance(n, ast.If):
            n.test, what = ast.UnaryOp(ast.Not(), n.test), "The condition was turned round"
        elif isinstance(n, ast.Return):
            n.value, what = ast.Constant(None), "It returned nothing"
        else:
            old = n.value
            n.value, what = old + 1, f"{old} became {old + 1}"
        out.append((line, what, ast.unparse(ast.fix_missing_locations(tree))))
    return out


def on_purpose(files: dict[str, str], most: int = 60) -> dict:
    """Small faults put in the code one at a time. A fault that no test notices shows a line the tests do not look after."""
    now = strategy_tests.run(files)["tests"]
    if not now:
        raise ValueError("There are no tests yet")
    if any(t["status"] != "passed" for t in now):
        raise ValueError("The tests must pass first")
    todo = [(f, *x) for f, code in files.items() if f.endswith(".py") and not f.startswith("test_") and code.strip() for x in _faults(code)]
    if len(todo) > most:
        todo = [todo[i] for i in np.unique(np.linspace(0, len(todo) - 1, most).astype(int))]

    def seen(x) -> bool:
        return any(t["status"] != "passed" for t in strategy_tests.run({**files, x[0]: x[3]})["tests"])

    with ThreadPoolExecutor(3) as pool:
        got = list(pool.map(seen, todo))
    return {"made": len(todo), "noticed": sum(got), "missed": [{"file": f, "line": line, "what": what} for (f, line, what, _), g in zip(todo, got, strict=True) if not g]}


# What it reads, and what it must have -------------------------------------------------------------------------------------


def reads(spec: Strategy, settings: Settings) -> dict:
    """The fields, names and days a strategy leans on, and what would stop if one of them went."""
    text = {r: getattr(spec, r) for r in C.ROLES if getattr(spec, r).strip()}
    if spec.code.strip():
        text["main.py"] = spec.code
        text |= {k: v for k, v in spec.files.items() if k.endswith(".py")}
    fields = []
    for name, doc in formula.known().items():
        used = [where for where, t in text.items() if re.search(rf"\b{name}\b", t)]
        if used:
            fields.append({"field": name, "about": doc, "used": used, "own": name.startswith(own.PREFIX)})
    prep = B.prepare(settings)
    p, ok = prep.panel, np.isfinite(prep.panel.close)
    first, last = np.argmax(ok, 0), len(p.dates) - 1 - np.argmax(ok[::-1], 0)
    holes = [int((~ok[a:b, i]).sum()) for i, (a, b) in enumerate(zip(first, last, strict=True))]
    missing = [s for s in settings.symbols if s not in p.symbols]
    for f in fields:
        if f["own"] and (m := prep.sig_bars.get(f["field"])) is not None:
            f["known"] = float(np.isfinite(m).mean())
            seen = np.flatnonzero(np.isfinite(m).any(1))
            f["last"] = str(p.dates[seen[-1]].date()) if len(seen) else None
    names = [{"name": s, "from": str(p.dates[first[i]].date()), "to": str(p.dates[last[i]].date()), "holes": holes[i], "ended": bool(last[i] < len(p.dates) - 5)} for i, s in enumerate(p.symbols) if ok[:, i].any()]
    return {"fields": fields, "bars": C.warmup_bars(spec), "names": sorted(names, key=lambda x: (-x["holes"], x["name"]))[:200], "of": len(names), "missing": missing, "from": str(p.dates[0].date()), "to": str(p.dates[-1].date()), "data": data.data_version()}


MUST = {"stop": "Every trade has a stop", "costs": "Costs are on", "tests": "It has tests, and they pass", "idea": "The idea is written down", "cap": "No name above a quarter of the account", "limits": "A drawdown limit is set", "next": "Fills come after the signal"}


def lacks(spec: Strategy, settings: Settings, must: list[str], ideas: int = 0) -> list[dict]:
    """Which of a project's own rules a strategy breaks."""
    x, code = spec.exits, spec.code
    has = {"stop": lambda: bool(x.stop or x.stop_atr or x.trail) or bool(re.search(r"\b(stop_order|trailing_stop_order|bracket|stop_limit_order)\s*\(", code)),
           "costs": lambda: any(getattr(settings.costs, k) for k in ("commission_bps", "commission_share", "commission_min", "slippage_bps", "slippage_range", "spread", "impact")),
           "tests": lambda: bool(rows := strategy_tests.run(spec.project_files())["tests"]) and all(t["status"] == "passed" for t in rows),
           "idea": lambda: ideas > 0 or len(spec.hypothesis.strip()) >= 20,
           "cap": lambda: 0 < spec.risk.max_position <= 0.25 or not code.strip() and spec.sizing.mode == "equal" and spec.sizing.max_positions >= 4,
           "limits": lambda: spec.risk.max_drawdown > 0,
           "next": lambda: settings.fill != "same_close"}
    return [{"rule": k, "text": MUST[k]} for k in must if k in MUST and not has[k]()]
