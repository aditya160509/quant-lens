"""Optimise acceptance (PAGES O-1..O-3)."""

import time

import numpy as np
import pandas as pd
import pytest

from app.services.studio_v3.core import goals, search, store
from app.services.studio_v3.core import optimise as O
from app.services.studio_v3.core.spec import Settings, Strategy

RANGES = {"a": (0.0, 10.0, 1.0), "b": (0.0, 10.0, 1.0)}


def _cells(f):
    return [{"a": float(a), "b": float(b), "score": f(a, b)} for a in range(11) for b in range(11)]


def test_spike_is_called_a_spike():  # O-1
    out = O.plateau(_cells(lambda a, b: 3.0 if (a, b) == (7, 2) else 0.1 * np.sin(a * b)), ["a", "b"], RANGES)
    assert out["status"] == "spike" and out["best"] == {"a": 7.0, "b": 2.0}


def test_plateau_is_called_a_plateau():  # O-1
    out = O.plateau(_cells(lambda a, b: 1.0 - 0.02 * ((a - 5) ** 2 + (b - 5) ** 2)), ["a", "b"], RANGES)
    assert out["status"] == "plateau" and 4 <= out["centre"]["a"] <= 6 and 4 <= out["centre"]["b"] <= 6


def test_thousand_cells_one_symbol_under_ten_seconds_and_every_cell_is_a_trial(tmp_path, monkeypatch):  # O-2, O-3
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "studio.sqlite")
    spec = Strategy(entry_long="crosses_above(sma(close, fast), sma(close, slow))", exit_long="crosses_below(sma(close, fast), sma(close, slow))",
                    params={"fast": {"value": 20, "min": 5, "max": 100, "step": 1}, "slow": {"value": 100, "min": 50, "max": 300, "step": 1}})
    t = time.perf_counter()
    out = O.run_optimise(spec, Settings(symbols=["SPY"]), "grid", "sharpe", 1000)
    assert time.perf_counter() - t < 10
    assert out["meta"]["cells"] >= 900 and len(out["_trials"]) == out["meta"]["cells"]
    sid = store.create(spec)["id"]
    for tr in out["_trials"][:50]:
        store.record_trial(sid, tr["hash"], "human", "optimise", tr["sharpe"], tr["returns"])
    led = store.ledger(sid, detail=False)
    assert led["raw"] == 50 and led["effective"] < 50  # neighbouring cells are correlated tries


def test_custom_objective_and_link_rule_are_checked_and_applied():
    from app.services.studio_v3.core import optimise as O
    from app.services.studio_v3.core.backtest import Refusal

    assert goals.arith("cagr / abs(max_drawdown)", {"cagr": 0.1, "max_drawdown": -0.2}) == pytest.approx(0.5)
    assert goals.arith("fast < slow", {"fast": 10, "slow": 50}) is True
    with pytest.raises(Refusal):
        goals.check_expr("__import__('os')", goals.NAMES)
    cells = [{"a": a, "b": b, "score": float(a + b)} for a in range(5) for b in range(5)]
    st = O.stability(cells, ["a", "b"], {"a": (0, 4, 1), "b": (0, 4, 1)}, {"a": 4, "b": 4})
    assert st["cells"] == 4 and st["within_20pct"] == 0.75  # (3,3)=6 is more than 20% below the best 8


def test_python_declared_parameters_are_used_by_preview_and_grid():
    from app.services.studio_v3.core import backtest
    from app.services.studio_v3.core import compile as C

    spec = Strategy(code="""class Strategy:
    params = {"shares": (2, 1, 3, 1)}
    def on_data(self, ctx):
        if ctx.bar_index == 10:
            ctx.market_order("SPY", ctx.param("shares"))
        elif ctx.bar_index == 11:
            ctx.liquidate("SPY")
""")
    compiled = C.compile_spec(spec)
    assert compiled["ok"] and compiled["parameters"]["shares"]["value"] == 2
    assert (a := search.space_of(spec).axes["shares"]).lo == 1 and a.hi == 3 and a.step == 1
    prep = backtest.prepare(Settings(symbols=["SPY"]))
    for quantity in (1, 2, 3):
        result = backtest.simulate(spec, prep, Settings(symbols=["SPY"]), params={"shares": quantity})
        assert result.trades[:, backtest.engine.T_SHARES].tolist() == [quantity]
    result = O.run_optimise(spec, Settings(symbols=["SPY"]), "grid", "sharpe", 3)
    assert result["meta"]["cells"] == 3


