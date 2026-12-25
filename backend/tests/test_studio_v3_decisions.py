"""Backtest's third pass (K-98 to K-127): decisions, copies, forks, choices, doubtful prices, changes between runs, a broker's fills and files for other tools."""

import copy
import io
import json
import time
import zipfile

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import studio_asks, studio_v3
from app.services.studio_v3.core import (
    analyse,
    asks,
    backtest,
    desk,
    engine,
    store,
    tryout,
)
from app.services.studio_v3.core import compile as C
from app.services.studio_v3.core.asks import draws, skill
from app.services.studio_v3.core.backtest import Refusal
from app.services.studio_v3.core.spec import Exits, Settings, Sizing, Strategy
from app.services.studio_v3.core.suite import Case
from app.services.studio_v3.features import feature_01

NAMES = ["SPY", "AAPL", "MSFT", "XOM", "JPM", "KO", "PG", "WMT", "CVX", "MRK"]
P = lambda v: {"value": v, "min": 10, "max": 300, "step": 10}
SPEC = Strategy(name="Swing", entry_long="(close > sma(close, slow)) & (rsi(close, 3) < 25)", exit_long="rsi(close, 3) > 65", params={"slow": P(100)}, exits=Exits(stop=0.08, target=0.12), sizing=Sizing(mode="equal", max_positions=3))
BOTH = Strategy(name="Both", entry_long="rsi(close, 3) < 15", exit_long="rsi(close, 3) > 60", entry_short="rsi(close, 3) > 90", exit_short="rsi(close, 3) < 40", sizing=Sizing(mode="equal", max_positions=4))
E = engine


def made(spec, **more):
    r = feature_01.run({"spec": spec.model_dump(), "symbols": NAMES, "start": "2013-01-01", **more})
    r.pop("_trial", None)
    return r


@pytest.fixture(scope="module")
def run():
    return made(SPEC)


@pytest.fixture(scope="module")
def case(run):
    m = run["meta"]
    return tryout.tested(Strategy(**m["spec"]), Settings(**m["settings"]), None)


@pytest.fixture(scope="module")
def two_sided():
    return made(BOTH)


def ask(run, key, **given):
    return asks.ask(run, key, given)


def test_the_decisions_add_up_to_the_profit(run, case):  # K-98
    rows = ask(run, "decisions")["tables"]["decision_skill"]
    assert sum(r["added"] for r in rows) == pytest.approx(case.closed[:, E.T_PNL].sum())
    parts = skill.split_trades(case)
    whole = sum(parts[k] for k in ("market", "name", "entry", "exit", "size"))
    assert whole == pytest.approx(parts["gross"]) and all(0.001 <= r["p"] <= 1 for r in rows if r["own"])


@pytest.mark.parametrize("fill", ["next_open", "next_close", "same_close"])
def test_buying_more_and_selling_a_part_are_told_apart_from_size(fill):  # K-98
    grown = SPEC.model_copy(update={"scale_in": "rsi(close, 3) < 25", "max_entries": 3, "exits": Exits(stop=0.08, target=0.12, scale_at=0.04, scale_frac=0.5)})
    c = tryout.tested(grown, Settings(symbols=NAMES, start="2013-01-01", fill=fill), None)
    assert len(c.base.adds) > 20
    first, more, part, went_on = skill._builds(c)
    k = more[:, 0].astype(int)
    shares = first[:, E.T_SHARES] + np.bincount(k, more[:, 2], len(first))
    money = first[:, E.T_SHARES] * first[:, E.T_ENTRY_PX] + np.bincount(k, more[:, 2] * more[:, 3], len(first))
    assert shares == pytest.approx(c.closed[:, E.T_SHARES]) and money / shares == pytest.approx(c.closed[:, E.T_ENTRY_PX])
    rows = {r["decision"]: r for r in skill.decisions(c, {}, None).tables["decision_skill"]}
    assert sum(r["added"] for r in rows.values()) == pytest.approx(c.closed[:, E.T_PNL].sum())
    assert rows["Buying more"]["made"] == len(more) and rows["Selling a part"]["made"] == went_on.sum() > 0
    assert part.sum() == pytest.approx(len({(x[E.T_SYM], x[E.T_ENTRY_BAR]) for x in c.closed}))


