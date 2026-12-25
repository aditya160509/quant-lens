"""Risk model: how much could it move, and is that right?"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..core import hidden as H
from ..core import mine
from ..core import risk_model as R
from ..core.market import label
from ..core.risk_model import Spec
from .base import (
    BOOL,
    COUNT,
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
    market,
    out,
)
from .bets import subject

YEAR = 252
INPUTS["risk"] = (
    inp("What", "portfolio_id", "Portfolio", "", kind="text"), inp("What", "list", "Or tickers", "", kind="text", help="AAPL 40, MSFT 60"),
    inp("Model", "styles", "Styles", "", kind="text", help="Which styles stand beside the market and the sectors. Empty is all that can be built here. A factor of your own, or a published daily one, stands beside them"), inp("Model", "most", "Only the names that trade most", 0, 0, 5000, 50, help="0 for all"), inp("Model", "dollars", "Least traded a day", 1.0, 0, 1000, 0.5, unit="$M"),
    inp("Model", "weight", "Names weigh by", "root", kind="choice", choices=(("root", "Root of size"), ("equal", "Equally")), help="Large names move less by themselves, so they say more about the factors"),
    inp("Memory", "swing", "Swings, half-life", 84, 5, 504, 1, unit="days"), inp("Memory", "link", "Links, half-life", 252, 21, 1260, 21, unit="days", help="Links change slower than swings, so more days are used"), inp("Memory", "own", "Own risk, half-life", 84, 10, 504, 1, unit="days"), inp("Memory", "lags", "Days a return spills into", 2, 0, 10, 1),
    inp("Corrections", "regime", "When all swings change together", True, kind="switch"), inp("Corrections", "mixes", "For mixes an optimiser picked", True, kind="switch"),
)


def spec(c: Ctx) -> Spec:
    """The page's model; pages without its settings use our own."""
    p = c.p
    if "styles" not in p:
        return Spec()
    named = {v[0].lower(): k for k, v in R.STYLES.items()}
    named |= {x["name"].lower(): x["key"] for x in mine.listing()}  # the reader's own go by name too
    keys = tuple(named.get(x.strip().lower(), x.strip()) for x in p["styles"].split(",") if x.strip())
    if bad := [k for k in keys if k not in R.STYLES and ":" not in k]:
        raise ValueError(f"No style called “{bad[0]}”")
    return Spec(keys, p["most"], p["dollars"] * 1e6, p["weight"], p["swing"], p["link"], p["own"], p["lags"], p["regime"], p["mixes"])


def headline(c: Ctx, d: dict) -> str:
    n, r = d.get("fr_now"), d.get("fr_right")
    if not n:
        return ""
    how = "" if not r else ", and forecasts like it have been about right" if 0.9 <= r["bias"] <= 1.1 else f", and it has moved {abs(r['bias'] - 1):.0%} {'more' if r['bias'] > 1 else 'less'} than forecasts like it said"
    return f"Likely to swing {n['yearly']:.0%} a year, {n['most_share']:.0%} of it from {n['most']}{how}"


@dataclass(frozen=True)
class Held:
    """The holdings: those the model covers, and the others with their own returns."""

    name: str
    at: np.ndarray  # places of the covered ones
    w: np.ndarray
    others: list[str]
    v: np.ndarray
    r: np.ndarray  # returns of the others by day


def held(c: Ctx) -> Held:
    if "_held" not in c.__dict__:
        from app.services.portfolio_v2.core import panel

        s, m, o = subject(c), market.market(), R.model(spec(c))
        inside = {k: v for k, v in s.holds.items() if k in m.at and o.ok[-1][m.at[k]] and v}
        rest = {k: v for k, v in s.holds.items() if k not in inside and v}
        r = panel.prices(list(rest)).pct_change(fill_method=None).reindex(m.dates).to_numpy(float) if rest else np.empty((len(m.dates), 0))
        c.__dict__["_held"] = Held(s.name, np.array([m.at[k] for k in inside], int), np.array(list(inside.values()), float), list(rest), np.array(list(rest.values()), float), r)
    return c.__dict__["_held"]


def by_returns(o: R.Model, r: np.ndarray, day: int, window: int = 504) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Exposures of what the model has no figures for, from a regression of its returns on the factors' over the days before. A little is taken off so that a short record says little."""
    a = max(day + 1 - window, o.begin)
    f, b, own, known = o.f[a : day + 1], np.zeros((r.shape[1], o.f.shape[1])), np.zeros(r.shape[1]), np.zeros(r.shape[1], bool)
    for j in range(r.shape[1]):
        y = r[a : day + 1, j]
        ok = np.isfinite(y)
        if ok.sum() < 126:
            continue
        x = f[ok]
        scale = (x**2).sum(0)
        b[j] = np.linalg.solve(x.T @ x + np.diag(0.02 * scale + 1e-12), x.T @ y[ok])
        own[j], known[j] = ((y[ok] - x @ b[j]) ** 2).mean(), True
    return b, own, known