def test_python_starter_gallery_trades_on_real_market_data():
    from app.services.studio_v3.core import backtest, templates
    from app.services.studio_v3.core import compile as C

    gallery = templates.list_python_templates()
    assert len({item["name"] for item in gallery}) == len(gallery) == 32
    prepared = {}
    for item in gallery:
        spec = Strategy(**item["spec"])
        settings = Settings(symbols=item["symbols"], benchmark="")
        key = tuple(settings.symbols)
        if key not in prepared:
            prepared[key] = backtest.prepare(settings)
        assert C.compile_spec(spec)["ok"], item["name"]
        result = backtest.simulate(spec, prepared[key], settings)
        assert len(result.trades) > 0, item["name"]


def test_template_stats_cover_every_starter(tmp_path, monkeypatch):  # B-97
    from app.services.studio_v3.core import templates

    monkeypatch.setattr(store, "DB_PATH", tmp_path / "studio.sqlite")
    first = templates.stats()
    for _ in range(240):
        if first["status"] == "ready":
            break
        time.sleep(0.25)
        first = templates.stats()
    stats = first["stats"]
    names = [t["name"] for t in templates.list_templates()] + [t["name"] for t in templates.list_python_templates()]
    assert first["status"] == "ready" and set(stats) == set(names)
    assert all("total_return" in v and v["trades"] >= 0 for v in stats.values())


CROSS = Strategy(entry_long="crosses_above(sma(close, fast), sma(close, slow))", exit_long="crosses_below(sma(close, fast), sma(close, slow))",
                 params={"fast": {"value": 20, "min": 5, "max": 50, "step": 5}, "slow": {"value": 100, "min": 60, "max": 200, "step": 10}})


@pytest.mark.parametrize("method", [m for m in O.METHODS if m not in ("tradeoffs", "own")])  # these two need more than ranges; see below
def test_every_search_method_gives_the_same_answer_twice(method):
    runs = []
    for _ in range(2):
        O._cache.clear()
        runs.append(O.run_optimise(CROSS, Settings(symbols=["SPY"]), method, "sharpe", 40, unseen=0.3))
    a, b = ([(c["fast"], c["slow"], c["score"]) for c in r["tables"]["cells"]] for r in runs)
    assert a == b and len({c[:2] for c in a}) == len(a) >= 20 and all(5 <= f <= 50 and 60 <= s <= 200 for f, s, _ in a)
    if method == "halving":
        assert runs[0]["meta"]["dropped"] > len(a) / 2


def test_the_sweep_scores_match_a_full_run_and_never_see_the_unseen_part():
    from app.services.shared import metrics as M
    from app.services.studio_v3.core import backtest

    settings = Settings(symbols=["SPY", "AAPL"])
    out = O.run_optimise(CROSS, settings, "grid", "sharpe", 9, unseen=0.3)
    prep = backtest.prepare(settings)
    cut = len(prep.panel.dates) - int(len(prep.panel.dates) * 0.3)
    assert out["meta"]["unseen_from"] == str(prep.panel.dates[cut].date())
    for c in out["tables"]["cells"][:4]:
        eq = backtest.simulate(CROSS, prep, settings, params={"fast": c["fast"], "slow": c["slow"]}).equity
        full, later = M.return_metrics(eq[:cut]), M.return_metrics(eq[cut - 1:])
        assert c["score"] == c["sharpe"] == pytest.approx(full["sharpe"]) and c["max_drawdown"] == pytest.approx(full["max_drawdown"]) and c["cagr"] == pytest.approx(full["cagr"])
        assert c["unseen_sharpe"] == pytest.approx(later["sharpe"]) and c["unseen_return"] == pytest.approx(later["total_return"])


def test_a_repeated_sweep_comes_from_the_cache():
    O._cache.clear()
    first, again = (O.run_optimise(CROSS, Settings(symbols=["SPY"]), "grid", o, 25) for o in ("sharpe", "cagr"))
    assert first["meta"]["cached"] == 0 and again["meta"]["cached"] == again["meta"]["cells"]


def test_setup_sheet_ranges_patience_and_estimate():
    space = {"slow": {"on": False}, "fast": {"min": 10, "max": 20, "step": 1}}
    out = O.run_optimise(CROSS, Settings(symbols=["SPY"]), "grid", "sharpe", 50, space=space)
    assert out["meta"]["parameters"] == ["fast"] and sorted(c["fast"] for c in out["tables"]["cells"]) == list(range(10, 21))
    short = O.run_optimise(CROSS, Settings(symbols=["SPY"]), "random", "sharpe", 200, patience=10)
    assert short["meta"]["cells"] < 200 and "no better setting" in short["meta"]["stopped_early"]
    est = O.estimate(CROSS, Settings(symbols=["SPY"]), "grid", 100, link="fast < slow", tried=50)
    assert est["cells"] == 100 and est["seconds"] > 0 and est["hurdle"] > 0 and est["parameters"] == ["fast", "slow"]


