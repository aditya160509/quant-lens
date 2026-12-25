"""Factors as symbols, for charts, benchmarks and drivers: F: and the factor's key. F:MOM_12 is one built here and F:FRENCH_HML a published one."""

from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
import pandas as pd

from . import build, library, market, published, statements

MARK = "F:"


@lru_cache(maxsize=2)
def _all(stamp: tuple) -> dict[str, tuple[str, str]]:
    have = {"prices"} | ({"sectors"} if market.sector_of() else set()) | ({"statements"} if statements.source() else set())
    keys = [(k, f.name) for k, f in library.ALL.items() if f.needs in have]
    keys += [(k, published.series(k).name) for where in ("usa", "india") for k in published.factors(where) if published.series(k).per_year == 252]  # a monthly one has no daily line
    return {MARK + re.sub(r"[^A-Z0-9]+", "_", k.upper()): (k, name) for k, name in keys}


def known() -> dict[str, tuple[str, str]]:
    """Each symbol with the factor's key and its name. The reader's own come first, under their names."""
    from . import mine

    own: dict[str, tuple[str, str]] = {}
    for x in mine.listing():
        slug = MARK + (re.sub(r"[^A-Z0-9]+", "_", x["name"].upper()).strip("_") or x["key"].split(":")[1].upper())
        while slug in own:
            slug += "_2"
        own[slug] = (x["key"], x["name"])
    return own | _all(tuple(sorted((k, v.get("downloaded", "")) for k, v in published.log().items())))


def matching(text: str) -> list[dict[str, str]]:
    w = text.strip().upper()
    return [{"symbol": s, "name": name} for s, (_, name) in known().items() if w and (w in s or w in name.upper())]


def label(ref: str) -> str:
    return known().get(ref.upper(), ("", "Missing factor"))[1]


def line(ref: str) -> pd.Series:
    """What a dollar in it became, from 100: bought in what it buys, with as much sold of what it sells, before costs."""
    got = known().get(ref.upper())
    if got is None:
        raise ValueError(f"No factor called {ref}")
    if got[0] in library.ALL:
        b = build.one(got[0], build.Recipe())
        r, dates = b.side(), b.dates
    else:
        s = published.series(got[0])
        if s.per_year != 252:
            raise ValueError(f"{s.name} is by month, so it has no daily line")
        r, dates = s.r, s.dates
    return pd.Series(np.cumprod(1 + np.nan_to_num(r)) * 100, dates)