@dataclass(frozen=True)
class Seen:
    """A mix at one close: its exposures, and the variance each holding adds by itself."""

    b: np.ndarray
    own: np.ndarray  # by holding, covered ones first
    each: np.ndarray  # exposures of each holding
    covered: float


def seen(c: Ctx, o: R.Model, fc: R.Forecasts, i: int) -> Seen:
    h, day = held(c), int(fc.days[i])
    a = o.change(day)
    x, var = o.exposures(a, h.at), fc.own[i][h.at]
    ok = o.ok[a][h.at] & np.isfinite(var)
    b, own, known = by_returns(o, h.r, day)
    size = np.abs(h.w)[ok].sum() + np.abs(h.v)[known].sum()
    whole = np.abs(h.w).sum() + np.abs(h.v).sum()
    grow = whole / size if size else 0.0  # what is not known yet is taken to be like the rest
    w, v = np.where(ok, h.w, 0) * grow, np.where(known, h.v, 0) * grow
    each = np.vstack([x * w[:, None], b * v[:, None]])
    return Seen(each.sum(0), np.r_[w**2 * np.where(ok, var, 0), v**2 * own], each, size / whole if whole else 0.0)


def today(c: Ctx, **other) -> tuple[R.Model, R.Forecasts, Seen]:
    o = R.model(spec(c))
    fc = o.forecasts(np.array([len(o.m.dates) - 1]), **other)
    return o, fc, seen(c, o, fc, 0)


def names_of(c: Ctx) -> list[str]:
    from app.services.portfolio_v2.core import panel

    h, m = held(c), market.market()
    return [label(m.names[j]) for j in h.at] + [panel.label(k) for k in h.others]


def _groups(o: R.Model) -> dict[str, np.ndarray]:
    k = np.array(o.kinds)
    return {"the market": k == "market", "sectors": k == "sector", "styles": k == "style"}


@card("risk", "fr_now", {"fr_now": out("Where the risk comes from", "faRiskNow", name=("Factor", TEXT, "group"), kind=("Kind", TEXT, "group"), exposure=("Exposure", RATIO, "value"), share=("Share of the risk", PCT, "value"), swing=("Swing it adds", PCT, "value"), factor=("Swing of the factor", PCT, "value"))},
      (Opt("count", "Factors shown", 12, 3, 40, 1),))
def now(c: Ctx, o_: dict) -> Answer:
    """How much it is likely to swing in the weeks ahead and which factors that comes from. A factor's share is its exposure times what it and the factors linked to it add, so shares can be below zero where one offsets another. What each name does by itself is the rest. Three figures stand side by side: the page's own memory, a short one and a long one."""
    a = Answer()
    o, fc, s = today(c)
    var = R.variance(s.b, fc.cov[0], np.ones(len(s.own)), s.own)
    part = s.b * (fc.cov[0] @ s.b) / var
    own = float(s.own.sum() / var)
    sd = np.sqrt(np.diag(fc.cov[0]) * YEAR)
    yearly = float(np.sqrt(var * YEAR))
    rows = [{"name": n, "kind": k, "exposure": float(b), "share": float(p), "swing": float(p * yearly), "factor": float(z)} for n, k, b, p, z in zip(o.names, o.kinds, s.b, part, sd, strict=True)]
    rows.append({"name": "Each name by itself", "kind": "own", "exposure": None, "share": own, "swing": own * yearly, "factor": None})
    rows.sort(key=lambda x: -abs(x["share"]))
    a.tables["fr_now"] = rows[: o_["count"]]
    groups = {k: float(part[v].sum()) for k, v in _groups(o).items()} | {"each name by itself": own}
    most = max(groups, key=groups.get)
    short, long = (np.sqrt(YEAR * R.variance(q.b, g.cov[0], np.ones(len(q.own)), q.own)) for _, g, q in (today(c, **R.SHORT), today(c, swing=252, link=504, own=252)))
    a.detail = {"name": held(c).name, "yearly": yearly, "daily": float(np.sqrt(var)), "bad_day": float(1.645 * np.sqrt(var)), "short": float(short), "long": float(long), "own": own, "most": most, "most_share": groups[most], "covered": s.covered, "by_returns": len(held(c).others), "lift": float(fc.lift[0])}
    return a


def _through(c: Ctx, o: R.Model, days: np.ndarray, step: int, **other) -> tuple[R.Record, R.Forecasts, np.ndarray]:
    """The mix held at today's weights: forecast at each close and followed to the next."""
    fc = o.forecasts(days, **other)
    h, r = held(c), np.asarray(o.m.r)
    said, made, moved, length, covered, hits = [], [], [], [], [], []
    for i, d in enumerate(days):
        s = seen(c, o, fc, i)
        said.append(np.sqrt(max(R.variance(s.b, fc.cov[i], np.ones(len(s.own)), s.own), 1e-18)))
        x = np.column_stack([r[d + 1 : d + 1 + step][:, h.at].astype(float), h.r[d + 1 : d + 1 + step]])
        w = np.r_[h.w, h.v]
        have = np.isfinite(x).any(0)
        w = np.where(have, w, 0) * (np.abs(w).sum() / max(np.abs(w)[have].sum(), 1e-12))
        day = np.nan_to_num(x) @ w
        made.append(day.sum())
        moved.append((day**2).sum())
        length.append(len(day))
        covered.append(s.covered)
        hits.append((day < -1.645 * said[-1]).sum())
    keep = np.array(covered) >= 0.8
    c.__dict__["_hits"] = (int(np.array(hits)[keep].sum()), int(np.array(length)[keep].sum()))
    return R.Record(days[keep], np.array(said)[None, keep], np.array(made)[None, keep], np.array(moved)[None, keep], np.array(length)[keep]), fc, keep


