"""ML V2 barriers implementation."""
from __future__ import annotations
from typing import Any
import math
import numpy as np
import pandas as pd
from numba import njit
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import LogisticRegression
from .validation import purged_date_folds
from .common import compact_records, date_str, number_like, response, summary
from .panel import MLContext, load_context


def run_triple_barrier(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    ctx = load_context(payload, min_symbols=8)
    horizon = int(number_like(ctx.payload.get("max_holding_period"), 21) or 21)
    pt = float(number_like(ctx.payload.get("profit_taking_barrier"), 0.05) or 0.05)
    sl = float(number_like(ctx.payload.get("stop_loss_barrier"), 0.03) or 0.03)
    barrier_mode = str(ctx.payload.get("barrier_mode") or "fixed").lower()
    barrier_side = str(ctx.payload.get("barrier_side") or "bilateral").lower()
    if pt <= 0 or sl <= 0 or horizon < 1 or barrier_side != "bilateral":
        raise ValueError("Require positive PT/SL, a positive horizon and bilateral barriers")
    if barrier_mode not in {"fixed", "vol_scaled"}:
        raise ValueError(f"Unsupported barrier_mode: {barrier_mode}")
    if barrier_mode == "vol_scaled" and min(pt, sl) < 0.25:
        raise ValueError("vol_scaled barriers are multiples of horizon volatility (for example 2.0 and 1.5), not return fractions")
    barriers = Barriers(ctx)
    labels = pd.DataFrame([row for ticker in ctx.returns.columns for row in barriers.rows(ticker, horizon, pt, sl, 600, barrier_mode)])
    if labels.empty:
        raise ValueError("No complete OHLC event windows for triple-barrier labeling")
    labels = labels.sort_values(["date", "ticker"]).reset_index(drop=True)
    dist = labels.groupby("label").size().reset_index(name="count")
    # Primary side is observable at event formation, never the future barrier label.
    sides = ctx.returns.rolling(21).sum().stack()
    labels["primary_side"] = np.sign(sides.reindex(pd.MultiIndex.from_arrays([pd.to_datetime(labels["date"]), labels["ticker"]])).to_numpy())
    features = labels[["vol_21", "primary_side"]].astype(float)
    target = (labels["primary_side"] * labels["forward_return"] > 0).astype(int)
    probabilities = np.full(len(labels), np.nan)
    for train_idx, test_idx in purged_date_folds(labels, n_splits=3, horizon=horizon, embargo=int(ctx.payload.get("embargo_period", 5))):
        valid_train = (features.iloc[train_idx].notna().all(axis=1) & labels["forward_return"].iloc[train_idx].notna()).to_numpy()
        valid_test = features.iloc[test_idx].notna().all(axis=1).to_numpy()
        train_idx, test_idx = train_idx[valid_train], test_idx[valid_test]
        if len(train_idx) < 30 or target.iloc[train_idx].nunique() < 2:
            continue
        model = LogisticRegression(max_iter=500, random_state=7)
        model.fit(features.iloc[train_idx], target.iloc[train_idx])
        probabilities[test_idx] = model.predict_proba(features.iloc[test_idx])[:, 1]
    labels["meta_probability"] = probabilities
    confidence = float(number_like(ctx.payload.get("confidence_level"), 0.90) or 0.90)
    sizing = str(ctx.payload.get("position_sizing") or "probability").lower()
    if sizing not in {"probability", "binary"}:
        raise ValueError("Only probability and binary sizing are supported; calibrated payoff Kelly sizing is unavailable")
    labels["position_size"] = np.where(labels["meta_probability"].isna(), np.nan, np.where(sizing == "binary", (labels["meta_probability"] >= 0.5).astype(float), labels["meta_probability"]))
    cqr_meta = {"method": "lightgbm_quantile_cqr", "target_coverage": confidence}
    labels, cqr_meta = _lightgbm_cqr_intervals(labels, confidence=confidence, horizon=horizon, annualization=ctx.annualization)
    coverage = cqr_meta.get("test_empirical_coverage")
    coverage_by_date = _rolling_coverage_audit(labels, confidence)
    # Compare like with like: the volatility-scaled barrier is set to the same median width as the fixed one.
    horizon_vol = float(np.nanmedian(labels["vol_21"].astype(float))) / math.sqrt(ctx.annualization) * math.sqrt(horizon)
    settings = {"fixed": (pt, sl) if barrier_mode == "fixed" else (pt * horizon_vol, sl * horizon_vol),
                "vol_scaled": (pt, sl) if barrier_mode == "vol_scaled" else (pt / horizon_vol, sl / horizon_vol)}
    label_comparison = [{"method": mode, **barriers.share(ctx.symbols, horizon, *widths, 600, mode)} for mode, widths in settings.items()]
    barrier_sensitivity = barrier_sensitivity_rows(barriers, horizon)
    return response(
        "04",
        [summary("Events", len(labels), "labels"), summary(f"Interval coverage (target {confidence:.0%})", coverage, "%"), summary("PT/SL", f"{pt:.2%}/{sl:.2%}", "barrier")],
        charts={
            "triple_barrier_label_distribution": compact_records(dist),
            "event_outcome_timeline": compact_records(labels, limit=500),
            "meta_label_probability_distribution": compact_records(labels[["meta_probability"]], limit=500),
            "cqr_interval_width_distribution": compact_records(pd.DataFrame({"interval_width": labels["cqr_upper"] - labels["cqr_lower"]}), limit=500),
            "cqr_coverage_audit": coverage_by_date or [{"target_coverage": confidence, "empirical_coverage": coverage}],
            "barrier_hit_path_examples": compact_records(labels.head(120)),
            "label_method_comparison": label_comparison,
            "barrier_sensitivity_surface": barrier_sensitivity,
        },
        tables={"label_audit": compact_records(labels, limit=800), "barrier_parameters": [{"profit_taking": pt, "stop_loss": sl, "max_holding_period": horizon, "barrier_mode": barrier_mode, "barrier_side": barrier_side}], "label_method_comparison": label_comparison, "barrier_sensitivity": barrier_sensitivity},
        meta={"implemented_outputs": 9, "method": "high_low_path_triple_barrier", **cqr_meta},
    )



@njit(cache=True, nogil=True)
def _touches(high, low, close, first, horizon, up_by, down_by):
    """For each day from `first`: the bar on which the price left its range (or the last one), whether it went up (1), down (-1) or neither, both on one bar, and if every bar is known."""
    m = len(up_by)
    step, label, both, fine = np.zeros(m, np.int64), np.zeros(m, np.int64), np.zeros(m, np.bool_), np.zeros(m, np.bool_)
    for k in range(m):
        i = first + k
        top, floor = close[i] * (1 + up_by[k]), close[i] * (1 - down_by[k])
        fine[k], step[k], found = np.isfinite(close[i]) and close[i] > 0, horizon - 1, False
        for s in range(horizon):
            h, l = high[i + 1 + s], low[i + 1 + s]
            if not (np.isfinite(h) and np.isfinite(l) and np.isfinite(close[i + 1 + s])):
                fine[k] = False
                break
            if not found and (top <= h or floor >= l):
                found, step[k], label[k], both[k] = True, s, 1 if top <= h else -1, top <= h and floor >= l
    return step, label, both, fine


class Barriers:
    """Bilateral barriers on the high and low path. Each name's bars are put in order once, for every setting tried."""

    def __init__(self, ctx: MLContext) -> None:
        self.ctx = ctx
        vol = ctx.returns.rolling(21).std()
        self.bars = {}
        for ticker, df in ctx.ohlcv.sort_values("Date", kind="stable").groupby("Ticker", observed=True, sort=False):
            dates = pd.DatetimeIndex(df["Date"])
            self.bars[ticker] = (dates, *(df[c].to_numpy(dtype=float) for c in ("High", "Low", "Close")), vol[ticker].reindex(dates).to_numpy(dtype=float) if ticker in vol else np.full(len(df), np.nan))

    def events(self, ticker: str, horizon: int, pt: float, sl: float, max_events: int = 120, mode: str = "fixed") -> dict[str, np.ndarray] | None:
        """Fixed mode: pt and sl are return fractions; vol_scaled: multiples of horizon volatility."""
        if mode not in {"fixed", "vol_scaled"}:
            raise ValueError(f"Unsupported barrier_mode: {mode}")
        if ticker not in self.bars:
            return None
        dates, high, low, close, daily_vol = (x[-(max_events + horizon + 5):] for x in self.bars[ticker])
        n = len(dates)
        first = max(0, n - max_events - horizon)
        if n <= horizon:
            return None
        vol = daily_vol[first:n - horizon]
        up, down = np.full(len(vol), pt), np.full(len(vol), sl)
        if mode == "vol_scaled":
            up, down = (np.maximum(1e-4, x * vol * math.sqrt(horizon)) for x in (pt, sl))
        step, label, both, fine = _touches(high, low, close, first, horizon, up, down)
        if mode == "vol_scaled":
            fine &= np.isfinite(vol) & (vol > 0)
        kept = np.flatnonzero(fine)[-max_events:]
        return {"at": first + kept, "touch": first + kept + 1 + step[kept], "label": label[kept], "both": both[kept], "up": up[kept], "down": down[kept], "vol": vol[kept], "dates": dates, "close": close}

    def rows(self, ticker: str, horizon: int, pt: float, sl: float, max_events: int, mode: str) -> list[dict[str, Any]]:
        e = self.events(ticker, horizon, pt, sl, max_events, mode)
        if e is None:
            return []
        entry, label, both = e["close"][e["at"]], e["label"], e["both"]
        upper, lower = entry * (1 + e["up"]), entry * (1 - e["down"])
        forward = np.where(both, np.nan, np.where(label == 1, upper / entry - 1, np.where(label == -1, lower / entry - 1, e["close"][e["touch"]] / entry - 1)))
        said, touched = (e["dates"][e[k]].strftime("%Y-%m-%d") for k in ("at", "touch"))
        kind = np.select([both, label == 1, label == -1], ["ambiguous_same_bar_order", "profit_taking", "stop_loss"], "vertical")
        some = lambda x: x if math.isfinite(x) else None
        return [{"date": d, "ticker": ticker, "forward_return": some(f), "label": None if b else k, "vol_21": some(v), "touch_date": t, "touch_type": why, "upper_barrier": u, "lower_barrier": l, "barrier_method": "high_low_path"}
                for d, f, b, k, v, t, why, u, l in zip(said, forward.tolist(), both.tolist(), label.tolist(), (e["vol"] * math.sqrt(self.ctx.annualization)).tolist(), touched, kind.tolist(), upper.tolist(), lower.tolist(), strict=True)]

    def share(self, symbols, horizon: int, pt: float, sl: float, max_events: int, mode: str = "fixed") -> dict[str, Any]:
        """How often each side is reached over all names."""
        found = [e for ticker in symbols if (e := self.events(ticker, horizon, pt, sl, max_events, mode)) is not None]
        label, both = (np.concatenate([e[k] for e in found]) if found else np.empty(0) for k in ("label", "both"))
        known = label[~both.astype(bool)]
        return {"events": len(label), "ambiguous": len(label) - len(known), **{name: float(np.mean(known == value)) if len(known) else None for name, value in (("positive_rate", 1), ("negative_rate", -1), ("neutral_rate", 0))}}


def barrier_sensitivity_rows(barriers: Barriers, horizon: int) -> list[dict[str, Any]]:
    rows = []
    for pt in (.02, .04, .06, .08):
        for sl in (.02, .04, .06):
            got = barriers.share(barriers.ctx.symbols, horizon, pt, sl, 120)
            rows.append({"profit_taking": pt, "stop_loss": sl, "events": got["events"], "ambiguous_events": got["ambiguous"], **{k: got[k] for k in ("positive_rate", "negative_rate", "neutral_rate")}})
    return rows


def _lightgbm_cqr_intervals(labels: pd.DataFrame, confidence: float, horizon: int, annualization: float):
    """Quantile regression with disjoint purged training/calibration/test dates."""
    out = labels.sort_values(["date", "ticker"]).reset_index(drop=True).copy()
    for column in ["cqr_lower", "cqr_upper", "cqr_interval_width"]:
        out[column] = np.nan
    dates = pd.DatetimeIndex(pd.to_datetime(out["date"]).unique()).sort_values()
    train_end, calibration_end = int(len(dates) * .6), int(len(dates) * .8)
    train_dates = dates[:max(0, train_end - horizon - 5)]
    calibration_dates = dates[train_end:max(train_end, calibration_end - horizon - 5)]
    test_dates = dates[calibration_end:]
    features = out[["vol_21", "primary_side"]].astype(float)
    valid = features.notna().all(axis=1) & out["forward_return"].notna()
    masks = [valid & pd.to_datetime(out["date"]).isin(part)
             for part in [train_dates, calibration_dates, test_dates]]
    train, calibration, test = masks
    if train.sum() < 30 or calibration.sum() < 10 or test.sum() < 10:
        return out, {"method": "quantile_cqr", "status": "unavailable", "reason": "Insufficient disjoint event dates"}
    alpha = 1 - confidence
    estimators = [GradientBoostingRegressor(loss="quantile", alpha=q, n_estimators=100,
                  max_depth=2, random_state=7) for q in [alpha / 2, 1 - alpha / 2]]
    for model in estimators:
        model.fit(features.loc[train], out.loc[train, "forward_return"])
    lo, hi = [model.predict(features.loc[calibration]) for model in estimators]
    y_cal = out.loc[calibration, "forward_return"].to_numpy()
    scores = np.maximum(lo - y_cal, y_cal - hi)
    level = min(1., np.ceil((len(scores) + 1) * confidence) / len(scores))
    correction = max(0., float(np.quantile(scores, level, method="higher")))
    lo, hi = [model.predict(features.loc[test]) for model in estimators]
    out.loc[test, "cqr_lower"] = np.minimum(lo, hi) - correction
    out.loc[test, "cqr_upper"] = np.maximum(lo, hi) + correction
    out["cqr_interval_width"] = out["cqr_upper"] - out["cqr_lower"]
    coverage = ((out.loc[test, "forward_return"] >= out.loc[test, "cqr_lower"]) &
                (out.loc[test, "forward_return"] <= out.loc[test, "cqr_upper"])).mean()
    return out, {"method": "sklearn_quantile_cqr", "status": "fit",
                 "calibration_qhat": correction, "calibration_rows": int(calibration.sum()),
                 "test_rows": int(test.sum()), "test_empirical_coverage": float(coverage),
                 "coverage_scope": "held_out_test_only", "coverage_guarantee": "Exchangeability not assumed for financial events"}



def _rolling_coverage_audit(labels: pd.DataFrame, confidence: float) -> list[dict[str, Any]]:
    if labels.empty or "date" not in labels:
        return []
    df = labels.dropna(subset=["forward_return", "cqr_lower", "cqr_upper"]).copy()
    df["covered"] = ((df["forward_return"] >= df["cqr_lower"]) & (df["forward_return"] <= df["cqr_upper"])).astype(float)
    grouped = df.groupby("date")["covered"].mean().rolling(21, min_periods=5).mean().dropna()
    return [{"date": date_str(d), "target_coverage": confidence, "empirical_coverage": float(v)} for d, v in grouped.tail(160).items()]