def test_an_objective_in_python_scores_the_sweep_and_its_errors_name_the_line():
    from app.services.studio_v3.core.backtest import Refusal

    code = "def objective(result):\n    if len(result.trades) < 5:\n        return None\n    return result.metrics['sharpe'] - 0.01 * result.params['fast'] + 0 * float(result.returns.mean())\n"
    spec = CROSS.model_copy(update={"files": {"objective.py": code}})
    out = O.run_optimise(spec, Settings(symbols=["SPY"]), "grid", "python", 9)
    assert all(c["score"] is None or c["score"] == pytest.approx(c["sharpe"] - 0.01 * c["fast"]) for c in out["tables"]["cells"]) and any(c["score"] is not None for c in out["tables"]["cells"])
    for bad, says in (("def objective(result):\n    return result.nope\n", "line 2"), ("x = 1\n", "def objective"), ("import os\n", "os")):
        with pytest.raises(Refusal, match=says):
            O.run_optimise(CROSS.model_copy(update={"files": {"objective.py": bad}}), Settings(symbols=["SPY"]), "grid", "python", 4)
    assert spec.hash() == CROSS.hash()  # a way of judging runs, not a change to the strategy


def test_warnings_for_an_edge_and_a_sweep_that_did_not_hold():
    cells = [{"a": float(a), "score": float(a), "sharpe": float(a), "unseen_sharpe": float(-a)} for a in range(11)]
    names = " ".join(w["warning"] for w in O._warnings({"status": "plateau", "best": {"a": 10.0}}, {"a": (0.0, 10.0, 1.0)}, cells, 0.3))
    assert "edge: a 10" in names and "did not stay good" in names


def test_one_setting_can_be_backtested_without_saving_it():
    from app.services.studio_v3.features.inputs import parse

    spec, *_ = parse({"spec": CROSS.model_dump(), "params": {"fast": 35}})
    assert spec.values() == {"fast": 35, "slow": 100} and spec.hash() != CROSS.hash()
    with pytest.raises(ValueError, match="no parameter nope"):
        parse({"spec": CROSS.model_dump(), "params": {"nope": 1}})


def test_two_different_sweeps_never_share_a_hash():
    run = lambda **k: O.run_optimise(CROSS, Settings(symbols=["SPY"]), "grid", "sharpe", 9, **k)["meta"]["run_hash"]
    assert run() == run()
    assert len({run(), run(unseen=0.3), run(link="fast < slow"), run(space={"slow": {"on": False}})}) == 4


def test_the_luck_hurdle_is_never_below_the_sampling_error_of_one_sharpe():
    alike = np.array([1.0, 1.001, 0.999])
    assert O._hurdle(20, alike, 252) == pytest.approx(2 * O._hurdle(20, alike, 1008)) and O._hurdle(20, alike, 252) > O._hurdle(5, alike, 252) > 0.5


def _curves(means, days=1500, seed=3):
    """Ten settings of one parameter; `means(k, half)` is each one's daily drift in the first and second half."""
    rng, dates = np.random.default_rng(seed), pd.bdate_range("2015-01-01", periods=days)
    out = []
    for k in range(10):
        r = rng.normal(0, 0.01, days) + np.where(np.arange(days) < days // 2, means(k, 0), means(k, 1))
        eq = np.cumprod(1 + r).astype(np.float32)
        out.append({"a": float(k), "score": float(k), "neighbourhood": float(k), "trial": k + 1, "sharpe": 1.0, "cagr": 0.1, "max_drawdown": -0.1, "profit_factor": 1.5, "trades": 30, "total_return": 0.1, "_equity": eq})
    return out, dates


def test_choosing_never_sees_what_comes_after():  # O-94, O-104
    from app.services.studio_v3.core import choose

    cells, dates = _curves(lambda k, half: 0.0002 * k)
    panel = lambda: choose.Panel(np.array([c["_equity"] for c in cells], dtype=float), np.arange(10.0)[:, None])
    before = choose.walk(panel(), dates, 500, 3, 252, "plateau")[1]
    for c in cells:  # a different future after bar 1,000
        c["_equity"][1000:] = c["_equity"][999] * np.cumprod(np.full(500, 1.0 + 0.001 * (5 - c["a"])))
    after = choose.walk(panel(), dates, 500, 3, 252, "plateau")[1]
    pairs = [(x[2].tolist(), y[2].tolist()) for x, y in zip(before, after, strict=True) if x[0] <= 999]
    assert len(pairs) > 5 and all(x == y for x, y in pairs)


def test_tuning_is_judged_against_leaving_it_alone():  # O-94
    from app.services.studio_v3.core import choose

    ranges = {"a": (0.0, 9.0, 1.0)}
    cells, dates = _curves(lambda k, half: 0.002 if k >= 7 else 0.0)
    study = lambda still: choose.study(cells, ["a"], ranges, dates, 1000, ({"a": float(still)}, cells[still]["_equity"]), None, 0.5, {}, "plateau")
    assert study(0)["verdict"]["state"] == "paid" and study(8)["verdict"]["state"] == "same"
    out = study(0)
    assert out["today"]["setting"]["a"] >= 7 and out["worth"][0]["gain"] > 0 and len(out["schedule"]) == 25
    assert out["expect"]["low"] < out["expect"]["sharpe"] < out["expect"]["high"] and next(p for p in out["picks"] if p["key"] == "present")["setting"] == {"a": 0.0}


def test_running_sums_give_the_same_sharpe_as_the_returns():
    from app.services.studio_v3.core import choose

    cells, _ = _curves(lambda k, half: 0.0003 * k)
    p = choose.Panel(np.array([c["_equity"] for c in cells], dtype=float), np.arange(10.0)[:, None])
    r = p.r[4, 200:700]
    assert p.sharpe(200, 700)[4] == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(252), rel=1e-6)