@card("risk", "fr_right", {"fr_right": out("Forecast against what happened", "faRiskRight", date=("Date", DATE, "x"), said=("Forecast", PCT, "value"), was=("What followed", PCT, "value"))}, (Opt("step", "Days ahead", 21, 5, 63, 1, unit="days"),))
def right(c: Ctx, o_: dict) -> Answer:
    """Today's weights held all along. At each close the model says how much it will swing over the days ahead, from days before only, and the other line is how much it did. A bias of 1 is right; above 1 it moved more than was said. Its band is what chance alone would give a perfect model."""
    a, o = Answer(), R.model(spec(c))
    days = R.periods(o, o_["step"])
    rec, _, _ = _through(c, o, days, o_["step"])
    if len(rec.days) < 12:
        raise ValueError("Too short a record to judge the forecasts")
    was = np.sqrt(rec.moved[0] / rec.length * YEAR)
    a.tables["fr_right"] = [{"date": str(o.m.dates[d].date()), "said": float(s * np.sqrt(YEAR)), "was": float(w)} for d, s, w in zip(rec.days, rec.said[0], was, strict=True)]
    n = len(rec.days)
    hits, count = c.__dict__["_hits"]
    a.detail = {"bias": float(rec.bias()[0]), "low": 1 - np.sqrt(2 / n), "high": 1 + np.sqrt(2 / n), "loss": float(rec.loss()[0]), "together": float(np.corrcoef(rec.said[0], was)[0, 1]), "hits": hits / count if count else None, "periods": n, "from": str(o.m.dates[rec.days[0]].date()), "to": str(o.m.dates[-1].date())}
    return a


@card("risk", "fr_check", {"fr_check": out("Is the model right?", "faRiskCheck", kind=("Mix", TEXT, "group"), bias=("Bias", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), plain=("Without the corrections", RATIO, "was"), ours=("Our own model", RATIO, "was"), loss=("Loss", RATIO, "value"), inside=("Within what chance allows", PCT, "value"), mixes=("Mixes", COUNT, "group")), "fr_years": out("Bias by year", "faRiskYears", kind=("Mix", TEXT, "group"), year=("Year", TEXT, "x"), bias=("Bias", RATIO, "value")), "fr_crises": out("Bias in crises", "faRiskCrises", crisis=("Crisis", TEXT, "group"), kind=("Mix", TEXT, "x"), bias=("Bias", RATIO, "value"))},
      (Opt("many", "Mixes of each random kind", 40, 5, 200, 5),))
def check(c: Ctx, o_: dict) -> Answer:
    """Forecasts for mixes of six kinds, one a month, against what followed. Bias is how large returns were against the forecast: 1 is right and 1.2 means the model said a sixth too little. The range is the middle nine tenths of the mixes of a kind. The two corrections are for days when all swings change together and for mixes an optimiser picked, whose risk is always guessed too low."""
    from app.services.portfolio_v2.core.stress import CRISES

    a, o = Answer(), R.model(spec(c))
    days = R.periods(o)
    if len(days) < 24:
        raise ValueError("Too short a record to judge the model")
    kinds, give = R.sample_mixes(o, o_["many"])
    rec = R.follow(o, o.forecasts(days), give)
    plain = R.follow(o, o.forecasts(days, regime=False, mixes=False), give).bias()
    mine = o.spec != Spec()
    ours = None
    if mine:
        base = R.model(Spec())
        d2 = R.periods(base)
        ours = R.follow(base, base.forecasts(d2), R.sample_mixes(base, o_["many"])[1]).bias()
    bias, loss, band = rec.bias(), rec.loss(), np.sqrt(2 / len(days))
    at = {k: np.array([i for i, x in enumerate(kinds) if x == k]) for k in R.KINDS}
    year, dates = o.m.dates[days].year.to_numpy(), o.m.dates[days]
    for k, i in at.items():
        b = bias[i][np.isfinite(bias[i])]
        a.tables.setdefault("fr_check", []).append({"kind": k, "bias": float(np.sqrt((b**2).mean())), "low": float(np.quantile(b, 0.05)), "high": float(np.quantile(b, 0.95)), "plain": float(np.sqrt(np.nanmean(plain[i] ** 2))), "ours": float(np.sqrt(np.nanmean(ours[i] ** 2))) if ours is not None else None, "loss": float(np.nanmean(loss[i])), "inside": float((np.abs(b - 1) <= 1.645 * band).mean()), "mixes": len(b)})
        for y in np.unique(year):
            if (year == y).sum() >= 6:
                a.tables.setdefault("fr_years", []).append({"kind": k, "year": str(y), "bias": float(np.sqrt(np.nanmean(rec.z[i][:, year == y] ** 2)))})
        for name, start, end in CRISES:
            its = (dates >= pd.Timestamp(start) - pd.Timedelta(days=21)) & (dates <= pd.Timestamp(end))
            if its.sum() >= 1 and dates[0] < pd.Timestamp(start):
                a.tables.setdefault("fr_crises", []).append({"crisis": name, "kind": k, "bias": float(np.sqrt(np.nanmean(rec.z[i][:, np.asarray(its)] ** 2)))})
    rows = a.tables["fr_check"]
    worst = max(rows, key=lambda x: abs(np.log(x["bias"])))
    a.detail = {"mean": float(np.mean([x["bias"] for x in rows])), "worst": worst["kind"], "worst_bias": worst["bias"], "loss": float(np.nanmean(loss)), "band": float(1.645 * band), "periods": len(days), "mine": mine, "from": str(dates[0].date()), "to": str(o.m.dates[-1].date())}
    return a


