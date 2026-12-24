"""Is choosing a setting worth it, which one, and how often to choose again: worked out from the equity lines a sweep already has.

Nothing here runs a backtest. Every walk-forward figure uses only bars before the moment of choosing; the setting is then held on the bars after it.
"""

from __future__ import annotations

import itertools
import math

import numpy as np
import pandas as pd
from scipy.spatial import cKDTree

from app.services.shared import metrics as M

from . import validate

RULES = {"plateau": "Plateau", "highest": "Highest", "top_ten": "Middle of the top ten", "together": "Best tenth together"}
EVERY = {0: "Never", 12: "Yearly", 6: "Half-yearly", 3: "Quarterly", 1: "Monthly"}  # months between choices
PAST = {252: "1 year", 504: "2 years", 756: "3 years", 1260: "5 years", 0: "All"}  # sessions looked back on
USUAL = (12, 756)
FADE = ((0, 3), (3, 6), (6, 12), (12, 24))  # months since choosing
SETTINGS = 1_500  # settings studied; a larger sweep is thinned evenly by rank so good and bad ones stay in proportion
MONTH = 21


class Panel:
    """Daily returns of every setting, with running sums so the Sharpe of all of them over any stretch costs one subtraction."""

    def __init__(self, equity: np.ndarray, params: np.ndarray):
        self.r = (equity[:, 1:] / equity[:, :-1] - 1).astype(np.float64)
        zero = np.zeros((len(self.r), 1))
        self.s1, self.s2 = np.hstack([zero, np.cumsum(self.r, 1)]), np.hstack([zero, np.cumsum(self.r**2, 1)])
        self.x = params
        self.near = cKDTree(params).query(params, min(len(params), 2 * params.shape[1] + 3))[1].reshape(len(params), -1)

    def sharpe(self, a: int, b: int) -> np.ndarray:
        n = b - a
        mean = (self.s1[:, b] - self.s1[:, a]) / n
        var = np.maximum((self.s2[:, b] - self.s2[:, a]) / n - mean**2, 0) * n / max(1, n - 1)
        return np.where(var > 1e-16, mean / np.sqrt(np.where(var > 1e-16, var, 1)) * math.sqrt(M.ANN), 0.0)

    def pick(self, rule: str, score: np.ndarray) -> np.ndarray:
        """The setting, or settings held together, that a rule takes from one set of scores."""
        if rule == "highest":
            return np.array([int(np.argmax(score))])
        if rule == "top_ten":
            top = np.argsort(-score, kind="stable")[:10]
            return top[[int(np.argmin(np.abs(self.x[top] - np.median(self.x[top], 0)).sum(1)))]]
        hood = np.median(score[self.near], 1)
        return np.array([int(np.argmax(hood))]) if rule == "plateau" else np.argsort(-hood, kind="stable")[: max(3, len(score) // 10)]


def stats(r: np.ndarray) -> dict:
    """Sharpe, growth, worst fall and the t-statistic of the mean for one line of daily returns."""
    if len(r) < 20:
        return {"sharpe": None, "cagr": None, "max_drawdown": None, "t": None}
    eq, sd = np.concatenate([[1.0], np.cumprod(1 + r)]), float(r.std(ddof=1))
    s = float(r.mean() / sd * math.sqrt(M.ANN)) if sd > 1e-9 else None
    return {"sharpe": s, "cagr": float(eq[-1] ** (M.ANN / len(r)) - 1) if eq[-1] > 0 else None, "max_drawdown": float((eq / np.maximum.accumulate(eq) - 1).min()), "t": s * math.sqrt(len(r) / M.ANN) if s is not None else None}


def _moments(dates: pd.DatetimeIndex, first: int, every: int) -> list[int]:
    """Return indexes at which the setting is chosen again: `first`, then the first session of every Nth month."""
    if not every:
        return [first]
    month = (dates.year * 12 + dates.month).to_numpy()
    turns = [i for i in range(first + 1, len(dates) - 1) if month[i] != month[i - 1] and (month[i] - month[first]) % every == 0]
    return [first, *turns]


def walk(p: Panel, dates: pd.DatetimeIndex, first: int, every: int, past: int, rule: str, gap: int = 0, switch: float = 0.0) -> tuple[np.ndarray, list[tuple[int, int, np.ndarray, float]]]:
    """Choose on the past, hold until the next choice, and join what followed. Returns the joined daily returns and each step."""
    at, out, steps = _moments(dates, first, every), np.zeros(p.r.shape[1] - first), []
    for b, c in zip(at, [*at[1:], p.r.shape[1]], strict=True):
        known = max(b - gap, 60)
        score = p.sharpe(max(0, known - past) if past else 0, known)
        idx = p.pick(rule, score)
        out[b - first:c - first] = p.r[idx, b:c].mean(0)
        if switch and steps and not np.array_equal(idx, steps[-1][2]):
            out[b - first] -= switch  # positions of the old setting are closed and the new one's opened
        steps.append((b, c, idx, float(score[idx].mean())))
    return out, steps


def _verdict(tuned: np.ndarray, present: np.ndarray, name: str) -> dict:
    """Tuning paid only if it beat the untouched setting by more than chance would, at the same risk."""
    a, b = (x / x.std(ddof=1) if x.std(ddof=1) > 1e-9 else x for x in (tuned, present))
    d = a - b
    t = float(d.mean() / d.std(ddof=1) * math.sqrt(len(d))) if d.std(ddof=1) > 1e-9 else 0.0
    state = "paid" if t >= 1.65 else "lost" if t <= -1.65 else "same"
    text = {"paid": f"Tuning paid: it beat {name} by more than chance", "lost": f"Tuning made it worse than {name}", "same": f"No clear gain from tuning over {name}"}[state]
    return {"state": state, "t": t, "text": text}


def _thin(dates: pd.DatetimeIndex, first: int, lines: dict[str, np.ndarray], points: int = 240) -> list[dict]:
    eq = {k: np.concatenate([[1.0], np.cumprod(1 + r)]) for k, r in lines.items()}
    n = len(next(iter(eq.values())))
    return [{"date": str(dates[first + i].date()), **{k: float(v[i]) for k, v in eq.items()}} for i in np.unique(np.linspace(0, n - 1, min(n, points)).astype(int))]


def _states(p: Panel, dates: pd.DatetimeIndex, first: int, benchmark: np.ndarray | None, rule: str, fixed: np.ndarray, switch: float) -> dict | None:
    """A setting of its own for a rising and a falling market, or a calm and a wild one. The state of a day is known at the close before it, and each state's
    setting is chosen once a year from that state's past days only. It earns its place only by beating one setting for all days."""
    if benchmark is None:
        return None
    b = pd.Series(benchmark).ffill().bfill()
    vol = b.pct_change().rolling(20).std()
    kinds = {"Market above or below its 200-day average": (b > b.rolling(200, min_periods=100).mean(), ("Above", "Below")),
             "Market calm or wild": (vol < vol.expanding(252).median(), ("Calm", "Wild"))}
    out = []
    for name, (state, words) in kinds.items():
        on = state.to_numpy()[:-1]  # known at the close before each return
        line, last, settings = np.zeros(p.r.shape[1] - first), None, {}
        for a, z in zip(at := _moments(dates, first, USUAL[0]), [*at[1:], p.r.shape[1]], strict=True):
            for v in (True, False):
                days = np.flatnonzero(on[:a] == v)
                if len(days) < 120:
                    settings[v] = p.pick(rule, p.sharpe(0, a))
                    continue
                r = p.r[:, days]
                sd = r.std(1)
                settings[v] = p.pick(rule, np.where(sd > 1e-9, r.mean(1) / np.where(sd > 1e-9, sd, 1) * math.sqrt(M.ANN), 0.0))
            for t in range(a, z):
                idx = settings[bool(on[t])]
                line[t - first] = p.r[idx, t].mean() - (switch if last is not None and not np.array_equal(idx, last) else 0)
                last = idx
        said = _verdict(line, fixed, "one setting for every day")
        out.append({**stats(line), "name": name, "t": said["t"], "better": said["state"] == "paid", "now": {w: [int(i) for i in settings[v][:1]] for w, v in zip(words, (True, False), strict=True)}, "days": float(on[first:].mean())})
    return {"kinds": out, "fixed": stats(fixed)["sharpe"]}


def _groups(p: Panel, score: np.ndarray, cut: int, hood: np.ndarray, keep: int = 6) -> list[dict]:
    """Good settings that behave alike, one for each: correlated above 0.8 on average over the searched part."""
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform

    top = np.argsort(-score, kind="stable")[:300]
    top = top[(score[top] > 0) & (p.r[top, :cut].std(1) > 1e-9)]
    if len(top) < 3:
        return []
    corr = np.corrcoef(p.r[top, :cut])
    label = fcluster(linkage(squareform(np.clip(1 - corr, 0, 2), checks=False), "average"), 0.2, "distance")
    out = []
    for g in np.unique(label):
        at = np.flatnonzero(label == g)
        out.append({"index": int(top[at[np.argmax(hood[top[at]])]]), "size": len(at), "at": int(at[np.argmax(hood[top[at]])])})
    out = sorted(out, key=lambda g: -hood[g["index"]])[:keep]
    for g in out:
        g["alike"] = float(corr[g["at"], out[0]["at"]])
    return out


def study(cells: list[dict], names: list[str], ranges: dict, dates: pd.DatetimeIndex, cut: int, present: tuple[dict, np.ndarray] | None, benchmark: np.ndarray | None,
          hurdle: float | None, plat: dict, rule: str = "plateau", gap: int = 0, switch: float = 0.0) -> dict:
    """Everything on this page that can be answered from the curves. `cells` carry `_equity`; `cut` is the first unseen bar."""
    ok = [c for c in cells if c["score"] is not None and c.get("_equity") is not None and len(c["_equity"]) == len(dates)]
    if len(ok) < 5 or len(dates) < 504:
        return {"status": "skipped", "reason": "needs 5 settings with a result and two years of prices"}
    if len(ok) > SETTINGS:
        order = sorted(ok, key=lambda c: -c["score"])
        ok = [order[i] for i in np.unique(np.linspace(0, len(order) - 1, SETTINGS).astype(int))]
    unit = lambda v, n: (v - ranges[n][0]) / (ranges[n][1] - ranges[n][0])
    x = np.array([[unit(c[n], n) for n in names] for c in ok])
    p = Panel(np.array([c["_equity"] for c in ok], dtype=np.float64), x)
    score, hood = np.array([c["score"] for c in ok]), np.array([c.get("neighbourhood", c["score"]) for c in ok])
    end, seen = p.r.shape[1], cut - 1 if cut < len(dates) else p.r.shape[1]
    params = lambda i: {n: ok[i][n] for n in names}
    now = present[1][1:].astype(np.float64) / present[1][:-1] - 1 if present is not None else None

    # Does tuning help: every rule re-chooses once a year on three years, against leaving it alone.
    first = int(min(756, max(252, end * 0.35)))
    lines, ways, usual = {}, [], {}
    for key, label in RULES.items():
        usual[key] = walk(p, dates, first, *USUAL, key, gap, switch)
        ways.append({"way": label, "key": key, "kind": "tuned", **stats(usual[key][0])})
    if now is not None:
        ways.append({"way": "Left alone", "key": "present", "kind": "still", **stats(now[first:])})
        lines["present"] = now[first:]
    after = p.sharpe(first, end)
    typical = int(np.argsort(after, kind="stable")[len(after) // 2])
    ways.append({"way": "A setting at random", "key": "typical", "kind": "still", **stats(p.r[typical, first:])})
    if benchmark is not None:
        b = pd.Series(benchmark).ffill().bfill().to_numpy(float)
        lines["hold"] = b[1:][first:] / b[:-1][first:] - 1
        ways.append({"way": "Buy and hold", "key": "hold", "kind": "hold", **stats(lines["hold"])})
    lines = {"tuned": usual[rule][0], **lines, "typical": p.r[typical, first:]}
    verdict = _verdict(lines["tuned"], lines.get("present", lines["typical"]), "the setting left alone" if now is not None else "a random setting")

    # Ways to pick one setting on the searched part, and what each did afterwards.
    region = np.flatnonzero([bool(c.get("plateau")) for c in ok])
    before = [tuple(params(int(i[0])).values()) for b, _, i, _ in usual["plateau"][1] if b <= seen]
    often = max(set(before), key=before.count) if before else None
    middle = int(np.argsort(score, kind="stable")[len(score) // 2])
    picks: list[dict] = []
    def add(key, label, idx, series=None, setting=None, note=None):
        r = series if series is not None else p.r[idx].mean(0)
        a, b = stats(r[:seen]), stats(r[seen:])
        picks.append({"key": key, "way": label, "setting": setting if setting is not None else params(int(idx[0])) if len(idx) == 1 else None, "settings": [params(int(i)) for i in idx[:24]] if len(idx) > 1 else None,
                      **{k: a[k] for k in ("sharpe", "cagr", "max_drawdown")}, **{f"unseen_{k}": b[k] for k in ("sharpe", "cagr", "max_drawdown")}, "note": note})
    centre, best = int(np.argmax(hood)), int(np.argmax(score))
    add("plateau", "Middle of the plateau", np.array([centre]))
    add("highest", "Highest", np.array([best]))
    if len(region) > 2:
        add("together", "Plateau held together", region[np.argsort(-hood[region], kind="stable")][:24], note=len(region))
    if often is not None:
        add("often", "Most often chosen", np.array([next(i for i, c in enumerate(ok) if tuple(c[n] for n in names) == often)]))
    if any("kept" in c for c in ok):
        add("sturdy", "Strongest on other pasts", np.array([int(np.argmax([c.get("kept", 0) * max(c["sharpe"] or 0, 0) for c in ok]))]))
    add("middle", "Middle of all settings", np.array([middle]))
    if now is not None:
        add("present", "Present", np.array([], int), series=now, setting=present[0])

    # What to expect: how far winners fell from the part they were picked on to the part they were not.
    fall = validate.pbo_detail(p.r[:, :seen].T)
    drop = max(0.0, float(np.mean([q["is_sharpe"] - q["oos_sharpe"] for q in fall["pairs"]]))) if fall else None
    r = p.r[centre, :seen]
    s, sd = float(p.sharpe(0, seen)[centre]), r.std()
    z = (r - r.mean()) / sd if sd > 1e-9 else r
    d = s / math.sqrt(M.ANN)
    error = math.sqrt(max(1 - float((z**3).mean()) * d + (float((z**4).mean()) - 1) / 4 * d * d, 1e-6) / max(1, len(r) - 1)) * math.sqrt(M.ANN)
    expect = {"searched": s, "drop": drop, "sharpe": None if drop is None else s - drop, "low": None if drop is None else s - drop - 1.645 * error, "high": None if drop is None else s - drop + 1.645 * error}

    spread = []
    for k in ("sharpe", "cagr", "max_drawdown", "profit_factor", "trades"):
        v = np.array([c[k] for c in ok if c.get(k) is not None], float)
        if len(v) >= 5 and ok[centre].get(k) is not None:
            q = np.percentile(v, [5, 25, 50, 75, 95])
            spread.append({"stat": k, **dict(zip(("p5", "p25", "p50", "p75", "p95"), map(float, q), strict=True)), "chosen": float(ok[centre][k]), "above": float((v < ok[centre][k]).mean())})

    # Search profile. The page compares each value with the user's own bar; these are the defaults.
    held = pd.Series(score).corr(pd.Series(p.sharpe(seen, end)), method="spearman") if end - seen > 60 else None
    deviation = float(score.std()) or 1e-9
    profile = [row for row in (
        {"key": "profitable", "check": "Settings that made money", "value": float(np.mean([(c["total_return"] or 0) > 0 for c in ok])), "bar": 0.6, "over": True, "unit": "pct"},
        {"key": "average", "check": "Average score", "value": float(score.mean()), "bar": 0.0, "over": True, "unit": "num"},
        {"key": "reach", "check": "Best, in deviations from the average", "value": float((score.max() - score.mean()) / deviation), "bar": 3.0, "over": False, "unit": "num"},
        {"key": "rough", "check": "Jump between neighbours, in deviations", "value": float(np.median(np.abs(score - hood)) / deviation), "bar": 0.5, "over": False, "unit": "num"},
        {"key": "held", "check": "Good settings stayed good, rank correlation", "value": None if held is None or not math.isfinite(held) else float(held), "bar": 0.2, "over": True, "unit": "num"},
        {"key": "pbo", "check": "Chance the search is overfit", "value": fall["pbo"] if fall else None, "bar": 0.3, "over": False, "unit": "pct"},
        {"key": "luck", "check": "Best Sharpe above luck alone", "value": None if hurdle is None else float(p.sharpe(0, seen).max() - hurdle), "bar": 0.0, "over": True, "unit": "num"},
    ) if row["value"] is not None]

    groups = [{"setting": params(g["index"]), "size": g["size"], "alike": g["alike"], "sharpe": float(p.sharpe(0, seen)[g["index"]]), "unseen_sharpe": float(p.sharpe(seen, end)[g["index"]]) if end - seen > 60 else None}
              for g in _groups(p, score, seen, hood)]

    # A parameter earns its place if choosing it, year by year, beat keeping it where it is.
    worth = []
    free = stats(usual[rule][0])["sharpe"]
    for j, n in enumerate(names):
        at = present[0].get(n) if present is not None else ok[centre][n]
        fixed = min({c[n] for c in ok}, key=lambda v: abs(v - at))
        rows = np.flatnonzero([c[n] == fixed for c in ok])
        if len(rows) == len(ok) or len(rows) < (1 if len(names) == 1 else 4) or free is None:
            continue
        kept = p.r[rows[0], first:] if len(rows) == 1 else walk(Panel(np.array([ok[i]["_equity"] for i in rows], dtype=np.float64), np.delete(x[rows], j, 1) if len(names) > 1 else x[rows]), dates, first, *USUAL, rule, gap, switch)[0]
        frozen = stats(kept)["sharpe"]
        if frozen is not None:
            worth.append({"parameter": n, "at": fixed, "gain": free - frozen, "searched": free, "frozen": frozen})

    # How often to choose again, and on how much past: every pair traded over the same bars.
    schedule, curves, steps = [], {}, []
    for every in EVERY:
        for past in PAST:
            joined, moves = walk(p, dates, first, every, past, rule, gap, switch)
            key = f"{every}:{past}"
            schedule.append({"key": key, "every": every, "past": past, **stats(joined), "changes": sum(not np.array_equal(a[2], b[2]) for a, b in itertools.pairwise(moves))})
            curves[key] = [round(float(v), 4) for v in np.concatenate([[1.0], np.cumprod(1 + joined)])[np.unique(np.linspace(0, len(joined), 120).astype(int))]]
            steps += [{"key": key, "from": str(dates[b].date()), "to": str(dates[c].date()), **params(int(i[0])), "searched_sharpe": before_, "unseen_sharpe": stats(joined[b - first:c - first])["sharpe"]} for b, c, i, before_ in moves]
    table = np.array([row["sharpe"] if row["sharpe"] is not None else np.nan for row in schedule]).reshape(len(EVERY), len(PAST))
    around = np.array([[np.nanmean(table[max(0, i - 1):i + 2, max(0, j - 1):j + 2]) for j in range(len(PAST))] for i in range(len(EVERY))])
    solid = (table + around) / 2  # a good cell among good ones, not a lone one
    i, j = np.unravel_index(int(np.nanargmax(solid)), solid.shape)
    every, past = list(EVERY)[i], list(PAST)[j]
    low = np.unravel_index(int(np.nanargmin(table)), table.shape)
    # The best of 25 beats the worst of 25 by luck alone, so the bar is higher than for one comparison.
    apart = _verdict(walk(p, dates, first, every, past, rule, gap, switch)[0], walk(p, dates, first, list(EVERY)[low[0]], list(PAST)[low[1]], rule, gap, switch)[0], "")["t"]

    states = _states(p, dates, first, benchmark, rule, usual[rule][0], switch)

    typical_all = []
    for lo, hi in FADE:
        gaps = []
        for b in _moments(dates, first, 3):
            a_, b_ = b + lo * MONTH, b + hi * MONTH
            if b_ > end:
                break
            idx = p.pick(rule, p.sharpe(max(0, b - past) if past else 0, b))
            got = stats(p.r[idx, a_:b_].mean(0))["sharpe"]
            if got is not None:
                gaps.append(got - float(np.median(p.sharpe(a_, b_))))
        if gaps:
            typical_all.append({"months": f"{lo} to {hi}", "gain": float(np.mean(gaps)), "share": float(np.mean([g > 0 for g in gaps])), "tries": len(gaps)})

    for kind in (states or {}).get("kinds", []):
        kind["now"] = {w: params(i[0]) for w, i in kind["now"].items()}

    latest = p.pick(rule, p.sharpe(max(0, end - past) if past else 0, end))
    today = {"setting": params(int(latest[0])), "count": len(latest), "due": str((dates[-1] + pd.DateOffset(months=every)).date()) if every else None, "as_of": str(dates[-1].date())}
    years = sorted({int(y) for y in dates.year})
    bounds = [(y, np.flatnonzero(dates[1:].year == y)) for y in years]
    bounds = [(y, a[0], a[-1] + 1) for y, a in bounds if len(a) > 120]
    by_year = np.array([p.sharpe(a, b) for _, a, b in bounds]).T if bounds else np.zeros((len(ok), 0))
    return {"status": "ok", "rule": rule, "rule_label": RULES[rule], "from": str(dates[first].date()), "verdict": verdict, "ways": ways, "lines": _thin(dates, first, lines), "picks": picks, "expect": expect, "spread": spread,
            "profile": profile, "pbo": fall["pbo"] if fall else None, "groups": groups, "worth": worth,
            "schedule": schedule, "schedule_dates": [str(dates[first + int(k)].date()) for k in np.unique(np.linspace(0, end - first, 120).astype(int))], "schedule_curves": curves, "steps": steps,
            "advice": {"every": every, "past": past, "key": f"{every}:{past}", "sharpe": float(table[i, j]), "around": float(around[i, j]), "clear": apart >= 3}, "every": {str(k): v for k, v in EVERY.items()}, "past": {str(k): v for k, v in PAST.items()},
            "fade": typical_all, "states": states, "gap": gap, "switch": switch, "today": today,
            "years": [y for y, _, _ in bounds], "by_year": [{"trial": c["trial"], **params(k), "v": [round(float(v), 3) for v in by_year[k]]} for k, c in enumerate(ok)]}