def test_random_entries_show_no_skill():  # K-98, K-99, K-101: the cards must not see talent where there is none
    base = tryout.tested(Strategy(entry_long="close > 0", exits=Exits(time_stop=15), sizing=Sizing(mode="equal", max_positions=4)), Settings(symbols=NAMES, start="2010-01-01"), None)
    false = 0
    for s in range(30):
        entries = (np.random.default_rng([4, s]).random(base.sig.entries.shape) < 0.01).astype(np.int8)
        sig = C.Signals(entries, base.sig.exits, None, None, None)
        c = Case(base.spec, base.settings, base.prep, base=backtest.simulate(base.spec, base.prep, base.settings, sig=sig))
        false += sum(r["p"] < 0.05 for r in skill.decisions(c, {}, None).tables["decision_skill"] if r["own"])
        false += skill.after_exit(c, {"days": 20, "against": "market"}, None).tables["after_exit"][0]["p"] < 0.05
    assert false <= 0.13 * 30 * 5  # five questions a run; 5% each is expected, about 6% was measured on 300 runs


def test_after_the_exit_reads_the_price_that_followed(run, case):  # K-99
    a = ask(run, "after_exit", days=20, against="plain")
    t = case.closed
    t = t[t[:, E.T_EXIT_BAR] + 5 < len(case.dates)]
    close = pd.DataFrame(case.panel.close).ffill().to_numpy()
    hand = close[t[:, E.T_EXIT_BAR].astype(int) + 5, t[:, E.T_SYM].astype(int)] / t[:, E.T_EXIT_PX] - 1
    assert a["tables"]["after_exit"][0]["after_5"] == pytest.approx(hand.mean()) and {r["exit"] for r in a["tables"]["after_exit"]} >= {"Every exit", "Signal"}


def test_life_bets_and_two_values(run, case):  # K-100, K-101, K-104
    a = ask(run, "life")
    assert a["charts"]["trade_life"][0]["ahead"] == 0 and len(a["charts"]["trade_life"]) == 21
    assert a["detail"]["life"]["was"] <= case.closed[:, E.T_PNL].sum() * 1.5 and all(r["best_day"] >= 1 for r in a["tables"]["life_years"])
    b = ask(run, "bets", groups=4)
    assert sum(r["trades"] for r in b["tables"]["bet_sizes"]) == len(case.closed) and b["detail"]["bets"]["real"] == pytest.approx(case.closed[:, E.T_PNL].sum())
    assert b["detail"]["bets"]["added"] == pytest.approx(b["detail"]["bets"]["real"] - b["detail"]["bets"]["even"])
    m = ask(run, "two_values", groups=2)["tables"]["two_values"]
    assert sum(r["trades"] for r in m) == len(case.closed) and sum(r["pnl"] for r in m) == pytest.approx(case.closed[:, E.T_PNL].sum())
    with pytest.raises(Refusal, match="groups need"):
        few = copy.copy(case)
        few.closed = case.closed[:20]
        skill.two_values(few, {"across": "rsi(close, 14)", "down": "std(returns, 20)", "groups": 3}, None)


def test_capture_ends_at_the_average_trade(run, case):  # K-102
    rows = ask(run, "capture", against="plain")["tables"]["capture"]
    assert rows[-1]["average"] == pytest.approx(case.closed[:, E.T_RET].mean()) and rows[2]["average"] >= rows[3]["average"]
    assert rows[0]["average"] + sum(r["change"] for r in rows[1:]) == pytest.approx(rows[-1]["average"]) and rows[0]["count"] > rows[1]["count"]


def test_sides_dealt_at_random(two_sided, run):  # K-103
    a = ask(two_sided, "sides")
    d = a["detail"]["sides"]
    assert d["real"] == pytest.approx(sum(t["pnl"] for t in two_sided["tables"]["trades"] if t["exit_reason"] != "open at end")) and d["adds"] == pytest.approx(d["real"] - d["middle"]) and 0 < d["p"] <= 1
    with pytest.raises(Refusal, match="one side"):
        ask(run, "sides")


