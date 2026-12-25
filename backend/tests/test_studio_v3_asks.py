"""Questions asked of a finished backtest, records brought in from files, and two runs compared: every answer agrees with the run or with a number worked out by hand (K-62 to K-97)."""

import io
import json
import time

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import studio_asks, studio_v3
from app.services.studio_v3.core import (
    against,
    analyse,
    asks,
    bring,
    engine,
    store,
    tryout,
)
from app.services.studio_v3.core.asks import money, when, why
from app.services.studio_v3.core.backtest import Refusal
from app.services.studio_v3.core.spec import Costs, Exits, Settings, Sizing, Strategy
from app.services.studio_v3.features import feature_01

NAMES = ["SPY", "AAPL", "MSFT", "XOM", "JPM", "KO", "PG", "WMT", "CVX", "MRK"]
SPEC = Strategy(name="Monthly", entry_long="(close > sma(close, 100)) & (roc(close, 63) > 0)", exit_long="(close < sma(close, 100)) | (roc(close, 63) < 0 - 0.1)", score="roc(close, 63)", frequency="month_start", market_filter="market > sma(market, 200)",
                exits=Exits(stop=0.1, target=0.3), sizing=Sizing(mode="equal", max_positions=4))
E = engine


@pytest.fixture(scope="module")
def run():
    return feature_01.run({"spec": SPEC.model_dump(), "symbols": NAMES, "start": "2012-01-01"})


@pytest.fixture(scope="module")
def case(run):
    m = run["meta"]
    return tryout.tested(Strategy(**m["spec"]), Settings(**m["settings"]), None)


def ask(run, key, **given):
    return asks.ask(run, key, given)


def test_every_question_answers_with_the_columns_it_promises(run):
    spec = {**asks.described()}
    for key, outputs in asks.HOLDS.items():
        if key in ("sides", "short_costs", "blend"):  # this strategy is never short and has no settings; test_studio_v3_decisions.py asks one that is and one that has
            continue
        a = ask(run, key)
        got = {**a["tables"], **a["charts"]}
        assert set(got) <= set(outputs) and any(got.values()), key
        assert set(a["options"]) == {o["key"] for o in spec[key]} and json.dumps(a["detail"], default=float)


def test_taking_a_rule_out_is_the_same_as_writing_the_strategy_without_it(run):  # K-62
    rows = {r["rule"]: r for r in ask(run, "rules")["tables"]["rule_value"]}
    assert {"close > sma(close, 100)", "roc(close, 63) > 0", "market > sma(market, 200)", "stop at 10%", "target at 30%", "entries only at the start of a month"} <= set(rows)
    alone = feature_01.run({"spec": SPEC.model_copy(update={"market_filter": ""}).model_dump(), "symbols": NAMES, "start": "2012-01-01"})["meta"]["metrics"]
    row = rows["market > sma(market, 200)"]
    assert row["without_sharpe"] == pytest.approx(alone["sharpe"], abs=0.01) and row["without_trades"] >= alone["trades"]
    assert row["adds"] == pytest.approx(run["meta"]["metrics"]["sharpe"] - alone["sharpe"], abs=0.01)
    assert why.parts("a > 1", {"a": 1})[0] == ["a > 1"] and why.parts("(close > 1) | (close < 5)", {})[1] == "|"


def test_values_at_entry_are_what_the_formula_read_and_a_range_is_traded_again(run, case):  # K-63
    a = ask(run, "entry_value", formula="close", groups=4)
    p, points = case.panel, a["tables"]["entry_points"]
    for r in points[:20]:
        assert r["value"] == pytest.approx(p.close[p.dates.get_loc(r["date"]), p.symbols.index(r["symbol"])])
    assert sum(g["trades"] for g in a["tables"]["entry_groups"]) == len(points) and sum(g["pnl"] for g in a["tables"]["entry_groups"]) == pytest.approx(sum(x["pnl"] for x in points))
    half = ask(run, "entry_value", formula="close", low=0.0, high=0.5)["detail"]["entry"]["kept"]
    assert half["trades"] < half["was"]["trades"] and half["to"] == pytest.approx(np.quantile([x["value"] for x in points], 0.5))


