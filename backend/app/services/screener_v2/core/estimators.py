"""Screener V2 estimators computations."""
from __future__ import annotations

import math
from typing import Any

import numba
import numpy as np
import pandas as pd

from .data_loader import (
    close_matrix,
    load_factor_returns,
    normalize_symbol,
    ohlcv_for_symbols,
    volume_matrix,
)
from .performance import pivot_last
from .stats import TRADING_DAYS, _safe_div, rank_pct, wilder_smooth


def sma_cross_event(short: pd.DataFrame, long: pd.DataFrame) -> pd.DataFrame:
    short_aligned, long_aligned = short.align(long, join="inner", axis=None)
    if short_aligned.empty or long_aligned.empty:
        return pd.DataFrame()
    above = (short_aligned > long_aligned).astype(float).where(short_aligned.notna() & long_aligned.notna())
    return above.diff()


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
    requested_symbols = [normalize_symbol(s) for s in symbols]
    fetch_symbols = list(dict.fromkeys(requested_symbols + ["SPY"]))
    raw_ohlcv = ohlcv_for_symbols(fetch_symbols, lookback_days=max(lookback_days, 300))
    as_of_date = pd.to_datetime(periods.get("as_of_date"), errors="coerce") if periods.get("as_of_date") else None
    if as_of_date is None or pd.isna(as_of_date) or raw_ohlcv.empty:
        prices = close_matrix(fetch_symbols, lookback_days=max(lookback_days, 260))
        volumes = volume_matrix(fetch_symbols, lookback_days=max(lookback_days, 260))
    else:
        raw_ohlcv = raw_ohlcv[raw_ohlcv["Date"] <= as_of_date]
        prices = pivot_last(raw_ohlcv, "Close")
        volumes = pivot_last(raw_ohlcv, "Volume").reindex(prices.index)
    from .currency import CONFIG
    config = CONFIG.get()
    calendar_symbol = config.get("calendar_ticker", "SPY")
    if calendar_symbol:
        calendar_quotes = ohlcv_for_symbols([config.get('calendar_ticker', 'SPY')])
        if calendar_quotes.empty:
            raise ValueError('calendar_ticker has no observed sessions')
        session_dates = pd.DatetimeIndex(calendar_quotes.Date.drop_duplicates().sort_values().tail(max(lookback_days, 260)))
        prices = prices.reindex(session_dates)
        volumes = volumes.reindex(session_dates)
        raw_ohlcv = raw_ohlcv[raw_ohlcv.Date.isin(session_dates)]
    if prices.empty:
        return pd.DataFrame(columns=["ticker"])
    volumes = volumes.reindex(prices.index) if not volumes.empty else pd.DataFrame(index=prices.index, columns=prices.columns)
    highs = _pivot_ohlc_field(raw_ohlcv, "High", prices.index) if not raw_ohlcv.empty else pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    lows = _pivot_ohlc_field(raw_ohlcv, "Low", prices.index) if not raw_ohlcv.empty else pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    opens = _pivot_ohlc_field(raw_ohlcv, "Open", prices.index) if not raw_ohlcv.empty else pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    del raw_ohlcv
    rets = prices.pct_change(fill_method=None)
    latest = prices.iloc[-1]
    out = pd.DataFrame(index=prices.columns)
    out["ticker"] = out.index
    out["price_observation_date"] = pd.Series(prices.index[-1], index=out.index).where(latest.notna())
    out["open"] = opens.iloc[-1].reindex(out.index)
    out["high"] = highs.iloc[-1].reindex(out.index)
    out["low"] = lows.iloc[-1].reindex(out.index)
    out["close"] = latest
    out["price"] = latest
    out["volume_today"] = volumes.iloc[-1]
    out["volume"] = out["volume_today"]
    out["volume_20d"] = volumes.tail(20).mean().where(volumes.tail(20).count().eq(20))
    out["volume_spike_ratio"] = _safe_div(out["volume_today"], out["volume_20d"])
    out["vratio"] = out["volume_spike_ratio"]
    from .currency import usd_price_matrix
    usd_prices = usd_price_matrix(prices)
    out["price_usd"] = usd_prices.iloc[-1]
    traded_usd = volumes * usd_prices
    out["dollar_volume_20d"] = traded_usd.tail(20).mean().where(traded_usd.tail(20).count().eq(20))
    out["dollar_volume_currency"] = "USD"
    for days, key in [(1, "return_1d"), (5, "return_1w"), (21, "return_1m"), (63, "return_3m"), (126, "return_6m"), (252, "return_12m")]:
        if len(prices) > days:
            out[key] = prices.iloc[-1] / prices.shift(days).iloc[-1] - 1.0
        else:
            out[key] = np.nan
    if len(prices) > 252:
        out["momentum_jt"] = prices.shift(21).iloc[-1] / prices.shift(252).iloc[-1] - 1.0
    else:
        out["momentum_jt"] = np.nan
    out["realized_vol_63d"] = rets.tail(63).std() * math.sqrt(TRADING_DAYS)
    out["realized_vol_252d"] = rets.tail(252).std() * math.sqrt(TRADING_DAYS)
    rolling_high = prices.tail(252).max()
    rolling_low = prices.tail(252).min()
    out["prox52"] = out["price"] / rolling_high.replace(0, np.nan)
    out["pct_from_52w_high"] = out["price"] / rolling_high - 1.0
    out["pct_above_52w_low"] = out["price"] / rolling_low - 1.0
    smas = {}
    for window in [20, 50, 100, 200]:
        ma_series = smas[window] = prices.rolling(window).mean()
        ma = ma_series.iloc[-1]
        out[f"sma_{window}"] = ma
        out[f"dist_sma_{window}"] = out["price"] / ma - 1.0
        ema = prices.ewm(span=window, adjust=False, min_periods=min(window, len(prices))).mean().iloc[-1]
        out[f"ema_{window}"] = ema
        out[f"dist_ema_{window}"] = out["price"] / ema - 1.0
        above_today = prices.iloc[-1] > ma_series.iloc[-1]
        above_yesterday = prices.iloc[-2] > ma_series.iloc[-2] if len(prices) > 1 else above_today
        valid_cross = prices.iloc[-1].notna() & prices.iloc[-2].notna() & ma_series.iloc[-1].notna() & ma_series.iloc[-2].notna() if len(prices) > 1 else pd.Series(False, index=out.index)
        out[f"crossed_above_sma_{window}_today"] = (above_today & ~above_yesterday).astype(float).where(valid_cross)
        out[f"crossed_below_sma_{window}_today"] = (~above_today & above_yesterday).astype(float).where(valid_cross)
    out["sma20_above_sma50"] = (out["sma_20"] > out["sma_50"]).astype(float).where(out["sma_20"].notna() & out["sma_50"].notna())
    out["sma50_above_sma200"] = (out["sma_50"] > out["sma_200"]).astype(float).where(out["sma_50"].notna() & out["sma_200"].notna())
    short_cross = smas[20] - smas[50]
    long_cross = smas[50] - smas[200]
    out["sma20_50_cross_days"] = _last_sign_cross_age(short_cross.tail(cross_lookback))
    out["sma50_200_cross_days"] = _last_sign_cross_age(long_cross.tail(cross_lookback))
    cross_50_200 = sma_cross_event(smas[50], smas[200])
    out["golden_cross_today"] = (cross_50_200.iloc[-1] == 1).astype(float)
    out["death_cross_today"] = (cross_50_200.iloc[-1] == -1).astype(float)
    out["golden_cross_within_20d"] = (cross_50_200.tail(20) == 1).any().astype(float)
    out["death_cross_within_20d"] = (cross_50_200.tail(20) == -1).any().astype(float)
    out["golden_cross_age_days"] = _last_event_age(cross_50_200.tail(cross_lookback), 1.0)
    out["death_cross_age_days"] = _last_event_age(cross_50_200.tail(cross_lookback), -1.0)
    del smas, ma_series, short_cross, long_cross, cross_50_200
    ema12 = prices.ewm(span=macd_fast, adjust=False, min_periods=macd_fast).mean()
    ema26 = prices.ewm(span=macd_slow, adjust=False, min_periods=macd_slow).mean()
    macd = ema12 - ema26
    macd_signal = macd.ewm(span=macd_signal_period, adjust=False, min_periods=macd_signal_period).mean()
    macd_hist = macd - macd_signal
    out["macd"] = macd.iloc[-1]
    out["macd_signal"] = macd_signal.iloc[-1]
    out["macd_histogram"] = macd_hist.iloc[-1]
    out["macd_bullish"] = (out["macd"] > out["macd_signal"]).astype(float).where(out["macd"].notna() & out["macd_signal"].notna())
    out["macd_cross_days"] = _last_sign_cross_age(macd_hist.tail(20))
    del ema12, ema26, macd, macd_signal, macd_hist
    bb_mid = prices.rolling(bb_period).mean()
    bb_std = prices.rolling(bb_period).std(ddof=0)
    bb_upper = bb_mid + bb_std_multiple * bb_std
    bb_lower = bb_mid - bb_std_multiple * bb_std
    out["bollinger_upper"] = bb_upper.iloc[-1]
    out["bollinger_lower"] = bb_lower.iloc[-1]
    out["bollinger_pct_b"] = (prices.iloc[-1] - bb_lower.iloc[-1]) / (bb_upper.iloc[-1] - bb_lower.iloc[-1]).replace(0, np.nan)
    out["bollinger_band_width"] = (bb_upper.iloc[-1] - bb_lower.iloc[-1]) / bb_mid.iloc[-1].replace(0, np.nan)
    out["bollinger_width_percentile"] = np.nan
    del bb_mid, bb_std, bb_upper, bb_lower
    ranges = [highs - lows, (highs - prices.shift(1)).abs(), (lows - prices.shift(1)).abs()]
    tr_columns = ranges[0].columns.union(ranges[1].columns).union(ranges[2].columns)
    a, b, c = (x.reindex(columns=tr_columns).to_numpy() for x in ranges)
    tr = pd.DataFrame(np.fmax(np.fmax(a, b), c), index=ranges[0].index, columns=tr_columns).dropna(how="all").dropna(axis=1, how="all")
    del ranges, a, b, c
    atr = wilder_smooth(tr, atr_period)
    out["atr_14"] = atr.iloc[-1]
    out["atr_pct_price"] = out["atr_14"] / out["price"].replace(0, np.nan)
    up_move = highs.diff()
    down_move = -lows.diff()
    plus_dm = up_move.where((up_move > down_move) & (up_move > 0), 0.0)
    minus_dm = down_move.where((down_move > up_move) & (down_move > 0), 0.0)
    plus_dm = plus_dm.where(up_move.notna() & down_move.notna())
    minus_dm = minus_dm.where(up_move.notna() & down_move.notna())
    atr_dm = wilder_smooth(tr, adx_period).replace(0, np.nan)
    plus_di = 100 * wilder_smooth(plus_dm, adx_period) / atr_dm
    minus_di = 100 * wilder_smooth(minus_dm, adx_period) / atr_dm
    dx = ((plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)) * 100
    out["adx_14"] = wilder_smooth(dx, adx_period).iloc[-1]
    out["dmi_plus"] = plus_di.iloc[-1]
    out["dmi_minus"] = minus_di.iloc[-1]
    del tr, atr, up_move, down_move, plus_dm, minus_dm, atr_dm, plus_di, minus_di, dx
    low14 = lows.rolling(stochastic_period).min()
    high14 = highs.rolling(stochastic_period).max()
    stoch_k = (prices - low14) / (high14 - low14).replace(0, np.nan) * 100
    out["stochastic_k"] = stoch_k.iloc[-1]
    out["stochastic_d"] = stoch_k.rolling(stochastic_d_period).mean().iloc[-1]
    out["williams_r"] = -100 * (high14.iloc[-1] - prices.iloc[-1]) / (high14.iloc[-1] - low14.iloc[-1]).replace(0, np.nan)
    del low14, high14, stoch_k
    signed_volume = np.sign(prices.diff()) * volumes
    obv = signed_volume.cumsum()
    out["obv_20d_slope"] = pd.Series((np.arange(20) - 9.5) @ obv.tail(20).to_numpy(float) / 665.0, index=obv.columns) if len(obv) >= 20 else np.nan
    del signed_volume, obv
    delta = prices.diff()
    gain = wilder_smooth(delta.clip(lower=0), rsi_period)
    loss = wilder_smooth(-delta.clip(upper=0), rsi_period)
    rs = gain / loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + rs)
    rsi = rsi.mask((loss == 0) & (gain > 0), 100).mask((gain == 0) & (loss > 0), 0).mask((gain == 0) & (loss == 0), 50)
    out["rsi_14"] = rsi.iloc[-1]
    del delta, gain, loss, rs, rsi
    prior_close = prices.iloc[-2] if len(prices) > 1 else pd.Series(np.nan, index=out.index)
    out["gap_1d"] = _safe_div(opens.iloc[-1].reindex(out.index) - prior_close.reindex(out.index), prior_close.reindex(out.index))
    out["max_1d_return_252d"] = rets.tail(252).max()
    out["max_1d_return_21d"] = rets.tail(21).max()
    out["min_1d_return_252d"] = rets.tail(252).min()
    up = rets.gt(0)
    down = rets.lt(0)
    out["consecutive_up_days"] = _trailing_true_count(up)
    out["consecutive_down_days"] = _trailing_true_count(down)
    out["short_term_reversal_flag"] = np.nan
    usd_returns = usd_prices.pct_change(fill_method=None)
    out["beta_return_currency"] = "USD"
    spy_available = "SPY" in usd_returns.columns
    sufficient_history = len(usd_returns) >= 252
    if spy_available and sufficient_history:
        market = usd_returns["SPY"].tail(252)
        var = market.var()
        near = usd_returns.tail(252)  # a name with a gap has no beta, so plain sums do
        out["beta_252"] = (near.sub(near.mean()).mul(market - market.mean(), axis=0).sum() / 251).reindex(out.index) / var if var else np.nan
        complete_beta = usd_returns.tail(252).notna().sum().eq(252) & market.notna().all()
        out["beta_252"] = out["beta_252"].where(complete_beta.reindex(out.index))
        out["beta_252_unavailable_reason"] = np.where(out["beta_252"].notna(), None, "missing returns in 252-session window")
    else:
        out["beta_252"] = np.nan
        out["beta_252_unavailable_reason"] = "insufficient_history" if not sufficient_history else "spy_series_missing"
        out["relative_return_3m_spy"] = np.nan
    if "SPY" in usd_prices.columns and len(prices) > 63:
        spy_return = usd_prices["SPY"].iloc[-1] / usd_prices["SPY"].shift(63).iloc[-1] - 1
        out["relative_return_3m_spy"] = (usd_prices.iloc[-1] / usd_prices.shift(63).iloc[-1] - 1) - spy_return
    amihud_observations = rets.abs().tail(20) / (volumes.tail(20) * usd_prices.tail(20)).replace(0, np.nan)
    out["amihud_20d"] = amihud_observations.mean().where(amihud_observations.count().eq(20))
    out["amihud_percentile"] = np.nan
    ff = load_factor_returns()
    out["ivol_ff3_63d"] = _idiosyncratic_vol(usd_returns.tail(63), ff)
    yz_window = 63
    valid_ohlc = opens.gt(0) & highs.gt(0) & lows.gt(0) & prices.gt(0)
    opens, highs, lows = opens.where(valid_ohlc), highs.where(valid_ohlc), lows.where(valid_ohlc)
    log_overnight = np.log(opens / prices.shift(1).where(prices.shift(1).gt(0))).replace([np.inf, -np.inf], np.nan)
    log_open_close = np.log(prices / opens).replace([np.inf, -np.inf], np.nan)
    rs_daily = (
        np.log(highs / opens) * np.log(highs / prices)
        + np.log(lows / opens) * np.log(lows / prices)
    ).replace([np.inf, -np.inf], np.nan)
    yz_k = 0.34 / (1.34 + (yz_window + 1.0) / max(1.0, yz_window - 1.0))
    yz_daily_variance = (
        log_overnight.tail(yz_window).var(ddof=1)
        + yz_k * log_open_close.tail(yz_window).var(ddof=1)
        + (1.0 - yz_k) * rs_daily.tail(yz_window).mean()
    ).clip(lower=0)
    yz_complete = pd.concat([log_overnight.tail(63).count(), log_open_close.tail(63).count(), rs_daily.tail(63).count()], axis=1).min(axis=1).eq(63)
    out["yang_zhang_vol_21d_estimate"] = np.sqrt(yz_daily_variance * 21.0).where(yz_complete)
    out["vol_estimate_method"] = "yang_zhang_63d_scaled_21d"
    out["technical_percentile"] = np.nan
    out["beta_effective"] = out["beta_252"]
    out["beta_effective_source"] = np.where(out["beta_252"].notna(), "spy_true_beta", "unavailable")
    return out


