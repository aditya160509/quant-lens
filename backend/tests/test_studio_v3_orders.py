"""Order types, tags, limits and the look-ahead check, on hand-made bars whose fills can be read off."""

import numpy as np
import pandas as pd
import pytest

from app.services.studio_v3.core import compile as C
from app.services.studio_v3.core import engine, pycode


def bars(close, open_=None, high=None, low=None, volume=1e6):
    c = np.asarray(close, float).reshape(len(close), -1)
    o = c if open_ is None else np.asarray(open_, float).reshape(c.shape)
    return {"open": o, "high": np.maximum(o, c) if high is None else np.asarray(high, float).reshape(c.shape),
            "low": np.minimum(o, c) if low is None else np.asarray(low, float).reshape(c.shape), "close": c, "volume": np.full(c.shape, float(volume))}


def go(body, data, *, start="2024-01-01", dates=None, output=None, repaint_bars=None, **settings):
    n, names = data["close"].shape
    code = body if body.lstrip().startswith(("class", "def", "import")) else "class Strategy:\n    def on_data(self, ctx):\n" + "\n".join("        " + line for line in body.strip().splitlines())
    params = engine.Params(**({"commission_bps": 0.0, "slippage_bps": 0.0, "borrow_bps": 0.0, "leverage": 10.0} | settings))
    return pycode.run_event(code, data, pd.bdate_range(start, periods=n) if dates is None else dates, {}, list("ABCD"[:names]), params, output=output, repaint_bars=repaint_bars)


def events(result, *keys):
    return [tuple(o[k] for k in keys) for o in result.orders]


def test_trailing_stop_follows_the_high_but_never_uses_the_same_bars_high():
    # bought at 100 on bar 1; the order is placed on bar 1's close, the high of bar 2 (120) moves the stop to 108 for bar 3
    data = bars([100, 100, 118, 109, 109], high=[100, 100, 120, 118, 110], low=[100, 100, 100, 107, 108], open_=[100, 100, 101, 117, 109])
    r = go("if ctx.t == 0: ctx.market_order('A', 10, tag='in')\nif ctx.t == 1: ctx.trailing_stop_order('A', -10, 0.10, tag='trail')", data)
    assert r.trades[0, engine.T_EXIT_BAR] == 3 and r.trades[0, engine.T_EXIT_PX] == pytest.approx(108)
    assert ("filled", "trail") in events(r, "state", "tag") and ("submitted", "trailing stop") in events(r, "state", "note")


@pytest.mark.parametrize(("call", "bar", "price"), [("market_on_open", 1, 101), ("market_on_close", 1, 105)])
def test_open_and_close_orders_fill_only_there(call, bar, price):
    data = bars([100, 105, 110], open_=[100, 101, 106])
    r = go(f"if ctx.t == 0: ctx.{call}('A', 1)", data)
    assert (r.trades[0, engine.T_ENTRY_BAR], r.trades[0, engine.T_ENTRY_PX]) == (bar, price)


def test_market_on_open_waits_for_the_next_open_in_a_same_close_run():
    r = go("if ctx.t == 0: ctx.market_on_open('A', 1)", bars([100, 105], open_=[100, 101]), fill=1)
    assert (r.trades[0, engine.T_ENTRY_BAR], r.trades[0, engine.T_ENTRY_PX]) == (1, 101)


def test_a_day_order_expires_and_a_gtc_order_does_not():
    data = bars([100, 100, 100, 90])
    assert not len(go("if ctx.t == 0: ctx.limit_order('A', 1, 95, days=2)", data).trades)
    assert ("cancelled", "expired") in events(go("if ctx.t == 0: ctx.limit_order('A', 1, 95, days=2)", data), "state", "note")
    assert go("if ctx.t == 0: ctx.limit_order('A', 1, 95)", data).trades[0, engine.T_ENTRY_PX] == 90