def test_luck_is_not_called_real_when_trades_share_their_days():  # K-64
    rng, real = np.random.default_rng(3), 0
    for _ in range(120):
        day = np.sort(rng.integers(0, 40, 150))
        ret, x = rng.normal(size=40)[day] * 0.7 + rng.normal(size=150) * 0.7, np.cumsum(rng.normal(size=(12, 40)), axis=1)[:, day]
        a, y = why._ranks(x), why._ranks(ret)
        most = np.abs(why._ranks(ret[why._dealt(rng, 150, 200)]) @ a.T).max(1)
        real += (1 + (most >= np.abs(a @ y).max()).sum()) / 201 < 0.05
    assert real <= 0.12 * 120
    dealt = why._dealt(rng, 17, 50)
    assert (np.sort(dealt, axis=1) == np.arange(17)).all()


def test_signals_left_behind_and_random_picks(run, case):  # K-65
    a = ask(run, "skipped", runs=50)
    groups = {g["signals"]: g for g in a["tables"]["skipped_groups"]}
    assert groups["Taken"]["trades"] == len(case.closed) and groups["Left behind"]["trades"] == a["detail"]["skipped"]["left"] > 0
    assert len(a["tables"]["random_picks"]) == 50 and 0 <= a["detail"]["skipped"]["beats"] <= 1


def test_profit_by_name_adds_up_to_the_account(run, case):  # K-67
    a = ask(run, "between", when="all")
    d, eq = a["detail"]["between"], case.base.equity
    assert d["profit"] + d["rest"] == pytest.approx(eq[-1] - eq[0]) and abs(d["rest"]) < 0.002 * abs(eq[-1] - eq[0]) + 1
    fall = ask(run, "between", when="fall1")["detail"]["between"]
    assert fall["return"] == pytest.approx(run["meta"]["metrics"]["max_drawdown"])
    with pytest.raises(Refusal, match="Write dates"):
        ask(run, "between", when="dates", start="soon")
    profit, _ = why._daily_profit(case.base.trades, pd.DataFrame(case.panel.close).ffill().to_numpy(), len(case.dates), len(case.panel.symbols), E.R_OPEN)
    assert profit.sum() == pytest.approx(case.base.trades[:, E.T_PNL].sum())


def test_the_book_on_a_day_is_the_trades_open_that_day(run, case):  # K-68
    a = ask(run, "day", date="2017-06-15")
    d = a["detail"]["day"]
    held = [t for t in run["tables"]["trades"] if t["entry_date"] <= d["date"] < t["exit_date"]]
    assert sorted(r["symbol"] for r in a["tables"]["book_day"]) == sorted(t["symbol"] for t in held)
    assert sum(r["value"] for r in a["tables"]["book_day"]) + d["cash"] == pytest.approx(d["equity"], rel=1e-6)
    assert "sma(close, 100)" in a["tables"]["reads_day"][0]
    worst = ask(run, "day")["detail"]["day"]
    assert worst["return"] == pytest.approx(run["meta"]["metrics"]["worst_day"])


def test_other_exits_agree_with_the_what_if_card(run):  # K-70
    a = ask(run, "exit_map", stop=0.08, target=0.16, steps=4)
    rows = {(round(r["stop"], 4), round(r["target"], 4)): r for r in a["tables"]["exit_map"]}
    for stop, target in ((0.02, None), (None, 0.08), (0.04, 0.12)):
        same = analyse.what_if(run, stop=stop, target=target)["changed"]
        assert rows[stop or 0, target or 0]["pnl"] == pytest.approx(same["pnl"], rel=1e-9)
        assert rows[stop or 0, target or 0]["win_rate"] == pytest.approx(same["win_rate"])


def test_inside_a_trade_and_its_timing(run, case):  # K-69, K-71
    a = ask(run, "inside", days=30)
    path = a["charts"]["trade_path"]
    assert path[0]["all"] == 0 and len(path) == 31 and path[-1]["winners"] > path[-1]["losers"]
    t = ask(run, "timing")["tables"]["timing"]
    assert all(-1e-9 <= r["entry_part"] <= 1 + 1e-9 and -1e-9 <= r["exit_part"] <= 1 + 1e-9 for r in t)
    assert all((r["kept_part"] > 0) == (r["exit_part"] + r["entry_part"] > 1) for r in t)


def test_more_money_pays_more_slippage(run):  # K-72, K-73, K-74
    rows = ask(run, "sizes", low=1e4, high=1e10, steps=7, cap=0)["tables"]["account_sizes"]
    slips = [r["slippage"] for r in rows]
    assert slips == sorted(slips) and slips[-1] > 10 * slips[0] and rows[-1]["cagr"] < rows[0]["cagr"]
    o = ask(run, "orders", bar=0.01)
    share = [r["share_of_day"] for r in o["tables"]["order_sizes"]]
    assert o["detail"]["orders"]["over"] == pytest.approx(np.mean([s > 0.01 for s in share])) and share == sorted(share, reverse=True)


