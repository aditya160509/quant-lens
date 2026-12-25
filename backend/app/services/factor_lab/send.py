"""A factor of the reader's own handed to the other labs: its scores to Research, what it buys to Portfolio and the Screener, its rule to Studio."""

from __future__ import annotations

import uuid
from typing import Any

import numpy as np
import pandas as pd

from .core import build as B
from .core import ideas, market, own
from .core.own import Design
from .core.statements import ranks
from .pages import trial
from .pages.base import INPUTS

# the factors of the library that Studio's language can spell, a high number being what is bought
SPELLED = {
    "mom_12": "delay(close, 21) / delay(close, 252) - 1", "mom_6": "delay(close, 21) / delay(close, 126) - 1", "mom_mid": "delay(close, 126) / delay(close, 252) - 1", "near_high": "close / highest(close, 253)",
    "rev_1m": "0 - roc(close, 21)", "rev_long": "0 - (delay(close, 252) / delay(close, 1260) - 1)", "low_vol": "0 - std(returns, 252)", "little_traded": "0 - sma(close * volume, 126)", "illiquid": "sma(abs(returns) / (close * volume), 252)",
    "even_trading": "0 - std(close * volume, 252) / sma(close * volume, 252)", "overnight": "sma(open / delay(close, 1) - 1, 21)",
}


def settings(payload: dict[str, Any]) -> dict[str, Any]:
    return {i.opt.key: i.read(payload.get(i.opt.key)) for i in INPUTS["test"]}


def rule(d: Design) -> str:
    """The score in Studio's language."""
    parts = []
    size = sum(abs(p.weight) for p in d.parts)
    for p in d.parts:
        text = SPELLED.get(p.what) if p.kind == "lib" else p.what.strip() if p.kind == "formula" else None
        if text is None:
            raise ValueError(f"{p.name} cannot be written in Studio's language. Send it to Portfolio or Research")
        if "\n" in text or "=" in text.replace("==", "").replace(">=", "").replace("<=", ""):
            raise ValueError("A formula of several lines cannot be sent to Studio yet. Write it on one line")
        parts.append((p.weight, text))
    if len(parts) == 1:
        w, text = parts[0]
        return text if w >= 0 else f"0 - ({text})"
    return " + ".join(f"{w / size:.4g} * rank({t})" for w, t in parts).replace("+ -", "- ")


def lost(d: Design) -> list[str]:
    """What a rule in Studio does not carry."""
    r = d.recipe
    out = [("the mix by record", d.mix != "rank" and len(d.parts) > 1), ("filling of missing scores", d.missing != "out"), ("trimming", d.trim != "none"), ("what is taken out", d.out != "none" or bool(d.out_factors)), ("ranks inside sectors", d.scale.startswith("sector")), ("smoothing", d.smooth > 0), ("books on other days", d.spread > 1), ("weights", r.weight != "equal"), ("the short side", True)]
    return [name for name, on in out if on]


def buys(payload: dict[str, Any]) -> list[tuple[str, float]]:
    """What the factor buys now, by its own weights."""
    d = trial.design(settings(payload))
    m, got = market.market(), own.make(d, ideas.file)
    x = np.where(B.counted(m, got.at[-1:], d.recipe), got.score[-1:], np.nan)
    place = ranks(x)
    g = np.where(np.isfinite(place), np.minimum((np.nan_to_num(place) * d.recipe.groups).astype(int), d.recipe.groups - 1), -1)
    if d.recipe.breaks != "all":
        g = np.where(g >= 0, B.edges(x, m.traded[got.at[-1:]], d.recipe.groups, m.nyse if d.recipe.breaks == "nyse" else None), -1)
    size = own.sizes(d.recipe, m, got.at[-1:])
    w = B.weigh(g, np.nan_to_num(place, nan=0.5), m.traded[got.at[-1:]] if size is None else size, d.recipe, x)[0]
    its = np.flatnonzero(g[0] == d.recipe.groups - 1)
    return sorted(((m.names[j], float(w[j])) for j in its if w[j] > 0), key=lambda t: -t[1])


def risk_model(payload: dict[str, Any]) -> dict[str, Any]:
    """The Risk model page's settings, for Portfolio to estimate risk by."""
    from .core import named
    from .core.risk_model import Spec
    from .pages import Ctx, model

    s = model.spec(Ctx("risk", payload))
    named.send(s)
    return {"href": "/portfolio/construct?estimator=factors", "said": f"Portfolio's factor model is now {'ours' if s == Spec() else 'yours'}. Choose it under Covariance"}


def to_portfolio(payload: dict[str, Any], name: str, count: int) -> dict[str, Any]:
    from app.services.portfolio_v2 import service
    from app.services.portfolio_v2.core import store

    held = buys(payload)[:count]
    whole = sum(w for _, w in held)
    p = service.create(store.Portfolio(name=name, holdings=[store.Holding(ref=n, weight=w / whole, target=w / whole) for n, w in held]))
    return {"href": f"/portfolio/construct?p={p['id']}", "said": f"{len(held)} names it buys"}


def to_screener(payload: dict[str, Any], name: str) -> dict[str, Any]:
    from app.services.screener_v2.core.state import save_universe

    held = [n for n, _ in buys(payload)]
    save_universe(f"factor-{uuid.uuid4().hex[:8]}", name, held)
    return {"href": "/screener/screen", "said": f"{len(held)} names it buys, kept as the universe {name}"}


def to_studio(payload: dict[str, Any], name: str) -> dict[str, Any]:
    from app.services.studio_v3.core import store as studio
    from app.services.studio_v3.core.spec import Strategy

    d = trial.design(settings(payload))
    text, k = rule(d), d.recipe.groups
    frequency = {"day": "daily", "week": "week_start"}.get(d.recipe.every, "month_start")
    left = lost(d)
    # held until it is well out of the group, so that a name on the edge is not bought and sold in turn
    s = studio.create(Strategy(name=name, entry_long=f"rank({text}) > {1 - 1 / k:.4g}", exit_long=f"rank({text}) < {max(1 - 1.5 / k, 0):.4g}", score=text, frequency=frequency, hypothesis=f"From Factors. Not carried over: {', '.join(left)}."))
    return {"href": "/studio/build", "strategy": s["id"], "said": f"Without {', '.join(left)}"}


def to_research(payload: dict[str, Any], folder) -> dict[str, Any]:
    d = trial.design(settings(payload))
    m, got = market.market(), own.make(d, ideas.file)
    a, j = np.nonzero(np.isfinite(got.score))
    folder.mkdir(parents=True, exist_ok=True)
    fid = f"signal_{uuid.uuid4().hex[:12]}.parquet"
    pd.DataFrame({"date": m.dates[got.at[a]], "ticker": np.array(m.names)[j], "signal": got.score[a, j]}).to_parquet(folder / fid, index=False)
    return {"href": "/research/canonical", "upload": fid, "said": f"Scores of {len(np.unique(j))} names on {len(got.at)} days"}


def scores_csv(payload: dict[str, Any], days: int = 120) -> str:
    """The scores of the last changes as a table: names down, dates across."""
    d = trial.design(settings(payload))
    m, got = market.market(), own.make(d, ideas.file)
    keep = np.isfinite(got.score[-days:]).any(0)
    t = pd.DataFrame(got.score[-days:, keep].T, index=[market.label(n) for n, k in zip(m.names, keep, strict=True) if k], columns=[str(x.date()) for x in m.dates[got.at[-days:]]])
    return t.rename_axis("name").to_csv(float_format="%.6g")
