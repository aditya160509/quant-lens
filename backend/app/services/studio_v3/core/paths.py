"""Backtest > When and > Paths: P&L by market regime, seasonality, and trade-order Monte Carlo (PAGES §3.2)."""

from __future__ import annotations

import numpy as np
import pandas as pd

RUIN_LEVELS = (0.1, 0.2, 0.3, 0.4, 0.5)


def regimes(bench: np.ndarray, dates: pd.DatetimeIndex, trend: int = 200, vol: int = 20, cut: float = 0.5) -> np.ndarray:
    """Label each bar from the benchmark known at that bar's close: trend (against its `trend`-day mean) × volatility (over `vol` days, against its own past at the `cut` quantile)."""
    s = pd.Series(bench, index=dates)
    mean, moves = s.rolling(trend, min_periods=trend).mean(), s.pct_change().rolling(vol, min_periods=vol).std()
    usual = moves.expanding(min_periods=60).quantile(cut)
    out = np.array([f"{t}, {'high' if h else 'low'} vol" for t, h in zip(np.where(s >= mean, "trend up", "trend down"), moves > usual, strict=True)], dtype=object)
    out[(mean.isna() | usual.isna()).to_numpy()] = "warm-up"
    return out


def by_regime(labels: np.ndarray, entry_bar: np.ndarray, pnl: np.ndarray, ret: np.ndarray) -> list[dict]:
    rows = []
    at = labels[entry_bar]
    total = float(pnl.sum())
    for lab in sorted(set(at)):
        m = at == lab
        rows.append({"regime": lab, "trades": int(m.sum()), "pnl": float(pnl[m].sum()), "share": float(pnl[m].sum() / total) if total > 0 else None,
                     "win_rate": float((pnl[m] > 0).mean()), "avg_return": float(ret[m].mean()), "days": int((labels == lab).sum())})
    return sorted(rows, key=lambda r: -r["pnl"])


def seasonality(equity: np.ndarray, dates: pd.DatetimeIndex) -> list[dict]:
    m = pd.Series(equity, index=dates).resample("ME").last().pct_change().dropna()
    g = m.groupby(m.index.month)
    return [{"month": pd.Timestamp(2000, k, 1).strftime("%b"), "mean": float(v.mean()), "hit_rate": float((v > 0).mean()), "years": len(v)} for k, v in g]


METHODS = ("shuffle", "resample", "blocks", "skip")