def test_the_run_itself_is_one_of_the_fills_and_one_of_the_sizes(run):  # K-77, K-81
    m = run["meta"]["metrics"]
    for key, table in (("fills", "fill_prices"), ("sizing", "sizing")):
        own = [r for r in ask(run, key)["tables"][table] if r["used"]]
        assert len(own) == 1 and own[0]["sharpe"] == pytest.approx(m["sharpe"], abs=0.01) and own[0]["max_drawdown"] == pytest.approx(m["max_drawdown"])


def test_unclear_days_are_counted_by_hand(case):  # K-77
    t = case.closed[np.isfinite(case.closed[:, E.T_STOP]) & np.isfinite(case.closed[:, E.T_TGT])]
    p, n = case.panel, 0
    for x in t:
        k, s = int(x[E.T_EXIT_BAR]), int(x[E.T_SYM])
        n += p.low[k, s] <= x[E.T_STOP] < p.open[k, s] < x[E.T_TGT] <= p.high[k, s]
    assert money.unclear(case) == n


def test_leverage_interest_and_slumps_by_hand():  # K-80
    r, gross = np.array([0.01, -0.02, 0.03]), np.array([1.0, 1.0, 0.5])
    assert money.levered(r, gross, np.ones(3), 0.05, 10) == pytest.approx(r)
    twice = money.levered(r, gross, np.full(3, 2.0), 0.0504, 10)
    assert twice == pytest.approx([0.02 - 0.0002 - 0.001, -0.04 - 0.0002, 0.06])
    assert money.levered(np.array([-0.6]), np.ones(1), np.array([2.0]), 0, 0)[0] == -1


def test_money_in_and_out(run, case):  # K-78 (K-58)
    none = ask(run, "cashflow", amount=0, start=100_000)["detail"]["cashflow"]
    years = (case.dates[-1] - case.dates[0]).days / 365.25
    assert none["end"] == pytest.approx(case.base.equity[-1] / case.base.equity[0] * 100_000) and none["return"] == pytest.approx((none["end"] / 1e5) ** (1 / years) - 1, abs=1e-6)
    out = ask(run, "cashflow", amount=-20_000, start=100_000)["detail"]["cashflow"]
    assert out["empty"] and out["end"] == 0 and out["out"] == pytest.approx(out["in"] + 20_000 * round((out["out"] - out["in"]) / 20_000), rel=0.2)
    own = ask(run, "cashflow", amount=0, start=100_000, own="2015-03-01 5000, 2018-06-01 -2,000")["detail"]["cashflow"]
    assert own["in"] == 105_000 and own["out"] == 2_000 and [m["money"] for m in own["marks"]] == [5000, -2000] and own["marks"][0]["date"] == "2015-03-02"
    with pytest.raises(Refusal, match="not a date"):
        ask(run, "cashflow", own="soon 5000")
    for w in money.withdrawals(case, {"prices": 0.03, "fail": 0.05}):
        assert 0 <= w["lasting"] < w["safe"] < w["middle"]


def test_a_flat_account_pays_out_exactly_its_share():
    class Flat:
        base = type("B", (), {"equity": np.full(2520, 100.0)})
        dates, cap = pd.bdate_range("2010-01-04", periods=2520), 100.0
        rng = staticmethod(np.random.default_rng)

    rows = money.withdrawals(Flat, {"prices": 0.0, "fail": 0.05})
    assert [r["safe"] for r in rows] == pytest.approx([1 / r["years"] for r in rows]) and all(r["lasting"] == 0 for r in rows)


def test_tax_by_hand(case):  # K-79 (K-59)
    a = money.after_tax(case, {"where": "own", "short": 0.0, "long": 0.0, "days": 365, "fee": 0.0, "share": 0.0}, None)
    assert a.detail["tax"]["now"]["cagr"] == pytest.approx(a.detail["tax"]["was"]["cagr"]) and a.detail["tax"]["tax"] == 0
    taxed = money.after_tax(case, {"where": "own", "short": 0.3, "long": 0.1, "days": 365, "fee": 0.0, "share": 0.0}, None)
    first = next(r for r in taxed.tables["tax_years"] if r["short_gains"] or r["long_gains"])
    assert first["tax"] == pytest.approx(0.3 * first["short_gains"] + 0.1 * first["long_gains"])
    fee = money.after_tax(case, {"where": "none", "short": 0, "long": 0, "days": 365, "fee": 0.02, "share": 0.0}, None)
    assert fee.detail["tax"]["was"]["cagr"] - fee.detail["tax"]["now"]["cagr"] == pytest.approx(0.02 * (1 + fee.detail["tax"]["was"]["cagr"]), rel=0.05)