@pytest.mark.parametrize(("partial", "filled"), [("cancel", [100]), ("keep", [100, 100, 50]), ("none", [])])
def test_partial_fill_rules_under_the_volume_cap(partial, filled):
    r = go(f"if ctx.t == 0: ctx.market_order('A', 250, partial='{partial}')", bars([10] * 6, volume=1000), volume_cap=0.1)
    assert [q for state, q in events(r, "state", "quantity") if state in ("filled", "partial")] == filled


def test_lot_and_tick_round_in_the_order_s_favour():
    r = go("if ctx.t == 0: ctx.limit_order('A', 157, 95.07, lot=50, tick=0.05)", bars([100, 90], open_=[100, 96], low=[100, 90]))
    assert r.trades[0, engine.T_SHARES] == 150 and r.trades[0, engine.T_ENTRY_PX] == pytest.approx(95.05)


def test_bracket_scales_out_by_share_of_the_position():
    data = bars([100, 100, 106, 111, 111], high=[100, 100, 106, 111, 111])
    r = go("if ctx.t == 0: ctx.bracket('A', 100, stop=0.05, target=[(0.05, 0.5), (0.10, 0.5)])", data)
    assert [(x[engine.T_SHARES], round(x[engine.T_EXIT_PX], 6)) for x in r.trades] == [(50, 106), (50, 111)]


def test_cool_down_and_new_order_cap_refuse_entries_and_never_exits():
    body = "if ctx.t % 2 == 0: ctx.market_order('A', 1)\nelse: ctx.liquidate('A')"
    data = bars(np.linspace(100, 80, 14))
    free, cooled = go(body, data), go(body, data, cooldown_losses=2, cooldown_bars=6)
    assert len(cooled.trades) < len(free.trades) and "cool-down after losses" in {n for (n,) in events(cooled, "note")}
    two = go("if ctx.t == 0:\n    for s in ctx.symbols: ctx.market_order(s, 1)", bars(np.full((3, 3), 10.0)), max_new_orders=2)
    assert len(two.trades) == 2


def test_order_preview_matches_the_order_that_follows():
    out = {}
    body = "if ctx.t == 0:\n    p = ctx.preview_order('A', 5000)\n    ctx.table('p', {'q': p.quantity, 'cash': p.cash, 'lev': p.leverage, 'by': p.limited_by})\n    ctx.market_order('A', 5000)"
    r = go(body, bars([10, 10, 10]), output=out, leverage=0.2, capital=100_000)
    cells = out["tables"]["p"][0]["cells"]
    assert cells == {"q": 2000, "cash": 80_000, "lev": 0.2, "by": "buying power or a risk cap"} and r.trades[0, engine.T_SHARES] == 2000


def test_schedules_at_period_ends_and_weekdays_step_around_holidays():
    # 2024-03-29 (Good Friday) is closed: the month and the week both end on Thursday the 28th
    dates = pd.DatetimeIndex([d for d in pd.bdate_range("2024-03-18", "2024-04-05") if d != pd.Timestamp("2024-03-29")])
    for schedule, expected in (("month_end", ["2024-03-28"]), ("friday", ["2024-03-22", "2024-03-28", "2024-04-05"]), ("week_end", ["2024-03-22", "2024-03-28", "2024-04-05"])):
        out = {}
        go(f"class Strategy:\n    rebalance_schedule = '{schedule}'\n    def rebalance(self, ctx): ctx.log('x')\n    def on_data(self, ctx): pass", bars([10] * len(dates)), dates=dates, output=out)
        assert [row["date"] for row in out["logs"]] == expected


def test_universe_hook_reports_listings_and_delistings():
    c = np.full((5, 2), 10.0)
    c[:2, 1], c[3:, 0] = np.nan, np.nan
    out = {}
    go("class Strategy:\n    def on_universe_changed(self, ctx, added, removed): ctx.log(f'{added} {removed}')\n    def on_data(self, ctx): pass", bars(c), output=out)
    assert [row["text"] for row in out["logs"]] == ["['A'] []", "['B'] []", "[] ['A']"]


def test_equity_curve_ends_at_this_close():
    out = {}
    go("if ctx.t == 0: ctx.market_order('A', 100)\nctx.plot('e', ctx.equity_curve(2)[0])", bars([10, 10, 12]), output=out)
    assert [p["value"] for p in out["plots"]["e"]] == [100_000, 100_000, 100_200]


