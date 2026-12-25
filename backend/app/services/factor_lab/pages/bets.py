"""Exposure: which factors am I betting on, and did they pay?"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core import build as B
from ..core import record, statements
from ..core.scores import Scores
from ..core.statements import Statements, ranks
from .base import (
    DATE,
    INPUTS,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    inp,
    library,
    lines,
    market,
    out,
    published,
)
from .shelf import MODELS

INPUTS["exposure"] = (
    inp("What", "portfolio_id", "Portfolio", "", kind="text"), inp("What", "list", "Or tickers", "", kind="text", help="AAPL 40, MSFT 60"),
    inp("Returns", "model", "Against", "ff6", kind="choice", choices=(*((k, n) for k, (n, _) in MODELS.items()), ("aqr", "Market, size, value now, momentum, quality, low beta"), ("here", "Factors built here"), ("long", "Long-only factors built here"), ("own", "My own list"))),
    inp("Returns", "factors", "My list", "french:Mkt-RF, french:Mom, aqr:QMJ", kind="text", needs=("model", "own")), inp("Returns", "days", "Days", 1260, 252, 7560, 21, unit="days"),
)
AQR = ("french:Mkt-RF", "french:SMB", "aqr:HML Devil", "french:Mom", "aqr:QMJ", "aqr:BAB")


def headline(c: Ctx, d: dict) -> str:
    r, s = d.get("fe_returns"), d.get("fe_styles")
    if r:
        sure = [("towards " if up else "against ") + name for name, up in r["leans"] if name != "Market"][:2]
        lean = f"It leans {' and '.join(sure)}" if sure else "It leans on nothing but the market" if r["leans"] else "No factor explains it"
        return f"{lean}. Factors explain {r['explained']:.0%} of its moves and it made {r['left']:+.1%} a year beyond them, {'more than luck explains' if r['luck'] < 0.05 else 'which could be luck'}"
    return f"It holds most of {s['most']} and least of {s['least']}" if s else ""


@dataclass(frozen=True)
class Subject:
    """What is looked at: its daily returns above cash, and what it holds."""

    name: str
    dates: pd.DatetimeIndex
    r: np.ndarray
    holds: dict[str, float]  # weight by name, as shares of the whole


def subject(c: Ctx) -> Subject:
    if "_subject" in c.__dict__:
        return c.__dict__["_subject"]
    from app.services.portfolio_v2.core import panel

    text, pid = c.p["list"].strip(), c.p["portfolio_id"].strip()
    if text:
        weights: dict[str, float] = {}
        for part in filter(None, re.split(r"[,;\n]+", text)):
            words = part.split()
            if len(words) > 2 or (len(words) == 2 and not re.fullmatch(r"-?[\d.]+%?", words[1])):
                raise ValueError(f"Could not read “{part.strip()}”. Write a ticker and its weight, with commas between them")
            ref = words[0] if words[0][:2] in ("s:", "p:", "x:") else panel.data_loader.normalize_symbol(words[0].upper())
            weights[ref] = float(words[1].strip("%")) if len(words) == 2 else 1.0
        gone = [k for k in weights if k not in panel.known() and k[:2] not in ("s:", "p:", "x:")]
        if gone:
            raise ValueError(f"No prices for {', '.join(gone[:5])}")
        size = sum(abs(v) for v in weights.values())
        if not size:
            raise ValueError("The weights add up to nothing")
        holds = {k: v / size for k, v in weights.items()}
        name = panel.label(next(iter(holds))) if len(holds) == 1 else f"{len(holds)} names"
    elif pid:
        b = panel.book(pid)
        holds, name = {k: float(v) for k, v in zip(b.refs, b.weights, strict=True)}, b.doc.name
    else:
        raise ValueError("Choose a portfolio, or write tickers")
    p = panel.prices(list(holds))
    v = market.view()
    p = p.loc[v.start or None : v.end or None]
    r = p.pct_change(fill_method=None)
    w = pd.Series(holds)
    have = r.notna().mul(w.abs(), axis=1).sum(axis=1) >= 0.8 * w.abs().sum()
    if not have.any():
        raise ValueError("Too few days on which most of it has prices")
    r = r[have.idxmax() :]
    mix = r.fillna(0).to_numpy() @ w.reindex(r.columns).to_numpy() - panel.cash_returns(r.index) * float(w.sum())
    c.__dict__["_subject"] = got = Subject(name, r.index, mix, holds)
    return got


HERE = ("small", "cheap", "gross_profit", "slow_assets", "mom_12", "low_vol")


def line_of(c: Ctx, key: str) -> published.Series:
    """A published factor, or one built here: `ours:` both sides, `long:` only what it buys, against the average name."""
    kind, _, k = key.partition(":")
    if key in library.ALL:
        kind, k = "ours", key
    if kind not in ("ours", "long"):
        return published.series(key)
    b, f = B.one(k, B.Recipe()), library.ALL[k]
    return published.Series(key, f.name + (", bought side" if kind == "long" else ""), f.theme, f.says, f.paper, f.year, f.sample, b.dates, b.side("long" if kind == "long" else "both"), 252, "Built here", "")


def factors(c: Ctx) -> list[str]:
    if c.p["model"] in ("here", "long"):
        return ["french:Mkt-RF", *(f"{'ours' if c.p['model'] == 'here' else 'long'}:{k}" for k in HERE if k in c.usable)]
    if c.p["model"] == "own":
        keys = [k.strip() for k in c.p["factors"].split(",") if k.strip()]
        for k in keys:
            line_of(c, k)  # says which one is not known
        if not 1 <= len(keys) <= 15:
            raise ValueError("Give one to fifteen factors")
        return keys
    return list(AQR if c.p["model"] == "aqr" else MODELS[c.p["model"]][1])


def table(c: Ctx, keys: list[str] | None = None, days: int | None = None) -> tuple[pd.DataFrame, bool]:
    """The subject beside its factors on the days all have; months where a factor is published by month."""
    s = subject(c)
    parts = {k: line_of(c, k) for k in keys or factors(c)}
    by_month = any(x.per_year == 12 for x in parts.values())
    y = pd.Series(s.r, s.dates)
    if by_month:
        cols = {"y": record.monthly(s.r, s.dates)} | {k: record.monthly(x.r, x.dates) if x.per_year == 252 else pd.Series(x.r, x.dates) for k, x in parts.items()}
    else:
        cols = {"y": y} | {k: pd.Series(x.r, x.dates) for k, x in parts.items()}
    t = pd.concat(cols, axis=1, sort=True).dropna()
    n = (days or int(c.p["days"])) // (21 if by_month else 1)
    t = t.iloc[-n:]
    if len(t) < (24 if by_month else 120):
        raise ValueError("Too few days in common with the factors")
    return t, by_month


def fit(t: pd.DataFrame, by_month: bool):
    import statsmodels.api as sm

    return sm.OLS(t["y"], sm.add_constant(t.drop(columns="y"))).fit(cov_type="HAC", cov_kwds={"maxlags": 6 if by_month else 5})


@card("exposure", "fe_returns", {"fe_returns": out("Exposure, from returns", "faExposure", name=("Factor", TEXT, "group"), beta=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), made=("Return a year from it", PCT, "value"), risk=("Of the risk", PCT, "value"), clear=("Clear", TEXT, "group"))},
      (Opt("even", "Every factor at the same swings", False, kind="switch"), Opt("choose", "Keep only those that matter", False, kind="switch")))
def by_returns(c: Ctx, o: dict) -> Answer:
    """A regression of its returns above cash on the factors together. The ranges are 90% and allow for days that hang together. What each earned, and what is left, add up to the whole. Keeping only those that matter is done by lasso: the fewest factors that explain days not used within one standard error of the best."""
    a = Answer()
    t, by_month = table(c)
    per = 12 if by_month else 252
    dropped: list[str] = []
    if o["choose"]:
        from sklearn.linear_model import Lasso, LassoCV
        from sklearn.model_selection import TimeSeriesSplit

        x = t.drop(columns="y")
        z = (x - x.mean()) / x.std()
        tried = LassoCV(cv=TimeSeriesSplit(5), alphas=60).fit(z, t["y"])
        miss, sure = tried.mse_path_.mean(1), tried.mse_path_.std(1) / np.sqrt(5)
        best = int(np.argmin(miss))
        simple = max(al for al, e in zip(tried.alphas_, miss, strict=True) if e <= miss[best] + sure[best])
        kept = Lasso(alpha=simple).fit(z, t["y"]).coef_
        dropped = [k for k, v in zip(x.columns, kept, strict=True) if abs(v) < 1e-9]
        if len(dropped) == x.shape[1]:
            raise ValueError("None of the factors helps to explain it")
        t = t.drop(columns=dropped)
    size = {k: (0.10 / (t[k].std() * np.sqrt(per)) if o["even"] else 1.0) for k in t.columns[1:]}  # every factor at 10% a year
    t = t.assign(**{k: t[k] * v for k, v in size.items()})
    f = fit(t, by_month)
    var = t["y"].var()
    rows = [{"key": k, "name": line_of(c, k).name, "beta": float(f.params[k]), "low": float(f.params[k] - 1.645 * f.bse[k]), "high": float(f.params[k] + 1.645 * f.bse[k]), "made": float(f.params[k] * t[k].mean() * per), "risk": float(f.params[k] * t[k].cov(t["y"]) / var)} for k in t.columns[1:]]
    for x in rows:
        x["clear"] = "Yes" if x["low"] * x["high"] > 0 else "No"
    rows.sort(key=lambda x: -abs(x["risk"]))
    a.tables["fe_returns"] = rows
    left, se = float(f.params["const"] * per), float(f.bse["const"] * per)
    years = len(t) / per
    a.detail = {"name": subject(c).name, "explained": float(f.rsquared), "left": left, "low": left - 1.645 * se, "high": left + 1.645 * se, "luck": float(f.pvalues["const"]), "total": float(t["y"].mean() * per), "own_risk": float(1 - f.rsquared), "leans": [[x["name"], x["beta"] > 0] for x in rows if x["clear"] == "Yes"], "dropped": [line_of(c, k).name for k in dropped],
                "from": str(t.index[0].date()), "to": str(t.index[-1].date()), "years": years, "needed": float(years * (1.96 * se / left) ** 2) if left and abs(left) < 1.96 * se else None, "old_prices": "french:HML" in t and "french:Mom" in t}
    return a


@card("exposure", "fe_split", {"fe_split": out("What each factor earned", "faSplit", name=("Part", TEXT, "group"), made=("Added to the return", PCT, "value")), "fe_split_line": out("Through time", "faSplitLine", date=("Date", DATE, "x"), total=("In all", PCT, "value"), market=("The market", PCT, "value"), styles=("Other factors", PCT, "value"), left=("The rest", PCT, "value"))},
      (Opt("span", "Over", "all", kind="choice", choices=(("all", "All the days"), ("1", "The last year"), ("3", "Three years"), ("5", "Five years"))),))
def split(c: Ctx, o: dict) -> Answer:
    """The whole return above cash, cut into what each factor brought and the rest. Exposures come from all the days; each day's parts are linked so that they add up exactly to the compounded return over any span."""
    a = Answer()
    t, by_month = table(c)
    f = fit(t, by_month)
    per = 12 if by_month else 252
    if o["span"] != "all":
        t = t.iloc[-int(o["span"]) * per :]
    y = t["y"].to_numpy()
    parts = {k: f.params[k] * t[k].to_numpy() for k in t.columns[1:]}
    rest = y - sum(parts.values())
    link = np.where(np.abs(y) > 1e-12, np.log1p(y) / np.where(np.abs(y) > 1e-12, y, 1), 1.0)
    whole = float(np.expm1(np.log1p(y).sum()))
    grown = np.log1p(y).sum()
    scale = whole / grown if abs(grown) > 1e-12 else 1.0
    rows = [{"name": line_of(c, k).name, "made": float((v * link).sum() * scale)} for k, v in parts.items()]
    rows.sort(key=lambda x: -abs(x["made"]))
    a.tables["fe_split"] = [*rows, {"name": "The rest", "made": float((rest * link).sum() * scale)}, {"name": "In all", "made": whole}]
    at = dated(t.index, 800)
    run = lambda v: np.cumsum(v * link)[at] * scale
    mk = parts.get("french:Mkt-RF", np.zeros(len(y)))
    a.tables["fe_split_line"] = lines(t.index[at], total=run(y), market=run(mk), styles=run(sum(parts.values()) - mk), left=run(rest))
    a.detail = {"whole": whole, "rest": a.tables["fe_split"][-2]["made"], "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


@card("exposure", "fe_time", {"fe_time": out("Exposure through time", "faExposureTime", date=("Date", DATE, "x"), value=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), all=("All days", RATIO, "was"))},
      (Opt("factor", "Factor", "french:Mkt-RF", kind="text"), Opt("window", "Days in each", 756, 126, 2520, 21, unit="days")))