def test_a_condition_on_its_own(run):  # K-113
    own = ask(run, "claim")
    assert own["detail"]["claim"]["own"] and "_try" not in own["detail"]
    new = ask(run, "claim", formula="rsi(close, 2) < 5", days=10)
    path = {r["day"]: r for r in new["charts"]["claim_path"]}
    assert new["detail"]["_try"]["rule"].startswith("rsi(close, 2) < 5") and path[10]["low"] <= path[10]["ahead"] <= path[10]["high"] and path[10]["ahead"] == pytest.approx(new["detail"]["claim"]["ahead"])
    short = ask(run, "claim", formula="rsi(close, 2) < 5", days=10, side="short")
    assert short["detail"]["claim"]["ahead"] == pytest.approx(-new["detail"]["claim"]["ahead"])
    with pytest.raises(Refusal, match="held on"):
        ask(run, "claim", formula="close < 0")


def test_copies_with_nothing_changed_are_the_run(run):  # K-105
    still = ask(run, "copies", runs=50, ties=False, fills=0, late=0, costs=1)
    assert {round(r["cagr"], 12) for r in still["tables"]["copies"]} == {round(still["tables"]["copy_ranges"][0]["value"], 12)} and still["detail"]["copies"]["lucky"] == 0.5
    a = ask(run, "copies", runs=100)
    r = {x["metric"]: x for x in a["tables"]["copy_ranges"]}
    assert r["cagr"]["low"] < r["cagr"]["middle"] < r["cagr"]["high"] and a["charts"]["copy_band"][-1]["low"] < a["charts"]["copy_band"][-1]["high"]


def test_a_fork_drops_one_trade_and_says_what_followed(run):  # K-106
    trade = max(run["tables"]["trades"], key=lambda t: abs(t["pnl"]))
    f = ask(run, "fork", symbol=trade["symbol"], date=trade["entry_date"])
    d = f["detail"]["fork"]
    assert (d["symbol"], d["entry_date"]) == (trade["symbol"], trade["entry_date"]) and d["pnl"] == pytest.approx(trade["pnl"])
    assert d["parts"] >= trade["entry_date"] and all(x["tested"] == x["without"] for x in f["charts"]["fork_line"] if x["date"] < trade["entry_date"])
    assert ask(run, "fork")["detail"]["fork"]["symbol"] == trade["symbol"]
    with pytest.raises(Refusal, match="never traded"):
        ask(run, "fork", symbol="ZZZ")


def test_a_day_s_choices(run, case):  # K-107
    busy = ask(run, "choices")
    rows, d = busy["tables"]["day_choices"], busy["detail"]["choices"]
    bought = {t["symbol"] for t in run["tables"]["trades"] if t["signal_date"] == d["date"]}
    assert {r["symbol"] for r in rows if r["outcome"] == "Bought"} == bought and any(r["outcome"].startswith("No room") for r in rows) and d["signals"] > d["bought"]
    quiet = int(np.flatnonzero((case.sig.entries != 0).sum(1) == 0)[50])
    why = ask(run, "choices", date=str(case.dates[quiet].date()), symbol="KO")["detail"]["choices"]
    assert why["symbol"] == "KO" and why["why"] in ("The rule did not fire", "Held already") and (why["fails"] or why["why"] == "Held already")


def test_profit_on_a_bad_price_is_found(case):  # K-114
    t = case.closed[np.argmax(case.closed[:, E.T_PNL])]
    c = copy.copy(case)
    c.made = {}
    c.panel = copy.deepcopy(case.panel)
    c.panel.high[int(t[E.T_EXIT_BAR]), int(t[E.T_SYM])] *= 2
    a = draws.doubtful(c, {"jump": 0.25, "stuck": 5}, None)
    assert any(r["pnl"] == pytest.approx(t[E.T_PNL]) and "spike" in r["reason"] for r in a.tables["doubtful_trades"]) and a.detail["doubtful"]["now"]["cagr"] != a.detail["doubtful"]["was"]["cagr"]


