"""Validate's Scenarios and Compare tabs, rounds and strategy sets, against numbers worked out by hand (V-34, V-62, V-71, V-82 to V-88)."""

import numpy as np
import pytest

from app.services.studio_v3.core import (
    booktest,
    edge,
    engine,
    live,
    pycode,
    rounds,
    store,
    suite,
    tryout,
    validations,
    verdict,
)
from app.services.studio_v3.core import validate as V
from app.services.studio_v3.core.backtest import Refusal
from app.services.studio_v3.core.spec import Exits, Settings, Strategy

P = lambda v, a, b, s: {"value": v, "min": a, "max": b, "step": s}
RULE = Strategy(name="Trend", hypothesis="Large funds take weeks to trade, so moves carry on", entry_long="sma(close, fast) > sma(close, slow)", exit_long="sma(close, fast) < sma(close, slow)", params={"fast": P(5, 3, 15, 3), "slow": P(30, 20, 60, 10)})
OTHER = RULE.model_copy(update={"name": "Dip", "entry_long": "rsi(close, 3) < 30", "exit_long": "rsi(close, 3) > 60", "params": {}})
SET = Settings(symbols=["SPY", "AAPL", "MSFT", "XOM", "JPM", "KO", "PG", "WMT", "CVX", "MRK"], start="2012-01-01")


@pytest.fixture(autouse=True)
def _own_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "studio.db")
    tryout._kept.clear()


def test_a_shock_changes_only_what_it_says():  # V-83
    run = tryout.tested(RULE, SET)
    old, t = run.prep.sig_bars, 500
    c = old["close"]
    move = lambda b: b["close"][1:] / b["close"][:-1] - 1
    gap = tryout.shocked(old, run.market, t, tryout.shock_design({"gap": -0.2, "days": 1}))
    assert np.allclose(gap["close"][:t], c[:t]) and np.allclose(gap["close"][t:], 0.8 * c[t:]) and np.allclose(gap["open"][t:], 0.8 * old["open"][t:])
    wild = tryout.shocked(old, run.market, t, tryout.shock_design({"volatility": 3, "days": 20}))
    assert np.allclose(move(wild)[t - 1:t + 19], 3 * move(old)[t - 1:t + 19]) and np.allclose(move(wild)[t + 19:], move(old)[t + 19:])
    one = tryout.shocked(old, run.market, t, tryout.shock_design({"together": 1, "days": 20}))
    assert np.allclose(move(one)[t - 1:t + 19], run.market[t - 1:t + 19, None])
    slow = tryout.shocked(old, run.market, t, tryout.shock_design({"slide": -0.3, "days": 40}))
    assert np.allclose(slow["close"][-1], 0.7 * c[-1])
    every = tryout.shocked(old, run.market, t, tryout.shock_design({"gap": -0.1, "volatility": 5, "together": 0.7, "slide": -0.2, "days": 60}))
    assert (every["high"] >= np.maximum(every["open"], every["close"]) - 1e-9).all() and (every["low"] <= np.minimum(every["open"], every["close"]) + 1e-9).all()
    lone = tryout.shocked(old, run.market, t, tryout.shock_design({"gap": -0.2, "days": 1}), np.array([3]))
    assert np.allclose(np.delete(lone["close"], 3, 1), np.delete(c, 3, 1)) and np.allclose(lone["close"][t:, 3], 0.8 * c[t:, 3])
    r = tryout.shock(RULE, SET, {"gap": -0.2, "days": 5, "when": "anywhere"})
    assert len(r["rows"]) == 24 and r["worst"]["worst"] < -0.05
    with pytest.raises(Refusal):
        tryout.shock(RULE, SET, {"gap": -0.2, "when": "2035-01-01"})


def test_kept_shocks_and_markets_run_in_every_validation():  # V-82, V-83
    tryout.keep("shocks", {"name": "Crash", "gap": -0.3, "days": 1})
    tryout.keep("markets", {"name": "Funds", "symbols": "QQQ, DIA IWM"})
    m = V.run_validate(RULE, SET, profile="check", sims=200)
    assert [r["shock"] for r in m["tables"]["shocks"] if r["mine"]] == ["Crash"] and m["tables"]["other_markets"][0]["name"] == "Funds"
    tryout.keep("shocks", {"name": "Crash", "gap": -0.5, "days": 1})
    assert [s["gap"] for s in tryout.own("shocks")] == [-0.5] and tryout.forget("shocks", "Crash") == []
    r = tryout.markets(RULE, SET, [{"name": "Funds", "symbols": ["QQQ", "DIA", "IWM"]}, {"name": "Nothing", "symbols": ["NOSUCH"]}], each=True)
    assert r["rows"][1]["names"] == 3 and "reason" in r["rows"][2] and {x["symbol"] for x in r["alone"]} <= {"QQQ", "DIA", "IWM"}