MODELS = {"ours": "Our model", "plain": "Past links as they were", "shrunk": "Shrunk (Ledoit and Wolf)", "one": "Shrunk to one correlation", "hidden": "Ten hidden factors", "both": "Our model and shrunk, half each"}


@card("risk", "fr_models", {"fr_models": out("Against other models", "faRiskModels", model=("Model", TEXT, "group"), loss=("Loss", RATIO, "value"), bias=("Bias, random mixes", RATIO, "value"), picked=("Bias, optimised mixes", RATIO, "value"), least=("Swing of its least risky mix", PCT, "value"), best=("Best", BOOL, "group"))},
      (Opt("names", "Names", 150, 30, 400, 10), Opt("window", "Past days used by the others", 756, 252, 1260, 21, unit="days")))
def contest(c: Ctx, o_: dict) -> Answer:
    """Each model forecasts the same mixes of the same names at the end of each quarter, and is judged on the quarter after. The loss is lowest for the model whose forecasts were closest. The last figure is how much each model's own least risky mix really swung: lower is better."""
    from app.services.portfolio_v2.core.covariance import covariance

    a, o, rng = Answer(), R.model(spec(c)), np.random.default_rng(3)
    r, w = np.asarray(o.m.r), o_["window"]
    days = np.arange(max(o.begin + 504, o.begin + w), len(o.m.dates) - 21, 63)
    if len(days) < 8:
        raise ValueError("Too short a record to compare models")
    fc = o.forecasts(days)
    got: dict[str, dict[str, list]] = {k: {"loss": [], "z": [], "zp": [], "least": []} for k in MODELS}
    for i, d in enumerate(days):
        ch = o.change(int(d))
        past = r[d + 1 - w : d + 1]
        full = o.ok[ch] & np.isfinite(fc.own[i]) & (np.isfinite(past).mean(0) > 0.98)
        its = np.flatnonzero(full)
        if len(its) < 30:
            continue
        its = its[np.argsort(-o.m.traded[d][its])][: o_["names"]]
        x, n = np.nan_to_num(past[:, its]).astype(float), len(its)
        after = np.nan_to_num(r[d + 1 : d + 64][:, its]).astype(float)
        e = o.exposures(ch, its)
        covs = {"ours": e @ fc.cov[i] @ e.T + np.diag(fc.own[i][its]), "plain": covariance(x, "sample"), "shrunk": covariance(x, "ledoit_wolf"), "one": covariance(x, "constant_correlation")}
        m = H.fit(x)
        b = m.vector[:, :10] * np.sqrt(np.maximum(m.value[:10], 0))
        z = b @ b.T
        np.fill_diagonal(z, 1.0)
        covs["hidden"] = z * np.outer(m.swing, m.swing)
        covs["both"] = (covs["ours"] + covs["shrunk"]) / 2
        mixes = np.zeros((40, n))
        for q in range(40):
            mixes[q, rng.choice(n, min(20, n), replace=False)] = 1 / min(20, n)
        want = rng.standard_normal((20, n)) * x.std(0)
        for k, cov in covs.items():
            safe = cov + np.eye(n) * 1e-10
            sd = np.sqrt(((mixes @ cov) * mixes).sum(1))
            day = after @ mixes.T
            ratio = (day**2).sum(0) / (sd**2 * len(after))
            got[k]["loss"].append(float((ratio - np.log(ratio) - 1).mean()))
            got[k]["z"].append(day.sum(0) / (sd * np.sqrt(len(after))))
            picked = np.linalg.solve(safe, want.T).T
            sp = np.sqrt(((picked @ cov) * picked).sum(1))
            got[k]["zp"].append((after @ picked.T).sum(0) / (sp * np.sqrt(len(after))))
            least = np.linalg.solve(safe, np.ones(n))
            got[k]["least"].append(after @ (least / least.sum()))
    if not got["ours"]["loss"]:
        raise ValueError("Too few names have a whole record")
    rows = [{"model": MODELS[k], "loss": float(np.mean(v["loss"])), "bias": float(np.sqrt(np.mean(np.square(v["z"])))), "picked": float(np.sqrt(np.mean(np.square(v["zp"])))), "least": float(np.concatenate(v["least"]).std() * np.sqrt(YEAR))} for k, v in got.items()]
    rows.sort(key=lambda x: x["loss"])
    for i, x in enumerate(rows):
        x["best"] = i == 0
    a.tables["fr_models"] = rows
    calm = min(rows, key=lambda x: x["least"])
    a.detail = {"best": rows[0]["model"], "calmest": calm["model"], "calmest_swing": calm["least"], "ours": next(i for i, x in enumerate(rows) if x["model"] == MODELS["ours"]) + 1, "of": len(rows), "periods": len(got["ours"]["loss"]), "from": str(o.m.dates[days[0]].date()), "to": str(o.m.dates[-1].date())}
    return a


