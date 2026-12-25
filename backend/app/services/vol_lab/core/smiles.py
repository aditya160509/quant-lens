"""Clean smiles from a day's file of options: only strikes that traded, the forward from calls and puts together, and only the side that is out of the money."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .implied import cdf, free, implied

LEAST = 5  # strikes a maturity needs
RATE = 0.065  # India's short rate. A strike near the forward hardly depends on it


def forwards(t: pd.DataFrame) -> pd.DataFrame:
    """The forward of each name and maturity: strike + call - put at the five strikes where call and put are nearest in price. `apart` is how far these five disagree."""
    both = t.pivot_table(index=["name", "expiry", "strike"], columns="call", values="price", aggfunc="first").dropna()
    if both.empty or both.shape[1] < 2:
        return pd.DataFrame(columns=["name", "expiry", "forward", "apart", "pairs"])
    both["gap"] = both[True] - both[False]
    both = both.reset_index()
    both["far"] = both["gap"].abs()
    near = both.sort_values("far").groupby(["name", "expiry"]).head(5)
    near = near.assign(f=near["strike"] + near["gap"])
    g = near.groupby(["name", "expiry"])["f"]
    return pd.DataFrame({"forward": g.median(), "apart": (g.max() - g.min()) / g.median(), "pairs": g.size()}).reset_index()


def points(t: pd.DataFrame, day: pd.Timestamp, rate: float = RATE) -> pd.DataFrame:
    """One row for each strike with its implied volatility. `t` has name, expiry, strike, call, price, volume and open."""
    t = t[(t["price"] > 0) & (t["expiry"] > day)].copy()
    t["years"] = (t["expiry"] - day).dt.days / 365
    t["price"] *= np.exp(rate * t["years"])
    t = t.merge(forwards(t), on=["name", "expiry"])
    t = t[(t["pairs"] >= 3) & (t["apart"] < 0.03)]
    t["k"] = np.log(t["strike"] / t["forward"])
    t = t[t["call"] == (t["k"] > 0)]
    if t.empty:
        return t.assign(vol=[])
    t["vol"] = implied((t["price"] / t["forward"]).to_numpy(), t["k"].to_numpy(), t["years"].to_numpy(), t["call"].to_numpy())
    wide = t["k"].abs() / (t["vol"] * np.sqrt(t["years"]))  # beyond four of its own steps a price is a tick, not a view
    return t[t["vol"].between(0.02, 4) & (wide < 4)].sort_values(["name", "expiry", "k"])


COLUMNS = ("name", "expiry", "years", "forward", "atm", "put25", "call25", "free", "strikes", "volume", "open")


def summary(p: pd.DataFrame) -> pd.DataFrame:
    """The figures of each smile that are kept for every day: the middle, 25 delta on both sides, and the volatility from all strikes together."""
    rows = []
    for (name, expiry), g in p.groupby(["name", "expiry"], sort=False):
        k, v, y = g["k"].to_numpy(), g["vol"].to_numpy(), float(g["years"].iloc[0])
        if len(k) < LEAST or k[0] > -0.005 or k[-1] < 0.005:
            continue
        atm = float(np.interp(0, k, v))
        s = v * math.sqrt(y)
        call = np.array([cdf(-a / b + b / 2) for a, b in zip(k, s, strict=True)])  # falls as k rises
        put25, call25 = (float(np.interp(-d, -call, v)) if call[-1] <= d <= call[0] else math.nan for d in (0.75, 0.25))
        rows.append((name, expiry, y, float(g["forward"].iloc[0]), atm, put25, call25, free(k, v, y), len(k), float(g["volume"].sum()), float(g["open"].sum())))
    return pd.DataFrame(rows, columns=COLUMNS)