def test_money_meets_the_chance_it_was_asked_for():  # V-86
    r = tryout.money(RULE, SET, fall=0.2, chance=0.05, years=3)
    assert r["needed"] == pytest.approx(SET.capital / r["size"]) and next(x for x in r["at_size"] if x["years"] == 3)["fall_20"] == pytest.approx(0.05, abs=0.01)
    assert r["size"] > tryout.money(RULE, SET, fall=0.1, chance=0.05, years=3)["size"] and r["size"] > tryout.money(RULE, SET, fall=0.2, chance=0.05, years=3, kept=0)["size"]
    fall, end = tryout._paths(np.array([0.1, -0.5, 0.2]), np.array([[0, 1, 2]]), 1.0, np.array([2, 3]))
    assert fall[0].tolist() == pytest.approx([-0.5, -0.5]) and end[0].tolist() == pytest.approx([0.55, 0.66])


def test_challenge_rules_by_hand():  # V-87
    def go(r, daily=0.05, total=0.1, trailing=0, days=0, min_days=0, best=0.0, targets=(0.08,), pay=2, horizon=10, low=None):
        return tryout._attempts(np.array(r, float), np.array(r if low is None else low, float), np.array([0]), len(r), 1.0, np.array(targets), daily, total, trailing, days, min_days, best, 0.8, pay, horizon)[0].tolist()

    assert go([0.04, 0.04])[:2] == [tryout.PASSED, 2] and go([0.04, -0.05])[:2] == [tryout.DAILY, 2]
    assert go([-0.04, -0.04, -0.03])[:2] == [tryout.TOTAL, 3] and go([0.01, 0.01], days=2)[:2] == [tryout.LATE, 2] and go([0.01])[:2] == [tryout.OPEN, 1]
    assert go([0.04, 0.03, -0.04, -0.04, -0.03])[0] == tryout.OPEN and go([0.04, 0.03, -0.04, -0.04, -0.03], trailing=1)[:2] == [tryout.TOTAL, 5]  # the loss line follows the best balance
    assert go([0.07, 0.01, 0.02, 0.04], best=0.5)[:2] == [tryout.PASSED, 4]  # one day may not be most of the profit
    assert go([0.04, 0.04, 0.03, 0.03], targets=(0.08, 0.05))[:2] == [tryout.PASSED, 4]
    assert go([0.08, 0.02, 0.03, -0.06])[2:] == pytest.approx([0.04, 1, 1])  # 80% of 5%, then the funded account is lost
    assert go([0.04, 0.04], low=[-0.02, -0.06])[:2] == [tryout.DAILY, 2] and go([0.0, 0.0, 0.08], low=[-0.04, -0.11, 0], daily=0)[:2] == [tryout.TOTAL, 2]  # won back by the close, but too late
    run = tryout.tested(RULE, SET)
    low = tryout.day_lows(run)
    assert (low <= run.daily + 1e-12).all() and low.min() < run.daily.min() and tryout.challenge(RULE, SET, {"low": True})["pass"] <= tryout.challenge(RULE, SET, {"low": False})["pass"]
    r = tryout.challenge(RULE, SET, {"target": 0.05})
    assert 0 <= r["pass"] <= 1 and sum(e["share"] for e in r["ends"]) == pytest.approx(1) and r["best_size"] in [x["size"] for x in r["by_size"]]
    with pytest.raises(ValueError):
        tryout.challenge(RULE, SET, {"total": 0})


def test_better_only_when_it_is_better():  # V-88
    twin, dip = store.create(RULE)["id"], store.create(OTHER)["id"]
    r = {x["name"]: x for x in tryout.versus(RULE, SET, [twin, dip])["rows"]}
    assert r["Trend"]["same"] and r["Dip"]["low"] < r["Dip"]["gap"] < r["Dip"]["high"]
    called = 0
    for seed in range(40):  # two streams with no difference are called different about as often as the bar says
        rng = np.random.default_rng(seed)
        a, b = rng.normal(0.0004, 0.01, (2, 1500))
        pick = edge._blocks(rng, 1500, 400, 10)
        ratio = [x[pick].mean(1) / x[pick].std(1) for x in (a, b)]
        called += (ratio[0] - ratio[1] > 0).mean() > 0.95
    assert called <= 6