def test_ranges_can_be_typed_and_parameters_can_follow_each_other():  # O-42, O-46, O-48, O-51
    from app.services.studio_v3.core.backtest import Refusal

    read = search.read_values
    assert read("5..25:5") == {"min": 5, "max": 25, "step": 5} and read("50, 10 20") == {"values": [10, 20, 50]}
    assert read("10..20:20%") == {"values": [10, 12, 14, 17]} and read("0.1..0.2:50%") == {"values": [0.1, 0.15]}
    with pytest.raises(Refusal, match="ten"):
        read("ten")
    out = O.run_optimise(CROSS, Settings(symbols=["SPY"]), "grid", "sharpe", 50, space={"fast": {"values": "10, 20, 30"}}, link="slow = fast * 4 and fast < 30")
    assert sorted((c["fast"], c["slow"]) for c in out["tables"]["cells"]) == [(10, 40), (20, 80)] and out["meta"]["parameters"] == ["fast", "slow"] and out["meta"]["removed"] == {"fast < 30": 1}
    with pytest.raises(Refusal, match="no parameter speed"):
        search.space_of(CROSS, link="speed = fast * 2")


def test_the_automatic_search_runs_everything_when_it_fits():  # O-52
    few = search.space_of(CROSS, {"fast": {"values": [10, 20]}, "slow": {"values": [100, 150, 200]}})
    assert few.size() == 6 and search.choose_method(few, 6) == "grid" and search.choose_method(few, 5) == "sobol"
    assert len(few.grid(6)) == 6 and len(search.space_of(CROSS).grid(100)) <= 100
    tried = search.planned("random", search.space_of(CROSS), 30, 1)
    assert tried[0] == {k: float(v) for k, v in CROSS.values().items()}  # O-59 the strategy's own setting goes first


@pytest.mark.parametrize("method", ["zoom", "hill", "one_by_one", "bayesian"])
def test_a_learning_search_climbs_the_wide_hill(method):  # O-53, O-55, O-56
    space = search.Space({"a": search.Axis(0, 100, 1), "b": search.Axis(0, 100, 1)}, {"a": 5.0, "b": 95.0})
    hill = lambda p: float(np.exp(-((p["a"] - 60) ** 2 + (p["b"] - 40) ** 2) / 800)) + (1.5 if (p["a"], p["b"]) == (5, 95) else 0)
    steps, seen = search.plan(method, space, 120, 7), {}
    batch, _ = next(steps)
    while batch:
        scores = [hill(p) for p in batch]
        seen.update({tuple(p.values()): s for p, s in zip(batch, scores, strict=True)})
        try:
            batch, _ = steps.send(scores)
        except StopIteration:
            break
    top = max((k for k in seen if k != (5, 95)), key=seen.get)
    assert len(seen) <= 120 and abs(top[0] - 60) <= 8 and abs(top[1] - 40) <= 8


def test_goals_by_hand():  # O-65 to O-70
    dates = pd.bdate_range("2019-01-01", "2020-12-31")
    r = np.where(np.arange(len(dates) - 1) % 2 == 0, 0.01, -0.005)
    eq = np.concatenate([[1.0], np.cumprod(1 + r)])
    frame = goals.Frame(dates, 0, len(dates), eq.copy())
    m = goals.measure(eq, np.array([2.0, -1, -1, 3, -1, 2]), frame, np.array([0.02, -0.01, -0.01, 0.03, -0.01, 0.02]), np.array([1, 2, 3, 4, 5, 3]), np.full(len(eq), 0.5))
    assert m["losing_streak"] == 2 and m["holding"] == 3 and m["expectancy"] == pytest.approx(0.04 / 6) and m["exposure"] == 0.5 and m["return_on_time"] == pytest.approx(m["cagr"])
    assert m["beta"] == pytest.approx(1) and m["excess"] == pytest.approx(0) and m["alpha"] == pytest.approx(0) and m["tail_loss"] == pytest.approx(-0.005)
    assert m["low_sharpe"] < m["sharpe"] and m["worst_year"] <= m["middle_year"] and m["cautious_factor"] < m["profit_factor"] == pytest.approx(7 / 3)
    assert m["sharpe_without_best"] < m["sharpe"] and 0.9 < m["straightness"] <= 1
    assert goals.broken(["trades >= 6", "losing_streak < 2"], m) == "breaks losing_streak < 2" and goals.broken(["trades >= 6"], m) is None


