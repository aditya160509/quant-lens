"""Factors the reader brings: a file of one factor's returns, or a hidden factor kept by name. Both are read like a published one, so every page and the other labs can use them."""

from __future__ import annotations

import time
import uuid
from dataclasses import replace
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

from . import hidden, ideas, market
from .published import Series

GROUPS = ("file", "hidden")


def listing() -> list[dict[str, str]]:
    """Every factor of the reader's own, by key and name."""
    return [{"key": f"hidden:{k}", "name": v["name"], "theme": "Hidden"} for k, v in (ideas.kv("hidden") or {}).items()] + [{"key": f"file:{f['id']}", "name": f["name"].rsplit(".", 1)[0], "theme": "Yours"} for f in ideas.files() if f["kind"] == "returns"]


def keep(name: str, names: list[str], vector: np.ndarray, days: int, est: tuple) -> dict[str, str]:
    """Keep one hidden factor: the names it was found among, how much of each it holds, and how it was found."""
    all_, key = ideas.kv("hidden") or {}, uuid.uuid4().hex[:8]
    if len(all_) >= 50:
        raise ValueError("Fifty hidden factors are kept already. Remove one first")
    all_[key] = {"name": name.strip()[:80] or "Hidden factor", "names": names, "vector": [round(float(v), 8) for v in vector], "days": days, "est": list(est), "at": time.time()}
    ideas.kv("hidden", all_)
    return {"key": f"hidden:{key}", "name": all_[key]["name"]}


def drop(key: str) -> None:
    all_ = ideas.kv("hidden") or {}
    if all_.pop(key.removeprefix("hidden:"), None) is None:
        raise KeyError("That factor is not kept here")
    ideas.kv("hidden", all_)


@lru_cache(maxsize=32)
def _hidden(version: tuple, names: tuple, vector: tuple, days: int, est: tuple) -> pd.Series:
    """Its daily returns. The names' weights come from the days before each month and are traded a close later; which of a month's factors is this one is told by following it back from the one that was kept."""
    m = market.market()
    its = [m.at[n] for n in names if n in m.at]
    if len(its) < 8:
        raise ValueError("Too few of the names this factor was found among still have prices")
    r = np.nan_to_num(np.asarray(m.r)[:, its].astype(float))
    traded = np.isfinite(np.asarray(m.r)[:, its]).mean(1) > 0.9
    begin = int(np.argmax(traded))
    r, dates = r[begin:], m.dates[begin:]
    v = np.array([x for n, x in zip(names, vector, strict=True) if n in m.at])
    t = hidden.trace(r, 1, days, est=est, start=(v / np.linalg.norm(v))[:, None])
    lost = np.flatnonzero(~np.isfinite(t.value[:, 0]))
    first = int(lost[-1]) + 1 if len(lost) else 0
    if first >= len(t.at):
        raise ValueError("This factor cannot be found in the latest days any more")
    out = np.full(len(r), np.nan)
    for a in range(first, len(t.at)):
        w = t.vector[a][:, 0] / np.where(t.swing[a] > 1e-9, t.swing[a], np.inf)
        up, down = w[w > 0].sum(), -w[w < 0].sum()
        w = w / (max(up, down) if min(up, down) > 0.1 * max(up, down) else up + down)
        s, e = t.at[a] + 2, t.at[a + 1] + 2 if a + 1 < len(t.at) else len(r)
        out[s:e] = r[s:e] @ w
    return pd.Series(out, dates).dropna()


def series(key: str) -> Series:
    s = _series(key)
    if not (end := market.view().end):
        return s
    n = int(s.dates.searchsorted(pd.Timestamp(end), side="right"))
    if n < 24:
        raise ValueError(f"{s.name} has no record up to {end}")
    return replace(s, dates=s.dates[:n], r=s.r[:n])


def _series(key: str) -> Series:
    group, _, it = key.partition(":")
    if group == "file":
        said = next((f for f in ideas.files() if f["id"] == it and f["kind"] == "returns"), None)
        if said is None:
            raise KeyError("That file is not kept here any more")
        t = ideas.file(it)
        x = pd.Series(t["score"].to_numpy(float), pd.DatetimeIndex(t["date"])).dropna().sort_index()
        if len(x) < 24:
            raise ValueError("The file has fewer than 24 returns")
        apart = float(np.median(np.diff(x.index.to_numpy()) / np.timedelta64(1, "D")))
        if 4 < apart < 25:
            raise ValueError("The returns are neither daily nor monthly")
        return Series(key, said["name"].rsplit(".", 1)[0], "Yours", "From your file.", "Yours", x.index[0].year - 1, (0, 0), x.index, x.to_numpy(), 12 if apart >= 25 else 252, "Your file", "")
    kept: dict[str, Any] | None = (ideas.kv("hidden") or {}).get(it)
    if kept is None:
        raise KeyError("That factor is not kept here any more")
    x = _hidden(market.version(), tuple(kept["names"]), tuple(kept["vector"]), kept["days"], tuple(kept["est"]))
    return Series(key, kept["name"], "Hidden", f"Found from the returns of {len(kept['names'])} names alone.", "Yours", x.index[0].year - 1, (0, 0), x.index, x.to_numpy(), 252, "Hidden factors", "")
