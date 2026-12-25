"""The reader's own measures on a portfolio: of the whole at today's weights, and of each holding."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np

from ..core import figures, risk, store
from ..core.figures import EACH, RETURNS, WHOLE, Lines
from .base import Ctx


def kept() -> list[store.Measure]:
    return [store.Measure(**m) for m in store.kv("measures") or []]


def named(name: str) -> store.Measure:
    if (m := next((m for m in kept() if m.name == name), None)) is None:
        raise ValueError(f"There is no measure of yours called {name}")
    return m


def _last(c: Ctx, days: int) -> slice:
    return slice(-days if days else None, None)


def _day(c: Ctx) -> np.ndarray:
    return np.nan_to_num(c.book.returns[-1])


def of_whole(c: Ctx, m: store.Measure) -> float | None:
    """One number for the portfolio: today's weights held through the last days."""
    tree, at = figures.read(m.text, tuple(WHOLE)), _last(c, m.days)
    asked = figures.names_in(tree)
    share = risk.shares(c.cov, c.w) if asked & {"largest_risk", "bets"} else np.zeros(0)
    how: dict[str, Callable[[], float]] = {
        "value": lambda: c.book.value, "day": lambda: float(_day(c) @ c.w + c.book.cash[-1] * c.book.cash_weight), "cash": lambda: c.book.cash_weight, "holdings": lambda: float(len(c.w)), "largest": lambda: float(c.w.max()),
        "largest_risk": lambda: float(share.max()), "bets": lambda: float(risk.bets(c.cov, c.w)["risk"] or np.nan),
    }
    got = figures.evaluate(tree, Lines(c.mix[at][:, None], c.cash[at], c.benchmark[at], c.market[at]), {k: how[k]() for k in asked & set(how)})[0]
    return float(got) if np.isfinite(got) else None


def of_each(c: Ctx, m: store.Measure, paid: np.ndarray | None = None) -> np.ndarray:
    """One number for each holding on its own."""
    tree, at, w, b = figures.read(m.text, tuple(EACH)), _last(c, m.days), c.w, c.book
    asked = figures.names_in(tree)
    price = b.prices.ffill().iloc[-1].to_numpy(float)

    def rest() -> np.ndarray:
        x = c.x
        whole = x @ w
        return np.array([np.corrcoef(x[:, j], whole - x[:, j] * w[j])[0, 1] if np.std(whole - x[:, j] * w[j]) > 1e-12 else np.nan for j in range(len(w))])

    how: dict[str, Callable[[], np.ndarray]] = {
        "value": lambda: w * b.value, "day": lambda: _day(c), "price": lambda: price, "weight": lambda: w, "target": lambda: b.targets if b.targets is not None else np.full(len(w), np.nan),
        "risk": lambda: risk.shares(c.cov, w), "gain": lambda: w * b.value / paid - 1 if paid is not None else np.full(len(w), np.nan), "correlation": rest,
    }
    return figures.evaluate(tree, Lines(c.full[0][at], c.cash[at], c.benchmark[at], c.market[at]), {k: how[k]() for k in asked & set(how)})


def fits(m: store.Measure) -> dict[str, str]:
    """Where a measure can be used, with the reason where it cannot. A measure that fits nowhere is refused."""
    why: dict[str, str] = {}
    for place, extra in (("whole", tuple(WHOLE)), ("each", tuple(EACH)), ("aim", ())):
        try:
            figures.read(m.text, extra)
        except ValueError as e:
            why[place] = str(e)
    if "whole" in why and "each" in why:
        raise ValueError(why["whole"])
    return why


def words() -> list[dict[str, Any]]:
    """Every figure a formula may name, and where."""
    out = [{"name": k, "label": label, "unit": unit, "whole": True, "each": True} for k, (label, unit, _) in RETURNS.items()]
    for where, extra in (("whole", WHOLE), ("each", EACH)):
        for k, (label, unit) in extra.items():
            old = next((r for r in out if r["name"] == k), None)
            if old:
                old[where] = True
            else:
                out.append({"name": k, "label": label, "unit": unit, "whole": where == "whole", "each": where == "each"})
    return out


def attempt(c: Ctx, m: store.Measure) -> dict[str, Any]:
    """What a formula gives now, for the page that writes it."""
    why = fits(m)
    each = None if "each" in why else of_each(c, m)
    return {"value": None if "whole" in why else of_whole(c, m), "why": why, "holdings": None if each is None else [{"name": n, "value": float(v) if np.isfinite(v) else None} for n, v in zip(c.names, each, strict=True)]}
