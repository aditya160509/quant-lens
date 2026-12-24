"""Questions asked of a finished run: the answers must agree with the run itself."""

import io

import numpy as np
import pandas as pd
import pytest

from app.services.studio_v3.core import analyse, backtest, paths
from app.services.studio_v3.core.spec import Settings, Strategy

SPEC = Strategy(entry_long="close > sma(close, 20)", exit_long="close < sma(close, 20)", entry_short="rsi(close, 14) < 30", exit_short="rsi(close, 14) > 50")
NAMES = ["SPY", "QQQ", "AAPL", "JPM"]


@pytest.fixture(scope="module")
def run():
    return backtest.run_backtest(SPEC, Settings(symbols=NAMES, start="2017-01-01"))


def test_the_whole_range_gives_the_run_s_own_statistics(run):
    again = analyse.slice_stats(run)["metrics"]
    for key, value in run["meta"]["metrics"].items():
        assert again[key] == (value if value is None else pytest.approx(value, rel=1e-6, abs=1e-6)), key


def test_a_range_and_a_side_count_only_their_own_trades(run):
    part = analyse.slice_stats(run, "2019-01-01", "2019-12-31", "short")
    trades = [t for t in run["tables"]["trades"] if t["side"] == "short" and "2019-01-01" <= t["exit_date"] <= "2019-12-31"]
    assert part["metrics"]["trades"] == len(trades) > 0 and part["metrics"]["avg_win"] == pytest.approx(np.mean([t["pnl"] for t in trades if t["pnl"] > 0]))
    assert part["from"] == "2019-01-02" and part["sessions"] == 252
    with pytest.raises(ValueError, match="three sessions"):
        analyse.slice_stats(run, "2019-01-05", "2019-01-06")


def test_what_if_changes_nothing_when_nothing_fires_and_caps_losses_when_it_does(run):
    same = analyse.what_if(run, stop=0.99, target=9)
    assert same["changed"] == same["actual"] and sum(same["moved"].values()) == 0
    tight = analyse.what_if(run, stop=0.02)
    assert tight["moved"]["stop"] > 0 and tight["changed"]["worst_trade"] >= tight["actual"]["worst_trade"] and tight["curve"][-1]["changed"] == pytest.approx(100_000 + tight["changed"]["pnl"])


def test_what_if_matches_a_real_run_of_the_same_stop():
    """One name at a time and a fixed size, so nothing but the exit can differ from a true re-run's shared trades."""
    base = {"entry_long": SPEC.entry_long, "exit_long": SPEC.exit_long, "sizing": {"mode": "shares", "value": 10}}
    plain, stopped = (backtest.run_backtest(Strategy(**base, exits={"stop": s}), Settings(symbols=["AAPL"], start="2018-01-01")) for s in (0.0, 0.03))
    guess = analyse.what_if(plain, stop=0.03)
    real = {t["entry_date"]: t for t in stopped["tables"]["trades"]}
    both = [t for t in plain["tables"]["trades"] if t["entry_date"] in real and t["exit_reason"] != "open at end"]
    assert len(both) > 20 and guess["moved"]["stop"] == sum(real[t["entry_date"]]["exit_reason"] == "stop" for t in both)


@pytest.mark.parametrize("method", paths.METHODS)
def test_monte_carlo_methods(run, method):
    out = analyse.monte_carlo(run, method, 300)
    assert out["paths"] == 300 and out["return_p5"] <= out["return_median"] <= out["return_p95"] and out["drawdown_p95"] <= out["drawdown_median"] <= 0
    if method == "shuffle":
        assert out["return_p5"] == pytest.approx(out["return_p95"])  # same trades, so the same end


def test_one_trade_up_close(run):
    k = next(i for i, t in enumerate(run["tables"]["trades"]) if t["exit_reason"] == "signal" and t["side"] == "long")
    out = analyse.trade(run, k)
    read = {(r["role"], r["expression"]): r["value"] for r in out["readings"]}
    assert read["entry", "close"] > read["entry", "sma(close, 20)"] and read["exit", "close"] < read["exit", "sma(close, 20)"]
    assert out["bars"][0]["date"] < out["trade"]["entry_date"] and all(b["date"] < run["meta"]["holdout_from"] for b in out["bars"])


def test_weights_run_ups_and_files(run):
    share, exposure = run["charts"]["weights"], {r["date"]: r for r in run["charts"]["exposure"]}
    assert all(sum(v for k, v in r.items() if k != "date") == pytest.approx(exposure[r["date"]]["net"], abs=0.02) for r in share)
    ups = run["tables"]["run_ups"]
    assert ups == sorted(ups, key=lambda r: -r["gain"]) and all(r["gain"] > 0 and r["from"] < r["to"] for r in ups)
    assert len(pd.read_parquet(io.BytesIO(analyse.parquet(run)))) == len(run["tables"]["trades"])


