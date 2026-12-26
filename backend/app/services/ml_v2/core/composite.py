"""Historical factor weighting and next-close long-short portfolios."""
from __future__ import annotations
import numpy as np
import pandas as pd
from app.services.shared.ranks import spearman_by


def daily_ic_table(features, targets, dates):
    """Per-date cross-sectional Spearman IC of every feature column against the target (NaN below 4 pairs)."""
    x = features.to_numpy(float)
    y = targets.reindex(features.index).to_numpy(float)
    codes, days = pd.factorize(pd.Series(np.asarray(dates)), sort=True)
    order = np.argsort(codes, kind="stable")
    counts = np.bincount(codes)
    found = spearman_by(np.asfortranarray(x[order]), y[order], np.r_[0, np.cumsum(counts)])
    kept = counts >= 4
    return pd.DataFrame(found[kept], columns=features.columns, index=pd.Index(days[kept], name="date")) if kept.any() else pd.DataFrame(columns=features.columns)