@card("risk", "fr_explains", {"fr_explains": out("Which factors matter, by year", "faRiskExplains", name=("Factor", TEXT, "group"), year=("Year", TEXT, "x"), clear=("Days it mattered", PCT, "value")), "fr_said": out("Share explained", "faRiskSaid", date=("Date", DATE, "x"), value=("Of all moves of names", PCT, "value")), "fr_factors": out("The factors", "faRiskFactors", name=("Factor", TEXT, "group"), kind=("Kind", TEXT, "group"), month=("Last month", PCT, "value"), year=("Last year", PCT, "value"), yearly=("A year on average", PCT, "value"), swing=("Swing now", PCT, "value"), usual=("Usual swing", PCT, "was"), clear=("Days it mattered, last 3 years", PCT, "value"), before=("Before", PCT, "was"), faded=("Stopped explaining", BOOL, "group"))})
def explains(c: Ctx, o_: dict) -> Answer:
    """A factor matters on a day when its return is more than twice its error, which chance does one day in twenty. The share explained is how much of the differences between names on a day the factors account for together. One is marked as stopped when it matters on less than half as many days as before, or on no more than chance would give."""
    a = Answer()
    o, fc, _ = today(c)
    f, clear, there = o.f[o.begin :], np.abs(o.sure[o.begin :]) > 2, o.f[o.begin :] != 0  # a style without figures yet returned nothing at all
    dates = o.m.dates[o.begin :]
    for k, n in enumerate(o.names):
        for y in np.unique(dates.year):
            its = (dates.year == y) & there[:, k]
            if its.sum() > 60:
                a.tables.setdefault("fr_explains", []).append({"name": n, "year": str(y), "clear": float(clear[its, k].mean())})
    said = pd.Series(o.said[o.begin :], dates).rolling(63).mean().dropna()
    a.tables["fr_said"] = [{"date": str(said.index[i].date()), "value": float(said.iloc[i])} for i in dated(said.index, 600)]
    sd = np.sqrt(np.diag(fc.cov[0]) * YEAR)
    for k, (n, kind) in enumerate(zip(o.names, o.kinds, strict=True)):
        old = clear[:-756, k][there[:-756, k]]
        late, early = float(clear[-756:, k].mean()), float(old.mean()) if len(old) > 252 else None
        a.tables.setdefault("fr_factors", []).append({"name": n, "kind": kind, "month": float(np.prod(1 + f[-21:, k]) - 1), "year": float(np.prod(1 + f[-252:, k]) - 1), "yearly": float(f[there[:, k], k].mean() * YEAR), "swing": float(sd[k]), "usual": float(f[there[:, k], k].std() * np.sqrt(YEAR)), "clear": late, "before": early, "faded": early is not None and (late < early / 2 or late < 0.06)})
    a.detail = {"said": float(said.iloc[-1]), "usual": float(np.nanmean(o.said)), "faded": [x["name"] for x in a.tables["fr_factors"] if x["faded"]], "names": int(o.ok[-1].sum()), "factors": len(o.names), "from": str(dates[0].date()), "to": str(dates[-1].date())}
    return a


@card("risk", "fr_misses", {"fr_misses": out("What the model misses", "faRiskMisses", group=("Group", TEXT, "group"), names=("Names that move together", TEXT, "group"), sector=("Mostly", TEXT, "group"), strength=("Strength against noise", RATIO, "value"), link=("Average link between them", RATIO, "value"))},
      (Opt("days", "Days", 504, 126, 1260, 21, unit="days"), Opt("most", "Names looked at", 600, 60, 1500, 20)))