def through_time(c: Ctx, o: dict) -> Answer:
    """The exposure to one factor, the others held fixed, over the days before each point, with a 90% range. A line that leaves its range changed."""
    a = Answer()
    s = subject(c)
    t, by_month = table(c, days=len(s.r))
    key = o["factor"] if o["factor"] in t else t.columns[1]
    w = max(int(o["window"]) // (21 if by_month else 1), 24)
    if len(t) < w + 10:
        raise ValueError("The record is shorter than the days asked for")
    x = np.column_stack([np.ones(len(t)), t.drop(columns="y").to_numpy()])
    y, j = t["y"].to_numpy(), list(t.columns).index(key)
    rows = []
    for at in np.unique(np.linspace(w, len(t), min(300, len(t) - w + 1)).astype(int)):
        z, v = x[at - w : at], y[at - w : at]
        inv = np.linalg.pinv(z.T @ z)
        b = inv @ z.T @ v
        e = z * (v - z @ b)[:, None]
        se = float(np.sqrt((inv @ (e.T @ e) @ inv)[j, j]))
        rows.append((t.index[at - 1], b[j], b[j] - 1.645 * se, b[j] + 1.645 * se))
    whole = float(fit(t, by_month).params[key])
    d = pd.DatetimeIndex([q[0] for q in rows])
    a.tables["fe_time"] = lines(d, value=np.array([q[1] for q in rows]), low=np.array([q[2] for q in rows]), high=np.array([q[3] for q in rows]), all=np.full(len(rows), whole))
    a.detail = {"factor": key, "name": line_of(c, key).name, "now": float(rows[-1][1]), "whole": whole, "moved": bool(rows[-1][2] > whole or rows[-1][3] < whole), "choices": [[k, line_of(c, k).name] for k in t.columns[1:]]}
    return a


def scored(c: Ctx) -> tuple[list[str], np.ndarray]:
    """Where every name stands on each factor today, 0 to 1."""
    if "_scored" not in c.__dict__:
        m = market.market()
        at = np.array([len(m.dates) - 1])
        s, f = Scores(m, at), Statements(m, at)
        ok = B.counted(m, at, B.Recipe())
        keys = c.usable
        c.__dict__["_scored"] = keys, np.stack([ranks(np.where(ok, library.ALL[k].make(s, f), np.nan))[0] for k in keys])
    return c.__dict__["_scored"]


@card("exposure", "fe_styles", {"fe_styles": out("Exposure, from what is held", "faStyles", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), mine=("Yours", RATIO, "value"), usual=("The market", RATIO, "was"), gap=("Apart", RATIO, "value"), covered=("Of the money", PCT, "value")), "fe_holds": out("Which holding gives it", "faHolds", name=("Holding", TEXT, "group"), weight=("Weight", PCT, "value"), factor=("Factor", TEXT, "x"), place=("Place", RATIO, "value"))}, (Opt("by", "By", "theme", kind="choice", choices=(("theme", "Theme"), ("factor", "Each factor"))),))
def by_holdings(c: Ctx, o: dict) -> Answer:
    """Each holding's place among all names on every factor today, 1 for the lowest and 100 for the highest, averaged by weight, against the same average for all names, by market value where it is known and else by dollars traded. A theme is the average of its factors. Funds and names without a place are left out and counted."""
    a = Answer()
    m, s = market.market(), subject(c)
    held = {k: v for k, v in s.holds.items() if k in m.at}
    if not held:
        raise ValueError("What it holds is not known here, only its price. Its exposure from returns is beside this")
    keys, place = scored(c)
    names, themes = {k: library.ALL[k].name for k in keys}, {k: library.ALL[k].theme for k in keys}
    if o.get("by") == "theme":
        sets = {t: [i for i, k in enumerate(keys) if themes[k] == t] for t in dict.fromkeys(themes.values())}
        n = np.stack([np.isfinite(place[i]).sum(0) for i in sets.values()])
        place = np.stack([np.nansum(place[i], 0) for i in sets.values()]) / np.where(n > 0, n, np.nan)
        keys, names, themes = list(sets), {t: t for t in sets}, {t: t for t in sets}
    j, w = np.array([m.at[k] for k in held]), np.array(list(held.values()))
    size = np.nan_to_num(Statements(m, np.array([len(m.dates) - 1])).value[0]) if statements.source() else np.nan_to_num(m.traded[-1])
    rows = []
    for i, k in enumerate(keys):
        p = place[i, j]
        ok, every = np.isfinite(p), np.isfinite(place[i])
        if not ok.any() or abs(w[ok].sum()) < 1e-9:
            continue
        mine, usual = float(p[ok] @ w[ok] / np.abs(w[ok]).sum()), float(place[i][every] @ size[every] / size[every].sum())
        rows.append({"key": k, "name": names[k], "theme": themes[k], "mine": 1 + 99 * mine, "usual": 1 + 99 * usual, "gap": 99 * (mine - usual), "covered": float(np.abs(w[ok]).sum())})
    if not rows:
        raise ValueError("None of its holdings has a place on any factor yet")
    rows.sort(key=lambda x: -x["gap"])
    a.tables["fe_styles"] = rows
    top = np.argsort(-np.abs(w))[:40]
    company = market.known_names()
    a.tables["fe_holds"] = [{"name": market.label(m.names[j[q]]), "company": company.get(m.names[j[q]], ("",))[0], "weight": float(w[q]), "key": k, "factor": names[k], "place": float(1 + 99 * place[i, j[q]]) if np.isfinite(place[i, j[q]]) else None} for q in top for i, k in enumerate(keys)]
    a.detail = {"most": rows[0]["name"].lower(), "least": rows[-1]["name"].lower(), "names": len(held), "of": len(s.holds), "covered": float(np.abs(w).sum()), "as_of": str(m.dates[-1].date())}
    return a