def test_the_first_rebalance_day_is_the_run_and_daily_entries_are_refused(run, case):  # K-83
    a = ask(run, "rebalance", days=10)
    assert a["detail"]["rebalance"]["tested"] == pytest.approx((case.base.equity[-1] / case.cap) ** (252 / len(case.dates)) - 1) and len(a["tables"]["rebalance_days"]) == 10
    daily = feature_01.run({"spec": SPEC.model_copy(update={"frequency": "daily"}).model_dump(), "symbols": NAMES[:4], "start": "2015-01-01"})
    with pytest.raises(Refusal, match="any day"):
        ask(daily, "rebalance")


def test_conditions_calendar_and_periods(run, case):  # K-86, K-87, K-88
    a = ask(run, "when", formula="close > sma(close, 200)")
    rows = {r["when"]: r for r in a["tables"]["when_true"]}
    assert rows["True"]["share_of_days"] + rows["False"]["share_of_days"] == pytest.approx(1) and rows["True"]["share_of_profit"] + rows["False"]["share_of_profit"] == pytest.approx(1)
    assert len(ask(run, "when", formula="std(returns, 20)", groups=4)["tables"]["when_true"]) == 4
    week = ask(run, "calendar", by="weekday")["tables"]["calendar_days"]
    assert sum(r["days"] for r in week) == len(case.daily) and np.prod([1 + r["total"] for r in week]) == pytest.approx(case.base.equity[-1] / case.base.equity[0])
    for by in ("month", "day", "turn", "holiday", "options"):
        assert ask(run, "calendar", by=by)["tables"]["calendar_days"]
    p = ask(run, "periods", mine="My spring 2016-03-01 2016-05-31", all=False)["tables"]["stretches"]
    own = next(r for r in p if r["mine"])
    i, j = case.dates.searchsorted(pd.Timestamp("2016-03-01")), case.dates.searchsorted(pd.Timestamp("2016-05-31"))
    assert own["period"] == "My spring" and own["strategy"] == pytest.approx(case.base.equity[j] / case.base.equity[i] - 1)
    with pytest.raises(Refusal, match="Cannot read"):
        ask(run, "periods", mine="2016")


def test_a_statistic_lies_inside_its_own_range(run):  # K-82
    m = run["meta"]["metrics"]
    rows = ask(run, "ranges", runs=1000)["tables"]["stat_ranges"]
    inside = [r["low"] <= m[r["metric"]] <= r["high"] for r in rows if m.get(r["metric"]) is not None and r["metric"] != "max_drawdown"]
    assert len(rows) >= 20 and np.mean(inside) > 0.9
    r = np.random.default_rng(1).normal(0.0005, 0.01, 500)
    same = when._redrawn(r, r, np.arange(500)[None])[0]
    grown = np.cumprod(1 + r)
    assert same[0] == pytest.approx(grown[-1] - 1) and same[3] == pytest.approx(r.mean() / r.std(ddof=1) * np.sqrt(252)) and same[11] == pytest.approx(1) and same[5] == pytest.approx((grown / np.maximum.accumulate(np.r_[1, grown])[1:] - 1).min())


def test_years_months_and_the_new_statistics(run, case):  # K-85, K-89, K-90
    years, m = run["tables"]["years"], run["meta"]["metrics"]
    assert np.prod([1 + y["return"] for y in years]) == pytest.approx(case.base.equity[-1] / case.cap) and sum(y["trades"] for y in years) == m["trades"] and sum(y["costs"] for y in years) == pytest.approx(m["fees_total"], rel=1e-6)
    assert len(run["tables"]["months"]) > 80
    eq = case.base.equity
    dd = eq / np.maximum.accumulate(eq) - 1
    assert m["pain_index"] == pytest.approx(-dd.mean()) and m["time_in_market"] == pytest.approx((case.base.gross_exposure > 1e-9).mean()) and m["best_12m"] == pytest.approx((eq[252:] / eq[:-252] - 1).max())
    assert 0 < m["straightness"] <= 1 and m["years_needed"] > 0 and m["outlier_trades"] >= 0


