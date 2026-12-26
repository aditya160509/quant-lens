"""A quick look at a pattern: how often it was followed by a rise, against how often any date was."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from ._series import ours
from .base import Answer, Cannot, Frame, In, hand, num, p_text, study


def _after(up: np.ndarray, total: np.ndarray, hit: np.ndarray) -> tuple[float, float]:
    return float(up[hit].mean()), float(total[hit].mean())


@study("quick_look", "timeseries", "One series", "How often did it rise after this?", "Conditional frequency against the base rate, circular-shift test", (
    In("name", "Share or factor", "text", "SPY"),
    In("what", "After", "choice", "down", (("down", "This many falls in a row"), ("up", "This many rises in a row"), ("low", "A fall of at least"), ("high", "A rise of at least"), ("worst", "Its lowest close in"), ("best", "Its highest close in"))),
    In("n", "How many", "number", 5, lo=1, hi=250, step=1, when=("what", ("down", "up"))),
    In("size", "How much, %", "number", 5, lo=0.5, hi=50, step=0.5, when=("what", ("low", "high"))),
    In("back", "This many rows", "number", 250, lo=5, hi=1000, step=5, when=("what", ("worst", "best"))),
    In("ahead", "Then look ahead", "number", 5, lo=1, hi=250, step=1), In("every", "How often", "choice", "day", (("day", "Every day"), ("week", "Every week"), ("month", "Every month")))), needs_data=False,
    words="pattern streak consecutive down days winning streak win rate base rate seasonality quick rebound drawdown 52 week high", mistakes=("Quoting how often it rose without how often it rises anyway.", "Trying patterns until one works, and showing that one."))
def quick_look(f: Frame, o: dict[str, Any], a: Answer) -> None:
    """Finds every date with the pattern and counts what came next. Beside it stands the same count for all dates, because shares rise on most days anyway. It counts as a try like any other."""
    z = ours([str(o["name"]).strip()], o["every"], "ret")
    z.d = z.d.dropna()
    name, r = z.d.columns[0], z.d.iloc[:, 0].to_numpy(float) / 100
    m, h, n = len(r), int(o["ahead"]), int(o["n"])
    if m < 100:
        raise Cannot(f"{name} has {m} rows. At least 100 are needed")
    level = np.cumsum(np.log1p(r))
    s = pd.Series(r)
    kind = o["what"]
    if kind in ("down", "up"):
        hit = ((s < 0) if kind == "down" else (s > 0)).rolling(n).sum().to_numpy() == n
        said = f"{n} {'falls' if kind == 'down' else 'rises'} in a row" if n > 1 else f"a {'fall' if kind == 'down' else 'rise'}"
    elif kind in ("low", "high"):
        hit = r <= -o["size"] / 100 if kind == "low" else r >= o["size"] / 100
        said = f"a {'fall' if kind == 'low' else 'rise'} of {o['size']:g}% or more"
    else:
        w = pd.Series(level).rolling(int(o["back"]))
        hit = level <= w.min().to_numpy() if kind == "worst" else level >= w.max().to_numpy()
        said = f"its {'lowest' if kind == 'worst' else 'highest'} close in {int(o['back'])} rows"
    if m <= h + 50:
        raise Cannot(f"There are {m} rows, too few to look {h} ahead")
    hit = np.nan_to_num(hit).astype(bool)[:-h]
    total = np.expm1(level[h:] - level[:-h])
    up = (total > 0).astype(float)
    # Dates that share the days ahead are one event; the first of each spell stands for it
    where, own, last = np.flatnonzero(hit), [], -h
    for i in where:
        if i - last >= h:
            own.append(i)
            last = i
    if len(own) < 5:
        raise Cannot(f"{said[0].upper()}{said[1:]} came {len(own)} separate times, too few to count. Ask for something less rare")
    share, mean = _after(up, total, hit)
    base, usual = float(up.mean()), float(total.mean())
    # Slide the pattern along the series: spells stay spells, only the link with what followed is broken
    turn = np.conj(np.fft.rfft(hit.astype(float)))
    luck = lambda v: np.fft.irfft(np.fft.rfft(v) * turn, len(v))[1:] / hit.sum()  # noqa: E731
    shares, means = luck(up), luck(total)
    p = float((1 + (np.abs(shares - base) >= abs(share - base) - 1e-12).sum()) / len(up))
    pm = float((1 + (np.abs(means - usual) >= abs(mean - usual) - 1e-15).sum()) / len(up))
    lo, hi = share - float(np.quantile(np.abs(shares - base), 0.95)), share + float(np.quantile(np.abs(shares - base), 0.95))
    unit = f"{h} {o['every']}{'s' if h > 1 else ''}"
    better = share > base
    clear = min(p, pm) < 0.025
    a.said = f"After {said}, {name} was higher {unit} later {share:.0%} of the time. On any date it is {base:.0%}. " + (f"The gap is more than chance would give ({p_text(min(1.0, 2 * min(p, pm)))})." if clear else "A gap that size could be chance.") + f" It came {len(own)} separate times."
    a.write = f"Following {said} ({int(hit.sum())} dates, {len(own)} non-overlapping), {name} rose over the next {unit} in {share:.1%} of cases against an unconditional {base:.1%} ({p_text(p)}, circular-shift test); the mean return was {num(mean * 100)}% against {num(usual * 100)}% ({p_text(pm)})."
    a.table("counts", f"The next {unit}", [("what", "", "text"), ("n", "Dates", "n"), ("up", "Higher", "pct"), ("mean", "Average (%)", "d2"), ("mid", "Middle (%)", "d2"), ("low", "One in ten below (%)", "d2"), ("high", "One in ten above (%)", "d2")],
            [{"what": w, "n": int(k.sum()), "up": float(up[k].mean()), "mean": float(total[k].mean()) * 100, "mid": float(np.median(total[k])) * 100, "low": float(np.quantile(total[k], 0.1)) * 100, "high": float(np.quantile(total[k], 0.9)) * 100} for w, k in ((f"After {said}", hit), ("Any date", np.ones(len(up), bool)))], f"Range for the share: {lo:.0%} to {hi:.0%}.")
    a.chart("gap", f"The next {unit}, in %", "spread", groups=[{"label": f"After {said}", "values": (total[hit] * 100)[:3000]}, {"label": "Any date", "values": (total[:: max(1, len(total) // 3000)] * 100)}], xlabel="%")
    half = len(up) // 2
    two = [(w, k) for w, k in (("First half", np.arange(len(up)) < half), ("Second half", np.arange(len(up)) >= half)) if (hit & k).sum() >= 5]
    if len(two) == 2:
        gaps = [float(up[hit & k].mean() - up[k].mean()) for _, k in two]
        a.check("The same in both halves", gaps[0] * gaps[1] > 0, f"Against any date: {gaps[0]:+.0%} in the first half, {gaps[1]:+.0%} in the second.", "" if gaps[0] * gaps[1] > 0 else "It changed sides, so do not count on it.")
    a.check("Enough separate times", len(own) >= 30, f"It came {len(own)} times that do not share days.", "" if len(own) >= 30 else "A handful of times can point anywhere.")
    a.check("It was chosen before looking", None, "One pattern in twenty looks clear by luck.", "Say how many you tried. The Home page keeps count.")
    a.fact("share", "Higher after it", share, "pct")
    a.fact("base", "Higher after any date", base, "pct")
    a.fact("p", "p, both looked at", min(1.0, 2 * min(p, pm)), "p")
    a.fact("times", "Separate times", len(own), "n")
    a.limits = ["What followed in the past need not follow again.", "Costs are not taken off."] + ([f"The {'rise' if better else 'fall'} may come from what else was going on at those times."] if clear else [])
    hand("series", lambda: pd.DataFrame({"date": z.d.index, "ret": r, "hit": np.r_[hit, np.zeros(h, bool)].astype(int)}))
    a.code = f"""import pandas as pd, numpy as np
d = pd.read_csv("series.csv")  # each row's return, and 1 where the pattern was complete
h = {h}
level = np.log1p(d.ret).cumsum().to_numpy()
up, hit = level[h:] > level[:-h], d.hit.to_numpy()[:-h] == 1
print(up[hit].mean(), up.mean())
moved = np.array([up[np.roll(hit, k)].mean() for k in range(1, len(hit))])
print((1 + (abs(moved - up.mean()) >= abs(up[hit].mean() - up.mean()) - 1e-12).sum()) / len(hit))"""
    a.sources = ["Politis, D. N., & Romano, J. P. (1992). A circular block-resampling procedure for stationary data. In Exploring the Limits of Bootstrap, 263-270."]