@card("exposure", "fe_both", {"fe_both": out("The two answers side by side", "faBoth", name=("Factor", TEXT, "group"), held=("From what is held", RATIO, "value"), moved=("From returns", RATIO, "value"), agree=("Agree", TEXT, "group"))}, (Opt("days", "Days", 504, 126, 2520, 21, unit="days"),))
def both(c: Ctx, o: dict) -> Answer:
    """The same factors, built here, asked both ways: how far the holdings lean from the market today, and how its returns moved with the factor once the market is out, each in standard deviations of that measure over all names. They part when holdings changed, or when a name behaves unlike its score."""
    a = Answer()
    held = {x["key"]: x for x in by_holdings(c, {}).tables["fe_styles"]}
    s = subject(c)
    y = pd.Series(s.r, s.dates)
    m = market.market()
    mk = pd.Series(np.nan_to_num(np.nanmean(np.where(np.isfinite(m.r), m.r, np.nan), 1)), m.dates)
    rows = []
    n = int(o["days"])
    for k, x in held.items():
        b = c.all[k]
        t = pd.concat({"y": y, "f": pd.Series(b.side(), b.dates), "m": mk}, axis=1, sort=True).dropna().iloc[-n:]
        if len(t) < 120:
            continue
        z = np.column_stack([np.ones(len(t)), t["m"]])
        f = t["f"] - z @ np.linalg.lstsq(z, t["f"].to_numpy(), rcond=None)[0]
        e = t["y"] - z @ np.linalg.lstsq(z, t["y"].to_numpy(), rcond=None)[0]
        link = float(np.corrcoef(e, f)[0, 1])
        lean = x["gap"] / 99 / 0.2887  # places are spread evenly: their standard deviation is 0.29
        rows.append({"key": k, "name": x["name"], "held": lean, "moved": link, "agree": "Yes" if lean * link > 0 or (abs(lean) < 0.15 and abs(link) < 0.1) else "No"})
    if not rows:
        raise ValueError("Needs half a year of days in common")
    a.tables["fe_both"] = sorted(rows, key=lambda x: -x["held"])
    a.detail = {"agree": sum(x["agree"] == "Yes" for x in rows), "of": len(rows)}
    return a