def test_a_mix_ranks_so_no_number_drowns_another():  # O-67
    rows = [{"sharpe": 1.0, "max_drawdown": -0.5}, {"sharpe": 2.0, "max_drawdown": -0.1}, {"sharpe": 900.0, "max_drawdown": -0.9}]
    assert goals.mixed(rows, {"sharpe": 1, "max_drawdown": 1}) == pytest.approx([0.5, 5 / 6, 2 / 3])
    out = O.run_optimise(CROSS, Settings(symbols=["SPY"]), "auto", "mix", 25, mix={"sharpe": 2, "worst_year": 1}, limit="trades >= 5")
    scores = [c["score"] for c in out["tables"]["cells"] if c["score"] is not None]
    assert scores == sorted(scores, reverse=True) and 0 < scores[-1] <= scores[0] <= 1


def test_close_scores_can_go_to_the_quieter_setting_and_costs_can_be_raised():  # O-71, O-73
    run = lambda **k: O.run_optimise(CROSS, Settings(symbols=["SPY"]), "grid", "sharpe", 60, **k)
    plain, quiet, dear = run(), run(prefer="fewer_trades", close=0.2), run(costs=5.0)
    trades = lambda r: next(c["trades"] for c in r["tables"]["cells"] if all(c[k] == v for k, v in r["meta"]["plateau"]["centre"].items()))
    assert trades(quiet) <= trades(plain)
    by = lambda r: {(c["fast"], c["slow"]): c["total_return"] for c in r["tables"]["cells"]}
    assert all(by(dear)[k] <= v for k, v in by(plain).items())


def test_a_run_without_names_uses_the_most_traded_and_says_it_is_hindsight(monkeypatch):  # O-162
    from app.services.studio_v3.core import backtest, data

    monkeypatch.setattr(backtest.data_loader, "parse_symbols", lambda *a, **k: [])
    names = backtest._universe(Settings(top_n=5))
    assert len(names) == 5 and names == list(data.most_traded(data.data_version())[:5]) and "SPY" in names
    out = O.run_optimise(CROSS, Settings(top_n=5, start="2020-06-01", costs={"commission_bps": 0, "slippage_bps": 0}), "grid", "sharpe", 9)
    said = " ".join(w["warning"] for w in out["tables"]["warnings"])
    assert "hindsight" in said and "No costs" in said and "trades to choose" in said


def test_other_pasts_keep_what_they_say_they_keep():  # O-80 to O-93
    from app.services.studio_v3.core import pasts
    from app.services.studio_v3.core.backtest import prepare

    prep = prepare(Settings(symbols=["SPY", "AAPL"], start="2015-01-01"))
    close, n = prep.sig_bars["close"], len(prep.panel.dates)
    same = pasts._rows(prep, np.arange(n))
    assert np.allclose(same.sig_bars["close"], close, equal_nan=True) and np.allclose(same.sig_bars["high"], prep.sig_bars["high"], equal_nan=True)
    order = np.concatenate([[0], np.random.default_rng(1).permutation(np.arange(1, n))])
    mixed = pasts._rows(prep, order).sig_bars["close"]
    moves = lambda c: np.diff(np.log(c), axis=0)
    assert np.allclose(np.sort(moves(mixed), axis=0), np.sort(moves(close), axis=0)) and np.allclose(moves(mixed)[:, 0], moves(close)[order[1:] - 1, 0])  # same days, other order, names together
    drift = np.nanmean(moves(close), axis=0)
    assert np.allclose(np.nanmean(moves(pasts._rows(prep, np.arange(n), drift).sig_bars["close"]), axis=0), 0, atol=1e-6)


