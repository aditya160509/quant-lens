"""Readings of this lab as symbols for Studio's chart and for strategies written as code: V: and what it is, such as V:VIX or V:STATE_SPY.

They are levels and cannot be held. Each is as it was known on that day's evening, so a rule that reads one trades after it."""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from . import cboe, files, looks, states
from .subject import subject

MARK = "V:"
FIXED = {"BAROMETER": "Barometer, 0 to 100", "CURVE": "VIX over 3 months", "SLOPE": "Second VIX future over the first", "PREMIUM": "VIX less volatility now", "ODDS": "Implied correlation, 3 months"}
OF = {"VOL": "volatility, last 21 days", "NEXT": "likely volatility, next month", "WEEK": "forecast for next week", "PLACE": "volatility's place in five years", "STATE": "state, 0 calm to 2 stressed"}


def _name(key: str) -> str:
    """A name as Studio spells it, back to ours."""
    from .panel import alias, everywhere

    got = everywhere().get(alias(key))
    if got is None:
        raise ValueError(f"No name called {key}")
    return got[1]


def matching(text: str) -> list[dict[str, str]]:
    """Readings that fit what was typed. A name typed after V: is offered in each of its forms."""
    w = text.strip().upper()
    if not w or not files.path("cboe").exists():
        return []
    q = w.removeprefix(MARK)
    out = [{"symbol": MARK + k, "name": n} for k, n in {**{k: f"{v}, implied" for k, v in cboe.SAID.items()}, **FIXED}.items() if q in k or q in n.upper()]
    m = re.fullmatch(r"(?:(VOL|NEXT|WEEK|PLACE|STATE)_)?([A-Z0-9^=_]+)", q)
    if w.startswith(MARK) and m:
        try:
            said = subject(_name(m[2])).label
            out += [{"symbol": f"{MARK}{k}_{m[2]}", "name": f"{said}, {t}"} for k, t in OF.items() if m[1] in (None, k)]
        except ValueError:
            pass
    return out[:40]


def line(ref: str) -> pd.Series:
    key = ref.upper().removeprefix(MARK)
    if key == "BAROMETER":
        from ..pages.now import barometer

        return barometer({})[0]
    if key in ("CURVE", "PREMIUM"):
        v = cboe.index("VIX")
        if key == "CURVE":
            return (v / cboe.index("VIX3M")).dropna()
        s = subject("^GSPC")
        return (v - pd.Series(s.rolling(21, "close") * 100, s.dates)).dropna()
    if key == "SLOPE":
        return cboe.steady()["slope"].dropna()
    if key == "ODDS":
        return cboe.index("COR3M")
    if key in cboe.table():
        return cboe.index(key)
    what, _, name = key.partition("_")
    if what not in OF or not name:
        raise ValueError(f"No reading called {ref}")
    s = subject(_name(name))
    if what == "VOL":
        return pd.Series(s.rolling(21), s.dates).dropna()
    if what == "NEXT":
        return pd.Series(np.sqrt(s.bands(21)[:, 2] * s.per_year), s.dates).dropna()
    if what == "WEEK":
        return pd.Series(np.sqrt(s.said[5] * s.per_year), s.dates).dropna()
    if what == "PLACE":
        return pd.Series(looks.place(s.rolling(21), 5 * s.per_year, 250), s.dates).dropna()
    return states.read(s)["state"].astype(float)