def misses(c: Ctx, o_: dict) -> Answer:
    """What is left of each name after the factors should move alone. Here the left-overs are searched for groups that still move together, by the same rule as Hidden factors. Strength is against the strongest group that noise with the same calm and wild days shows, so 1 is noise. Links under 0.05 hardly matter."""
    a, o = Answer(), R.model(spec(c))
    its = np.flatnonzero(o.ok[-1])
    its = its[np.argsort(-o.m.traded[-1][its])][: o_["most"]]
    u = o.left[-o_["days"] :][:, its]
    ok = np.isfinite(u).mean(0) > 0.98
    its, u = its[ok], np.nan_to_num(u[:, ok]).astype(float)
    if len(its) < 30:
        raise ValueError("Too few names have a whole record")
    fit = H.fit(np.clip(u, -6 * u.std(0), 6 * u.std(0)))
    line = H.fair(fit.x, 20)
    corr, sectors = np.corrcoef(u.T), [*o.m.sector_names, ""]
    real = int((fit.value > line).sum())
    for k in range(min(real, 8)):
        load = fit.loads[:, k]
        side = np.argsort(-load)[:8] if load.max() >= -load.min() else np.argsort(load)[:8]
        kind = pd.Series([sectors[o.m.sectors[its[j]]] for j in side]).mode()[0]
        a.tables.setdefault("fr_misses", []).append({"group": str(k + 1), "names": ", ".join(label(o.m.names[its[j]]) for j in side), "sector": kind, "strength": float(fit.value[k] / line), "link": float((corr[np.ix_(side, side)].sum() - 8) / 56)})
    off = corr[np.triu_indices(len(corr), 1)]
    a.detail = {"groups": real, "average": float(np.abs(off).mean()), "chance": float(np.sqrt(2 / np.pi / len(u))), "names": len(its), "strongest": a.tables["fr_misses"][0]["names"].split(", ")[:3] if real else []}
    if not real:
        a.tables["fr_misses"] = []
    return a


def _moves(text: str, o: R.Model) -> dict[int, float]:
    """`Momentum -5, Market -10` as moves of factors, in percent."""
    at, got = {n.lower(): i for i, n in enumerate(o.names)}, {}
    for part in filter(None, (p.strip() for p in re.split(r"[,;\n]+", text))):
        m = re.fullmatch(r"(.+?)\s+([+-]?\d+(?:\.\d+)?)\s*%?", part)
        if not m or m[1].lower() not in at:
            raise ValueError(f"Could not read “{part}”. Write a factor and how far it moves: Momentum -5")
        got[at[m[1].lower()]] = float(m[2]) / 100
    if not got:
        raise ValueError("Say which factor moves, and how far")
    return got


@card("risk", "fr_shock", {"fr_shock": out("If a factor moves", "faRiskShock", name=("Holding", TEXT, "group"), made=("Adds", PCT, "value"), weight=("Weight", PCT, "group")), "fr_shock_by": out("Through which factors", "faRiskShockBy", name=("Factor", TEXT, "group"), move=("Moves", PCT, "value"), exposure=("Exposure", RATIO, "value"), made=("Adds", PCT, "value"), given=("Yours", BOOL, "group"))},
      (Opt("moves", "Moves", "Market -10", kind="text"), Opt("follow", "Others follow by their links", True, kind="switch"), Opt("count", "Holdings shown", 12, 5, 100, 1)))
def shock(c: Ctx, o_: dict) -> Answer:
    """What it gains or loses when the factors you name move. With links, the others move as they usually do with them, as of now. Names' own moves are left out, since they do not come from a factor."""
    from app.services.portfolio_v2.core.stress import shock as moved

    a = Answer()
    o, fc, s = today(c)
    given = _moves(o_["moves"], o)
    f = moved(fc.cov[0], given, o_["follow"])
    each, w = s.each @ f, np.r_[held(c).w, held(c).v]
    rows = sorted(({"name": n, "made": float(v), "weight": float(k)} for n, v, k in zip(names_of(c), each, w, strict=True)), key=lambda x: -abs(x["made"]))
    rest = rows[o_["count"] :]
    a.tables["fr_shock"] = sorted(rows[: o_["count"]], key=lambda x: x["made"]) + ([{"name": f"{len(rest)} others", "made": sum(x["made"] for x in rest), "weight": sum(x["weight"] for x in rest)}] if rest else [])
    a.tables["fr_shock_by"] = sorted(({"name": n, "move": float(v), "exposure": float(b), "made": float(v * b), "given": i in given} for i, (n, v, b) in enumerate(zip(o.names, f, s.b, strict=True)) if abs(v * b) >= 5e-4 or i in given), key=lambda x: x["made"])
    a.detail = {"total": float(each.sum()), "factors": o.names, "far": float(max(abs(v) / np.sqrt(fc.cov[0][i, i] * 21) for i, v in given.items()))}
    return a


@card("risk", "fr_past", {"fr_past": out("Past crises on today's exposures", "faRiskPast", crisis=("Crisis", TEXT, "group"), made=("It would have made", PCT, "value"), factors=("From factors", PCT, "value"), own=("From names by themselves", PCT, "value"), market=("The market", PCT, "was"), measured=("Measured", PCT, "value"), worst=("Worst fall on the way", PCT, "value"), start=("From", DATE, "group"), end=("To", DATE, "group"))},
      (Opt("start", "Own dates from", "", kind="text"), Opt("end", "to", "", kind="text")))
