"""Screener V2 estimators computations."""
from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .currency import CONFIG, usd_price_matrix
from .data_loader import AS_OF, load_factor_returns, normalize_symbol, price_grid, sessions
from .indicators import SMA, indicators
from .stats import TRADING_DAYS, rank_pct


# Universe-relative columns: ranked over the requested names plus SPY, never stored (plan D04).


def technical_ranks(out: pd.DataFrame) -> pd.DataFrame:
    """Fill the universe-relative columns in place, over exactly the rows given."""
    out["bollinger_width_percentile"] = rank_pct(out["bollinger_band_width"])
    out["short_term_reversal_flag"] = ((rank_pct(out["return_1w"], higher_better=False) >= 90) | (rank_pct(out["return_1m"], higher_better=False) >= 90)).astype(float)
    out["amihud_percentile"] = rank_pct(out["amihud_20d"], higher_better=False)
    out["technical_percentile"] = (
        rank_pct(out["momentum_jt"]) * 0.35
        + rank_pct(out["return_6m"]) * 0.2
        + rank_pct(out["dist_sma_200"]) * 0.15
        + rank_pct(out["realized_vol_63d"], higher_better=False) * 0.15
        + rank_pct(out["dollar_volume_20d"]) * 0.15
    )
    return out


def finish_technical(out: pd.DataFrame, requested_symbols: list[str]) -> pd.DataFrame:
    """Rank over the computed rows (requested names plus SPY), then keep the requested names in order."""
    if out.empty:
        return out
    technical_ranks(out)
    dropped_symbols = sorted(set(requested_symbols) - set(out.index))
    out = out.reindex([s for s in requested_symbols if s in out.index])
    out["beta_spy"] = out["beta_252"]
    out = out.reset_index(drop=True).replace([np.inf, -np.inf], np.nan)
    out.attrs["dropped_symbols"] = dropped_symbols
    out.attrs["dropped_symbol_count"] = len(dropped_symbols)
    return out