MACRO = {"DGS10": ("Ten-year rate", True), "T10YIE": ("Expected inflation", True), "BAA10Y": ("Credit spread", True), "DCOILWTICO": ("Oil", False), "DTWEXBGS": ("Dollar", False), "VIXCLS": ("Volatility index", False)}  # whether it is read in points or in percent


@card("exposure", "fe_macro", {"fe_macro": out("To rates, prices and the dollar", "faMacro", name=("What moves", TEXT, "group"), effect=("In a usual month's rise", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), usual=("A usual month's move", TEXT, "group"))}, (Opt("months", "Months", 120, 36, 360, 12, unit="months"), Opt("market", "With the market taken out", True, kind="switch")))
def macro(c: Ctx, o: dict) -> Answer:
    """What it did in months when each of these rose by one standard deviation, the others held still. Each is a change over the month."""
    a = Answer()
    path = market.FILES / "macro.parquet"
    if not path.exists():
        raise ValueError(f"The economic series are not on this computer. {published.HOW}")
    raw = pd.read_parquet(path).set_index("date").rename(columns=str.upper)
    s = subject(c)
    months = raw.ffill(limit=10).resample("ME").last()
    x, said = {}, {}
    for k, (name, points) in MACRO.items():
        if k in months:
            v = months[k].where(months[k] > 0)
            x[name] = v.diff() if points else np.log(v).diff()
            said[name] = (lambda q: f"{q:.2f} points") if points else (lambda q: f"{q:.0%}")
    if o["market"]:
        f = published.series("french:Mkt-RF")
        x["Market"] = record.monthly(f.r, f.dates)
    t = pd.concat({"y": record.monthly(s.r, s.dates)} | x, axis=1, sort=True).dropna().iloc[-int(o["months"]) :]
    if len(t) < 36:
        raise ValueError("Needs three years of months in common")
    sd = t.std()
    z = t.assign(**{k: (t[k] - t[k].mean()) / sd[k] for k in t.columns[1:]})
    f = fit(z, True)
    a.tables["fe_macro"] = [{"name": k, "effect": float(f.params[k]), "low": float(f.params[k] - 1.645 * f.bse[k]), "high": float(f.params[k] + 1.645 * f.bse[k]), "usual": said[k](sd[k])} for k in t.columns[1:] if k != "Market"]
    a.tables["fe_macro"].sort(key=lambda q: -abs(q["effect"]))
    a.detail = {"months": len(t), "from": str(t.index[0].date()), "to": str(t.index[-1].date()), "clear": sum(q["low"] * q["high"] > 0 for q in a.tables["fe_macro"]), "explained": float(f.rsquared)}
    return a



