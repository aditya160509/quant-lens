"""What a Python script for the chart can say. This file is run inside the sandboxed child, next to the reader's code, and hands back what was drawn in the same terms as our other scripts."""

import math
import re
from types import SimpleNamespace

import numpy as np
import pandas as pd

BLUE, GREEN, RED, GREY = "#2962ff", "#089981", "#f23645", "#787b86"
NAMED = {"blue": BLUE, "green": GREEN, "red": RED, "grey": GREY, "gray": GREY, "orange": "#ff9800", "purple": "#7e57c2", "yellow": "#fdd835", "teal": "#00897b", "pink": "#e91e63", "white": "#ffffff", "black": "#000000", "aqua": "#00bcd4"}
STYLES = {"line": "line", "step": "step", "area": "area", "histogram": "histogram", "columns": "columns", "dots": "circles", "crosses": "cross"}
SOURCES = ["open", "high", "low", "close", "hl2", "hlc3", "ohlc4", "volume"]


class Sheet:
    """One run: the bars, the settings asked for, and everything drawn."""

    def __init__(self, job: dict):
        b = job["bars"]
        at = pd.to_datetime(np.array(b["t"], dtype="int64"), unit="ms")
        self.t, self.n, self.given = np.array(b["t"], dtype="int64"), len(b["t"]), job.get("inputs") or {}
        s = {k: pd.Series(np.array(b[k[0]], dtype=float), index=at, name=k) for k in ("open", "high", "low", "close", "volume")}
        s |= {"hl2": (s["high"] + s["low"]) / 2, "hlc3": (s["high"] + s["low"] + s["close"]) / 3, "ohlc4": (s["open"] + s["high"] + s["low"] + s["close"]) / 4}
        self.prices, self.at = s, at
        self.said = {"title": "Untitled", "short": None, "overlay": False, "precision": None}
        self.asked, self.series, self.fills, self.levels, self.labels, self.backs, self.tints, self.offers, self.plots = [], [], [], [], [], [], [], [], []

    def line(self, x) -> pd.Series:
        if isinstance(x, pd.Series) and len(x) == self.n:
            return pd.Series(x.to_numpy(dtype=float, na_value=np.nan), index=self.at)
        if np.isscalar(x):
            return pd.Series(float(x), index=self.at)
        a = np.asarray(x, dtype=float).ravel()
        if len(a) != self.n:
            raise ValueError(f"This has {len(a)} values and the chart has {self.n} bars")
        return pd.Series(a, index=self.at)

    def true(self, x) -> np.ndarray:
        return np.nan_to_num(self.line(x).to_numpy()) != 0

    def colour(self, c, fade: float = 0) -> str:
        c = NAMED.get(str(c).lower(), str(c))
        if not re.fullmatch(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?", c):
            raise ValueError(f"There is no colour called {c}")
        return c[:7] + f"{round(255 * (1 - fade / 100)):02x}" if fade else c


def fill_in(names: dict, job: dict) -> Sheet:
    """Puts everything a script can use into its names."""
    k = Sheet(job)
    pane = lambda over: "price" if (over if over is not None else k.said["overlay"]) else "own"

    def title(name: str, short: str | None = None, overlay: bool = False, precision: int | None = None) -> None:
        k.said.update(title=str(name), short=short, overlay=bool(overlay), precision=precision)

    def ask(kind: str, name: str, value, **more):
        key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") or f"in_{len(k.asked)}"
        k.asked.append({"key": key, "kind": kind, "title": name, "defval": value} | {a: v for a, v in more.items() if v is not None})
        return k.given.get(key, value)

    number = lambda f: lambda name, value, low=None, high=None, step=None, group=None, tip=None: f(ask("int" if f is int else "float", name, f(value), min=low, max=high, step=step, group=group, tooltip=tip))
    param = SimpleNamespace(
        int=number(int), float=number(float), bool=lambda name, value=True, group=None: bool(ask("bool", name, bool(value), group=group)),
        choice=lambda name, options, value=None, group=None: ask("string", name, value if value is not None else options[0], options=[str(o) for o in options], group=group),
        text=lambda name, value="", group=None: str(ask("string", name, str(value), group=group)), color=lambda name, value="blue", group=None: ask("color", name, k.colour(value), group=group),
        price=lambda name="Source", value="close", group=None: k.prices[ask("source", name, value, options=SOURCES, group=group)])

    def plot(x, name: str = "Plot", color="blue", width: float = 1, style: str = "line", offset: int = 0, overlay: bool | None = None, base: float = 0) -> str:
        if style not in STYLES:
            raise ValueError(f"A plot can be {', '.join(STYLES)}")
        v = k.line(x).to_numpy()
        many = not isinstance(color, str)
        colours = [None if c is None or (isinstance(c, float) and math.isnan(c)) else k.colour(c) for c in color] if many else []
        main = next((c for c in reversed(colours) if c), BLUE) if many else k.colour(color)
        sid = f"s{len(k.series)}"
        value = lambda i: None if not (0 <= i < k.n) or not math.isfinite(v[i]) else float(v[i])
        step = int(k.t[-1] - k.t[-2]) if k.n > 1 else 86_400_000
        times = [int(t) for t in k.t] + [int(k.t[-1]) + step * (i + 1) for i in range(max(0, offset))]
        points = [{"time": t, "value": value(i - offset)} | ({"color": colours[i - offset]} if many and 0 <= i - offset < k.n and colours[i - offset] and colours[i - offset] != main else {}) for i, t in enumerate(times)]
        k.series.append({"id": sid, "title": str(name), "paneId": pane(overlay), "kind": STYLES[style], "points": points, "style": {"color": main, "width": max(1, min(4, width)), "lineStyle": "solid"} | ({"base": base} if style in ("area", "histogram", "columns") else {})})
        k.plots.append({"title": str(name), "kind": "plot", "color": main, "width": width})
        return sid

    def level(y: float, name: str = "Level", color="grey", width: float = 1, dash: bool = True) -> str:
        sid = f"s{len(k.series)}"
        k.levels.append({"id": f"h{len(k.levels)}", "paneId": pane(None), "price": float(y), "color": k.colour(color), "lineStyle": "dashed" if dash else "solid", "width": width})
        k.series.append({"id": sid, "title": str(name), "paneId": pane(None), "kind": "line", "visible": False, "display": {"pane": False, "priceScale": False, "legend": False, "dataWindow": False}, "points": [{"time": int(t), "value": float(y)} for t in k.t], "style": {"color": k.colour(color), "width": 1, "lineStyle": "solid"}})
        k.plots.append({"title": str(name), "kind": "level", "color": k.colour(color), "width": width})
        return sid

    def fill(a: str, b: str, color="blue", fade: float = 85, where=None) -> None:
        f = {"id": f"f{len(k.fills)}", "paneId": pane(None), "fromSeriesId": a, "toSeriesId": b}
        if where is None:
            k.fills.append(f | {"color": k.colour(color, fade)})
        else:
            c = k.colour(color, fade)
            k.fills.append(f | {"colors": [c if on else None for on in k.true(where)]})

    def mark(when, text: str = "", color="blue", where: str = "below", shape: str | None = None) -> None:
        under = where == "below"
        c = k.colour(color)
        name = f"Marks {len([p for p in k.plots if p['kind'] == 'shape']) + 1}"
        k.plots.append({"title": text or name, "kind": "shape", "color": c, "width": 1})
        for i in np.flatnonzero(k.true(when))[-1500:]:
            k.labels.append({"id": f"m{len(k.plots)}_{i}", "paneId": pane(None), "xloc": "bar_index", "x": int(i), "y": 0, "yloc": "belowbar" if under else "abovebar", "size": "small", "textAlign": "center", "fontFamily": "default", "color": c, "textColor": "#ffffff", "text": text or None, "style": ("label_up" if under else "label_down") if text else shape or ("triangleup" if under else "triangledown")})

    def background(when, color="blue", fade: float = 88) -> None:
        on, c, i = k.true(when), k.colour(color, fade), 0
        while i < k.n:
            if on[i]:
                j = i
                while j + 1 < k.n and on[j + 1]:
                    j += 1
                k.backs.append({"id": f"b{len(k.backs)}", "paneId": pane(None), "from": int(k.t[i]), "to": int(k.t[min(j + 1, k.n - 1)]) if j + 1 < k.n else int(k.t[-1]) + int(k.t[-1] - k.t[-2]), "color": c})
                i = j
            i += 1

    def bars(when, color="blue") -> None:
        c = k.colour(color)
        k.tints.extend({"time": int(k.t[i]), "color": c} for i in np.flatnonzero(k.true(when)))

    def alert(when, name: str = "Alert", text: str = "") -> None:
        k.offers.append({"title": str(name), "text": str(text or name), "hits": [int(i) for i in np.flatnonzero(k.true(when))]})

    s = k.line
    sma = lambda x, n: s(x).rolling(int(n)).mean()

    def ema(x, n):
        x, n = s(x), int(n)
        y = x.copy()
        first = x.first_valid_index()
        if first is None or x.loc[first:].size < n:
            return x * np.nan
        a = x.loc[first:]
        seeded = a.copy()
        seeded.iloc[: n - 1] = np.nan
        seeded.iloc[n - 1] = a.iloc[:n].mean()
        y[:] = np.nan
        y.loc[first:] = seeded.ewm(alpha=2 / (n + 1), adjust=False).mean().where(seeded.notna().cummax())
        return y

    def rma(x, n):
        x, n = s(x), int(n)
        first = x.first_valid_index()
        y = x * np.nan
        if first is None or x.loc[first:].size < n:
            return y
        a = x.loc[first:].copy()
        a.iloc[n - 1], a.iloc[: n - 1] = a.iloc[:n].mean(), np.nan
        y.loc[first:] = a.ewm(alpha=1 / n, adjust=False).mean().where(a.notna().cummax())
        return y

    def wma(x, n):
        w = np.arange(1, int(n) + 1, dtype=float)
        a = s(x).to_numpy()
        out = np.full(k.n, np.nan)
        if k.n >= len(w):
            out[len(w) - 1:] = np.convolve(np.nan_to_num(a), w[::-1] / w.sum(), "valid")
            out[s(x).rolling(int(n)).count().to_numpy() < n] = np.nan
        return s(out)

    change = lambda x, n=1: s(x).diff(int(n))
    highest = lambda x, n: s(x).rolling(int(n)).max()
    lowest = lambda x, n: s(x).rolling(int(n)).min()
    stdev = lambda x, n: s(x).rolling(int(n)).std(ddof=0)

    def tr():
        w = k.prices["close"].shift()
        return pd.concat([k.prices["high"] - k.prices["low"], (k.prices["high"] - w).abs(), (k.prices["low"] - w).abs()], axis=1).max(axis=1)

    def rsi(x, n=14):
        d = change(x)
        up, down = rma(d.clip(lower=0), n), rma(-d.clip(upper=0), n)
        return (100 - 100 / (1 + up / down)).where(down != 0, 100.0).where(up.notna())

    def macd(x, fast=12, slow=26, signal=9):
        m = ema(x, fast) - ema(x, slow)
        g = ema(m, signal)
        return m, g, m - g

    def bb(x, n=20, mult=2.0):
        m, d = sma(x, n), stdev(x, n) * mult
        return m, m + d, m - d

    crossover = lambda a, b: (s(a) > s(b)) & (s(a).shift() <= s(b).shift())
    crossunder = lambda a, b: (s(a) < s(b)) & (s(a).shift() >= s(b).shift())
    stoch = lambda n=14: 100 * (k.prices["close"] - lowest(k.prices["low"], n)) / (highest(k.prices["high"], n) - lowest(k.prices["low"], n))

    def vwap():
        day = pd.Series(k.at.normalize(), index=k.at)
        v = k.prices["volume"]
        return (k.prices["hlc3"] * v).groupby(day.to_numpy()).cumsum() / v.groupby(day.to_numpy()).cumsum()

    names.update(k.prices, time=k.at, n=k.n, np=np, pd=pd, symbol=job.get("symbol", ""), interval=job.get("tf", ""), title=title, param=param, plot=plot, level=level, fill=fill, mark=mark, background=background, bars=bars, alert=alert,
                 sma=sma, ema=ema, rma=rma, wma=wma, change=change, highest=highest, lowest=lowest, stdev=stdev, tr=tr, atr=lambda n=14: rma(tr(), n), rsi=rsi, macd=macd, bb=bb, stoch=stoch, vwap=vwap, crossover=crossover, crossunder=crossunder, where=lambda c, a, b: s(np.where(k.true(c), a, b)), colours=lambda c, a, b: [a if on else b for on in k.true(c)])
    return k


def answer(k: Sheet) -> dict:
    return {"ok": True, "kind": "indicator", "title": k.said["title"], "short": k.said["short"], "overlay": k.said["overlay"], "precision": k.said["precision"], "asked": k.asked, "props": [], "offers": k.offers, "alarms": [], "notes": [], "warnings": [], "report": None, "usesView": False, "plots": k.plots,
            "drawn": {"series": k.series, "fills": k.fills, "backgrounds": k.backs, "priceLines": k.levels, "lines": [], "boxes": [], "labels": k.labels, "polylines": [], "linefills": [], "tables": [], "barColors": k.tints}}