def past(c: Ctx, o_: dict) -> Answer:
    """The factors' returns of those days on today's exposures, with what each name did beyond them where it traded then. The measured share is the money in names that did; for the rest only the factors speak, and that part is an estimate."""
    from app.services.portfolio_v2.core.stress import CRISES

    a = Answer()
    o, _, s = today(c)
    h, dates = held(c), o.m.dates
    spans = list(CRISES)
    if o_["start"] and o_["end"]:
        try:
            spans.insert(0, ("Your dates", str(pd.Timestamp(o_["start"]).date()), str(pd.Timestamp(o_["end"]).date())))
        except ValueError as e:
            raise ValueError("Write dates as 2020-02-19") from e
    k = np.array(o.kinds) == "market"
    for name, start, end in spans:
        d = np.flatnonzero((dates > pd.Timestamp(start)) & (dates <= pd.Timestamp(end)))
        if not len(d) or d[0] < o.begin or dates[0] > pd.Timestamp(start):
            continue
        by = o.f[d] @ s.b
        u = o.left[d][:, h.at]
        have = np.isfinite(u).mean(0) > 0.9
        alone = np.nan_to_num(u) @ np.where(have, h.w, 0)
        line = np.cumprod(1 + by + alone)
        a.tables.setdefault("fr_past", []).append({"crisis": name, "made": float(line[-1] - 1), "factors": float(np.prod(1 + by) - 1), "own": float(line[-1] - np.prod(1 + by)), "market": float(np.prod(1 + o.f[d][:, k].sum(1)) - 1), "measured": float(np.abs(h.w)[have].sum() / (np.abs(h.w).sum() + np.abs(h.v).sum())), "worst": float(min((line / np.maximum.accumulate(np.r_[1.0, line])[1:] - 1).min(), line.min() - 1, 0)), "start": start, "end": end})
    if "fr_past" not in a.tables:
        raise ValueError("The model does not reach back to any of these days")
    worst = min(a.tables["fr_past"], key=lambda x: x["made"])
    a.detail = {"worst": worst["crisis"], "worst_made": worst["made"], "count": len(a.tables["fr_past"])}
    return a


@card("risk", "fr_back", {"fr_back": out("What would lose this much", "faRiskBack", name=("Factor", TEXT, "group"), move=("Moves", PCT, "value"), swings=("In its own swings", RATIO, "value"), made=("Adds", PCT, "value"))},
      (Opt("loss", "Loss", 0.1, 0.01, 0.9, 0.01, kind="share"), Opt("days", "Within", 21, 1, 252, 1, unit="days")))
def backwards(c: Ctx, o_: dict) -> Answer:
    """Of all the ways to lose this much in this time, the likeliest one, as the model sees swings and links now. How unlikely it is follows from a bell curve, and real tails are fatter, so take the chance as the least it could be."""
    from scipy.stats import norm

    a = Answer()
    o, fc, s = today(c)
    cov, own = fc.cov[0] * o_["days"], s.own.sum() * o_["days"]
    var = float(s.b @ cov @ s.b + own)
    f = -o_["loss"] * (cov @ s.b) / var
    sd = np.sqrt(np.diag(cov))
    rows = [{"name": n, "move": float(v), "swings": float(v / z) if z > 0 else 0.0, "made": float(v * b)} for n, v, z, b in zip(o.names, f, sd, s.b, strict=True)]
    rows.append({"name": "Each name by itself", "move": None, "swings": None, "made": float(-o_["loss"] * own / var)})
    a.tables["fr_back"] = sorted(rows, key=lambda x: x["made"])
    far = o_["loss"] / np.sqrt(var)
    a.detail = {"far": float(far), "chance": float(norm.sf(far)), "loss": o_["loss"], "days": o_["days"]}
    return a


@card("risk", "fr_days", {"fr_days": out("Days most like now", "faRiskDays", date=("Date", DATE, "group"), alike=("Distance", RATIO, "value"), after=("It made after", PCT, "value"), market=("The market made", PCT, "was")), "fr_days_all": out("What followed", "faRiskAfter", after=("Return after", PCT, "value"))},
      (Opt("count", "Days", 20, 5, 100, 5), Opt("back", "Judged on the last", 21, 5, 126, 1, unit="days"), Opt("ahead", "And the next", 21, 5, 126, 1, unit="days")))
