"""The reader's portfolio as one line, from the Portfolio section: its mix as it is today, held all along, cash included."""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..core.subject import Subject
from .base import Ctx


def _book(c: Ctx):
    from app.services.portfolio_v2.core import panel as books

    if not c.portfolio:
        raise ValueError("Choose one of your portfolios above to see this")
    return books.book(c.portfolio)


def weights(c: Ctx) -> list[tuple[str, str, float]]:
    """Ticker, name and share of the value of each holding, the largest first."""
    b = _book(c)
    return sorted(((r, n, float(w)) for r, n, w in zip(b.refs, b.names, b.weights, strict=True) if abs(w) > 1e-9), key=lambda x: -abs(x[2]))


def book(c: Ctx) -> Subject:
    b = _book(c)
    r = b.complete()[0] @ b.weights + b.cash * b.cash_weight
    close = np.r_[1.0, np.cumprod(1 + np.maximum(r, -0.99))]
    last = np.r_[1.0, close[:-1]]
    dates = pd.DatetimeIndex([b.dates[0] - pd.Timedelta(days=1), *b.dates])
    return Subject(b.doc.name or "My portfolio", b.doc.name or "My portfolio", "mix", 252, "USD", dates, last, np.maximum(last, close), np.minimum(last, close), close, None, -1, np.arange(len(close)))