def test_stops_moved_for_each_trade():  # V-84
    held = RULE.model_copy(update={"exits": Exits(stop=0.05, time_stop=20)})
    prep = V.prepare(SET)
    sig = V.C.signals(held, prep.sig_bars, prep.panel.dates)
    exact = V.moved_stops(held, prep, SET, sig, 1, 1, reach=0.0)[0]
    assert np.allclose(exact.equity, V.simulate(held, prep, SET, sig=sig).equity, rtol=0.02)  # unmoved, the stop measured from the signal's close is almost the one measured from the fill
    assert len({round(r.equity[-1]) for r in V.moved_stops(held, prep, SET, sig, 5, 1)}) == 5 and V.moved_stops(RULE, prep, SET, sig, 5, 1) == []
    tile = next(t for t in V.run_validate(RULE, SET, profile="check", sims=200)["tables"]["tiles"] if t["test"] == "stops")
    assert tile["status"] == "skipped"


def test_rounds_keep_every_reason_and_count_every_try():  # V-85
    sid = store.create(RULE)["id"]
    plan = [{"name": "One", "from": 0, "to": 50, "needs": "trades >= 20 and sharpe > 0.2"}, {"name": "Two", "from": 50, "to": 100, "tests": ["delay"]}]
    r = rounds.run(RULE, SET, sid, plan, 9, [])
    a, b = r["rounds"]
    assert a["entered"] == r["tries"] and a["left"] == b["entered"] and b["left"] == r["survived"] and a["fresh"] == b["fresh"] == 1 and a["to"] < b["from"]
    assert all(c["reason"] for c in r["candidates"] if c["fell_in"]) and store.ledger(sid)["raw"] == r["tries"]
    sealed = V.prepare(SET).holdout_from
    assert b["to"] < sealed
    for bad in ([{"needs": ""}], [{"needs": "import os"}], [{"needs": "sharpe > 0", "from": 60, "to": 50}]):
        with pytest.raises(ValueError):
            rounds.checked(bad)


def test_a_set_gets_the_same_verdict():  # V-34
    members = [("a", 1, RULE), ("b", 1, OTHER)]
    r = booktest.run(members, SET, "inverse_vol", profile="check", rules={})
    assert set(r["grade"]["questions"]) == set(verdict.QUESTIONS) and {"members", "together", "skill", "mcpt"} <= {t["test"] for t in r["tiles"]} and sum(m["weight"] for m in r["members"]) == pytest.approx(1)
    twins = booktest.run([("a", 1, RULE), ("b", 1, RULE)], SET, "equal", profile="check", rules={})
    assert twins["together"][0]["correlation"] == pytest.approx(1) and twins["sharpe"] == pytest.approx(twins["members"][0]["sharpe"])
    x = np.random.default_rng(0).normal(0, 0.01, (1000, 3))
    assert abs(booktest.together(x, x[:, 0])[0]["correlation"]) < 0.1


def test_reasons_both_ways_and_one_alarm_line():  # V-62, V-71
    g = V.run_validate(RULE, SET, profile="check", sims=200, rules={})["meta"]["grade"]
    assert 1 <= len(g["for"]) <= 3 and all(x["status"] == "pass" for x in g["for"]) and all(x["status"] != "pass" for x in g["against"])
    d = np.random.default_rng(1).normal(0.0005, 0.01, 1500)
    assert np.allclose(live.band(d, 252, 7)[0][:63], live.band(d, 63, 7)[0])  # Live and Validate stop at the same return