def days_like(c: Ctx, o_: dict) -> Answer:
    """Past days whose recent factor returns and swings were nearest to today's, each at least a month from the next, and what today's exposures made after them. The factors are set to equal swings first. A few days cannot say much, so the range of all days stands beside them."""
    a = Answer()
    o, _, s = today(c)
    f, n, ahead = o.f[o.begin :], o_["back"], o_["ahead"]
    sd = f.std(0)
    sum_ = np.cumsum(np.vstack([np.zeros(f.shape[1]), f]), 0)
    move = (sum_[n:] - sum_[:-n]) / (sd * np.sqrt(n))  # row i ends on day i + n - 1
    sq = np.cumsum(np.vstack([np.zeros(f.shape[1]), f**2]), 0)
    swing = np.log(np.sqrt((sq[n:] - sq[:-n]) / n) / sd + 1e-9)
    state = np.column_stack([move, 1.5 * swing])
    gap = np.sqrt(((state - state[-1]) ** 2).mean(1))
    by = f @ s.b
    total, mk = np.cumsum(np.r_[0, by]), np.cumsum(np.r_[0, f[:, 0]])
    end = np.arange(len(state)) + n  # one past the day
    ok = end + ahead <= len(f)
    ok[-max(n, 21) :] = False
    picked: list[int] = []
    for i in np.argsort(gap):
        if ok[i] and all(abs(i - j) >= 21 for j in picked):
            picked.append(int(i))
            if len(picked) == o_["count"]:
                break
    if len(picked) < 5:
        raise ValueError("Too short a record to find days like now")
    dates = o.m.dates[o.begin :]
    after = lambda i: float(total[end[i] + ahead] - total[end[i]])
    a.tables["fr_days"] = [{"date": str(dates[end[i] - 1].date()), "alike": float(gap[i]), "after": after(i), "market": float(mk[end[i] + ahead] - mk[end[i]])} for i in picked]
    every = np.array([after(i) for i in np.flatnonzero(ok)[::5]])
    a.tables["fr_days_all"] = [{"after": float(v)} for v in every]
    x = np.array([r["after"] for r in a.tables["fr_days"]])
    a.detail = {"middle": float(np.median(x)), "low": float(np.quantile(x, 0.1)), "high": float(np.quantile(x, 0.9)), "up": float((x > 0).mean()), "usual": float(np.median(every)), "usual_up": float((every > 0).mean()), "count": len(x), "ahead": ahead, "near": float((gap < gap[picked[-1]]).mean())}
    return a


@card("risk", "fr_budget", {"fr_budget": out("Risk budget", "faRiskBudget", name=("Part", TEXT, "group"), takes=("Takes", PCT, "value"), allowed=("Allowed", PCT, "was"), over=("Over", BOOL, "value"))}, (Opt("budget", "Budget", "Market 70, Sectors 15, Styles 15, Own 30", kind="text"),))
def budget(c: Ctx, o_: dict) -> Answer:
    """The share of the risk each part or factor may take, and what it takes now. A part is Market, Sectors, Styles or Own; a factor goes by its name. Shares need not add to all of it."""
    a = Answer()
    o, fc, s = today(c)
    var = R.variance(s.b, fc.cov[0], np.ones(len(s.own)), s.own)
    part = s.b * (fc.cov[0] @ s.b) / var
    takes = {n.lower(): float(p) for n, p in zip(o.names, part, strict=True)} | {k.removeprefix("the "): float(part[v].sum()) for k, v in _groups(o).items()} | {"own": float(s.own.sum() / var)}
    for piece in filter(None, (p.strip() for p in re.split(r"[,;\n]+", o_["budget"]))):
        m = re.fullmatch(r"(.+?)\s+(\d+(?:\.\d+)?)\s*%?", piece)
        if not m or m[1].lower() not in takes:
            raise ValueError(f"Could not read “{piece}”. Write a part and its share: Momentum 10")
        t, most = takes[m[1].lower()], float(m[2]) / 100
        a.tables.setdefault("fr_budget", []).append({"name": m[1], "takes": t, "allowed": most, "over": abs(t) > most + 1e-9})
    if "fr_budget" not in a.tables:
        raise ValueError("Give a part and the share it may take")
    a.detail = {"over": [x["name"] for x in a.tables["fr_budget"] if x["over"]], "names": ["Market", "Sectors", "Styles", "Own", *o.names[1:]]}
    return a


def table(c: Ctx, what: str) -> str:
    """The model's own tables as text, with the day and the version on the first line."""
    o = R.model(spec(c))
    day = len(o.m.dates) - 1
    fc = o.forecasts(np.array([day]))
    its = np.flatnonzero(o.ok[-1])
    if what == "exposures":
        t = pd.DataFrame(o.exposures(len(o.at) - 1, its), index=[label(o.m.names[j]) for j in its], columns=o.names)
    elif what == "covariance":
        t = pd.DataFrame(fc.cov[0] * YEAR, index=o.names, columns=o.names)
    elif what == "own":
        t = pd.DataFrame({"own risk a year": np.sqrt(fc.own[0][its] * YEAR), "days it rests on": fc.count[0][its].astype(int)}, index=[label(o.m.names[j]) for j in its])
    elif what == "returns":
        t = pd.DataFrame(o.f[o.begin :], index=[str(x.date()) for x in o.m.dates[o.begin :]], columns=o.names)
    else:
        raise KeyError("No such table")
    import hashlib

    said = hashlib.sha256(repr((o.spec, market.version())).encode()).hexdigest()[:8]
    return f"# {what}, prices to {o.m.dates[-1].date()}, version {said}\n" + t.rename_axis("name" if what != "returns" else "date").to_csv(float_format="%.8g")