def test_the_side_of_an_or_that_fired():  # K-66
    r = feature_01.run({"spec": Strategy(name="Two ways in", entry_long="(rsi(close, 3) < 15) | (close > highest(delay(close, 1), 100))", exit_long="rsi(close, 3) > 70").model_dump(), "symbols": NAMES[:5], "start": "2015-01-01"})
    said = {t["rule"] for t in r["tables"]["trades"]}
    assert said >= {"rsi(close, 3) < 15", "close > highest(delay(close, 1), 100)"} and "" not in said


# --- records from files --------------------------------------------------------------------------------------------


def _files(run):
    t = pd.DataFrame(run["tables"]["trades"])
    own = t[["symbol", "side", "entry_date", "exit_date", "entry", "exit", "shares", "pnl", "costs"]].to_csv(index=False)
    one = t[t["symbol"] == t["symbol"].iloc[0]].reset_index(drop=True)
    legs = [{"Trade #": i + 1, "Type": f"{leg} long", "Date/Time": f"{r[f'{leg.lower()}_date']} 16:00", "Price USD": f"{r[leg.lower()]:,.4f}", "Position size (qty)": r["shares"], "Net P&L USD": f"{r['pnl']:,.2f}"} for i, r in one.iterrows() for leg in ("Exit", "Entry")]
    line = pd.DataFrame(run["charts"]["equity_curve"])[["date", "strategy"]]
    pct = line.assign(Return=(line["strategy"].pct_change().fillna(0) * 100).map("{:.8f}%".format))[["date", "Return"]]
    return own, pd.DataFrame(legs).to_csv(index=False), line.rename(columns={"strategy": "Equity"}).to_csv(index=False, sep=";"), pct.to_csv(index=False), one


def test_a_record_reads_back_as_the_run_it_came_from(run, case):  # K-94
    own, tradingview, value, returns, one = _files(run)
    m = run["meta"]["metrics"]
    back = bring.run({"imported": {"text": own, "name": "Mine"}})
    assert back["meta"]["imported"] == {"kind": "trades", "trades": len(run["tables"]["trades"]), "names": len({t["symbol"] for t in run["tables"]["trades"]}), "marked": len({t["symbol"] for t in run["tables"]["trades"]}), "sized": 0}
    assert back["meta"]["metrics"]["max_drawdown"] == pytest.approx(m["max_drawdown"], abs=0.003) and back["meta"]["total_return"] == pytest.approx(run["meta"]["total_return"], rel=0.002)
    for text in (value, returns):
        line = bring.run({"imported": {"text": text}})
        assert line["meta"]["metrics"]["sharpe"] == pytest.approx(m["sharpe"], abs=1e-3) and line["meta"]["metrics"]["max_drawdown"] == pytest.approx(m["max_drawdown"], abs=1e-6) and not line["tables"]["trades"]
    kind, rows = bring.read(tradingview, one["symbol"].iloc[0])
    assert kind == "trades" and rows["pnl"].tolist() == pytest.approx(one["pnl"].tolist(), abs=0.01) and (rows["symbol"] == one["symbol"].iloc[0]).all()


def test_names_without_prices_earn_only_when_they_end():
    text = "ticker,entry date,exit date,entry price,exit price,qty\nZZZZ,2020-01-06,2020-01-10,10,12,100\nZZZZ,2020-01-08,2020-01-15,20,15,10\n"
    r = bring.run({"imported": {"text": text}, "capital": 10_000})
    line = {p["date"]: p["strategy"] for p in r["charts"]["equity_curve"]}
    assert line["2020-01-09"] == 10_000 and line["2020-01-10"] == 10_200 and line["2020-01-15"] == 10_150 and r["tables"]["warnings"][0]["level"] == "high"


@pytest.mark.parametrize(("text", "says"), [("a,b\n1,2\n", "No trades and no returns"), ("date,return\n2020-01-01,0.1\n", "Only 1 days"), ("symbol,entry date,exit date,pnl\nA,x,y,z\n", "No trade could be read")])
def test_a_file_that_cannot_be_read_says_why(text, says):
    with pytest.raises(Refusal, match=says):
        bring.read(text)