def test_every_other_past_is_scored_and_the_same_seed_repeats_it():
    from app.services.studio_v3.core import pasts

    run = lambda: O.run_optimise(CROSS, Settings(symbols=["SPY", "AAPL", "MSFT", "XOM"], start="2015-01-01"), "grid", "sharpe", 16, unseen=0.3, tests=list(pasts.TESTS), copies=3)["meta"]["pasts"]
    a, b = run(), run()
    assert a == b and [t["key"] for t in a["tests"]] == [t for t in pasts.TESTS if t != "names"] and a["names"] and not a["skipped"] and 0 <= a["luck"]["chance"] <= 1
    for row in a["rows"]:
        assert 0 <= row["kept"] <= 1 and row["dear"] <= row["real"] + 1e-9 and row["noise_low"] <= row["noise"]
    python = Strategy(code="class Strategy:\n    params = {'n': (2, 1, 5, 1)}\n    def on_data(self, ctx):\n        ctx.market_order('SPY', ctx.param('n')) if ctx.bar_index == 10 else None\n")
    out = O.run_optimise(python, Settings(symbols=["SPY"]), "grid", "sharpe", 5, tests=["late", "halves"])["meta"]["pasts"]
    assert [s["reason"] for s in out["skipped"]] == ["needs rules, not Python", "needs four names or more"]


BOTH = Strategy(entry_long="(sma(close, fast) > sma(close, slow)) & (rsi(close, 14) < 70)", exit_long="sma(close, fast) < sma(close, slow)", entry_short="sma(close, fast) < sma(close, slow)", exit_short="sma(close, fast) > sma(close, slow)",
                params={"fast": {"value": 20, "min": 5, "max": 50, "step": 5}, "slow": {"value": 100, "min": 60, "max": 200, "step": 20}})


def test_a_sweep_can_move_more_than_parameters():  # O-43, O-44, O-47
    from app.services.studio_v3.core import backtest, levers

    have = levers.available(BOTH)
    assert {"stop", "positions", "entries_on", "entry_delay", "rule_1", "rule_2", "entry_short", "average_kind", "fast_short"} <= set(have)
    on = lambda **v: {k: {"on": True, **x} for k, x in v.items()}
    sheet = {"slow": {"on": False}, "fast": {"values": "10, 20"}, **on(rule_2={}, average_kind={}, stop={"values": [0, 0.05]}, entries_on={"values": [0, 2]})}
    out = O.run_optimise(BOTH, Settings(symbols=["SPY", "AAPL"], start="2015-01-01"), "grid", "sharpe", 100, space=sheet)
    assert out["meta"]["cells"] == 32 and out["meta"]["levers"]["rule_2"]["choices"] == ["Off", "On"]
    prep, settings = backtest.prepare(Settings(symbols=["SPY", "AAPL"], start="2015-01-01")), Settings(symbols=["SPY", "AAPL"], start="2015-01-01")
    for c in out["tables"]["cells"][::7]:  # a saved setting trades exactly as it did in the sweep
        saved = levers.written(BOTH, {k: c[k] for k in out["meta"]["parameters"]})
        assert backtest.simulate(saved, prep, settings).equity[-1] / settings.capital - 1 == pytest.approx(c["total_return"], abs=1e-6)
    late = levers.written(BOTH, {"entry_delay": 2.0, "fast": 20.0})
    assert np.array_equal(backtest.simulate(late, prep, settings).equity, levers.simulate(BOTH, prep, settings, params={"entry_delay": 2.0, "fast": 20.0}).equity)
    own = levers.written(BOTH, {"fast": 20.0, "fast_short": 40.0})
    assert "fast_short" in own.entry_short and "fast_short" not in own.entry_long and own.values()["fast_short"] == 40


def test_a_parameter_is_searched_only_when_it_applies():  # O-45
    sheet = {"fast": {"on": False}, "slow": {"on": False}, "stop": {"on": True, "values": [0, 0.05]}, "trail": {"on": True, "values": [0, 0.1, 0.2]}}
    out = O.run_optimise(BOTH, Settings(symbols=["SPY"], start="2015-01-01"), "grid", "sharpe", 50, space=sheet, link="trail only if stop > 0")
    assert sorted((c["stop"], c["trail"]) for c in out["tables"]["cells"]) == [(0, 0), (0.05, 0), (0.05, 0.1), (0.05, 0.2)]


def test_stages_hold_the_last_one_and_starts_are_compared():  # O-54, O-62
    from app.services.studio_v3.core import levers

    sheet = {"stop": {"on": True, "min": 0, "max": 0.2, "step": 0.02}, "positions": {"on": True, "min": 1, "max": 5, "step": 1}}
    out = O.run_optimise(BOTH, Settings(symbols=["SPY", "AAPL", "MSFT"], start="2015-01-01"), "staged", "sharpe", 60, space=sheet)
    rows = sorted(out["tables"]["cells"], key=lambda c: c["trial"])
    assert out["meta"]["stages"] == {"fast": "entry", "slow": "entry", "stop": "exit", "positions": "size"}
    exits = [c for c in rows if c["stop"] != 0]
    assert exits and len({(c["fast"], c["slow"]) for c in exits}) == 1  # entries stay where the first stage left them
    assert levers.stage_of(BOTH, "fast", {}) == "entry"
    many = O.run_optimise(CROSS, Settings(symbols=["SPY"], start="2012-01-01"), "bayesian", "sharpe", 90, starts=3)["meta"]
    assert len(many["starts"]["runs"]) == 3 and 1 <= many["starts"]["agree"] <= 3 and many["cells"] <= 90