def test_signals_function_trades_the_position_it_returns():
    r = go("def signals(df):\n    return (df['close'] > df['close'].rolling(2).mean()).astype(int)", bars([10, 11, 12, 11, 10, 10]))
    assert [tuple(r.trades[0, [engine.T_ENTRY_BAR, engine.T_EXIT_BAR]])] == [(2, 4)]


@pytest.mark.parametrize("code", [
    "def signals(df):\n    return (df['close'].shift(-1) > df['close']).astype(int)",
    ("import numpy as np\nclass Leak:\n    def compute(self, bars): return {'x': np.append(np.diff(bars['close']), 0.0)}\n"
    "class Strategy:\n    def init(self, ctx): self.x = self.use(Leak)\n    def on_bar(self, ctx):\n        if self.x['x'] > 0: ctx.buy()\n        else: ctx.sell()"),
])
def test_look_ahead_check_catches_whole_history_code_that_reads_tomorrow(code):
    out = {}
    go(code, bars(100 + np.sin(np.arange(40.0)) * 5), output=out, repaint_bars=list(range(5, 39)))
    assert out["repaint"]["changed"] > 0


def test_flat_at_week_end_uses_the_calendar_not_the_last_bar():
    dates = pd.bdate_range("2024-01-01", "2024-01-10")  # a Wednesday: the week is not over
    assert [str(d.date()) for d in dates[C._last_week_bars(dates)]] == ["2024-01-05"]
    thursday = pd.bdate_range("2024-03-25", "2024-03-28")  # Good Friday is closed
    assert C._last_week_bars(thursday, pd.Timestamp("2024-04-01"))[-1] and not C._last_week_bars(thursday)[-1]


TREE = {"corridor": 0.03, "root": {"weight": "fixed", "shares": [0.6, 0.4], "children": [
    {"type": "if", "rule": "close > sma(close, 3)", "symbol": "a", "then": [{"type": "filter", "by": "roc(close, 2)", "count": 1, "symbols": ["A", "B"]}], "otherwise": [{"type": "asset", "symbol": "C"}]},
    {"type": "group", "name": "Defence", "children": [{"type": "asset", "symbol": "C"}]}]}, "schedule": "daily", "invested": 1.0}


def test_allocation_tree_generates_the_code_that_trades_it():  # B-115
    from app.services.studio_v3.core.spec import Strategy
    spec = Strategy(tree=TREE, code="stale")
    assert 'universe = ["A", "B", "C"]' in spec.code and Strategy(code=spec.code).hash() == spec.hash()
    c = np.array([[10, 10, 10]] * 5 + [[11, 14, 10], [12, 15, 10], [12, 15, 10], [5, 15, 10], [5, 15, 10], [5, 15, 10]], float)
    out = {}
    go(spec.code + "        ctx.log(sorted((s, round(ctx.pos(s).quantity * ctx.bar(s).close / ctx.portfolio.total_value, 2)) for s in ctx.symbols if ctx.pos(s).invested))\n", bars(c), output=out)
    held = [row["text"] for row in out["logs"]]
    assert held[7] == "[('B', 0.6), ('C', 0.4)]" and held[-1] == "[('C', 1.0)]"  # the branch and the filter, then the other branch
    assert C.compile_spec(spec)["description"].splitlines()[1:4] == ["60% If A: close > sma(close, 3)", "  Best 1 of A, B by roc(close, 2), equal weight", "Else"]
    with pytest.raises(ValueError, match="one share per item"):
        Strategy(tree={"root": {"weight": "fixed", "shares": [1], "children": []}})


def test_old_versions_keep_their_hash_when_new_settings_are_off():
    from app.services.studio_v3.core.spec import Strategy
    base = Strategy(entry_long="close > 0")
    assert base.hash() == Strategy(entry_long="close > 0", risk={"cooldown_bars": 9}).hash() != Strategy(entry_long="close > 0", risk={"cooldown_losses": 2}).hash()