def raw_technical_features(symbols: list[str], lookback_days: int = 756, periods: dict[str, Any] | None = None) -> pd.DataFrame:
    """Ticker-local features, one row per requested name or SPY with prices; rank columns left empty."""
    periods = periods or {}
    rsi_period = max(2, int(periods.get("rsi_period", 14)))
    stochastic_period = max(2, int(periods.get("stochastic_period", 14)))
    stochastic_d_period = max(2, int(periods.get("stochastic_d_period", 3)))
    adx_period = max(2, int(periods.get("adx_period", 14)))
    atr_period = max(2, int(periods.get("atr_period", 14)))
    bb_period = max(2, int(periods.get("bollinger_period", 20)))
    bb_std_multiple = max(0.1, float(periods.get("bollinger_std_multiple", 2.0)))
    macd_fast = max(2, int(periods.get("macd_fast_period", 12)))
    macd_slow = max(macd_fast + 1, int(periods.get("macd_slow_period", 26)))
    macd_signal_period = max(2, int(periods.get("macd_signal_period", 9)))
    cross_lookback = max(1, min(252, int(periods.get("cross_lookback_days", 20))))
    g = price_grid()
    names, at = g.rows(sorted({normalize_symbol(s) for s in [*symbols, "SPY"]}))
    stop, least = g.until(at, AS_OF.get()), max(lookback_days, 260)
    if not stop:
        return pd.DataFrame(columns=["ticker"])
    begin = g.since(stop, 2 * max(lookback_days, 300))
    bars = g.take(at, begin, stop)
    config = CONFIG.get()
    as_of_date = pd.to_datetime(periods.get("as_of_date"), errors="coerce") if periods.get("as_of_date") else None
    dated = as_of_date is not None and not pd.isna(as_of_date)
    if dated:
        stop = int(np.searchsorted(g.dates, np.datetime64(as_of_date), side="right"))
        bars = [x[: max(stop - begin, 0)] for x in bars]
    elif not config.get("calendar_ticker"):
        for x in bars[3:]:  # the last `least` quotes of each name, never the shared calendar: another name's extra dates must not shorten its window
            x[(~np.isnan(x[::-1])).cumsum(0)[::-1] > least] = np.nan
    kept = ~np.isnan(bars[3]).all(0)
    if not kept.all():
        names, bars = [n for n, here in zip(names, kept, strict=True) if here], [x[:, kept] for x in bars]
    if not names:
        return pd.DataFrame(columns=["ticker"])
    if calendar := config.get("calendar_ticker", "SPY"):
        days = sessions(calendar, least)
        if not len(days):
            raise ValueError("calendar_ticker has no observed sessions")
    else:
        days = begin + np.flatnonzero(~np.isnan(bars[3]).all(1))
    if days[0] >= begin and days[-1] - days[0] + 1 == len(days) and days[-1] < begin + len(bars[3]):  # every day of the store: a slice will do
        full = [x[days[0] - begin : days[-1] - begin + 1] for x in bars]
    else:
        held = (days >= begin) & (days < begin + len(bars[3]))
        full = [np.full((len(days), len(names)), np.nan, order="F") for _ in bars]
        for x, y in zip(full, bars, strict=True):
            x[held] = y[days[held] - begin]
    if not dated and config.get("calendar_ticker"):  # one that has not traded on any of these days is gone
        here = ~np.isnan(full[3]).all(0)
        names, full = [n for n, k in zip(names, here, strict=True) if k], [np.asfortranarray(x[:, here]) for x in full]
    opens, highs, lows, closes, volumes = full
    prices = pd.DataFrame(closes, index=pd.DatetimeIndex(g.dates[days], name="Date"), columns=pd.Index(names, name="Ticker"))
    usd_prices = usd_price_matrix(prices)
    got = indicators(opens, highs, lows, closes, volumes, usd_prices.to_numpy(float), (rsi_period, stochastic_period, stochastic_d_period, adx_period, atr_period, bb_period, macd_fast, macd_slow, macd_signal_period, cross_lookback, bb_std_multiple))
    price, t = got["close"], len(closes)
    last = pd.Series(prices.index[-1], index=prices.columns).where(prices.iloc[-1].notna())
    col: dict[str, Any] = {"ticker": prices.columns, "price_observation_date": last}
    col |= {k: got[k] for k in ("open", "high", "low")} | {"close": price, "price": price, "volume_today": got["volume_today"], "volume": got["volume_today"]}
    col |= {"volume_20d": got["volume_20d"], "volume_spike_ratio": got["volume_spike_ratio"], "vratio": got["volume_spike_ratio"], "price_usd": got["price_usd"], "dollar_volume_20d": got["dollar_volume_20d"], "dollar_volume_currency": "USD"}
    col |= {k: got[k] for k in ("return_1d", "return_1w", "return_1m", "return_3m", "return_6m", "return_12m", "momentum_jt", "realized_vol_63d", "realized_vol_252d")}
    top, low = got["high_252"], got["low_252"]
    col |= {"prox52": price / np.where(top == 0, np.nan, top), "pct_from_52w_high": price / top - 1.0, "pct_above_52w_low": price / low - 1.0}
    for w in SMA:
        sma, ema = got[f"sma_{w}"], got[f"ema_{w}"]
        col |= {f"sma_{w}": sma, f"dist_sma_{w}": price / sma - 1.0, f"ema_{w}": ema, f"dist_ema_{w}": price / ema - 1.0, f"crossed_above_sma_{w}_today": got[f"above_{w}"], f"crossed_below_sma_{w}_today": got[f"below_{w}"]}
    above = lambda a, b: np.where(np.isnan(a) | np.isnan(b), np.nan, a > b)
    col |= {"sma20_above_sma50": above(got["sma_20"], got["sma_50"]), "sma50_above_sma200": above(got["sma_50"], got["sma_200"])}
    aged = {k: _ages(got[k]) for k in ("sma20_50_cross_days", "sma50_200_cross_days", "golden_cross_age_days", "death_cross_age_days", "macd_cross_days")}
    col |= {k: aged[k] if k in aged else got[k] for k in ("sma20_50_cross_days", "sma50_200_cross_days", "golden_cross_today", "death_cross_today", "golden_cross_within_20d", "death_cross_within_20d", "golden_cross_age_days", "death_cross_age_days", "macd", "macd_signal", "macd_histogram")}
    col |= {"macd_bullish": above(got["macd"], got["macd_signal"]), "macd_cross_days": aged["macd_cross_days"]}
    col |= {k: got[k] for k in ("bollinger_upper", "bollinger_lower", "bollinger_pct_b", "bollinger_band_width")} | {"bollinger_width_percentile": np.nan}
    col |= {"atr_14": got["atr_14"], "atr_pct_price": got["atr_14"] / np.where(price == 0, np.nan, price)}
    col |= {k: got[k] for k in ("adx_14", "dmi_plus", "dmi_minus", "stochastic_k", "stochastic_d", "williams_r", "obv_20d_slope", "rsi_14", "gap_1d", "max_1d_return_252d", "max_1d_return_21d", "min_1d_return_252d")}
    col |= {"consecutive_up_days": got["up_days"].astype(np.int64), "consecutive_down_days": got["down_days"].astype(np.int64), "short_term_reversal_flag": np.nan, "beta_return_currency": "USD"}
    out = pd.DataFrame(col, index=prices.columns)
    dollars, spy = usd_prices.to_numpy(float), names.index("SPY") if "SPY" in names else None
    with np.errstate(all="ignore"):
        usd_returns = dollars[1:] / dollars[:-1] - 1.0
    if spy is not None and t >= 252:
        near = usd_returns[-252:] if t > 252 else np.vstack([np.full(len(names), np.nan), usd_returns])
        market = near[:, spy]
        gap, var = market - market.mean(), market.var(ddof=1)  # a name with a gap has no beta, so plain sums do
        out["beta_252"] = gap @ (near - near.mean(0)) / 251 / var if var else np.nan
        out["beta_252_unavailable_reason"] = np.where(out["beta_252"].notna(), None, "missing returns in 252-session window")
    else:
        out["beta_252"] = np.nan
        out["beta_252_unavailable_reason"] = "insufficient_history" if t < 252 else "spy_series_missing"
        out["relative_return_3m_spy"] = np.nan
    if spy is not None and t > 63:
        moved = dollars[-1] / dollars[-64] - 1
        out["relative_return_3m_spy"] = moved - moved[spy]
    out["amihud_20d"] = got["amihud_20d"]
    out["amihud_percentile"] = np.nan
    out["ivol_ff3_63d"] = _idiosyncratic_vol(pd.DataFrame(usd_returns[-63:], index=prices.index[1:][-63:], columns=prices.columns), load_factor_returns())
    out["yang_zhang_vol_21d_estimate"] = got["yang_zhang"]
    out["vol_estimate_method"] = "yang_zhang_63d_scaled_21d"
    out["technical_percentile"] = np.nan
    out["beta_effective"] = out["beta_252"]
    out["beta_effective_source"] = np.where(out["beta_252"].notna(), "spy_true_beta", "unavailable")
    return out