def trade_monte_carlo(pnl: np.ndarray, capital: float, n: int = 1000, seed: int = 7, method: str = "shuffle") -> dict | None:
    """The same closed trades with different luck, n times: reshuffled, drawn with replacement, drawn in runs of neighbours (keeps streaks), or with one in ten missed."""
    count = len(pnl)
    if count < 10:
        return None
    if method not in METHODS:
        raise ValueError(f"method is one of {', '.join(METHODS)}")
    rng = np.random.default_rng(seed)
    if method == "shuffle":
        drawn = rng.permuted(np.tile(pnl, (n, 1)), axis=1)
    elif method == "resample":
        drawn = pnl[rng.integers(0, count, (n, count))]
    elif method == "blocks":
        size = max(2, round(count ** (1 / 3)) * 2)
        starts = rng.integers(0, count, (n, -(-count // size)))
        drawn = pnl[((starts[:, :, None] + np.arange(size)) % count).reshape(n, -1)[:, :count]]
    else:
        drawn = np.where(rng.random((n, count)) < 0.10, 0.0, pnl)
    paths = np.hstack([np.full((n, 1), capital), capital + np.cumsum(drawn, axis=1)])
    peak = np.maximum.accumulate(paths, axis=1)
    dd = ((paths - peak) / peak).min(axis=1)
    losing = pnl <= 0
    streaks = _longest_rows((drawn <= 0) if method != "skip" else (drawn < 0))
    final = paths[:, -1] / capital - 1
    step = max(1, paths.shape[1] // 200)
    cols = sorted(set(range(0, paths.shape[1], step)) | {paths.shape[1] - 1})
    q = np.percentile(paths[:, cols], [5, 25, 50, 75, 95], axis=0)
    fan = [{"trade": c, "p5": q[0, i], "p25": q[1, i], "p50": q[2, i], "p75": q[3, i], "p95": q[4, i]} for i, c in enumerate(cols)]
    return {
        "fan": fan,
        "drawdown_p95": float(np.percentile(dd, 5)), "drawdown_median": float(np.median(dd)),
        "ruin": [{"drawdown": lvl, "probability": float((dd <= -lvl).mean())} for lvl in RUIN_LEVELS],
        "streak_p95": int(np.percentile(streaks, 95)), "streak_actual": _longest(losing),
        "streaks": [{"length": int(k), "share": float((streaks == k).mean())} for k in range(int(streaks.min()), int(streaks.max()) + 1)],
        "paths": n, "return_p5": float(np.percentile(final, 5)), "return_median": float(np.median(final)), "return_p95": float(np.percentile(final, 95)), "loss_probability": float((final < 0).mean()),
    }


def _longest_rows(flags: np.ndarray) -> np.ndarray:
    """Longest run of true values in each row."""
    count = np.cumsum(flags, axis=1)
    return (count - np.maximum.accumulate(np.where(flags, 0, count), axis=1)).max(axis=1)


def _longest(flags: np.ndarray) -> int:
    best = cur = 0
    for f in flags:
        cur = cur + 1 if f else 0
        best = max(best, cur)
    return best


def conditions(equity: np.ndarray, market: np.ndarray, dates: pd.DatetimeIndex) -> list[dict]:
    """Strategy's daily results split by market conditions known at the prior close (no look-ahead)."""
    r = pd.Series(equity, index=dates).pct_change()
    m = pd.Series(market, index=dates)
    vol = m.pct_change().rolling(20, min_periods=20).std() * np.sqrt(252)
    dd = m / m.cummax() - 1
    ma = m.rolling(200, min_periods=200).mean()
    tests = {"Market above its 200-day average": m > ma, "Market below its 200-day average": m <= ma,
             "Market volatility above 25%": vol > 0.25, "Market volatility 25% or less": vol <= 0.25,
             "Market more than 10% off its high": dd < -0.10, "Market within 10% of its high": dd >= -0.10}
    rows = []
    for name, cond in tests.items():
        known = cond.shift(1).fillna(False).astype(bool) & ma.shift(1).notna()
        x = r[known].dropna()
        if len(x) < 20:
            continue
        sd = x.std()
        rows.append({"condition": name, "days": len(x), "share_of_days": len(x) / r.notna().sum(), "annual_return": float((1 + x).prod() ** (252 / len(x)) - 1),
                     "sharpe": float(x.mean() / sd * np.sqrt(252)) if sd > 0 else None, "hit_rate": float((x > 0).mean())})
    return rows


def rule_check(equity: np.ndarray, dates: pd.DatetimeIndex, target: float, daily_loss: float, max_dd: float, min_days: int, every: int = 21) -> dict:
    """Prop-style evaluation from many start dates: pass on reaching the target after min_days, fail on a daily loss or a drawdown from the start balance."""
    rows = []
    daily = np.r_[0.0, np.diff(equity) / equity[:-1]]
    for s in range(0, len(equity) - max(min_days, 2), every):
        base, outcome, days = equity[s], "open", 0
        for t in range(s + 1, len(equity)):
            days = t - s
            if daily[t] <= -daily_loss:
                outcome = "fail: daily loss"
                break
            if equity[t] / base - 1 <= -max_dd:
                outcome = "fail: drawdown"
                break
            if equity[t] / base - 1 >= target and days >= min_days:
                outcome = "pass"
                break
        rows.append({"start": str(dates[s].date()), "outcome": outcome, "days": days})
    n = len(rows)
    count = {k: sum(r["outcome"] == k for r in rows) for k in ("pass", "fail: daily loss", "fail: drawdown", "open")}
    passed = [r["days"] for r in rows if r["outcome"] == "pass"]
    return {"starts": n, **{k.replace("fail: ", "fail_").replace(" ", "_"): v for k, v in count.items()}, "pass_share": count["pass"] / n if n else None,
            "median_days_to_pass": float(np.median(passed)) if passed else None, "rows": rows}