def test_python_is_validated_by_its_own_engine():
    code = """class Strategy:
    rebalance_schedule = "month_start"

    def on_data(self, ctx):
        if not ctx.rebalancing:
            return
        ranked = ctx.rank("roc(close, 63)", top=3)
        ctx.target_weights({s: 0.3 if s in dict(ranked) else 0 for s in ctx.symbols})
"""
    spec = Strategy(name="Python", code=code, hypothesis=RULE.hypothesis)
    few = SET.model_copy(update={"symbols": SET.symbols[:5], "start": "2018-01-01"})
    m = V.run_validate(spec, few, profile="check", sims=200, rules={})["meta"]
    prep = V.prepare(few)
    base = V.simulate(spec, prep, few)
    assert m["metrics"]["sharpe"] == pytest.approx(V._sharpe(base.equity)) and next(t for t in m["tiles"] if t["test"] == "lookahead")["status"] == "pass"
    assert np.array_equal(V.played(spec, prep, few, None, 7).equity, base.equity) and V.played(spec, prep, few, None, 7, missed=1.0).equity[-1] == few.capital
    late = V.played(spec, prep, few, None, 7, late=3)
    assert (np.sort(late.trades[:, engine.T_ENTRY_BAR])[:3] == np.sort(base.trades[:, engine.T_ENTRY_BAR])[:3] + 3).all()  # each order reaches the market three sessions after it was decided


def test_each_run_of_a_warm_child_starts_clean():
    """The children keep their libraries loaded between runs; nothing a strategy changes may reach the next one."""
    code = "class Strategy:\n    seen = []\n    def on_bar(self, ctx):\n        Strategy.seen.append(ctx.t)\n        ctx.buy() if len(Strategy.seen) == 3 else None\n"
    prep = V.prepare(SET.model_copy(update={"symbols": ["SPY"], "start": "2022-01-01"}))
    runs = [V.simulate(Strategy(code=code), prep, SET) for _ in range(4)]
    assert all(np.array_equal(r.equity, runs[0].equity) for r in runs) and len(runs[0].trades) == 1
    with pytest.raises(pycode.CodeError, match="ZeroDivisionError"):
        V.simulate(Strategy(code=code.replace("Strategy.seen.append(ctx.t)", "1 / 0")), prep, SET)
    assert np.array_equal(V.simulate(Strategy(code=code), prep, SET).equity, runs[0].equity)  # a run that fails does not take the child with it


def test_one_check_alone_gives_what_the_whole_run_gave():  # VF-1, VF-63
    whole = V.run_validate(RULE, SET, rules={})
    tiles = {t["test"]: t for t in whole["tables"]["tiles"]}
    for key in ("random", "shuffled", "walk", "splits", "altered", "execution", "trades", "regimes", "names", "sensitivity", "data"):
        alone = suite.ask(RULE, SET, key, {}, None, "quick")
        assert alone["tests"] and all(t["value"] == tiles[t["test"]]["value"] for t in alone["tests"]), key


def test_every_setting_can_be_changed_and_kept():  # VF-4, VF-5, VF-9 to VF-26
    for key, check in suite.CHECKS.items():
        for o in check.opts:
            if o.kind in ("number", "share") and o.key not in ("runs", "search", "stop_runs", "least", "most"):
                assert o.lo <= float(o.read(None, V.PROFILES["quick"])) <= o.hi, (key, o.key)
                assert o.read(1e9, {}) == o.hi or o.read(1e9, {}) == round(o.hi)
    a = suite.ask(RULE, SET, "altered", {"size": 2, "runs": 5, "reads": "sharpe"}, None, "quick")
    assert a["options"]["size"] == 2 and len(a["tables"]["noise_runs"]) == 5 and a["tests"][0]["value"] < suite.ask(RULE, SET, "altered", {"runs": 5, "reads": "sharpe"}, None, "quick")["tests"][0]["value"] + 0.2
    assert suite.ask(RULE, SET, "altered", {"reads": "formula", "formula": "sharpe - max_drawdown", "runs": 5}, None, "quick")["tests"][0]["value"] is not None
    verdict.save_options("altered", {"size": 1, "runs": 30})
    assert verdict.policy()["options"] == {"altered": {"size": 1}}  # only what differs from the start is kept
    assert V.run_validate(RULE, SET, profile="check")["meta"]["options"]["altered"]["size"] == 1
    assert verdict.save_options("altered", {})["options"] == {}
    for bad in (("altered", {"size": "x"}), ("altered", {"nonsense": 1}), ("nothing", {})):
        with pytest.raises(ValueError):
            verdict.save_options(*bad)


def test_a_small_skill_is_not_said_to_survive():  # VF-68
    case = suite.Case(RULE, SET)
    level = case.reader({})(case.base.equity)
    case.years = 0.25 / level**2  # its error is twice its size
    assert case.kept([level], {}) == (None, f"the {case.word({})} is smaller than its own error, so a change in it says nothing")
    case.years = 4 / level**2
    assert case.kept([level / 2], {})[0] == pytest.approx(0.5)