def test_two_goals_searched_together_and_a_search_of_ones_own():  # O-57, O-159
    from app.services.studio_v3.core.backtest import Refusal

    settings = Settings(symbols=["SPY", "AAPL"], start="2015-01-01")
    run = lambda: O.run_optimise(CROSS, settings, "tradeoffs", "mix", 40, mix={"sharpe": 1, "trades_a_year": 1})
    a, b = run(), run()
    assert [c["fast"] for c in a["tables"]["cells"]] == [c["fast"] for c in b["tables"]["cells"]] and a["meta"]["cells"] >= 25
    with pytest.raises(Refusal, match="two to four"):
        O.run_optimise(CROSS, settings, "tradeoffs", "sharpe", 10)
    code = "def ask(history, ranges, left):\n    if len(history) >= 6:\n        return []\n    n = len(history)\n    return [{'fast': ranges['fast']['min'] + 5 * n + 5 * i, 'slow': 101} for i in range(3)]\n"
    own = CROSS.model_copy(update={"files": {"search.py": code}})
    out = O.run_optimise(own, settings, "own", "sharpe", 50)
    assert out["meta"]["cells"] == 6 and all(c["slow"] == 100 for c in out["tables"]["cells"])  # 101 is moved to the nearest step
    with pytest.raises(Refusal, match="search.py"):
        O.run_optimise(CROSS.model_copy(update={"files": {"search.py": "def ask(history, ranges, left):\n    return [{'x': 1}]\n"}}), settings, "own", "sharpe", 5)


def test_a_sweep_carries_on_and_a_crash_loses_one_setting_only(tmp_path, monkeypatch):  # O-130, O-135, O-136
    from app.services.studio_v3.core import shelf

    monkeypatch.setattr(shelf, "PATH", tmp_path / "settings.sqlite")
    settings = Settings(symbols=["SPY"], start="2015-01-01")
    first = O.run_optimise(CROSS, settings, "random", "sharpe", 20)
    prior = [({k: c[k] for k in ("fast", "slow")}, c["score"]) for c in first["tables"]["cells"]]
    for method in ("random", "bayesian", "zoom"):
        more = O.run_optimise(CROSS, settings, method, "sharpe", 15, how=search.How(prior=list(prior)))
        assert more["meta"]["cached"] >= len(prior) and len(prior) < more["meta"]["cells"] <= len(prior) + 15
    code = "class Strategy:\n    params = {'n': (2, 1, 5, 1)}\n    def on_data(self, ctx):\n        if ctx.param('n') == 3:\n            raise ValueError('three is bad')\n        if ctx.bar_index == 10:\n            ctx.market_order('SPY', ctx.param('n'))\n"
    O._cache.clear()
    out = O.run_optimise(Strategy(code=code), settings, "grid", "sharpe", 5)
    failed = [c for c in out["tables"]["cells"] if c["excluded"]]
    assert [c["n"] for c in failed] == [3] and "three is bad" in failed[0]["excluded"]
    O._cache.clear()  # as after a restart
    assert O.run_optimise(Strategy(code=code), settings, "grid", "sharpe", 5)["meta"]["cached"] == 4


def test_drift_held_strategies_and_states():  # O-77, O-91, O-108, O-114
    from app.services.studio_v3.core.backtest import Refusal

    settings = Settings(symbols=["SPY", "AAPL", "MSFT"], start="2010-01-04")
    out = O.run_optimise(CROSS, settings, "grid", "sharpe", 40, detrend=True, held=[BOTH], gap=5, costs=2.0)
    c = next(c for c in out["tables"]["cells"] if c["score"] is not None)
    assert c["score"] == pytest.approx(c["flat_sharpe"]) and c["adds"] is not None
    choice = out["meta"]["choice"]
    assert choice["switch"] == pytest.approx(2 * 3 * 2 / 1e4) and choice["gap"] == 5 and len(choice["states"]["kinds"]) == 2 and all("t" in k for k in choice["states"]["kinds"])
    with pytest.raises(Refusal, match="nothing held"):
        O.run_optimise(CROSS, settings, "grid", "adds", 9)
    assert O.run_optimise(CROSS, settings, "grid", "adds", 9, held=[BOTH])["tables"]["cells"][0]["score"] is not None


def test_the_answer_is_one_sentence_with_reasons():  # O-29, O-122, O-131
    out = O.run_optimise(CROSS, Settings(symbols=["SPY", "AAPL"], start="2012-01-01"), "grid", "sharpe", 60, unseen=0.3, grade=2, seen_before=3)["meta"]
    a = out["answer"]
    assert a["text"] and len(a["for"]) <= 2 and 1 <= len(a["against"]) <= 2 and out["together"][0]["share"] >= 0 and {g["key"] for g in out["grades"]} == {"plateau", "highest"} and out["grades"][0]["grade"] in "ABCDEF"