def test_finder_splits_the_period_and_keeps_an_entry(monkeypatch):  # B-118
    from app.services.studio_v3.core import finder
    from app.services.studio_v3.core.spec import Settings, Strategy
    out = finder.find(Strategy(entry_long="close > sma(close, 30)"), Settings(symbols=["SPY", "QQQ"]), 12, keep="entry", min_trades=1)
    assert out["tried"] == 12 == len(out["_trials"]) == len({t["hash"] for t in out["_trials"]}) and out["period"][0] < out["split_date"] < out["period"][1]
    assert all("sma(close, 30)" in row["entry"] for row in out["rows"]) and out["luck_sharpe"] > 0
    assert [r["family"] for r in finder.candidates(Strategy(), 4, 1, ["Dip", "Trend"])] == ["Trend", "Dip", "Trend", "Dip"]


def test_next_rebalances_follow_nyse_holidays():  # EX-26
    from app.services.studio_v3.core import sessions
    after = pd.Timestamp("2024-03-20")
    assert sessions.upcoming("month_end", after, 3) == ["2024-03-28", "2024-04-30", "2024-05-31"]
    assert sessions.upcoming("friday", after, 3) == ["2024-03-22", "2024-03-28", "2024-04-05"]
    assert sessions.upcoming("monday", pd.Timestamp("2024-05-22"), 2) == ["2024-05-28", "2024-06-03"]  # Memorial Day
    assert sessions.upcoming("year_start", after, 2) == ["2025-01-02", "2026-01-02"] and len(sessions.upcoming("quarter_start", after)) == 10
    assert sessions.upcoming("daily", after) == [] == sessions.upcoming(21, after)


def test_every_starter_has_a_style_and_the_framework_trades():
    from app.services.studio_v3.core import backtest, templates
    from app.services.studio_v3.core.spec import Strategy
    python = templates.list_python_templates()
    assert {t["style"] for t in python + templates.list_templates()} == {"Reversion", "Breakout", "Momentum", "Allocation", "Trend"}
    framework = next(t for t in python if t["name"] == "Python framework")
    out = backtest.preview(Strategy(**framework["spec"]), "SPY", 2.0)
    assert out["status"] == "ok" and out["trades"] and out["repaint"]["changed"] == 0


def test_research_signals_are_daily_formulas_that_rank_the_whole_universe():  # EX-27
    from app.services.studio_v3.core import formula
    rng = np.random.default_rng(3)
    data = bars(100 * np.cumprod(1 + rng.normal(0, 0.01, (800, 3)), axis=0))
    dates = pd.bdate_range("2020-01-01", periods=800)
    signals = formula.catalogue()["research"]
    assert len(signals) == len(formula.RESEARCH) and all(np.isfinite(formula.evaluate(s["example"], data, dates)[-1]).all() for s in signals)
    momentum = formula.evaluate(formula.RESEARCH["mom_12_1"], data, dates)[-1]
    assert np.allclose(momentum, data["close"][-22] / data["close"][-253] - 1)  # twelve months to one month ago, in sessions


@pytest.mark.parametrize(("cap", "shares"), [({"max_position": 0.2}, 2000), ({"max_gross": 0.5}, 5000)])
def test_risk_caps_hold_for_share_orders(cap, shares):
    r = go("if ctx.t < 3: ctx.market_order('A', 1500)\nif ctx.t < 1: ctx.market_order('A', 4000)", bars([10] * 7), **cap)
    assert r.trades[:, engine.T_SHARES].sum() == pytest.approx(min(shares, 7000))


@pytest.mark.parametrize("extra", [0, 1, 2])
def test_a_backtest_reports_whatever_its_number_of_bars(extra):
    from app.services.studio_v3.core import backtest
    from app.services.studio_v3.core.spec import Settings, Strategy
    start = str(backtest.prepare(Settings(symbols=["SPY"], benchmark="")).panel.dates[-(300 + extra)].date())
    out = backtest.run_backtest(Strategy(entry_long="close > sma(close, 5)", exit_long="close < sma(close, 5)"), Settings(symbols=["SPY"], start=start, benchmark=""))
    assert out["meta"]["headline"]