def _pivot_ohlc_field(raw_ohlcv: pd.DataFrame, field: str, index_like: pd.Index) -> pd.DataFrame:
    if raw_ohlcv.empty:
        return pd.DataFrame(index=index_like)
    return pivot_last(raw_ohlcv, field).reindex(index_like)


def _ages(found: np.ndarray, columns: pd.Index) -> pd.Series:
    """A column of ages. With none at all it holds None, as a column of nothing did before."""
    return pd.Series(found if np.isfinite(found).any() else None, index=columns, dtype=None if np.isfinite(found).any() else object)


@numba.njit(cache=True)
def _cross_ages(x: np.ndarray) -> np.ndarray:
    """Observed values since each column last changed sign."""
    out = np.full(x.shape[1], np.nan)
    for j in range(x.shape[1]):
        n, last, before = 0, -1, 0.0
        for v in x[:, j]:
            if np.isnan(v):
                continue
            sign = np.sign(v)
            if n and sign != before:
                last = n - 1
            before = sign
            n += 1
        if last >= 0:
            out[j] = n - last - 2
    return out


def _last_sign_cross_age(frame: pd.DataFrame) -> pd.Series:
    return _ages(_cross_ages(frame.to_numpy(float)), frame.columns)


def _last_event_age(frame: pd.DataFrame, event: float) -> pd.Series:
    """Rows since each column last held this event."""
    back = frame.to_numpy(float)[::-1] == event
    return _ages(np.where(back.any(0), back.argmax(0), np.nan), frame.columns)


def _trailing_true_count(frame: pd.DataFrame) -> pd.Series:
    """How many of the last rows of each column are true in a row."""
    back = ~frame.to_numpy(bool)[::-1]
    return pd.Series(np.where(back.any(0), back.argmax(0), len(frame)), index=frame.columns)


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