def test_a_crew_of_processes_gives_the_same_numbers_as_one(monkeypatch):  # O-140
    settings = Settings(symbols=["SPY", "AAPL"], start="2015-01-01")
    O._cache.clear()
    alone = O.run_optimise(CROSS, settings, "sobol", "sharpe", 60, unseen=0.3)
    O._cache.clear()
    monkeypatch.setattr(O, "WORTH_IT", 10)
    monkeypatch.setattr(O, "LARGE", 50)
    crew = O.run_optimise(CROSS, settings, "sobol", "sharpe", 60, unseen=0.3)
    assert crew["meta"]["cores"] > 1 and crew["meta"]["cached"] == 0 and crew["tables"]["cells"] == alone["tables"]["cells"]


def test_each_name_with_a_setting_of_its_own():  # O-84, O-88
    out = O.run_optimise(CROSS, Settings(symbols=["SPY", "AAPL", "MSFT", "XOM"], start="2010-01-04"), "grid", "sharpe", 20, tests=["names", "double", "dear"])["meta"]["pasts"]
    n = out["names"]
    assert {r["name"] for r in n["rows"]} == {"SPY", "AAPL", "MSFT", "XOM"} and n["own"] == pytest.approx(np.mean([r["own"] for r in n["rows"]]))
    assert [c["times"] for c in out["costs"]] == [2, 3] and [t["key"] for t in out["tests"]] == ["double", "dear"]


def test_a_group_becomes_a_book_and_the_chain_stops_at_the_first_failure(tmp_path, monkeypatch):  # O-96, O-149
    from app.api import studio_v3 as api
    from app.services.studio_v3.core import book, store
    from app.services.studio_v3.features import feature_02 as f2

    monkeypatch.setattr(store, "DB_PATH", tmp_path / "s.db")
    sid = store.create(CROSS)["id"]
    got = api.sweep_group(api.GroupRequest(strategy_id=sid, settings=[{"fast": 10, "slow": 100}, {"fast": 20, "slow": 100}, {"fast": 20, "slow": 100}]), None)
    assert [m["weight"] for m in got["book"]["members"]] == [0.5, 0.5] and book.books()[0]["id"] == got["book"]["id"]
    assert store.get(got["strategy_id"], 2)["spec"]["params"]["fast"]["value"] == 20 and store.get(sid)["version"] == 1
    meta = {"choice": {"status": "ok", "verdict": {"state": "paid", "text": "Tuning paid"}}, "grades": [{"grade": "A", "reason": "all pass", "setting": {"fast": 10.0, "slow": 100.0}}]}
    chain = lambda m, then="paper", actor="human": [(c["step"], c["ok"]) for c in f2._chain({"then": then, "_actor": actor}, CROSS, sid, m)]
    assert chain({**meta, "grades": [{**meta["grades"][0], "grade": "D"}]}) == [("Search", True), ("Validate", False)] and not store.kv_get(f"paper:{sid}", [])
    assert chain(meta, actor="agent:x")[-1] == ("Paper trade", False) and chain(meta, "validate")[-1] == ("Validate", True)
    assert chain(meta)[-1] == ("Paper trade", True) and store.kv_get(f"paper:{sid}")[0]["version"] == 2


def test_a_waiting_run_can_go_first(tmp_path):  # O-143
    import threading

    from app.services.studio.jobs import JobStore

    jobs, gate, order = JobStore(path=tmp_path / "jobs.json"), threading.Event(), []
    ids = [jobs.create(job_type="t", params={"n": n})["job_id"] for n in range(5)]
    futures = [jobs.submit(j, (lambda: gate.wait(5)) if n < 2 else (lambda n=n: order.append(n))) for n, j in enumerate(ids)]
    while len(jobs.waiting()) > 3:
        pass
    assert jobs.waiting() == ids[2:] and jobs.run_first(ids[4]) and not jobs.run_first("x")
    assert jobs.waiting() == [ids[4], ids[2], ids[3]]
    gate.set()
    [f.result(5) for f in futures]
    assert sorted(order) == [2, 3, 4] and jobs.get(ids[4])["status"] == "completed"


def test_no_job_route_hides_another():  # /jobs/{id}/{anything} once answered before /cancel did
    from fastapi.testclient import TestClient

    from main import app

    web = TestClient(app)
    for what in ("cancel", "pause"):
        assert web.post(f"/api/studio-v3/jobs/none/{what}").status_code == 404, what
    assert web.post("/api/studio-v3/jobs/none/resume").json() == {"job_id": "none", "paused": False}