def test_missed_entries_are_repeated_until_steady():  # VF-67
    rng = np.random.default_rng(0)
    draws = rng.normal(1, 0.2, 500)
    got = suite.steady(lambda i: draws[i], 10, 400, 0.02)
    assert 100 < len(got) < 400 and abs(np.median(got) - 1) < 0.05 and len(suite.steady(lambda i: 1.0, 10, 400, 0.02)) == 10


def test_survivors_lower_the_grade():  # VF-70
    m = V.run_validate(RULE, SET, profile="check", sims=200)["meta"]
    t = next(t for t in m["tiles"] if t["test"] == "survivors")
    assert t["status"] == "fail" and t["decides"] and "names that stopped trading" in m["what_would_change"]
    good = [verdict.answer(k, v[3]) for k, v in verdict.TESTS.items() if k != "survivors"]
    assert verdict.judge(good, False)["grade"] == "A" and verdict.judge([*good, t], False)["grade"] == "B"


def test_a_shock_drawn_by_hand_moves_prices_as_drawn():  # VF-53
    drawn = [0.95, 0.9, 0.8, 0.85, 0.9]
    r = tryout.shock(RULE, SET, {"path": drawn, "when": "2020-06-01"})
    at = next(i for i, x in enumerate(r["line"]) if x["date"] == r["worst"]["on"])
    ratio = [r["line"][at + i]["price"] / r["line"][at + i]["price_tested"] for i in range(5)]
    assert ratio == pytest.approx(drawn, abs=1e-9) and r["design"]["days"] == 5 and r["line"][at - 1]["price"] == pytest.approx(r["line"][at - 1]["price_tested"])
    with pytest.raises(ValueError, match="two days"):
        tryout.shock_design({"path": [1.0]})


def test_strategies_are_compared_by_the_statistic_and_dates_chosen():  # VF-28
    full = tryout.versus(RULE, SET, [])
    for read in tryout.READ:
        row = tryout.versus(RULE, SET, [], read=read)["rows"][0]
        assert row["low"] <= row["high"] and 0 <= row["better"] <= 1
    part = tryout.versus(RULE, SET, [], read="return", start="2018-01-01", end="2020-12-31", wrong=0.2)
    assert part["line"][0]["date"] >= "2017-12-20" and part["line"][-1]["date"] <= "2020-12-31" and part["needed"] == pytest.approx(0.8) and part["result"] != full["result"]
    with pytest.raises(ValueError):
        tryout.versus(RULE, SET, [], read="luck")


def test_paths_of_a_challenge_end_as_the_rules_say():  # VF-54
    r = tryout.challenge(RULE, SET, {"target": 0.05, "low": False, "min_days": 0})
    by = {}
    for x in r["tried"]:
        by.setdefault(x["attempt"], []).append(x)
    assert len(by) > 10
    for path in by.values():
        end = path[-1]["balance"]
        assert {"Passed": end >= 0.05 - 1e-9, "Total loss": end <= -0.1 + 1e-9, "Daily loss": path[-1]["balance"] < path[-2]["balance"]}[path[0]["outcome"]]


def test_a_named_set_of_test_settings_and_what_changed_between_two_validations():  # VF-4, VF-62
    kept = tryout.keep("tests", {"name": "Strict", "policy": {"bars": {"mcpt": [0.01, 0.05]}, "options": {"altered": {"size": 0.5, "runs": 30}}}})
    assert kept[-1]["policy"]["options"] == {"altered": {"size": 0.5}} and kept[-1]["policy"]["bars"] == {"mcpt": [0.01, 0.05]}
    tryout.forget("tests", "Strict")
    sid = store.create(RULE)["id"]
    a = V.run_validate(RULE, SET, sid, 1, profile="check", sims=200)["meta"]
    for job, meta in (("one", a), ("two", {**a, "tiles": a["tiles"][:-1]})):
        validations.remember(job, {**meta, "strategy": {"id": sid, "version": 1}})
    d = validations.between(sid, "one", "two")
    assert len(d["rows"]) == len(a["tiles"]) and sum(r["to"][0] is None for r in d["rows"]) == 1
    with pytest.raises(KeyError):
        validations.between(sid, "one", "three")