def test_fixed_prices_are_warned_about():  # K-115
    warned = lambda **k: [w[1] for w in analyse.fixed_prices(Strategy(**{"entry_long": "close > sma(close, 50)", **k}))]
    assert not warned() and not warned(entry_long="close / sma(close, 50) > 1.1") and not warned(entry_long="rsi(close, 14) < 30") and not warned(entry_long="close * volume > 1000000")
    assert "close > 5" in warned(entry_long="(close > 5) & (rsi(close, 2) < 10)")[0] and warned(entry_long="sma(close, 20) < floor", params={"floor": P(20)})


def test_before_and_after(run, case):  # K-119
    a = ask(run, "before_after", date="2018-01-02")
    rows = {r["metric"]: r for r in a["tables"]["before_after"]}
    eq, k = case.base.equity, int(case.dates.searchsorted(pd.Timestamp("2018-01-02")))
    assert rows["cagr"]["after"] == pytest.approx((eq[-1] / eq[k]) ** (252 / (len(eq) - k)) - 1) and rows["trades"]["before"] + rows["trades"]["after"] == len(case.closed) and 0 < rows["sharpe"]["p"] <= 1
    with pytest.raises(Refusal, match="40 days"):
        ask(run, "before_after", date=str(case.dates[5].date()))


def test_limits_and_room(run, case, monkeypatch):  # K-120, K-121
    a = ask(run, "limits", gross=0.5, name=0.2, fall=0.05, day=0.02)
    use = {r["limit"]: r for r in a["tables"]["limit_use"]}
    assert use["Fall from the high"]["highest"] == pytest.approx(-run["meta"]["metrics"]["max_drawdown"]) and use["Invested"]["days_over"] == int((case.base.gross_exposure > 0.5 * 1.001).sum())
    assert sum(b["days"] for b in a["tables"]["limit_breaches"] if b["limit"] == "Invested") == use["Invested"]["days_over"]
    monkeypatch.setattr("app.services.factors_v2.core.data_loader.load_sector_maps", lambda: {"sector": dict.fromkeys(case.panel.symbols, "All")})
    use = {r["limit"]: r for r in ask(run, "limits")["tables"]["limit_use"]}
    assert use["One sector"]["highest"] == pytest.approx(use["Invested"]["highest"], rel=0.02) and use["One sector"]["highest"] >= use["One name"]["highest"]
    rows = ask(run, "room")["tables"]["room_years"]
    double = ask(run, "room", share=0.02)["tables"]["room_years"]
    assert [2 * r["room"] for r in rows] == pytest.approx([r["room"] for r in double])


def test_shorts_cost_more_where_names_are_thin(two_sided, run):  # K-122
    free = ask(two_sided, "short_costs", easy=two_sided["meta"]["settings"]["costs"]["borrow_bps"] / 1e4, extra=0, bar=False)["detail"]["shorts"]
    assert free["now"]["cagr"] == pytest.approx(free["was"]["cagr"])
    dear = ask(two_sided, "short_costs", easy=0.1, extra=0.5, bar=False, thin=500)["detail"]["shorts"]
    assert dear["fees"] > 0 and dear["now"]["cagr"] < dear["was"]["cagr"]
    with pytest.raises(Refusal, match="never short"):
        ask(run, "short_costs")


def test_a_region_of_settings_is_the_mean_of_its_accounts(run):  # K-112
    a = ask(run, "blend", each=3)
    assert a["detail"]["blend"]["settings"] == 3 and {r["setting"] for r in a["tables"]["blend_settings"]} == {"slow 80", "slow 100", "slow 120"}
    last = a["charts"]["blend_line"][-1]
    assert last["low"] <= last["blend"] <= last["high"]
    mean = sum(r["cagr"] for r in a["tables"]["blend_settings"]) / 3
    assert 0 <= a["detail"]["blend"]["crossed"] < 0.5 and a["detail"]["blend"]["saved"] >= 0 and a["detail"]["blend"]["now"]["cagr"] == pytest.approx(mean, abs=0.02)