def test_benchmarks_can_be_a_mix_or_another_strategy(monkeypatch):
    from app.services.studio_v3.core import store
    monkeypatch.setattr(store, "get", lambda sid, version=None: {"spec": SPEC.model_dump(), "version": 1})
    one = backtest.run_backtest(SPEC, Settings(symbols=NAMES, start="2018-01-01", benchmark_mode="strategy", benchmark_strategy="x"))
    assert one["meta"]["metrics"]["excess_return"] == pytest.approx(0, abs=1e-9) and one["meta"]["metrics"]["beta"] == pytest.approx(1)
    mix = backtest.run_backtest(SPEC, Settings(symbols=NAMES, start="2018-01-01", benchmark_mode="mix", benchmark_mix="SPY 60, QQQ 40"))
    assert mix["meta"]["benchmark"] == "SPY 60% / QQQ 40%" and mix["charts"]["equity_curve"][0]["benchmark"] == 100_000
    with pytest.raises(backtest.Refusal, match="NOTREAL"):
        backtest.run_backtest(SPEC, Settings(symbols=NAMES, benchmark_mode="mix", benchmark_mix="NOTREAL 100"))
    assert Settings().hash() == Settings(benchmark_mix="SPY 100").hash()


def test_warnings_name_what_is_wrong(run):
    assert any("hand" in w["detail"] for w in run["tables"]["warnings"])
    bad = backtest.run_backtest(Strategy(entry_long="close >= highest(close, 200)", exit_long="close < sma(close, 100)", params={"n": {"value": 5, "min": 5, "max": 50}}), Settings(symbols=["SPY"], start="2020-01-01", fill="same_close", costs={"commission_bps": 0, "slippage_bps": 0}))
    names = " ".join(w["warning"] for w in bad["tables"]["warnings"])
    assert "closed trades" in names and "Costs are off" in names and "Fills at the close it reads" in names and "n at the end of its range" in names


@pytest.mark.parametrize("spec", [
    Strategy(entry_long="close > sma(close, 200)", exit_long="close < sma(close, 200)"),
    Strategy(code="class Strategy:\n    warmup = 200\n    def on_bar(self, ctx):\n        if ctx.position <= 0 and ctx.rule('close > sma(close, 200)'):\n            ctx.buy()\n        elif ctx.position > 0 and not ctx.rule('close > sma(close, 200)'):\n            ctx.sell()\n"),
], ids=["rules", "python"])
def test_a_run_with_a_start_date_is_ready_to_trade_on_its_first_day(spec):
    late = backtest.run_backtest(spec, Settings(symbols=["SPY"], start="2017-01-03", end="2018-12-31"))
    first = late["tables"]["trades"][0]
    assert late["meta"]["period"][0] == "2017-01-03" and first["signal_date"] == "2017-01-03" and first["entry_date"] == "2017-01-04"
    assert len(late["charts"]["equity_curve"]) == len(late["charts"]["exposure"]) == 502
    whole = backtest.run_backtest(spec, Settings(symbols=["SPY"], end="2018-12-31"))
    again = [t["entry_date"] for t in whole["tables"]["trades"] if t["entry_date"] > first["exit_date"]]
    assert again and again == [t["entry_date"] for t in late["tables"]["trades"]][1:]  # the same signals as the full history, whatever the start


def test_drivers_find_the_factor_and_the_sectors_behind_a_run(run, monkeypatch):
    from app.services.factors_v2.core import data_loader
    curve = run["charts"]["equity_curve"]
    dates = pd.DatetimeIndex([r["date"] for r in curve])
    mine = pd.Series([r["strategy"] for r in curve], index=dates).pct_change().fillna(0.0)
    noise = np.random.default_rng(1).normal(0, 0.01, (len(dates), 2))
    monkeypatch.setattr(data_loader, "load_factor_returns", lambda model: pd.DataFrame({"Mkt-RF": mine / 0.5, "SMB": noise[:, 0], "HML": noise[:, 1], "RF": 0.0}, index=dates))
    monkeypatch.setattr(data_loader, "load_sector_maps", lambda: {"sector": {"AAPL": "Technology", "JPM": "Financials"}})
    out = analyse.drivers(run)
    assert out["factors"][0]["beta"] == pytest.approx(0.5, abs=1e-6) and out["r2"] == pytest.approx(1) and abs(out["alpha"]) < 1e-6
    assert {s["sector"] for s in out["sectors"]} == {"Technology", "Financials", "Unknown"} and sum(s["pnl"] for s in out["sectors"]) == pytest.approx(sum(t["pnl"] for t in run["tables"]["trades"]))
    net = {r["date"]: r["net"] for r in run["charts"]["exposure"]}
    assert all(sum(v for k, v in r.items() if k != "date") == pytest.approx(net[r["date"]], abs=0.02) for r in out["sector_weights"])


def test_drivers_say_what_is_missing(run, monkeypatch):
    from app.services.factors_v2.core import data_loader

    def missing(*_):
        raise FileNotFoundError("no file")
    monkeypatch.setattr(data_loader, "load_factor_returns", missing)
    monkeypatch.setattr(data_loader, "load_sector_maps", missing)
    out = analyse.drivers(run)
    assert "not in the data folder" in out["factor_reason"] and out["sector_reason"] and out["factors"] == []
