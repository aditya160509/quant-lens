"""What this lab found, handed to the others: names to the Screener, the steady-risk rule to Studio, what it made to Portfolio."""

from __future__ import annotations

import uuid
from typing import Any

import numpy as np

from .core import sizing
from .core.panel import find
from .pages import Ctx
from .pages.screen import facts_of
from .pages.size import setup

CODE = '''"""{name} held at a steady {target:.0%} volatility, sized by the forecast of the Volatility lab."""

NAME, FORECAST = "{ticker}", "V:WEEK_{ticker}"
TARGET, MOST, BAND, EVERY = {target:g}, {most:g}, {band:g}, {every}


class Strategy:
    universe = [NAME, FORECAST]  # the forecast is read and never bought

    def on_data(self, ctx):
        if not ctx.every(EVERY):
            return
        said = ctx.value("close", FORECAST)
        if said > 0:
            ctx.target_weights({{NAME: min(TARGET / said, MOST)}}, corridor=BAND)
'''


def to_screener(payload: dict[str, Any], name: str, pick: str) -> dict[str, Any]:
    from app.services.screener_v2.core.state import save_universe

    t = facts_of(Ctx("screen", payload))
    t = {"loud": lambda: t[t["place"] > 0.9], "quiet": lambda: t[t["place"] < 0.1], "all": lambda: t}[pick]()
    if t.empty:
        raise ValueError("No name is on that list now")
    save_universe(f"volatility-{uuid.uuid4().hex[:8]}", name, t.sort_values("place", ascending=False)["name"].tolist())
    return {"href": "/screener/screen", "said": f"{len(t):,} names, kept as the universe {name}"}


def to_studio(payload: dict[str, Any]) -> dict[str, Any]:
    from app.services.studio_v3.core import store as studio
    from app.services.studio_v3.core.spec import Strategy

    c = Ctx("size", payload)
    s, p = c.s, c.p
    if s.family not in ("share", "fund") or find(s.name)[0].family not in ("share", "fund"):
        raise ValueError("Studio has prices of US shares and funds only")
    code = CODE.format(name=s.label, ticker=s.name.replace("-", "_"), target=p["target"], most=p["most"], band=p["band"], every=p["every"])
    got = studio.create(Strategy(name=f"{s.name} at {p['target']:.0%} volatility", code=code, hypothesis="From Volatility: the same risk held in calm and loud markets loses less in the worst months."))
    return {"href": "/studio/build", "strategy": got["id"], "said": "Sized by our forecast for next week" + (f". Allow {p['most']:g} times leverage in its settings" if p["most"] > 1 else "")}


def to_portfolio(payload: dict[str, Any]) -> dict[str, Any]:
    """The daily returns of the rule, after costs, as a line Portfolio can hold, measure and mix."""
    from app.services.portfolio_v2 import service
    from app.services.portfolio_v2.core import store

    c = Ctx("size", payload)
    s, d, r, cash, v = setup(c)
    p = c.p
    x, _ = sizing.ran(sizing.exposures(v[p["by"]], p["target"], p["most"], p["band"], p["every"]), r, cash, p["cost"] / 1e4)
    name = f"{s.name} at {p['target']:.0%} volatility"
    line = store.add_series(name, [str(x_.date()) for x_ in d], [float(q) for q in np.nan_to_num(x)])
    made = service.create(store.Portfolio(name=name, holdings=[store.Holding(ref=f"x:{line['id']}", weight=1, target=1)]))
    return {"href": f"/portfolio/performance?p={made['id']}", "said": f"{line['days']:,} days, after costs"}