def test_what_one_setting_buys_and_another_sells_costs_nothing(case):  # K-112
    orders = draws._planned_orders(case.base)
    spare, part = draws._crossed(np.array([[1, 0, 100.0], [1, 0, -60.0], [1, 1, 50.0], [2, 0, -60.0]]), 4)
    assert spare.tolist() == [0, 120, 0, 0] and part == pytest.approx(120 / 270)  # 60 bought and 60 sold never leave the account
    planned = np.isin(case.base.trades[:, E.T_REASON], (E.R_SIGNAL, E.R_TIME))
    assert len(orders) == len(case.base.trades) + planned.sum() and (orders[:len(case.base.trades), 2] > 0).all() and (orders[len(case.base.trades):, 2] < 0).all()


# --- across runs ------------------------------------------------------------------------------------------------------


def test_the_bar_rises_with_every_try(tmp_path, monkeypatch):  # K-109
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "s.db")
    sid = store.create(SPEC)["id"]
    first = desk.next_try(sid, 10)["needs"]
    assert first == pytest.approx(desk.bar(1, 0.1, 10)) and 0.4 < first < 0.7
    rng = np.random.default_rng(1)
    for i in range(30):
        store.record_trial(sid, f"r{i}", "human", "backtest", float(rng.normal(0, 0.4)), rng.normal(size=60))
    later = desk.next_try(sid, 10)
    assert later["tries"] == 30 and later["needs"] > first + 0.3 and desk.bar(20, 0.1, 5) > desk.bar(20, 0.1, 20)


def test_a_change_gets_a_verdict(run):  # K-108
    assert desk.verdict(run, run)["verdict"] == "Same run"
    tiny = made(SPEC.model_copy(update={"params": {"slow": P(110)}}))
    v = desk.verdict(tiny, run)
    assert v["verdict"] == "Inside the noise" and any("slow" in x for x in v["changed"])
    dear = made(SPEC, commission_bps=60, slippage_bps=60)
    assert desk.verdict(dear, run)["verdict"] == "Worse" and desk.verdict(run, dear)["verdict"] == "Holds"


def test_rules_are_remembered_by_idea(run, tmp_path):  # K-110
    bare = made(SPEC.model_copy(update={"exits": Exits(target=0.12)}))
    other = made(SPEC.model_copy(update={"exits": Exits(stop=0.1, target=0.12)}))
    files = []
    for i, r in enumerate((run, bare, other)):
        files.append(tmp_path / f"{i}.json")
        files[-1].write_text(json.dumps(backtest._clean(r), default=str))
    rows = desk.memory(files)["rows"]
    stop = next(r for r in rows if r["idea"].startswith("stop at"))
    assert stop["times"] == 2 and stop["adds"] == pytest.approx(np.mean([r["meta"]["metrics"]["sharpe"] - bare["meta"]["metrics"]["sharpe"] for r in (run, other)])) and len(rows) == 1


def test_a_broker_s_fills_explain_the_whole_gap(run):  # K-118
    t = [x for x in run["tables"]["trades"] if x["exit_reason"] != "open at end"][:12]
    lines = ["Date/Time,Symbol,Buy/Sell,Quantity,T. Price,Commission"]
    for i, x in enumerate(t):
        if i == 3:
            continue  # one missed
        px = x["entry"] * (1.01 if i == 5 else 1)  # one bought dearer, in two pieces
        for part in ((0.4, 0.6) if i == 5 else (1,)):
            lines.append(f"{x['entry_date']},{x['symbol']},BUY,{x['shares'] * part},{px},-1")
        lines.append(f"{x['exit_date']},{x['symbol']},SELL,{x['shares']},{x['exit']},-1")
    lines.append(f"{t[0]['entry_date']},ZZZ,BUY,10,5,0\n{t[2]['exit_date']},ZZZ,SELL,10,6,0")
    r = desk.reality({**run, "tables": {**run["tables"], "trades": t}}, "\n".join(lines))
    steps = {s["step"]: s["money"] for s in r["steps"]}
    assert r["counts"]["Missed"] == 1 and r["counts"]["Not in the test"] == 1 and steps["Trades not in the test"] == pytest.approx(10)
    assert steps["Trades missed"] == pytest.approx(-t[3]["pnl"]) and steps["Buying at another price"] == pytest.approx(-0.01 * t[5]["entry"] * t[5]["shares"])
    assert sum(s["money"] for s in r["steps"][:-1]) == pytest.approx(steps["The account"])