def _ages(found: np.ndarray) -> np.ndarray:
    """A column of ages. With none at all it holds None, as a column of nothing did before."""
    return found if np.isfinite(found).any() else np.full(len(found), None)


def _idiosyncratic_vol(returns: pd.DataFrame, factors: pd.DataFrame) -> pd.Series:
    """FF3 residual vol for every ticker in one least-squares projection.

    A ticker needs all 63 rows of returns and factors observed, so eligible tickers share one X.
    Same pseudo-inverse as statsmodels OLS; results match it to floating-point rounding (rtol 1e-9).
    """
    required = ["mkt_rf", "smb", "hml", "rf"]
    out = pd.Series(np.nan, index=returns.columns, dtype=float)
    if len(returns) < 63 or not set(required).issubset(factors.columns):
        return out
    aligned = factors.set_index("date")[required].reindex(returns.index).to_numpy(dtype=float)
    values = returns.to_numpy(dtype=float)
    if np.isnan(aligned).any():
        return out
    eligible = ~np.isnan(values).any(axis=0)
    if not eligible.any():
        return out
    y = values[:, eligible] - aligned[:, 3:]
    x = np.column_stack([np.ones(len(returns)), aligned[:, :3]])
    # Row-by-row accumulation, not matmul: BLAS/SIMD blocking changes low bits with the batch
    # width, and a ticker's value must not depend on which other tickers were requested.
    projector = np.linalg.pinv(x)
    coef = np.zeros((x.shape[1], y.shape[1]))
    for j in range(len(y)):
        coef += projector[:, j:j + 1] * y[j]
    residuals = y.copy()
    for i in range(x.shape[1]):
        residuals -= x[:, i:i + 1] * coef[i]
    squares = np.zeros(y.shape[1])
    for row in residuals:
        squares += row * row
    out.iloc[np.flatnonzero(eligible)] = np.sqrt(squares / len(y) * TRADING_DAYS)
    return out
