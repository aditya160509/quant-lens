"""Factor returns others publish: French, AQR, the q-factors, Global Factor Data and the Indian library. Read from the files scripts/factor_files.py downloads; nothing is fetched here."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from .library import ALL
from .market import FILES, view

HOW = "Run scripts/factor_files.py on this computer to download them"
SETS = {"french": "Kenneth French", "aqr": "AQR", "q5": "Hou, Xue and Zhang", "jkp_usa": "Global Factor Data", "jkp_ind": "Global Factor Data, India", "india": "IIM Ahmedabad", "osap": "Open Source Asset Pricing", "invespar": "Invespar", "world": "Global Factor Data"}
MONTHLY = ("jkp_usa", "jkp_ind", "osap", "invespar")
THEMES = {"Short-Term Reversal": "Reversal", "Low Leverage": "Leverage"}  # the other themes keep their names, in sentence case
OSAP = {  # themes of Open Source Asset Pricing by the names used here
    "valuation": "Value", "momentum": "Momentum", "accruals": "Accruals", "profitability": "Profitability", "profitability alt": "Profitability", "investment": "Investment", "investment alt": "Investment", "investment growth": "Investment", "asset composition": "Quality", "leverage": "Leverage", "liquidity": "Liquidity", "volume": "Liquidity", "volatility": "Low risk", "risk": "Low risk", "cash flow risk": "Low risk", "size": "Size", "short-term reversal": "Reversal", "long term reversal": "Reversal",
    "external financing": "Debt issuance", "sales growth": "Investment", "earnings forecast": "Analysts", "earnings event": "Earnings", "earnings growth": "Profit growth", "recommendation": "Analysts", "lead lag": "Momentum", "R&D": "Research and development", "ownership": "Holders", "short sale constraints": "Shorts", "optionrisk": "Options", "informed trading": "Options", "composite accounting": "Quality", "delayed processing": "Earnings", "default risk": "Leverage", "payout indicator": "Payout", "info proxy": "Holders", "other": "Other",
}
INVESPAR = {
    "SMB5": ("India, size (Invespar)", "Size", "Small Indian companies less large ones.", "Invespar", 2020, (0, 0)), "HML": ("India, value (Invespar)", "Value", "Cheap Indian companies less dear ones.", "Invespar", 2020, (0, 0)), "RMW": ("India, profitability", "Profitability", "Profitable Indian companies less the rest.", "Invespar", 2020, (0, 0)), "CMA": ("India, investment", "Investment", "Indian companies that expand little less those that expand much.", "Invespar", 2020, (0, 0)),
    "WML": ("India, momentum (Invespar)", "Momentum", "The past year's Indian winners less its losers.", "Invespar", 2020, (0, 0)), "MF": ("India, market (Invespar)", "Market", "All Indian shares less treasury bills.", "Invespar", 2020, (0, 0)), "CMS": ("India, conservative less speculative", "Low risk", "Calm Indian shares with payouts and momentum less the reverse.", "Blitz and van Vliet", 2018, (1929, 2016)),
}
NAMED = {  # name, theme, what it does, paper, year published, the years it looked at
    "french:Mkt-RF": ("Market", "Market", "All US shares less treasury bills.", "Sharpe", 1964, (0, 0)),
    "french:SMB": ("Size (SMB)", "Size", "Small companies less large ones.", "Fama and French", 1993, (1963, 1991)),
    "french:HML": ("Value (HML)", "Value", "Cheap companies by book value less dear ones.", "Fama and French", 1993, (1963, 1991)),
    "french:RMW": ("Profitability (RMW)", "Profitability", "Companies with high operating profit less those with low.", "Fama and French", 2015, (1963, 2013)),
    "french:CMA": ("Investment (CMA)", "Investment", "Companies that expand little less those that expand much.", "Fama and French", 2015, (1963, 2013)),
    "french:Mom": ("Momentum (UMD)", "Momentum", "The past year's winners less its losers.", "Carhart", 1997, (1963, 1993)),
    "french:ST_Rev": ("Reversal, rebuilt daily (ST Rev)", "Reversal", "The past month's losers less its winners, chosen again every day, which few could trade.", "Jegadeesh", 1990, (1934, 1987)),
    "french:LT_Rev": ("Reversal, 5 years (LT Rev)", "Reversal", "The losers of one to five years ago less the winners.", "De Bondt and Thaler", 1985, (1929, 1982)),
    "aqr:QMJ": ("Quality minus junk", "Quality", "Safe, profitable, growing companies less the rest.", "Asness, Frazzini and Pedersen", 2019, (1957, 2016)),
    "aqr:BAB": ("Betting against beta", "Low risk", "Low-beta shares, borrowed up, less high-beta ones, lent down.", "Frazzini and Pedersen", 2014, (1926, 2012)),
    "aqr:HML Devil": ("Value at today's prices", "Value", "Book value against the price of now, not of six months ago.", "Asness and Frazzini", 2013, (1950, 2011)),
    "q5:R_ME": ("Size (q)", "Size", "Small companies less large ones.", "Hou, Xue and Zhang", 2015, (1972, 2012)),
    "q5:R_IA": ("Investment (q)", "Investment", "Companies that invest little less those that invest much.", "Hou, Xue and Zhang", 2015, (1972, 2012)),
    "q5:R_ROE": ("Return on equity (q)", "Profitability", "High quarterly return on equity less low.", "Hou, Xue and Zhang", 2015, (1972, 2012)),
    "q5:R_EG": ("Expected growth (q)", "Investment", "Companies expected to invest more next year less those expected to invest less.", "Hou, Mo, Xue and Zhang", 2021, (1967, 2018)),
    "india:SMB": ("India, size", "Size", "Small Indian companies less large ones.", "Agarwalla, Jacob and Varma", 2013, (1994, 2012)),
    "india:HML": ("India, value", "Value", "Cheap Indian companies less dear ones.", "Agarwalla, Jacob and Varma", 2013, (1994, 2012)),
    "india:WML": ("India, momentum", "Momentum", "The past year's Indian winners less its losers.", "Agarwalla, Jacob and Varma", 2013, (1994, 2012)),
    "india:MF": ("India, market", "Market", "All Indian shares less treasury bills.", "Agarwalla, Jacob and Varma", 2013, (1994, 2012)),
}


def short(paper: str, year: int) -> str:
    """An author or two by name, more as the first and others."""
    if not paper:
        return ""
    who = [w for w in re.split(r",| and | & ", paper) if w.strip()]
    return f"{paper if len(who) < 3 else f'{who[0].strip()} et al.'} {year}".strip()


@dataclass(frozen=True)
class Series:
    """A published factor: its returns and where they come from."""

    key: str
    name: str
    theme: str
    says: str
    paper: str
    year: int
    sample: tuple[int, int]
    dates: pd.DatetimeIndex
    r: np.ndarray
    per_year: int
    source: str
    downloaded: str


@lru_cache(maxsize=16)
def _read(path: str, stamp: int) -> pd.DataFrame:
    return pd.read_parquet(path).set_index("date").sort_index()


def table(name: str) -> pd.DataFrame | None:
    path = FILES / f"{name}.parquet"
    return _read(str(path), path.stat().st_mtime_ns) if path.exists() else None


def log() -> dict[str, dict]:
    path = FILES / "log.json"
    return json.loads(path.read_text()) if path.exists() else {}


def version() -> tuple:
    """What kept answers about the files go by: the day of each download, and the last day looked at."""
    return (*sorted((k, v.get("downloaded", "")) for k, v in log().items()), view().end)


@lru_cache(maxsize=2)
def _details(path: str, stamp: int) -> dict[str, tuple]:
    return {r.key: (r.name, r.theme, r.paper, int(r.first), int(r.last)) for r in pd.read_parquet(path).itertuples(index=False)}


def details() -> dict[str, tuple]:
    path = FILES / "jkp_names.parquet"
    return _details(str(path), path.stat().st_mtime_ns) if path.exists() else {}


@lru_cache(maxsize=2)
def _signals(path: str, stamp: int) -> dict[str, tuple]:
    return {r.key: (str(r.name), OSAP.get(str(r.theme), str(r.theme).capitalize()), str(r.paper), int(r.year), (int(r.first), int(r.last))) for r in pd.read_parquet(path).itertuples(index=False) if pd.notna(r.year) and pd.notna(r.first) and pd.notna(r.last)}


def signals() -> dict[str, tuple]:
    path = FILES / "osap_names.parquet"
    return _signals(str(path), path.stat().st_mtime_ns) if path.exists() else {}


@lru_cache(maxsize=16)
def _world(path: str, stamp: int, name: str) -> pd.DataFrame:
    t = pd.read_parquet(path, filters=[("name", "==", name)])
    return t.assign(location=t["location"].astype(str)).pivot_table(index="date", columns="location", values="ret").sort_index()


def world(name: str) -> pd.DataFrame | None:
    """One factor of Global Factor Data in every country and region, by month."""
    path = FILES / "world.parquet"
    return _world(str(path), path.stat().st_mtime_ns, name) if path.exists() else None


def _about(key: str) -> tuple[str, str, str, str, int, tuple[int, int]]:
    group, _, column = key.partition(":")
    if key in NAMED:
        return NAMED[key]
    if group == "osap":
        name, theme, paper, year, sample = signals().get(column, (column, "Other", "", 2000, (1963, 2000)))
        return name, theme, "", paper, year, sample
    if group == "invespar":
        return INVESPAR.get(column, (f"India, {column.replace('_', ' ')}", "Other", "", "Invespar", 2020, (0, 0)))
    name, theme, paper, first, last = details().get(column, (column, "Other", "", 1963, 2000))
    year = next((int(w.strip("(),;.")) for w in reversed(paper.replace("(", " ").split()) if w.strip("(),;.")[:4].isdigit() and len(w.strip("(),;.")) == 4), last + 3)
    return f"{name}{', India' if group == 'jkp_ind' else ''}", THEMES.get(theme, theme.capitalize()), "", paper.split("(")[0].strip(), year, (first, last)


def factors(where: str = "usa") -> list[str]:
    """Every published factor on this computer for a country."""
    wanted = ("french", "aqr", "q5", "jkp_usa", "osap") if where == "usa" else ("india", "jkp_ind", "invespar")
    out = [k for k in NAMED if k.split(":")[0] in wanted and (t := table(k.split(":")[0])) is not None and k.split(":", 1)[1] in t]
    for group in wanted:
        if group in MONTHLY and (t := table(group)) is not None:
            out += [f"{group}:{c}" for c in t.columns]
    return out


def series(key: str) -> Series:
    group, _, column = key.partition(":")
    if group in ("file", "hidden"):  # the reader's own
        from . import mine

        return mine.series(key)
    if group not in SETS:
        raise KeyError(f"No factor called {key}")
    if (t := table(group)) is None:
        raise ValueError(f"The factor files are not on this computer. {HOW}")
    if column not in t:
        raise KeyError(f"No factor called {key}")
    x = t[column].dropna()
    if end := view().end:
        x = x[:end]
        if len(x) < 24:
            raise ValueError(f"{_about(key)[0]} has no record up to {end}")
    return Series(key, *_about(key), x.index, x.to_numpy(float), 12 if group in MONTHLY else 252, SETS[group], log().get(group, {}).get("downloaded", ""))


def twin(key: str) -> Series | None:
    """The published series one of ours should move with."""
    group, column = ALL[key].twin if key in ALL else ("", "")
    t = table(group) if group else None
    return series(f"{group}:{column}") if t is not None and column in t else None


def risk_free(dates: pd.DatetimeIndex) -> np.ndarray:
    """Return of treasury bills each day, zero where it is not known."""
    if (t := table("french")) is None:
        return np.zeros(len(dates))
    return t["RF"].reindex(dates).ffill(limit=5).fillna(0).to_numpy()