def test_an_update_shows_what_moved(run):  # K-116
    assert desk.moved(run, run)["same"]
    m = desk.moved(run, made(SPEC, start="2014-01-01"))
    assert not m["same"] and m["trades"] and m["now"]["trades"] < m["was"]["trades"]


def test_an_investor_s_questions(run):  # K-126, K-125
    rows = {r["question"]: r["answer"] for r in desk.questions(run)}
    assert len(rows) == 17 and "Simulated" in rows["How were the results made, and is this a real account?"] and "open of the day after" in rows["Are trades filled at the price that gave the signal?"] and rows["Is the longest history used?"] is None


def test_files_for_python_carry_the_same_account(run, case):  # K-127
    z = zipfile.ZipFile(io.BytesIO(desk.python_files(run)))
    ret, book, done = (pd.read_csv(z.open(n)) for n in ("returns.csv", "positions.csv", "transactions.csv"))
    assert np.prod(1 + ret["strategy"]) == pytest.approx(case.base.equity[-1] / case.base.equity[0]) and book.drop(columns="date").sum(axis=1).to_numpy() == pytest.approx(case.base.equity) and len(done) == 2 * len(case.closed) + len(case.base.trades) - len(case.closed)


def test_the_routes(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "s.db")
    monkeypatch.setattr(studio_v3, "RESULTS_DIR", tmp_path)
    app = FastAPI()
    app.include_router(studio_v3.router, prefix="/api")
    app.include_router(studio_asks.router, prefix="/api")
    c, at = TestClient(app), "/api/studio-v3"
    sid = store.create(SPEC)["id"]
    jobs = []
    for slow in (100, 120):
        job = c.post(f"{at}/feature/st01/jobs", json={"payload": {"strategy_id": sid, "symbols": NAMES[:5], "start": "2015-01-01", "params": {"slow": slow}}}).json()["job_id"]
        for _ in range(400):
            if c.get(f"{at}/jobs/{job}").json()["status"] not in ("queued", "running"):
                break
            time.sleep(0.05)
        jobs.append(job)
    a, b = jobs
    assert c.get(f"{at}/jobs/{b}/change").json()["verdict"] is None and c.put(f"{at}/strategies/{sid}/baseline", json={"job_id": a}).json() == {"baseline": a}
    assert c.get(f"{at}/jobs/{b}/change").json()["verdict"] in ("Inside the noise", "Worse", "Holds", "Probably luck") and c.get(f"{at}/strategies/{sid}/runs").json()["baseline"] == a
    tries = c.get(f"{at}/strategies/{sid}/next-try").json()["tries"]
    assert tries == 2 and "_try" not in c.post(f"{at}/jobs/{a}/ask/claim", json={"options": {"formula": "rsi(close, 2) < 10"}}).json()["detail"]
    assert c.get(f"{at}/strategies/{sid}/next-try").json()["tries"] == 3
    c.post(f"{at}/jobs/{a}/ask/claim", json={})
    assert c.get(f"{at}/strategies/{sid}/next-try").json()["tries"] == 3  # its own rule is not a new idea
    assert c.post(f"{at}/jobs/{a}/moved").json()["same"] and c.get(f"{at}/rules/memory").status_code == 200 and c.get(f"{at}/jobs/{a}/python.zip").content[:2] == b"PK"
    q = c.get(f"{at}/jobs/{a}/questions").json()["rows"][8]["question"]
    c.put(f"{at}/jobs/{a}/questions", json={"question": q, "answer": "Yes"})
    assert next(r for r in c.get(f"{at}/jobs/{a}/questions").json()["rows"] if r["question"] == q)["own"] == "Yes"
    assert c.get(f"{at}/jobs/{a}/fills").json() == {"rows": []} and c.put(f"{at}/jobs/{a}/fills", json={"text": "a,b\n1,2"}).status_code == 422
    assert c.get(f"{at}/jobs/{a}/followed").status_code == 422  # nothing has happened since the version was saved