def test_a_record_can_be_asked_everything_but_to_trade_again(run):
    payload = {"imported": {"text": _files(run)[0], "name": "Mine"}}
    r = bring.run(payload)
    r["meta"]["run"] = {"payload": payload}
    for key in asks.ASKS:
        if key in asks.TRADES:
            with pytest.raises(Refusal, match="no rule"):
                ask(r, key)
        elif key == "sides":
            with pytest.raises(Refusal, match="one side"):
                ask(r, key)
        else:
            assert ask(r, key)["took"] >= 0


# --- two runs, notes and the workbook -------------------------------------------------------------------------------


def test_two_runs_compared_trade_by_trade(run):  # K-91
    other = feature_01.run({"spec": SPEC.model_copy(update={"exits": Exits(stop=0.05, target=0.3)}).model_dump(), "symbols": NAMES, "start": "2012-01-01"})
    c = against.compare(run, other)
    assert [s for s in c["settings"] if s["setting"] == "Exit stop"] == [{"setting": "Exit stop", "this": "0.1", "other": "0.05"}]
    mine, theirs = (sum(t["pnl"] for t in x["tables"]["trades"] if t["exit_reason"] != "open at end") for x in (run, other))
    assert sum(g["gap"] for g in c["groups"]) == pytest.approx(mine - theirs) and sum(g["pnl"] for g in c["groups"]) == pytest.approx(mine)
    same = against.compare(run, run)
    assert same["settings"] == [] and [g["in"] for g in same["groups"]] == ["Both"] and same["better"] == 0.5 and same["together"] == pytest.approx(1)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "studio.db")
    monkeypatch.setattr(studio_v3, "RESULTS_DIR", tmp_path)
    app = FastAPI()
    app.include_router(studio_v3.router, prefix="/api")
    app.include_router(studio_asks.router, prefix="/api")
    return TestClient(app)


def test_the_routes_end_to_end(client, run):  # K-92, K-93, K-94
    at = "/api/studio-v3"
    made = client.post(f"{at}/backtest/import", json={"text": _files(run)[0], "name": "From a file"}).json()
    for _ in range(200):
        s = client.get(f"{at}/jobs/{made['job_id']}").json()
        if s["status"] not in ("queued", "running"):
            break
        time.sleep(0.05)
    assert s["status"] == "completed" and s["result"]["meta"]["strategy"]["name"] == "From a file"
    job = made["job_id"]
    assert client.post(f"{at}/jobs/{job}/ask/calendar", json={"options": {"by": "month"}}).json()["options"] == {"by": "month"}
    assert client.post(f"{at}/jobs/{job}/ask/nothing", json={}).status_code == 404 and "no rule" in client.post(f"{at}/jobs/{job}/ask/rules", json={}).json()["detail"]
    assert client.post(f"{at}/jobs/{job}/ask/calendar", json={"options": {"by": "moon"}}).status_code == 422
    assert client.put(f"{at}/jobs/{job}/note", json={"name": "Best", "star": True}).json() == {"name": "Best", "star": True}
    assert client.put(f"{at}/jobs/{job}/note", json={"name": ""}).json() == {"star": True}
    assert client.get(f"{at}/jobs/{job}/note").json() == {"star": True} and client.get(f"{at}/jobs/none/note").json() == {}
    assert client.put(f"{at}/build/prefs/report", json={"firm": "Mine"}).status_code == 200 and client.get(f"{at}/build/prefs/report").json()["value"] == {"firm": "Mine"}
    listed = client.get(f"{at}/strategies/imported/runs").json()["runs"]
    assert [r["job_id"] for r in listed] == [job] and listed[0]["star"]
    book = client.get(f"{at}/jobs/{job}/workbook.xlsx")
    assert book.status_code == 200 and book.content[:2] == b"PK" and len(io.BytesIO(book.content).getvalue()) > 20_000
    assert client.get(f"{at}/jobs/{job}/against/{job}").json()["better"] == 0.5
    assert client.post(f"{at}/backtest/import", json={"text": "x"}).status_code == 422
    assert set(client.get(f"{at}/asks").json()["settings"]) == set(asks.ASKS)


def test_costs_that_read_the_order_keep_old_runs_their_hash():  # K-72, K-75, K-76
    assert Settings().hash() == Settings(costs=Costs()).hash() != Settings(costs=Costs(impact=1)).hash()
    assert Settings(cash_bps=100).hash() != Settings().hash() and not Costs(commission_bps=0, slippage_bps=0, spread=0.5).off()
