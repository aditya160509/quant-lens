"""Saved portfolios, import and the pages, on made-up prices."""

from __future__ import annotations

import io
import itertools
import json
import re
import time
import zipfile

import numpy as np
import pandas as pd
import polars as pl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services.portfolio_v2 import pages, service
from app.services.portfolio_v2.core import data_loader, importer, panel, store

NAMES = ("SPY", "AGG", "TLT", "GLD", "IWM", "EFA", "HYG", "IEF", "BIL", "AAA", "BBB", "YOUNG", "BRK-B")
BASE = "/api/labs/portfolio/v2"


@pytest.fixture(scope="module")
def prices(tmp_path_factory):
    """Six years of days. Shares follow the market, bonds lean against it, YOUNG starts two years late, BIL pays 2%."""
    rng = np.random.default_rng(8)
    days = pd.bdate_range("2018-01-02", periods=1560)
    market = rng.standard_t(5, 1560) * 0.008 + 0.0004
    rows = []
    for i, n in enumerate(NAMES):
        beta = {"SPY": 1.0, "AGG": -0.05, "TLT": -0.3, "IEF": -0.15, "GLD": 0.05, "BIL": 0.0}.get(n, 0.9 + 0.05 * i)
        r = np.full(1560, 0.02 / 252) if n == "BIL" else beta * market + rng.normal(0.0001, 0.0001 if n == "SPY" else 0.006, 1560)
        close = 50 * (i + 1) * np.cumprod(1 + r)
        cut = 520 if n == "YOUNG" else 0
        rows.append(pd.DataFrame({"Ticker": n, "Date": days[cut:], "Open": close[cut:], "High": close[cut:], "Low": close[cut:], "Close": close[cut:], "Volume": 1e6}))
    path = tmp_path_factory.mktemp("prices") / "market.parquet"
    pl.from_pandas(pd.concat(rows, ignore_index=True)).write_parquet(path)
    return path


@pytest.fixture
def client(prices, tmp_path, monkeypatch):
    from app.api import portfolio_v2 as api
    from app.services.research_v2.core import data_loader as research
    from app.services.studio.jobs import JobStore
    from app.services.studio_v3.core import store as studio_store

    monkeypatch.setattr(data_loader, "PRICES", (prices,))
    for name in ("FF5_DAILY", "MOM_DAILY", "CATEGORY7_MACRO", "PARQUET_CACHE"):  # a test that needs a downloaded file makes its own
        monkeypatch.setattr(research, name, tmp_path / "none")
    research.load_factor_returns.cache_clear()
    research.load_macro.cache_clear()
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "portfolios.sqlite")
    monkeypatch.setattr(studio_store, "DB_PATH", tmp_path / "studio.sqlite")
    monkeypatch.setattr(api, "JOBS", JobStore(tmp_path / "jobs.json"))
    monkeypatch.setattr(api, "RESULTS", tmp_path / "results")
    app = FastAPI()
    app.include_router(api.router, prefix="/api")
    with TestClient(app) as c:
        yield c
    research.load_factor_returns.cache_clear()
    research.load_macro.cache_clear()


def _make(client, **more):
    doc = {"name": "Mine", "cash": 1000, "benchmark": "SPY", "holdings": [
        {"ref": "AAA", "shares": 10, "cost": 300, "target": 0.3, "group": "Shares"}, {"ref": "BBB", "shares": 8, "target": 0.2, "group": "Shares"},
        {"ref": "YOUNG", "shares": 5, "target": 0.1, "group": "Shares"}, {"ref": "AGG", "shares": 40, "target": 0.4, "group": "Bonds"}]} | more
    r = client.post(f"{BASE}/portfolios", json=doc)
    assert r.status_code == 200, r.text
    return r.json()


def test_save_edit_conflict_trash_and_copy(client):
    p = _make(client)
    assert client.get(f"{BASE}/portfolios").json()["portfolios"][0]["value"] > 0
    doc = client.get(f"{BASE}/portfolios/{p['id']}").json()
    doc["holdings"][0]["shares"] = 12
    saved = client.put(f"{BASE}/portfolios/{p['id']}?seen={p['updated']}", json=doc).json()
    assert saved["holdings"][0]["shares"] == 12
    assert client.put(f"{BASE}/portfolios/{p['id']}?seen={p['updated']}", json=doc).status_code == 409  # someone else saved meanwhile
    twin = client.post(f"{BASE}/portfolios/{p['id']}/copy", json={"name": "Twin"}).json()
    assert twin["holdings"] == saved["holdings"]
    client.delete(f"{BASE}/portfolios/{p['id']}")
    assert [x["name"] for x in client.get(f"{BASE}/portfolios").json()["portfolios"]] == ["Twin"]
    client.post(f"{BASE}/portfolios/{p['id']}/restore")
    assert len(client.get(f"{BASE}/portfolios").json()["portfolios"]) == 2
    assert client.get(f"{BASE}/portfolios/nope").status_code == 404
    bad = client.post(f"{BASE}/portfolios", json={"name": "x", "holdings": [{"ref": "NOPE", "shares": 1}]})
    assert bad.status_code == 422
    assert "NOPE" in bad.json()["detail"]


@pytest.mark.parametrize("page", [p for p in pages.PAGES if p != "overview"])
def test_every_page_answers_every_card(client, page):
    pid = _make(client)["id"]
    job = client.post(f"{BASE}/feature/pf{page}/jobs", json={"payload": {"portfolio_id": pid, **({"window": 252} if page in ("construct", "risk") else {})}}).json()
    for _ in range(200):
        got = client.get(f"{BASE}/jobs/{job['job_id']}").json()
        if got["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert got["status"] == "completed", got["error"]
    result = got["result"]
    needs = {"sources", "untouched", "lots", "names", "together", "capacity", "name_limits", "strategy_orders", "factors", "trade_skill", "sizes", "income", "check", "accounts", "sale", "conduct", "contest"}  # trades, strategies, or a file
    assert set(result["meta"]["refused"]) <= needs, result["meta"]["refused"]
    assert result["meta"]["headline"]
    spec = next(f for f in client.get(f"{BASE}/features").json()["features"] if f["id"] == f"pf{page}")
    for o in spec["outputs"]:
        rows = result["tables"].get(o["key"])
        if rows:
            assert set(o["fields"]) - {"beside"} <= set(rows[0]), f"{o['key']} lacks {set(o['fields']) - set(rows[0])}"


def test_overview_says_what_to_do_and_what_changed(client):
    p = _make(client, limits={"holding": 0.2, "vol": 0.01})
    got = client.get(f"{BASE}/portfolios/{p['id']}/overview").json()
    say = [a["what"] for a in got["tables"]["actions"]]
    assert "Volatility is over your limit" in say
    assert any("outside" in s for s in say)
    held = [r for r in got["tables"]["holdings"]]
    assert sum(r["weight"] for r in held) == pytest.approx(1)
    assert sum(r["value"] for r in held) == pytest.approx(next(s["value"] for s in got["summary_cards"] if s["key"] == "value"))
    assert sum(r["risk"] for r in held) == pytest.approx(1)
    assert any("YOUNG has prices from" in n for n in got["meta"]["research_caveats"])
    # weights the market moved since the last visit are not the reader's doing; a change of shares is
    b = panel.book(p["id"])
    before = b.weights * b.value / np.prod(1 + b.returns[-400:], axis=0)
    store.kv(f"seen:{p['id']}", {"day": str(b.dates[-401].date()), "weights": dict(zip(b.refs, (before / (before.sum() + 1000 / np.prod(1 + b.cash[-400:]))).tolist()))})
    ask = lambda: client.post(f"{BASE}/ask/changes", json={"page": "overview", "payload": {"portfolio_id": p["id"]}, "options": {"since": "visit"}}).json()["detail"]["changes"]["edits"]
    assert ask() == []
    client.put(f"{BASE}/portfolios/{p['id']}", json=p | {"holdings": [h | {"shares": h["shares"] * (2 if h["ref"] == "BBB" else 1)} for h in p["holdings"]]})
    assert ask()[0].startswith("BBB from")


def test_an_account_can_be_looked_at_alone(client):
    held = [{"ref": "AAA", "shares": 10, "target": 0.3, "account": "Home"}, {"ref": "BBB", "shares": 8, "target": 0.3, "account": "Home"}, {"ref": "AAA", "shares": 4, "target": 0.1, "account": "Pension"}, {"ref": "AGG", "shares": 40, "target": 0.3, "account": "Pension"}]
    p = _make(client, cash=0, holdings=held)
    listed = {c["name"]: c for c in client.get(f"{BASE}/portfolios").json()["portfolios"]}
    assert set(listed) == {"Mine", "Mine, Home", "Mine, Pension"}
    assert listed["Mine"]["value"] == pytest.approx(listed["Mine, Home"]["value"] + listed["Mine, Pension"]["value"])
    pid = listed["Mine, Pension"]["id"]
    b = panel.book(pid)
    assert b.names == ["AAA", "AGG"]
    np.testing.assert_allclose(b.targets, [0.25, 0.75])
    got = client.get(f"{BASE}/portfolios/{pid}/overview").json()
    assert got["meta"]["portfolio"]["name"] == "Mine, Pension"
    assert client.post(f"{BASE}/feature/pfrisk/jobs", json={"payload": {"portfolio_id": pid}}).status_code == 200
    assert client.post(f"{BASE}/portfolios/{pid}/targets", json={"targets": {"AAA": 1}}).status_code == 422  # it is changed in the whole
    assert client.get(f"{BASE}/portfolios/{p['id']}@nope").status_code == 404


def test_a_small_holding_with_much_of_the_risk_is_named_beside_a_larger_fund(client):
    p = _make(client, cash=0, holdings=[{"ref": "SPY", "weight": 0.55}, {"ref": "BBB", "weight": 0.2}, {"ref": "BIL", "weight": 0.25}])
    got = client.post(f"{BASE}/ask/actions", json={"page": "overview", "payload": {"portfolio_id": p["id"]}, "options": {"risky": 0.2}}).json()
    assert got["tables"]["actions"][0]["what"].startswith("BBB is 35% of the risk")  # SPY has 65% of it, on 55% of the money


def test_the_whole_period_is_one_number_on_every_card(client):
    got = pages.run("performance", {"portfolio_id": _make(client)["id"]})
    d, every = got["meta"]["detail"], next(r for r in got["tables"]["periods"] if r["period"] == "All")
    assert every["portfolio"] == pytest.approx(d["earned"]["total"], rel=1e-9) == pytest.approx(d["added"]["total"], rel=1e-9)
    assert every["benchmark"] == pytest.approx(d["earned"]["benchmark_total"], rel=1e-9)
    assert np.prod([1 + r["portfolio"] for r in got["tables"]["years"]]) == pytest.approx(1 + every["portfolio"], rel=1e-9)


def test_factors_from_a_file_as_ken_french_gives_it(client, tmp_path, monkeypatch):
    from app.services.research_v2.core import data_loader as research

    p = _make(client, cash=0, holdings=[{"ref": "SPY", "weight": 0.8}, {"ref": "IWM", "weight": 0.2}])
    ask = lambda page, card, **o: client.post(f"{BASE}/ask/{card}", json={"page": page, "payload": {"portfolio_id": p["id"]}, "options": o})
    assert "not on this computer" in ask("performance", "factors").json()["detail"]
    r = panel.prices(["SPY", "IWM", "BIL"]).pct_change().dropna().iloc[:-30]  # the published factors end before the prices do
    lines = ["This file was made by hand", "", ",Mkt-RF,SMB,RF", *(f"{d:%Y%m%d},{100 * (x.SPY - x.BIL):.6f},{100 * (x.IWM - x.SPY):.6f},{100 * x.BIL:.6f}" for d, x in r.iterrows())]
    (tmp_path / "ff.csv").write_text("\n".join(lines))
    monkeypatch.setattr(research, "FF5_DAILY", tmp_path / "ff.csv")
    (tmp_path / "mom.csv").write_text("\n".join(["Made by hand", "", ",Mom   ", *(f"{d:%Y%m%d},{0.1 * (i % 7 - 3):.2f}" for i, d in enumerate(r.index))]))
    monkeypatch.setattr(research, "MOM_DAILY", tmp_path / "mom.csv")
    research.load_factor_returns.cache_clear()
    got = ask("performance", "factors").json()
    rows, d = {x["driver"]: x for x in got["tables"]["factors"]}, got["detail"]["factors"]
    assert rows["Market"]["beta"] == pytest.approx(1, abs=0.02)
    assert rows["Size (SMB)"]["beta"] == pytest.approx(0.2, abs=0.02)
    assert d["left"] + sum(x["made"] for x in rows.values()) == pytest.approx(d["total"])
    assert d["behind"] > 30
    again = ask("risk", "drivers", by="factors").json()
    assert {x["driver"] for x in again["tables"]["drivers"]} == {"Market", "Size (SMB)", "Momentum (UMD)"}
    # a volatility index that rises a point when the market falls by 0.5%, and rates that move by themselves
    assert "not on this computer" in ask("risk", "drivers", by="macro").json()["detail"]
    noise = np.random.default_rng(3).normal(0, 0.05, len(r))
    pd.DataFrame({"date": r.index, "vixcls": 20 - np.cumsum(r.SPY.to_numpy()) * 200, "dgs10": 3 + np.cumsum(noise)}).to_parquet(tmp_path / "macro.parquet")
    monkeypatch.setattr(research, "CATEGORY7_MACRO", tmp_path / "macro.parquet")
    research.load_macro.cache_clear()
    moves = {x["driver"]: x for x in ask("risk", "drivers", by="macro").json()["tables"]["drivers"]}
    assert set(moves) == {"Volatility index (VIX)", "Ten-year rate"}
    assert moves["Volatility index (VIX)"]["beta"] == pytest.approx(-0.5 * (0.8 + 0.2 * np.cov(r.IWM, r.SPY)[0, 1] / r.SPY.var()), abs=0.03)
    research.load_factor_returns.cache_clear()
    research.load_macro.cache_clear()


def test_an_own_method_in_python_is_tried_like_the_others(client):
    pid = _make(client)["id"]
    ask = lambda code, card="methods": client.post(f"{BASE}/ask/{card}", json={"page": "construct", "payload": {"portfolio_id": pid, "window": 252, "method": "own", "code": code}})
    rows = {r["key"]: r for r in ask("def weights(returns, held):\n    assert returns.shape[0] == 252\n    return [1 / len(held)] * len(held)").json()["tables"]["methods"]}
    assert rows["own"]["yearly"] == pytest.approx(rows["equal"]["yearly"], rel=1e-9)
    then = {r["ref"]: r["then"] for r in ask("def weights(returns, held):\n    return {'SPY': 1, 'AAA': 3, 'AGG': 4}", "weights").json()["tables"]["weights"]}
    assert then == pytest.approx({"AAA": 3 / 7, "BBB": 0, "YOUNG": 0, "AGG": 4 / 7})  # SPY is not held, and the rest is made to add up
    wrong = ask("def weights(returns, held):\n    x = 1\n    return returns.nope", "weights")
    assert (wrong.status_code, "line 3" in wrong.json()["detail"]) == (422, True)
    assert "not allowed" in ask("import os\ndef weights(returns, held):\n    return held", "weights").json()["detail"]


def test_switch_rules_do_not_know_what_comes_next(client):
    pid = _make(client)["id"]

    def grown(**more):
        got = client.post(f"{BASE}/ask/switches", json={"page": "backtest", "payload": {"portfolio_id": pid, "early": "spread", **more}}).json()["tables"]
        return {(r["rule"], r["date"]): r["value"] for r in got["bt_switch_lines"]}

    whole, cut = grown(), grown(end="2022-06-30")
    both = set(whole) & set(cut)
    assert len({rule for rule, _ in both}) == 5
    assert len(both) > 200
    assert max(abs(whole[k] / cut[k] - 1) for k in both) < 1e-9


def test_own_rules_equal_the_built_in_one_and_do_not_know_what_comes_next(client):  # PF-242, PF-245
    pid = _make(client)["id"]
    ask = lambda card, options=None, **payload: client.post(f"{BASE}/ask/{card}", json={"page": "backtest", "payload": {"portfolio_id": pid, "early": "spread", **payload}, "options": options or {}})
    mine = ask("own_rules", {"check": "day"}).json()
    theirs = next(r for r in ask("switches").json()["tables"]["bt_switches"] if r["rule"].startswith("Out below"))
    assert mine["detail"]["own_rules"]["ruled"]["yearly"] == pytest.approx(theirs["yearly"], abs=1e-9)
    whole = {r["date"]: r for r in mine["tables"]["bt_switch_list"]}
    last = sorted(whole)[len(whole) // 2]
    early = ask("own_rules", {"check": "day"}, end=last).json()["tables"]["bt_switch_list"]
    assert all(whole[r["date"]]["to"] == r["to"] for r in early) and len(early) >= len(whole) // 2 - 1
    ruled = np.prod([1 + r["ruled"] for r in mine["tables"]["bt_switch_list"]])
    assert ruled == pytest.approx(mine["tables"]["bt_own"][-1]["ruled"], rel=0.25)  # what came before the first switch is left out
    two = [{"if": "month", "value": "5, 6", "move": 50, "into": "cash"}, {"if": "formula", "of": "SPY", "text": "close < sma(close, 50)", "move": 100, "into": "AGG"}]
    d = ask("own_rules", {"rules": json.dumps(two)}).json()["detail"]["own_rules"]
    assert d["said"] == ["It is May or June", "close < sma(close, 50) on SPY"] and all(0 < v < 1 for v in d["in_force"])
    for bad in ('[{"if": "magic"}]', "nonsense", '[{"if": "formula", "of": "SPY", "text": "clos <"}]', '[{"into": "NOPE"}]'):
        assert ask("own_rules", {"rules": bad}).status_code == 422
    assert ask("borrowing", {"times": 4.5}).status_code == 422 and "call at once" in ask("borrowing", {"times": 4.5}).json()["detail"]
    kept = ask("borrowing", {"times": 1}).json()["detail"]["borrowing"]
    assert kept["own"]["yearly"] == pytest.approx(kept["plain"]["yearly"])
    assert ask("cutting", {"levels": "10 to 50, 20 to 60"}).status_code == 422
    assert ask("random", {"runs": 200, "drawn": "weights"}, early="estimate").status_code in (200, 422)


def test_causes_and_scenarios_add_up(client):  # PF-257 to PF-259, PF-264, PF-266 to PF-269
    pid = _make(client, cash=0)["id"]
    ask = lambda page, card, **options: client.post(f"{BASE}/ask/{card}", json={"page": page, "payload": {"portfolio_id": pid}, "options": options})
    own = ask("risk", "drivers", by="own", own="SPY, TLT less AGG").json()
    assert {r["driver"] for r in own["tables"]["drivers"]} == {"SPY", "TLT less AGG"} and sum(r["share"] for r in own["tables"]["drivers"]) == pytest.approx(own["detail"]["drivers"]["explained"])
    assert ask("risk", "drivers", by="own", own="NOPE").status_code == 422
    hedge = ask("risk", "neutral", own="SPY").json()
    before, after = (hedge["tables"]["neutral_drivers"][0][k] for k in ("before", "after"))
    assert before > 0.4 and abs(after) < 0.12 and hedge["detail"]["neutral"]["hedged"]["volatility"] < hedge["detail"]["neutral"]["plain"]["volatility"]
    under = ask("risk", "hidden", count=4).json()
    assert sum(r["of"] for r in under["tables"]["hidden"]) == pytest.approx(1) and "SPY" in under["tables"]["hidden"][0]["like"]
    lost = ask("risk", "between", start="2020-01-02", end="2020-12-31").json()
    assert sum(r["part"] for r in lost["tables"]["between"]) == pytest.approx(lost["detail"]["between"]["result"]) and lost["detail"]["between"]["market"] + lost["detail"]["between"]["own"] == pytest.approx(lost["detail"]["between"]["result"])
    assert ask("risk", "between", start="soon").status_code == 422 and ask("risk", "pair", first="AAA", second="SPY", what="beta").json()["detail"]["pair"]["now"] == pytest.approx(1, abs=0.4)
    falls = ask("stress", "replay", size=0.05).json()
    two = [r for r in falls["tables"]["replay"]][:2]
    both = ask("stress", "replay", size=0.05, chain=",".join(r["start"] for r in two)).json()["detail"]["replay"]
    assert 1 + both["end"] == pytest.approx((1 + two[0]["portfolio"]) * (1 + two[1]["portfolio"])) and len(both["chain"]) == 2
    mine = ask("stress", "replay", start="2020-01-02", end="2020-12-31").json()["tables"]["replay"][0]
    assert mine["stretch"] == "Your stretch" and mine["portfolio"] == pytest.approx(lost["detail"]["between"]["result"], abs=0.02)
    all_ = {r["name"]: r["result"] for r in ask("stress", "scenarios").json()["tables"]["scenarios"]}
    odds = {"Shares fall 20%": 0.25, "Shares rise 20%": 0.25}
    d = ask("stress", "scenarios", chances=json.dumps(odds)).json()["detail"]["scenarios"]
    assert d["expected"] == pytest.approx(sum(v * all_[k] for k, v in odds.items())) and d["best"] >= d["expected"] - 1e-6
    assert ask("stress", "scenarios", chances='{"Shares fall 20%": 1.2}').status_code == 422


def test_views_ask_for_sizes_and_decisions_are_followed(client):  # PF-215, PF-217 to PF-219
    pid = _make(client, cash=0)["id"]
    ask = lambda **o: client.post(f"{BASE}/ask/ideas", json={"page": "construct", "payload": {"portfolio_id": pid}, "options": o}).json()
    put = lambda ref, **v: client.put(f"{BASE}/portfolios/{pid}/views/{ref}", json=v)
    assert ask()["detail"]["ideas"]["views"] == 0
    price = {r["ref"]: r["price"] for r in ask()["tables"]["ideas"]}
    p = price["AAA"]
    assert put("AAA", good=p * 2, likely=p * 1.2, bad=p * 0.7, p_good=0.4, p_bad=0.2, wrong="close > 0", look="2020-01-01").status_code == 200
    all_ = ask(most=0.6)["tables"]["ideas"]
    row = next(r for r in all_ if r["ref"] == "AAA")
    others = [r["size"] / r["held"] for r in all_ if r["ref"] != "AAA"]
    assert max(others) - min(others) < 1e-9 and sum(r["size"] for r in all_) <= 1 + 1e-9  # no view, no change among them
    assert row["expected"] == pytest.approx(0.4 * 2 + 0.2 * 0.7 + 0.4 * 1.2 - 1) and row["reward"] == pytest.approx((0.4 * 1 + 0.4 * 0.2) / (0.2 * 0.3))
    assert row["broken"] is True and row["due"] is True and row["age"] == 0
    high = row["size"]
    put("AAA", good=p * 1.05, likely=p * 0.8, bad=p * 0.5, p_good=0.2, p_bad=0.5)
    assert next(r for r in ask(most=0.6)["tables"]["ideas"] if r["ref"] == "AAA")["size"] < high
    assert put("AAA", good=p, bad=p * 2).status_code == 422 and put("AAA", p_good=0.7, p_bad=0.7).status_code == 422
    assert client.request("PUT", f"{BASE}/portfolios/{pid}/views/AAA").json()["views"] == {}
    saved = client.post(f"{BASE}/portfolios/{pid}/decisions", json={"text": "Hold"}).json()
    doc = {**saved, "decisions": [{**saved["decisions"][0], "date": "2022-01-03", "weights": {"SPY": 0.6, "AGG": 0.4}}]}
    assert client.put(f"{BASE}/portfolios/{pid}", json=doc).status_code == 200
    got = client.post(f"{BASE}/ask/decisions", json={"page": "performance", "payload": {"portfolio_id": pid}}).json()["tables"]["decisions"][0]
    p = panel.prices(["SPY", "AGG"])
    grown = p.iloc[-1] / p.loc[:"2022-01-03"].iloc[-1]
    assert got["kept"] == pytest.approx(0.6 * grown["SPY"] + 0.4 * grown["AGG"] - 1) and got["market"] == pytest.approx(grown["SPY"] - 1)
    assert client.delete(f"{BASE}/portfolios/{pid}/decisions/{saved['decisions'][0]['id']}").json()["decisions"] == []


def test_trades_are_judged_against_the_benchmark_and_against_waiting(client):  # PF-216, PF-221
    p = panel.prices(["AAA", "BBB", "SPY"])
    buys = [("2018-03-01", "AAA", 10), ("2019-03-01", "BBB", 5), ("2020-03-02", "AAA", 4)]
    trades = [{"date": d, "kind": "buy", "ref": r, "shares": n, "price": float(p[r].loc[d]), "amount": n * float(p[r].loc[d])} for d, r, n in buys]
    trades.append({"date": "2021-03-01", "kind": "sell", "ref": "BBB", "shares": 5, "price": float(p["BBB"].loc["2021-03-01"]), "amount": 5 * float(p["BBB"].loc["2021-03-01"])})
    pid = client.post(f"{BASE}/portfolios", json={"name": "Traded", "benchmark": "SPY", "trades": trades}).json()["id"]
    ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "performance", "payload": {"portfolio_id": pid}, "options": o}).json()
    got = ask("trade_skill")
    rows = {(r["name"], r["bought"]): r for r in got["tables"]["trade_list"]}
    row, end = rows["BBB", "2019-03-01"], p.loc["2021-03-01"] / p.loc["2019-03-01"]
    assert row["names"] == pytest.approx(row["money"] * (end["BBB"] - end["SPY"]), rel=2e-3) and row["sold"] == "2021-03-01"
    at = p.index.get_loc(pd.Timestamp("2021-03-01"))
    assert row["after"] == pytest.approx(p["BBB"].iloc[at + 60] / p["BBB"].iloc[at] - p["SPY"].iloc[at + 60] / p["SPY"].iloc[at], abs=2e-3)
    assert next(r for r in got["tables"]["trade_skill"] if r["decision"] == "What you bought")["added"] == pytest.approx(sum(r["names"] for r in rows.values()))
    both = ask("sizes")["detail"]["sizes"]
    assert both["held"] != both["even"] and both["from"] == "2019-03-04"


def test_a_large_holding_comes_down_in_steps(client):  # PF-271
    doc = {"name": "Large", "benchmark": "SPY", "holdings": [{"ref": "AAA", "shares": 100, "cost": 50}, {"ref": "BBB", "shares": 5, "cost": 90}, {"ref": "AGG", "shares": 10, "cost": 60}]}
    pid = client.post(f"{BASE}/portfolios", json=doc).json()["id"]
    ask = lambda **o: client.post(f"{BASE}/ask/large", json={"page": "rebalance", "payload": {"portfolio_id": pid}, "options": o})
    got = ask(to=0.4, years=4, most=1).json()
    assert "tables" in got, got
    rows, d = got["tables"]["large"], got["detail"]["large"]
    assert d["name"] == "AAA" and [r["year"] for r in rows] == [0, 1, 2, 3, 4] and rows[-1]["share"] == pytest.approx(0.4)
    assert sum(r["sold"] for r in rows) == pytest.approx((rows[0]["share"] - 0.4) * client.get(f"{BASE}/portfolios/{pid}/overview").json()["summary_cards"][0]["value"], rel=1e-3)
    assert d["tax"] == pytest.approx(d["tax_once"], rel=1e-6) and rows[-1]["volatility"] < rows[0]["volatility"]  # one lot at one price: waiting saves nothing
    assert sum(r["then"] for r in got["tables"]["large_rest"]) == pytest.approx(1) and next(r["then"] for r in got["tables"]["large_rest"] if r["it"]) == pytest.approx(rows[1]["share"])
    assert ask(to=0.9, holding="BBB").status_code == 422


def test_real_starts_are_no_longer_than_the_record(client):  # PF-288
    pid = _make(client)["id"]
    got = client.post(f"{BASE}/ask/ways", json={"page": "plan", "payload": {"portfolio_id": pid, "years": 30}, "options": {"futures": "real"}}).json()["detail"]["ways"]
    assert got["asked"] == 30 and got["years"] == 4 and 12 <= got["paths"] <= 24  # just under six years of prices


def test_a_change_is_tried_on_every_page_and_nothing_is_saved(client):  # PF-207
    pid = _make(client)["id"]
    before = client.get(f"{BASE}/portfolios/{pid}").json()
    draft = '{"AAA": 0, "AGG": 0.5}'
    tried = client.post(f"{BASE}/ask/whatif", json={"page": "try", "payload": {"portfolio_id": pid}, "options": {"weights": draft}}).json()
    rows = {r["ref"]: r for r in tried["tables"]["whatif_weights"]}
    look = client.get(f"{BASE}/portfolios/{pid}/overview", params={"draft": draft}).json()
    held = {r["ref"]: r["weight"] for r in look["tables"]["holdings"] if r.get("ref")}
    assert "AAA" not in held and held["AGG"] == pytest.approx(0.5) and all(held[k] == pytest.approx(r["then"]) for k, r in rows.items() if k in held)
    figure = lambda x, key: next(c["value"] for c in x["summary_cards"] if c["key"] == key)
    vol = next(r for r in tried["tables"]["whatif"] if r["key"] == "volatility")
    real = client.get(f"{BASE}/portfolios/{pid}/overview").json()
    assert figure(real, "vol") == pytest.approx(vol["now"], rel=1e-6) and figure(look, "vol") == pytest.approx(vol["then"], rel=1e-4)  # the shrinkage counts the holding tried at zero
    assert figure(look, "value") == pytest.approx(figure(real, "value"))
    assert sum(r["money"] for r in rows.values()) == pytest.approx(tried["detail"]["whatif"]["bought"] - tried["detail"]["whatif"]["sold"])
    assert client.get(f"{BASE}/portfolios/{pid}").json() == before
    assert client.get(f"{BASE}/portfolios/{pid}/overview", params={"draft": "{"}).status_code == 422


def test_some_cards_of_a_page_answer_together(client):  # PF-200
    pid = _make(client)["id"]
    look = lambda page, cards, **p: client.post(f"{BASE}/look", json={"page": page, "cards": cards, "payload": {"portfolio_id": pid, **p}})
    got = look("overview", ["value", "allocation"]).json()
    whole = client.get(f"{BASE}/portfolios/{pid}/overview").json()
    assert set(got["tables"]) == {"value_line", "allocation"} and got["tables"]["value_line"] == whole["tables"]["value_line"]
    long = look("overview", ["value"], period="all").json()
    assert long["tables"]["value_line"][0]["date"] < got["tables"]["value_line"][0]["date"]
    other = look("risk", ["shares"], against_all="AGG").json()
    assert other["meta"]["portfolio"]["benchmark"] == "AGG" and got["meta"]["portfolio"]["benchmark"] == "SPY"
    earned = look("performance", ["earned"], against_all="AGG").json()["meta"]["detail"]["earned"]
    assert earned != look("performance", ["earned"]).json()["meta"]["detail"]["earned"]
    assert look("risk", ["value"]).status_code == 404 and look("risk", ["shares"], against_all="NOPE").status_code == 422


def test_an_own_measure_is_a_headline_a_column_a_limit_and_an_aim(client):  # PF-201
    pid = _make(client, cash=0)["id"]
    try:
        new = {"name": "Return for the fall", "text": "yearly / fall", "days": 0, "headline": True, "column": True}
        tried = client.post(f"{BASE}/measures/try", json={"portfolio_id": pid, "measure": new}).json()
        assert client.put(f"{BASE}/measures/Return for the fall", json=new).status_code == 200
        look = client.get(f"{BASE}/portfolios/{pid}/overview").json()
        head = next(x for x in look["summary_cards"] if x["key"] == "own:Return for the fall")
        assert head["value"] == pytest.approx(tried["value"])
        column = look["meta"]["detail"]["holdings"]["own"][0]["key"]
        assert {r["name"]: r[column] for r in look["tables"]["holdings"] if r.get(column) is not None} == pytest.approx({h["name"]: h["value"] for h in tried["holdings"]})
        doc = client.get(f"{BASE}/portfolios/{pid}").json()
        client.put(f"{BASE}/portfolios/{pid}", json={**doc, "limits": {**doc["limits"], "own": {"Return for the fall": tried["value"] + 1}}})
        guard = client.get(f"{BASE}/portfolios/{pid}/overview").json()["tables"]
        assert guard["guard"][0]["ok"] is False and "Return for the fall" in guard["actions"][0]["what"]  # more is better, so the limit is the least
        aim = {"portfolio_id": pid, "method": "aim", "goal": "own", "own_goal": "Return for the fall", "most": 100}
        got = client.post(f"{BASE}/look", json={"page": "construct", "cards": ["weights"], "payload": aim}).json()
        assert not got["meta"]["refused"] and sum(r["then"] for r in got["tables"]["weights"]) == pytest.approx(1, abs=1e-6)
        assert client.put(f"{BASE}/measures/Bad", json={**new, "name": "Bad", "text": "yearl"}).status_code == 422
        size = {**new, "name": "Size", "text": "risk / weight", "headline": True}
        assert client.put(f"{BASE}/measures/Size", json=size).status_code == 200  # of a holding only: no headline, still a column
        assert all(x["key"] != "own:Size" for x in client.get(f"{BASE}/portfolios/{pid}/overview").json()["summary_cards"])
        assert "returns alone" in client.post(f"{BASE}/ask/weights", json={"page": "construct", "payload": {**aim, "own_goal": "Size"}}).json()["detail"]
    finally:
        for name in ("Return for the fall", "Size"):
            client.delete(f"{BASE}/measures/{name}")
    assert client.get(f"{BASE}/measures").json()["measures"] == []


def test_one_filter_for_every_page(client):  # PF-202
    held = [{"ref": "AAA", "shares": 10, "group": "Shares", "account": "Broker", "tags": ["core"]}, {"ref": "SPY", "shares": 2, "group": "Shares", "account": "Pension"}, {"ref": "AGG", "shares": 5, "group": "Bonds", "account": "Pension", "tags": ["core", "safe"]}]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Parts", "benchmark": "SPY", "cash": 500, "holdings": held}).json()["id"]
    look = lambda f, **p: client.get(f"{BASE}/portfolios/{pid}/overview", params={"slice": json.dumps(f), **p})
    refs = lambda f: {r["ref"] for r in look(f).json()["tables"]["holdings"] if r["ref"]}
    assert refs({"group": ["Shares"]}) == {"AAA", "SPY"} and refs({"group": ["Shares"], "account": ["Pension"]}) == {"SPY"} and refs({"tag": ["safe"]}) == {"AGG"} and refs({"ref": ["AAA", "AGG"]}) == {"AAA", "AGG"}
    price = panel.prices(["AAA", "SPY", "AGG"]).iloc[-1]
    value = lambda x: next(c["value"] for c in x["summary_cards"] if c["key"] == "value")
    assert value(look({"group": ["Shares"]}).json()) == pytest.approx(10 * price["AAA"] + 2 * price["SPY"])  # no cash
    assert look({"group": ["Gold"]}).status_code == 422 and look({"colour": ["red"]}).status_code == 422 and look({"age": ["long"]}).status_code == 422
    other = look({"group": ["Shares"]}, against_all="AGG").json()
    assert other["meta"]["portfolio"]["benchmark"] == "AGG"
    p = panel.prices(["AAA"])["AAA"]
    trades = [{"date": d, "kind": "buy", "ref": "AAA", "shares": n, "price": float(p.loc[d]), "amount": n * float(p.loc[d])} for d, n in (("2019-03-01", 7), (str(p.index[-20].date()), 3))]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Lots", "benchmark": "SPY", "trades": trades}).json()["id"]
    assert value(look({"age": ["long"]}).json()) == pytest.approx(7 * p.iloc[-1]) and value(look({"age": ["short"]}).json()) == pytest.approx(3 * p.iloc[-1])
    assert client.get(f"{BASE}/portfolios/{pid}").json()["trades"].__len__() == 2


def test_import_reads_columns_by_what_they_hold_and_remembers_what_it_was_taught(client):  # PF-282
    read = lambda text, **how: client.post(f"{BASE}/import/text", json={"text": text, **how}).json()
    is_ = lambda got: {c["title"]: c["is"] for c in got["columns"] if c["is"]}
    french = read("Titre;Nombre;Remarque\nAAA;10;x\nSPY;5;y\nAGG;2;z")
    assert french["kind"] == "holdings" and is_(french) == {"Titre": "ref", "Nombre": "shares"} and [r["shares"] for r in french["rows"]] == [10, 5, 2]
    half = read("Ticker,Wert\nAAA,$1000\nSPY,$500")
    assert half["reading"] == "value" and is_(half)["Wert"] == "value"
    deals = read("Tag,Was,Papier,Menge,Kurs\n2020-01-03,Buy,AAA,3,50\n2020-02-03,Sell,AAA,1,60")
    assert deals["kind"] == "trades" and is_(deals) == {"Tag": "date", "Was": "kind", "Papier": "ref", "Menge": "shares", "Kurs": "price"} and len(deals["rows"]) == 2
    odd = "Thing,Lots,Other\nMy big fund,7,3\nAAA,2,9"
    lost = read(odd)
    assert [p["text"] for p in lost["problems"] if p.get("unknown")] == ["My big fund"] and lost["known"] is False
    how = {"columns": {"ref": 0, "shares": 2}, "names": {"My big fund": "SPY"}, "account": "Broker"}
    right = read(odd, **how)
    assert {r["ref"]: (r["shares"], r["account"]) for r in right["rows"]} == {"SPY": (3, "Broker"), "AAA": (9, "Broker")}
    assert client.post(f"{BASE}/import/teach", json={"shape": right["shape"], **how}).status_code == 200
    again = read("Thing,Lots,Other\nMy big fund,1,4")  # the next file like it
    assert again["known"] and again["rows"][0]["ref"] == "SPY" and again["rows"][0]["shares"] == 4 and again["rows"][0]["account"] == "Broker"
    up = client.post(f"{BASE}/import/file", files={"upload": ("a.csv", odd)}, params={"how": json.dumps({"columns": {"ref": 0, "shares": 1}})}).json()
    assert [r["shares"] for r in up["rows"]] == [7, 2]
    none = read("Aa,Bb\nqqqq,zzzz\nrrrr,1")
    assert none["kind"] == "unknown" and "No column" in none["why"] and len(none["columns"]) == 2
    assert client.post(f"{BASE}/import/teach", json={"shape": right["shape"], "names": {"X": "NOPE"}}).status_code == 422


def test_the_past_in_more_ways(client):  # PF-205, PF-206, PF-212, PF-251 to PF-253, PF-261, PF-281, PF-285
    p = panel.prices(["AAA", "BBB", "SPY"])
    buy = lambda d, r, n: {"date": d, "kind": "buy", "ref": r, "shares": n, "price": float(p[r].loc[d]), "amount": n * float(p[r].loc[d])}
    paid = {"date": "2020-06-01", "kind": "dividend", "ref": "AAA", "amount": 12.5}
    pid = client.post(f"{BASE}/portfolios", json={"name": "Past", "benchmark": "SPY", "trades": [buy("2018-03-01", "AAA", 10), buy("2019-03-01", "BBB", 5), paid]}).json()["id"]
    ask = lambda card, page="performance", more=None, **o: client.post(f"{BASE}/ask/{card}", json={"page": page, "payload": {"portfolio_id": pid, **(more or {})}, "options": o}).json()
    rows = [r for r in ask("quilt")["tables"]["quilt"] if r["year"] == 2019]
    of = lambda r, y: float(p[r].loc[:f"{y}-12-31"].iloc[-1] / p[r].loc[:f"{y - 1}-12-31"].iloc[-1] - 1)
    assert {r["name"]: r["value"] for r in rows if r["name"] != "Portfolio"} == pytest.approx({"AAA": of("AAA", 2019), "BBB": of("BBB", 2019)}) and [r["value"] for r in rows] == sorted((r["value"] for r in rows), reverse=True)
    beside = {r["name"]: r for r in ask("beside")["tables"]["beside"]}
    daily = p["AAA"].pct_change().iloc[1:]
    assert beside["AAA"]["volatility"] == pytest.approx(daily.std() * 252**0.5, rel=1e-6) and beside["Portfolio"]["correlation"] is None
    wait = ask("waiting")
    assert wait["tables"]["waiting"][0]["months"] == 1 and all(r["worst"] <= r["low"] <= r["middle"] <= r["best"] for r in wait["tables"]["waiting"])
    got = ask("income", by="year")
    assert got["tables"]["income"] == [{"month": "2020-01-01", "name": "AAA", "money": pytest.approx(12.5)}] and got["detail"]["income"]["guessed"] is False
    turns = ask("lead", depth=0.05)["tables"]["lead_phases"]
    assert all(a["to"] == b["from_"] and a["phase"] != b["phase"] for a, b in itertools.pairwise(turns))
    through = ask("through", "risk", what="beta")["tables"]["through"]
    assert len(through) > 5 and through[-1]["date"] == str(p.index[-1].date())
    # a period the reader sets, and something taken off every return
    span = {"since": "2020-01-02", "until": "2020-12-31"}
    line = ask("earned", more=span)["tables"]["growth"]
    assert line[0]["date"] < "2020-01-03" and line[-1]["date"] <= "2020-12-31"
    whole, less = (ask("earned", more={"less": k, "less_rate": 3})["detail"]["earned"] for k in ("", "rate"))
    assert (1 + whole["yearly"]) / (1 + less["yearly"]) == pytest.approx(1.03, rel=2e-3)
    assert ask("earned", more={"less": "benchmark"})["detail"]["earned"]["benchmark_total"] == pytest.approx(0, abs=1e-9)
    assert "macro files" in ask("earned", more={"less": "prices"})["detail"]
    marks = ask("value", "overview", period="all", marks="trades")["detail"]["value"]["marks"]
    assert marks == [{"date": "2018-03-01", "label": "Bought AAA"}, {"date": "2019-03-01", "label": "Bought BBB"}]


def test_construct_says_why_how_far_and_what_holds_up(client):  # PF-226 to PF-241
    held = [{"ref": "AAA", "shares": 10, "cost": 20, "group": "Shares"}, {"ref": "BBB", "shares": 5, "cost": 60, "group": "Shares"}, {"ref": "AGG", "shares": 20, "group": "Bonds", "cost": 60}, {"ref": "SPY", "shares": 3, "cost": 100, "group": "Shares"}]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Why", "benchmark": "SPY", "holdings": held}).json()["id"]
    ask = lambda card, o=None, **p: client.post(f"{BASE}/ask/{card}", json={"page": "construct", "payload": {"portfolio_id": pid, "window": 500, **p}, "options": o or {}}).json()
    got = ask("why", method="min_variance", most=50, group_caps="Bonds 0-30")
    rows = got["tables"]["why"]
    for r in rows:
        assert r["wanted"] + r.get("holding", 0) + r.get("group", 0) == pytest.approx(r["then"], abs=1e-9)
    assert next(r for r in rows if r["ref"] == "AGG")["then"] == pytest.approx(0.3) and got["detail"]["why"]["moved"]["group"] > 0.05
    far = ask("how_far", {"years": 20, "aversion": 10}, method="min_variance")
    path = far["tables"]["how_far"]
    assert path[0]["net"] == 0 and far["detail"]["how_far"]["net"] == max(r["net"] for r in path) and all(a["cost"] <= b["cost"] + 1e-9 for a, b in itertools.pairwise(path))
    w = ask("worlds")
    by = {}
    for r in w["tables"]["worlds"]:
        by.setdefault(r["mix"], []).append(r["worth"])
    assert min(by["Holds up in all"]) == pytest.approx(max(min(v) for v in by.values()), abs=1e-6)  # nothing shown does better in its worst set
    assert ask("worlds", {"sets": "[]"})["detail"] and "not one of the holdings" in ask("worlds", {"sets": '[{"name": "x", "returns": {"ZZZ": 0.1}}]'})["detail"]
    copy = ask("copy", {"fund": "SPY", "count": 2})
    assert len(copy["tables"]["copy"]) <= 2 and sum(r["weight"] for r in copy["tables"]["copy"]) == pytest.approx(1) and copy["tables"]["copy_count"][-1]["learned"] <= copy["tables"]["copy_count"][0]["learned"]
    order = ask("weights", mean="pooled", views_any="AGG > AAA, BBB swings 25, AAA with BBB 0.2", method="max_sharpe")
    assert "tables" in order and "Could not read" in ask("weights", mean="pooled", views_any="AAA over", method="max_sharpe")["detail"]
    mix = ask("weights", method="mix", mix="Equal weight 100")["tables"]["weights"]
    assert all(r["then"] == pytest.approx(0.25) for r in mix) and "no method called" in ask("weights", method="mix", mix="Magic 10")["detail"]
    whole = client.post(f"{BASE}/look", json={"page": "construct", "cards": ["methods"], "payload": {"portfolio_id": pid, "window": 500, "method": "score", "score": "yearly", "beta": "0.2-1.5"}}).json()
    assert any(r["key"] == "score" for r in whole["tables"]["methods"])


def test_orders_are_checked_cut_and_spread_over_accounts(client):  # PF-220, PF-263, PF-272 to PF-278
    held = [{"ref": "AAA", "shares": 100, "cost": 20, "target": 0.3, "account": "Broker"}, {"ref": "AGG", "shares": 50, "cost": 60, "target": 0.4, "account": "Broker"}, {"ref": "BBB", "shares": 60, "cost": 40, "target": 0.3, "account": "Pension"}]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Two", "benchmark": "SPY", "holdings": held, "limits": {"holding": 0.35, "band": 0.05}}).json()["id"]
    ask = lambda card, page="rebalance", **o: client.post(f"{BASE}/ask/{card}", json={"page": page, "payload": {"portfolio_id": pid, "whole": False}, "options": o}).json()
    got = ask("check")["tables"]["check"][0]
    assert got["name"] == "Largest holding" and got["then"] == pytest.approx(0.4, abs=1e-3) and got["state"] == "broken"
    plan = ask("accounts", terms='{"Broker": {"income": 0.3, "gains": 0.2}, "Pension": {"income": 0, "gains": 0}}', yields="AGG 10", years=20)
    mix, price = plan["tables"]["account_mix"], panel.prices(["AAA", "AGG", "BBB"]).iloc[-1]
    whole = 100 * price["AAA"] + 50 * price["AGG"] + 60 * price["BBB"]
    of = lambda k, v: sum(r["then"] for r in mix if r[k] == v)
    assert of("account", "Pension") == pytest.approx(60 * price["BBB"]) and of("name", "AGG") == pytest.approx(0.4 * whole, rel=1e-6) and of("name", "AAA") == pytest.approx(0.3 * whole, rel=1e-6)
    assert plan["detail"]["accounts"]["yearly_then"] < plan["detail"]["accounts"]["yearly_even"] - 1  # what pays income went where income is not taxed
    barred = ask("accounts", terms='{"Pension": {"cannot": "AGG"}}')
    assert not any(r["account"] == "Pension" and r["name"] == "AGG" and r["then"] > 1 for r in barred["tables"]["account_mix"])
    sale = ask("sale", holding="AAA", money=500)
    row = sale["tables"]["sale"][0]
    assert row["money"] == pytest.approx(500) and row["gain"] == pytest.approx(500 * (1 - 20 / price["AAA"])) and row["left"] == pytest.approx(500 - row["tax"])
    dry = ask("selling", "risk", part=0.01)["tables"]["selling_dry"]
    assert all(r["in_1"] <= r["in_5"] <= r["in_20"] for r in dry) and dry[-1]["in_1"] <= dry[0]["in_1"]
    p = panel.prices(["AAA"])["AAA"]
    deal = lambda d, k, n: {"date": d, "kind": k, "ref": "AAA", "shares": n, "price": float(p.loc[d]), "amount": n * float(p.loc[d])}
    pid = client.post(f"{BASE}/portfolios", json={"name": "Quick", "benchmark": "SPY", "trades": [deal("2019-03-01", "buy", 10), deal("2019-03-15", "sell", 4)]}).json()["id"]
    rule = ask("conduct", "performance", hold=90, size=0, chase=0, panic=0, often=0)["tables"]["conduct"]
    assert len(rule) == 1 and rule[0]["broken"] == 1 and rule[0]["of"] == 1 and rule[0]["last"] == "2019-03-15"


def test_money_by_date_and_portfolios_against_each_other(client):  # PF-243, PF-246 to PF-249, PF-254, PF-256
    pid = _make(client)["id"]
    ask = lambda card, more=None, **o: client.post(f"{BASE}/ask/{card}", json={"page": "backtest", "payload": {"portfolio_id": pid, "cost": 0, "every": "day", **(more or {})}, "options": o}).json()
    p = panel.prices(["AAA", "SPY"])
    day = str(p.index[200].date())
    text = f"date,AAA,SPY\n{p.index[100].date()},1,0\n{day},0,1"
    got = ask("result", {"hold": "file", "file": text})
    line = got["tables"]["bt_growth"]
    want = p["AAA"].iloc[201] / p["AAA"].iloc[101] * p["SPY"].iloc[-1] / p["SPY"].iloc[201]  # known at the close of a day, traded at the next
    assert line[0]["date"] == str(p.index[102].date()) and line[-1]["portfolio"] == pytest.approx(want, rel=1e-6)
    assert "No prices" in ask("result", {"hold": "file", "file": "date,NOPE\n2020-01-02,1"})["detail"]
    flat = {"hold": "file", "file": f"date,SPY\n{p.index[100].date()},1"}
    ways = {r["way"]: r for r in ask("spread", flat, years=1, own=1, dip=0.5, wait=1)["tables"]["bt_spread"]}
    v = p["SPY"].to_numpy()[101:]
    assert ways["All at once"]["middle"] == pytest.approx(np.median(v[252:] / v[:-252]) - 1, abs=2e-2) and ways["Over 1 month"]["middle"] == pytest.approx(ways["All at once"]["middle"], abs=1e-9)
    drawn = ask("money", start=1000, monthly=0, streams='[{"amount": -12, "kind": "share", "every": "month"}]')
    whole = drawn["detail"]["money"]
    plain = ask("money", start=1000, monthly=0, streams='[{"amount": 1e-9}]')["detail"]["money"]
    months = len(pd.period_range(drawn["tables"]["bt_money"][0]["date"], p.index[-1], freq="M"))
    assert whole["end"] / plain["end"] == pytest.approx(0.99**months, rel=0.03)  # one per cent of it leaves each month
    into = ask("into", start=1000, monthly=100, one="AAA")["tables"]["bt_into"]
    assert min(into, key=lambda r: r["off"])["way"] == "To what is furthest from its target" and all(r["end"] > 0 for r in into)
    same = ask("beats", other=pid, shrink=0)
    assert all(r["chance"] == 0 and abs(r["middle"]) < 1e-12 for r in same["tables"]["bt_beats"])  # never ahead of itself
    other = client.post(f"{BASE}/portfolios", json={"name": "Bonds", "benchmark": "SPY", "value": 1000, "holdings": [{"ref": "AGG", "weight": 1}]}).json()["id"]
    table = ask("contest", which=other)["tables"]["bt_contest"]
    assert [r["place"] for r in table] == [1, 2] and {r["id"] for r in table} == {pid, other} and all(r["after"] <= r["yearly"] + 1e-9 for r in table if r["yearly"] > 0)
    made = client.post(f"{BASE}/series/made", json={"ref": "AAA", "times": 2, "borrow": 0, "name": "Twice", "save": True}).json()
    x = panel.prices([f"x:{made['id']}", "AAA"]).pct_change().iloc[5:50]
    cash = panel.cash_returns(p.index)[5:50]
    assert x.iloc[:, 0].to_numpy() == pytest.approx(2 * x.iloc[:, 1].to_numpy() - cash, abs=1e-9)
    joined = client.post(f"{BASE}/series/made", json={"ref": "AAA", "before": "SPY"}).json()
    assert -1 <= joined["fit"]["correlation"] <= 1 and joined["fit"]["days"] > 60


def _deal(ref: str, day: str, kind: str, n: float, price: float | None = None, **k) -> dict:
    price = float(panel.prices([ref])[ref].loc[day]) if price is None else price
    return {"date": day, "kind": kind, "ref": ref, "shares": n, "price": price, "amount": n * price, **k}


def test_the_record_says_what_is_wrong_and_can_be_mended(client):  # PF-284
    same = _deal("AAA", "2019-03-01", "buy", 10)
    trades = [same, dict(same), _deal("BBB", "2019-04-01", "sell", 5), _deal("SPY", "2019-05-01", "buy", 1, 0.7 * float(panel.prices(["SPY"])["SPY"].loc["2019-05-01"])), {"date": "2019-02-01", "kind": "deposit", "amount": 100}]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Wrong", "benchmark": "SPY", "trades": trades}).json()["id"]
    see = lambda: client.get(f"{BASE}/portfolios/{pid}/problems").json()["problems"]
    said = [q["what"] for q in see()]
    assert "2 rows are the same" in said and "More BBB is sold than was held" in said and any("far from the market" in q for q in said) and "Cash falls below zero" in said
    for _ in range(12):
        left = [q for q in see() if q["fix"]]
        if not left:
            break
        assert client.post(f"{BASE}/portfolios/{pid}/mend", json=left[0]["fix"]).status_code == 200
    assert see() == []
    doc = client.get(f"{BASE}/portfolios/{pid}").json()
    assert next(h["shares"] for h in doc["holdings"] if h["ref"] == "AAA") == 10
    assert client.post(f"{BASE}/portfolios/{pid}/mend", json={"do": "remove", "ids": ["none"]}).status_code == 422


def test_what_companies_do_keeps_cost_and_days(client):  # PF-283
    new = lambda: client.post(f"{BASE}/portfolios", json={"name": "Acts", "benchmark": "SPY", "trades": [_deal("AAA", "2019-03-01", "buy", 10, 50.0, account="Broker")]}).json()["id"]
    lots = lambda pid: {(r["name"], r["account"]): r for r in client.post(f"{BASE}/ask/lots", json={"page": "performance", "payload": {"portfolio_id": pid}}).json()["tables"]["lots"]}
    act = lambda pid, **k: client.post(f"{BASE}/portfolios/{pid}/happened", json={"ref": "AAA", "date": "2020-06-01", **k})
    pid = new()
    assert act(pid, kind="split", ratio=2).status_code == 200
    row = lots(pid)["AAA", "Broker"]
    assert row["shares"] == 20 and row["cost"] == pytest.approx(25) and row["bought"] == "2019-03-01"
    pid = new()
    act(pid, kind="merge", into="BBB", ratio=0.5, cash=3)
    row = lots(pid)["BBB", "Broker"]
    assert row["shares"] == 5 and row["cost"] == pytest.approx(100) and any(t["kind"] == "dividend" and t["amount"] == 30 for t in client.get(f"{BASE}/portfolios/{pid}").json()["trades"])
    pid = new()
    act(pid, kind="spin", into="BBB", ratio=0.2, part=0.3)
    got = lots(pid)
    assert got["AAA", "Broker"]["cost"] == pytest.approx(35) and got["BBB", "Broker"]["shares"] == 2 and got["BBB", "Broker"]["cost"] == pytest.approx(75) and got["BBB", "Broker"]["bought"] == "2019-03-01"  # 10 x 35 + 2 x 75 = 500
    pid = new()
    act(pid, kind="move", account="Broker", to="Pension", shares=4)
    got = lots(pid)
    assert got["AAA", "Pension"]["shares"] == pytest.approx(4) and got["AAA", "Broker"]["shares"] == pytest.approx(6) and got["AAA", "Pension"]["cost"] == pytest.approx(50)
    assert act(pid, kind="merge", into="NOPE").status_code == 422


def test_undo_bring_back_and_any_past_day(client):  # PF-208
    pid = _make(client)["id"]
    first = client.get(f"{BASE}/portfolios/{pid}").json()
    client.put(f"{BASE}/portfolios/{pid}", json={**first, "name": "Second"})
    client.put(f"{BASE}/portfolios/{pid}", json={**first, "name": "Third"})
    name = lambda r: r.json()["name"]
    assert client.get(f"{BASE}/portfolios/{pid}/steps").json() == {"undo": 2, "redo": 0}
    assert name(client.post(f"{BASE}/portfolios/{pid}/undo")) == "Second" and name(client.post(f"{BASE}/portfolios/{pid}/undo")) == first["name"]
    assert client.post(f"{BASE}/portfolios/{pid}/undo").status_code == 422
    assert name(client.post(f"{BASE}/portfolios/{pid}/redo")) == "Second" and client.get(f"{BASE}/portfolios/{pid}/steps").json() == {"undo": 1, "redo": 1}
    client.put(f"{BASE}/portfolios/{pid}", json={**first, "name": "Fourth"})
    assert client.post(f"{BASE}/portfolios/{pid}/redo").status_code == 422  # a new change ends what could be brought back
    p = panel.prices(["AAA"])["AAA"]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Then", "benchmark": "SPY", "trades": [_deal("AAA", "2019-03-01", "buy", 10), _deal("AAA", "2021-03-01", "buy", 5)]}).json()["id"]
    look = client.get(f"{BASE}/portfolios/{pid}/overview", params={"as_of": "2020-06-01"}).json()
    assert next(c["value"] for c in look["summary_cards"] if c["key"] == "value") == pytest.approx(10 * p.loc["2020-06-01"], rel=1e-6)
    assert look["tables"]["value_line"][-1]["date"] == "2020-06-01" and look["meta"]["as_of"] == "2020-06-01"
    assert client.get(f"{BASE}/portfolios/{pid}/overview", params={"as_of": "2018-06-01"}).status_code == 422


def test_benchmarks_funds_inside_and_attribution_your_way(client):  # PF-204, PF-213, PF-280, PF-299
    held = [{"ref": "AAA", "shares": 10, "group": "Shares", "target": 0.4}, {"ref": "SPY", "shares": 400, "group": "Shares", "target": 0.3}, {"ref": "AGG", "shares": 20, "group": "Bonds", "target": 0.3}]
    pid = client.post(f"{BASE}/portfolios", json={"name": "Ways", "benchmark": "SPY", "holdings": held}).json()["id"]
    ask = lambda card, page="performance", **o: client.post(f"{BASE}/ask/{card}", json={"page": page, "payload": {"portfolio_id": pid}, "options": o}).json()
    rows = {r["name"]: r for r in ask("yardsticks", list="SPY, 60 SPY 40 AGG, 5%, cash + 2, Ways")["tables"]["yardsticks"]}
    assert rows["5% a year"]["yearly"] == pytest.approx(0.05) and rows["5% a year"]["volatility"] == pytest.approx(0, abs=1e-9) and set(rows) == {"Portfolio", "SPY", "60 SPY, 40 AGG", "5% a year", "Cash plus 2.0%", "Ways"}
    assert "No prices" in ask("yardsticks", list="NOPE")["detail"]
    for level in ("group", "name", "both"):
        for formula in ("fachler", "beebower"):
            whole = {}
            for join in ("carino", "menchero"):
                d = ask("by_group", level=level, formula=formula, join=join)["detail"]["by_group"]
                whole[join] = d["allocation"] + d["selection"] + d["interaction"]
                if formula == "fachler":
                    assert whole[join] == pytest.approx(d["portfolio"] - d["plan"], abs=1e-6)
    try:
        client.put(f"{BASE}/inside/SPY", json={"text": "AAA 10\nSome Other Co 5.5\nBBB 2%"})
        got = ask("look_inside", "risk")
        by, w = {r["name"]: r for r in got["tables"]["look_inside"]}, {f["name"]: f["weight"] for f in got["detail"]["look_inside"]["funds"]}
        assert by["AAA"]["total"] == pytest.approx(w["AAA"] + 0.1 * w["SPY"]) and by["Some Other Co"]["through"] == pytest.approx(0.055 * w["SPY"]) and "SPY" not in by
        assert client.put(f"{BASE}/inside/SPY", json={"text": "AAA 80\nBBB 70"}).status_code == 422
    finally:
        client.put(f"{BASE}/inside/SPY", json={"text": ""})
    assert all(o["how"].endswith(".") and len(o["how"]) > 20 for f in client.get(f"{BASE}/features").json()["features"] for o in f["outputs"])


def test_phases_and_goals(client):  # PF-286, PF-289
    pid = _make(client)["id"]
    ask = lambda card, more=None, **o: client.post(f"{BASE}/ask/{card}", json={"page": "plan", "payload": {"portfolio_id": pid, "worth": 100_000, "inflation": 0, **(more or {})}, "options": o}).json()
    flat = [{"name": "Save", "years": 10, "monthly": 1000, "mix": "0%"}, {"name": "Spend", "years": 5, "monthly": -2000, "mix": "0%"}]
    got = ask("phases", {"returns": "past"}, rows=json.dumps(flat))
    a, b = got["tables"]["plan_phases"]
    assert a["middle"] == pytest.approx(220_000) and b["low"] == pytest.approx(b["high"]) == pytest.approx(100_000) and got["detail"]["phases"]["fails"] == 0
    broke = ask("phases", {"returns": "past"}, rows=json.dumps([{"name": "Spend", "years": 10, "monthly": -1000, "mix": "0%"}]))["detail"]["phases"]
    assert broke["fails"] == 1 and broke["gap"] == pytest.approx(20_000)
    two = [{"name": "Later", "year": 10, "amount": 90_000, "rank": 1}, {"name": "Sooner", "year": 1, "amount": 50_000, "rank": 2}]
    rows = {r["name"]: r for r in ask("goals", rows=json.dumps(two), monthly=0, grow=0)["tables"]["plan_goals"]}
    more = {r["name"]: r for r in ask("goals", rows=json.dumps([{**q, "rank": 1} for q in two]), monthly=0, grow=0)["tables"]["plan_goals"]}
    assert rows["Sooner"]["chance"] < 0.5 < more["Sooner"]["chance"] and rows["Later"]["chance"] >= more["Later"]["chance"]  # what matters more is kept safe
    rich = {r["name"]: r for r in ask("goals", rows=json.dumps(two), monthly=5000)["tables"]["plan_goals"]}
    assert rich["Later"]["chance"] >= rows["Later"]["chance"] and "Could not read" in ask("goals", rows="{")["detail"]


def test_presets_start_every_page(client):  # PF-210
    pid = _make(client)["id"]
    settings = lambda: next(f for f in client.get(f"{BASE}/features").json()["features"] if f["id"] == "pfrebalance")
    start = lambda key: next(i["default"] for i in settings()["inputs"] if i["key"] == key)
    was = start("cost")
    try:
        assert client.put(f"{BASE}/presets", json={"cost": 25, "rate_short": 0.4, "band": 0.03}).status_code == 200
        assert start("cost") == 25 and start("rate_short") == 40
        run = client.post(f"{BASE}/feature/pfbacktest/jobs", json={"payload": {"portfolio_id": pid}})
        assert run.status_code == 200
        one = client.post(f"{BASE}/ask/result", json={"page": "backtest", "payload": {"portfolio_id": pid}}).json()["detail"]["result"]["own"]["cost"]
        two = client.post(f"{BASE}/ask/result", json={"page": "backtest", "payload": {"portfolio_id": pid, "cost": 25}}).json()["detail"]["result"]["own"]["cost"]
        assert one == two and client.put(f"{BASE}/presets", json={"cost": -1}).status_code == 422
    finally:
        client.put(f"{BASE}/presets", json={})
    assert start("cost") == was


def test_what_leaves_says_no_sums_unless_asked(client):  # PF-292 to PF-294
    pid = client.post(f"{BASE}/portfolios", json={"name": "Private", "benchmark": "SPY", "cash": 1234.5, "holdings": [{"ref": "AAA", "shares": 137, "cost": 20, "target": 0.5}, {"ref": "SPY", "shares": 3, "cost": 100, "target": 0.4}], "decisions": [], "views": {}}).json()["id"]
    value = next(c["value"] for c in client.get(f"{BASE}/portfolios/{pid}/overview").json()["summary_cards"] if c["key"] == "value")
    groups = [{"key": "pfoverview|x", "page": "overview", "cards": ["holdings", "value", "actions", "allocation"], "payload": {"portfolio_id": pid}}, {"key": "pfrebalance|x", "page": "rebalance", "cards": ["orders"], "payload": {"portfolio_id": pid}}]
    token = client.post(f"{BASE}/shares", json={"name": "For you", "page": {"cards": []}, "groups": groups}).json()["token"]
    got = client.get(f"{BASE}/shares/{token}")
    text = got.text
    assert got.json()["results"]["pfoverview|x"]["tables"]["value_line"][-1]["value"] == pytest.approx(100) and pid not in text
    numbers = [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?:e-?\d+)?", text.replace(",", ", "))]
    price = float(panel.prices(["AAA"])["AAA"].iloc[-1])
    for real in (value, 137 * price, 1234.5, 137, 137 * 20, 137 * (price - 20), 3 * float(panel.prices(["SPY"])["SPY"].iloc[-1])):
        assert not any(abs(abs(x) - real) < 1e-4 * real for x in numbers), real
    assert token in client.get(f"{BASE}/shares").json()["shares"]
    client.delete(f"{BASE}/shares/{token}")
    assert client.get(f"{BASE}/shares/{token}").status_code == 404
    plain, full = client.get(f"{BASE}/portfolios/{pid}/text").text, client.get(f"{BASE}/portfolios/{pid}/text?sums=true").text
    assert "$" not in plain and f"${value:,.0f}" in full and "AAA" in plain
    raw = client.get(f"{BASE}/portfolios/{pid}/workbook").content
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        sheet = z.read("xl/worksheets/sheet1.xml").decode()
    assert "<f>E2*F2</f>" in sheet and "<f>SUM(G2:G4)</f>" in sheet
    table = pd.read_excel(io.BytesIO(raw), sheet_name="Holdings", engine="openpyxl") if _has("openpyxl") else None
    assert table is None or table.loc[table["Ticker"] == "Total", "Value"].iloc[0] == pytest.approx(value)


def _has(name: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(name) is not None


def test_a_portfolio_is_a_symbol_in_studio(client):  # PF-255
    from app.services.studio_v3.core import data

    pid = client.post(f"{BASE}/portfolios", json={"name": "My 60/40", "benchmark": "SPY", "value": 1000, "holdings": [{"ref": "SPY", "weight": 0.6}, {"ref": "AGG", "weight": 0.4}]}).json()["id"]
    symbol = next(s for s, (_, ref) in data.own_symbols().items() if ref == f"p:{pid}")
    assert symbol.startswith("P:MY_60_40")
    got = data.panel([symbol], "2020-01-01", "2020-12-31")
    line = panel.prices([f"p:{pid}"])[f"p:{pid}"]
    want = line.loc[got.dates[-1]] / line.loc[got.dates[0]] - 1
    assert got.close[-1, 0] / got.close[0, 0] - 1 == pytest.approx(want, rel=1e-6) and got.dates[0].year == got.dates[-1].year == 2020
    assert (got.open == got.close).all() and np.isnan(got.volume).all()
    assert data.panel([f"P:{pid.upper()}"], "2020-01-01", "2020-12-31").close == pytest.approx(got.close)  # by its id too
    assert data.panel(["P:NOBODY"]).symbols == ()


def test_every_portfolio_on_one_page(client):  # PF-290, PF-291
    a = _make(client, name="Quiet", cash=0)["id"]
    b = client.post(f"{BASE}/portfolios", json={"name": "Loud", "benchmark": "SPY", "holdings": [{"ref": "AAA", "shares": 10}, {"ref": "SPY", "shares": 1}], "limits": {"holding": 0.2, "band": 0.05}}).json()["id"]
    model = client.post(f"{BASE}/portfolios", json={"name": "Model", "benchmark": "SPY", "value": 1e6, "holdings": [{"ref": "AGG", "weight": 1}]}).json()["id"]
    got = client.get(f"{BASE}/everything").json()
    rows = {r["id"]: r for r in got["portfolios"]}
    assert rows[b]["rank"] == 0 and "over your limit" in rows[b]["todo"][0]["what"] and [r["rank"] for r in got["portfolios"]] == sorted(r["rank"] for r in got["portfolios"])
    assert rows[model]["counted"] is False and rows[a]["counted"] and rows[b]["counted"]
    two = client.get(f"{BASE}/everything?ids={a},{b}").json()
    mine = {r["id"]: r for r in two["portfolios"]}
    assert two["value"] == pytest.approx(mine[a]["value"] + mine[b]["value"]) and mine[a]["risk"] + mine[b]["risk"] == pytest.approx(1)
    assert sum(n["value"] for n in two["names"]) == pytest.approx(two["value"]) and set(next(n for n in two["names"] if n["ref"] == "AAA")["in"]) == {"Quiet", "Loud"}
    price = float(panel.prices(["AAA"])["AAA"].iloc[-1])
    client.put(f"{BASE}/portfolios/{b}/views/AAA", json={"likely": price, "wrong": "close > 0"})
    again = next(r for r in client.get(f"{BASE}/everything").json()["portfolios"] if r["id"] == b)
    assert any("has failed" in t["what"] for t in again["todo"])
    assert client.get(f"{BASE}/everything?ids=").json()["value"] == 0


def test_a_card_answers_again_with_its_own_settings(client):
    pid = _make(client)["id"]
    ask = lambda card, page, **o: client.post(f"{BASE}/ask/{card}", json={"page": page, "payload": {"portfolio_id": pid}, "options": o})
    a, b = (ask("loss", "risk", confidence=c).json()["detail"]["loss"] for c in (0.95, 0.99))
    assert a["confidence"] == 0.95
    assert b["confidence"] == 0.99
    was = ask("whatif", "try").json()
    assert all(r["now"] == pytest.approx(r["then"]) for r in was["tables"]["whatif"] if r["now"] is not None)
    calm = ask("whatif", "try", weights='{"AAA": 0, "AGG": 0.6}').json()
    vol = next(r for r in calm["tables"]["whatif"] if r["key"] == "volatility")
    assert vol["then"] < vol["now"]
    assert ask("whatif", "try", weights='{"NOPE": 0.1}').status_code == 422
    assert ask("nothing", "risk").status_code == 404
    assert ask("loss", "stress").status_code == 404


def test_targets_and_orders_marked_as_done(client):
    p = _make(client)
    pid = p["id"]
    got = client.post(f"{BASE}/ask/orders", json={"page": "rebalance", "payload": {"portfolio_id": pid}}).json()
    rows, d = got["tables"]["orders"], got["detail"]["orders"]
    assert d["off_after"] < 0.02 < d["off_before"]
    body = {"orders": [{"ref": r["ref"], "shares": r["shares"] * (1 if r["side"] == "Buy" else -1), "price": r["price"]} for r in rows], "cost": d["cost"]}
    after = client.post(f"{BASE}/portfolios/{pid}/done", json=body).json()
    assert after["cash"] == pytest.approx(d["cash"], abs=0.01)
    again = client.post(f"{BASE}/ask/orders", json={"page": "rebalance", "payload": {"portfolio_id": pid}}).json()
    assert again["detail"]["orders"]["off_before"] == pytest.approx(d["off_after"], abs=1e-3)
    set_ = client.post(f"{BASE}/portfolios/{pid}/targets", json={"targets": {"SPY": 0.5, "AGG": 0.5}}).json()
    assert {h["ref"]: h["target"] for h in set_["holdings"]}["SPY"] == 0.5
    assert {h["ref"]: h["target"] for h in set_["holdings"]}["AAA"] == 0


def test_import_trades_twice_adds_nothing_and_edits_join_the_record(client):
    close = panel.prices(["AAA"])["AAA"]
    text = f"Date,Action,Symbol,Quantity,Price\n2019-03-04,Buy,AAA,10,{close['2019-03-04']:.4f}\n2020-03-04,Buy,AAA,5,{close['2020-03-04']:.4f}\n2021-03-04,Sell,AAA,3,{close['2021-03-04']:.4f}\n"
    seen = client.post(f"{BASE}/import/text", json={"text": text}).json()
    assert (seen["kind"], len(seen["rows"]), seen["splits"]) == ("trades", 3, [])
    assert seen["holdings"][0]["shares"] == pytest.approx(12)
    p = client.post(f"{BASE}/portfolios", json={"name": "Traded", "trades": seen["rows"]}).json()
    assert p["holdings"][0]["shares"] == pytest.approx(12)
    twice = client.post(f"{BASE}/portfolios/{p['id']}/trades", json={"trades": seen["rows"]}).json()
    assert (twice["added"], twice["known"]) == (0, 3)
    doc = twice["portfolio"]
    doc["holdings"][0]["shares"] = 20
    doc = client.put(f"{BASE}/portfolios/{p['id']}", json=doc).json()
    assert len(doc["trades"]) == 4
    result = pages.run("performance", {"portfolio_id": p["id"]})
    assert set(result["meta"]["refused"]) == {"by_group", "factors", "income", "quilt", "sizes"}  # one holding; no targets yet, and no factor file
    d = result["meta"]["detail"]["earned"]
    assert d["gain"] == pytest.approx(sum(r["money"] for r in result["tables"]["added"]), rel=1e-6)
    assert sum(r["added"] for r in result["tables"]["added"]) == pytest.approx(d["total"], rel=1e-9)
    assert sum(r["money"] for r in result["tables"]["sources"]) == pytest.approx(d["gain"], rel=1e-6)


def test_trades_added_to_a_typed_portfolio_lose_nothing_it_held(client):
    p = _make(client)  # AAA 10 at 300, BBB 8, YOUNG 5, AGG 40
    close = panel.prices(["AAA"])["AAA"]
    seen = client.post(f"{BASE}/import/text", json={"text": f"Date,Action,Symbol,Quantity,Price\n2021-03-04,Buy,AAA,4,{close['2021-03-04']:.4f}\n"}).json()
    got = client.post(f"{BASE}/portfolios/{p['id']}/trades", json={"trades": seen["rows"]}).json()
    held = {h["ref"]: h for h in got["portfolio"]["holdings"]}
    assert {r: h["shares"] for r, h in held.items()} == pytest.approx({"AAA": 10, "BBB": 8, "YOUNG": 5, "AGG": 40})
    assert held["AAA"]["cost"] == pytest.approx((6 * 300 + 4 * close["2021-03-04"]) / 10, abs=0.01)
    assert (got["added"], got["portfolio"]["cash"]) == (1, 1000)
    assert client.post(f"{BASE}/portfolios/{p['id']}/trades", json={"trades": seen["rows"]}).json()["added"] == 0
    r = pages.run("performance", {"portfolio_id": p["id"]})
    assert r["meta"]["detail"]["earned"]["unrecorded"] == 1000  # the trades do not say when the cash came
    assert r["meta"]["portfolio"]["value"] == pytest.approx(r["tables"]["earned"][-1]["value"] + 1000, rel=1e-6)


def test_attribution_adds_up_and_a_group_on_one_side_has_no_pick(client):
    """PF-181: BBB's group is not in the plan and GLD's is only in the plan; neither may show a selection effect."""
    plan = _make(client, name="Plan", cash=0, holdings=[{"ref": "AAA", "weight": 0.6, "group": "Shares"}, {"ref": "GLD", "weight": 0.4, "group": "Gold"}])
    p = _make(client, cash=0, holdings=[{"ref": "AAA", "shares": 10, "group": "Shares"}, {"ref": "BBB", "shares": 10, "group": "Other"}])
    got = client.post(f"{BASE}/ask/by_group", json={"page": "performance", "payload": {"portfolio_id": p["id"]}, "options": {"against": plan["id"]}}).json()
    rows, d = {r["group"]: r for r in got["tables"]["by_group"]}, got["detail"]["by_group"]
    assert sum(r["total"] for r in rows.values()) == pytest.approx(d["portfolio"] - d["plan"], abs=1e-9)
    for g in ("Other", "Gold"):
        assert rows[g]["selection"] == pytest.approx(0, abs=1e-12)
        assert rows[g]["interaction"] == pytest.approx(0, abs=1e-12)
        assert abs(rows[g]["allocation"]) > 1e-4


def test_a_portfolio_and_a_series_inside_another(client):
    inner = _make(client, name="Inner")
    days = panel.prices(["SPY"]).index[-400:]
    s = client.post(f"{BASE}/series", json={"name": "Fund", "dates": [str(d.date()) for d in days], "returns": [0.001] * 400}).json()
    outer = client.post(f"{BASE}/portfolios", json={"name": "Outer", "holdings": [{"ref": f"p:{inner['id']}", "amount": 5000}, {"ref": f"x:{s['id']}", "amount": 3000}, {"ref": "SPY", "amount": 2000}]}).json()
    b = panel.book(outer["id"])
    assert b.names == ["Inner", "Fund", "SPY"]
    np.testing.assert_allclose(b.weights, [0.5, 0.3, 0.2], atol=1e-9)
    assert b.value == pytest.approx(10_000)
    back = client.post(f"{BASE}/import/text", json={"text": client.get(f"{BASE}/portfolios/{outer['id']}/file").text}).json()
    assert (back["problems"], [r["name"] for r in back["rows"]]) == ([], ["Inner", "Fund", "SPY"])
    np.testing.assert_allclose([r["value"] for r in back["rows"]], [5000, 3000, 2000], rtol=1e-4)
    loop = client.get(f"{BASE}/portfolios/{inner['id']}").json()
    loop["holdings"].append({"ref": f"p:{outer['id']}", "shares": 1})
    client.put(f"{BASE}/portfolios/{inner['id']}", json=loop)
    r = client.get(f"{BASE}/portfolios/{outer['id']}/overview")
    assert r.status_code == 422
    assert "holds itself" in r.json()["detail"]


def test_symbols_put_the_exact_and_the_leading_match_first(client):
    assert [s["symbol"] for s in client.get(f"{BASE}/symbols?q=A").json()["symbols"]][:2] == ["AAA", "AGG"]
    assert client.get(f"{BASE}/symbols?q=brk.b").json()["symbols"][0]["symbol"] == "BRK_B"


KNOWN = {"AAPL", "SPY", "AGG", "BRK_B", "KO"}


@pytest.mark.parametrize(("text", "reading", "rows"), [
    ("AAPL 10\nSPY 20", "shares", {"AAPL": 10, "SPY": 20}),
    ("SPY 60\nAGG 40", "weight", {"SPY": 0.6, "AGG": 0.4}),
    ("SPY\t60%\nAGG\t30%\nCash\t10%", "weight", {"SPY": 0.6, "AGG": 0.3}),
    ("Ticker;Value\nSPY;1.500,50\nAGG;$2,000", "value", {"SPY": 1500.5, "AGG": 2000}),
    ('"Positions for account"\n"Symbol","Qty (Quantity)","Cost Basis"\n"BRK/B","5","$2,000.00"\n"Account Total","--","$1"', "shares", {"BRK_B": 5}),
])
def test_holdings_are_read_however_they_are_written(text, reading, rows):
    got = importer.read(text, KNOWN)
    assert got["reading"] == reading
    assert {r["ref"]: r[reading] for r in got["rows"]} == pytest.approx(rows)
    assert not got["problems"]


def test_what_was_not_understood_is_said():
    got = importer.read("Ticker,Shares\nSPY,10\nZZZZ,5\nKO,\nCash,250", KNOWN)
    assert [p["line"] for p in got["problems"]] == [3, 4]
    assert got["cash"] == 250
    trades = importer.read("Date,Action,Symbol,Quantity,Price\n31/01/2020,Bought,KO,10,50\n01/02/2020,Sold,KO,4,55\n03/02/2020,Merger,KO,4,55", KNOWN)
    assert [(t["date"], t["kind"], t["shares"]) for t in trades["rows"]] == [("2020-01-31", "buy", 10), ("2020-02-01", "sell", 4)]
    assert "merger" in trades["problems"][0]["why"].lower()


def test_excel_is_read_without_a_library():
    sheet = '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c><c r="C1" t="s"><v>1</v></c></row><row r="2"><c r="A2" t="s"><v>2</v></c><c r="C2"><v>12.5</v></c></row></sheetData></worksheet>'
    words = '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Symbol</t></si><si><t>Shares</t></si><si><r><t>K</t></r><r><t>O</t></r></si></sst>'
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, "w") as z:
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/sharedStrings.xml", words)
    assert importer.read(raw.getvalue(), KNOWN)["rows"][0] | {} == {"ref": "KO", "shares": 12.5, "cost": None, "target": None, "group": "", "account": ""}


def test_split_hint():
    assert importer.split_hint(316.96, 77.3, 6.9) == 4
    assert importer.split_hint(42, 30, 11) == 1  # dividends of eleven years
    assert importer.split_hint(100, 101, 1) == 1


def test_a_file_of_this_portfolio_can_be_read_back(client):
    p = _make(client)
    text = client.get(f"{BASE}/portfolios/{p['id']}/file").text
    got = importer.read(text, panel.known())
    assert {r["ref"]: round(r["shares"], 6) for r in got["rows"]} == {"AAA": 10, "BBB": 8, "YOUNG": 5, "AGG": 40}
    assert {r["ref"]: r["target"] for r in got["rows"]} == pytest.approx({"AAA": 0.3, "BBB": 0.2, "YOUNG": 0.1, "AGG": 0.4})
    assert got["cash"] == pytest.approx(1000, abs=0.01)


def test_scenarios_are_kept_by_name(client):
    pid = _make(client)["id"]
    client.put(f"{BASE}/scenarios", json={"name": "Bonds crash", "shocks": {"AGG": -0.2}, "follow": False})
    rows = client.post(f"{BASE}/ask/scenarios", json={"page": "stress", "payload": {"portfolio_id": pid}}).json()["tables"]["scenarios"]
    mine = next(r for r in rows if r["mine"])
    b = panel.book(pid)
    assert mine["result"] == pytest.approx(-0.2 * b.weights[b.refs.index("AGG")])
    assert client.delete(f"{BASE}/scenarios/Bonds crash").json()["scenarios"] == []


def test_templates_need_every_fund(client):
    assert {t["name"] for t in client.get(f"{BASE}/templates").json()["templates"]} >= {"60/40", "Permanent"}
    assert "Equal sectors" not in {t["name"] for t in client.get(f"{BASE}/templates").json()["templates"]}


def test_names_are_plain_in_a_file(client):
    assert service._plain("=1+1") == "'=1+1"


def test_what_trades_were_worth_is_measured_against_the_same_record(client):
    from app.services.portfolio_v2.core import panel as P

    aaa = P.prices(["AAA", "BBB"])
    first, later = aaa.index[-700], aaa.index[-400]
    buy = {"date": str(first.date()), "kind": "buy", "ref": "AAA", "shares": 10, "price": float(aaa.AAA[first])}
    cash = {"date": str(first.date()), "kind": "deposit", "amount": 5000.0}
    swap = [{"date": str(later.date()), "kind": "sell", "ref": "AAA", "shares": 10, "price": float(aaa.AAA[later])}, {"date": str(later.date()), "kind": "buy", "ref": "BBB", "shares": 5, "price": float(aaa.BBB[later])}]

    def ask(trades, start=""):
        p = client.post(f"{BASE}/portfolios", json={"name": "T", "trades": trades}).json()
        return client.post(f"{BASE}/ask/untouched", json={"page": "performance", "payload": {"portfolio_id": p["id"]}, "options": {"start": start}}).json()["detail"]["untouched"]

    alone = ask([cash, buy], str(aaa.index[-300].date()))
    assert alone["trades"] == 0 and alone["apart"] == pytest.approx(0, abs=1e-6)  # nothing traded, nothing apart
    got = ask([cash, buy, *swap])  # nothing in the last year, so it goes back to the last trade
    assert got["trades"] == 2 and got["from"] == str(aaa.index[-401].date())
    now, then = aaa.iloc[-1], aaa.loc[later]
    want = 5 * (now.BBB - then.BBB) - 10 * (now.AAA - then.AAA)
    assert got["apart"] == pytest.approx(want, rel=1e-6)


def test_a_setting_means_the_same_kind_of_thing_on_every_page():
    """The form keeps its values while the page changes, so a number on one page must not be read as a date on the next."""
    seen: dict[str, tuple[str, str]] = {}
    for page, inputs in pages.INPUTS.items():
        for i in inputs:
            shown = i.shown()
            assert seen.setdefault(shown["key"], (shown["type"], page))[0] == shown["type"], f"{shown['key']} on {page} and {seen[shown['key']][1]}"


def test_rebalance_without_targets_says_so_and_does_not_fail(client):
    p = client.post(f"{BASE}/portfolios", json={"name": "No plan", "holdings": [{"ref": "AAA", "shares": 5}, {"ref": "AGG", "shares": 5}]}).json()
    got = pages.run("rebalance", {"portfolio_id": p["id"]})
    assert got["status"] == "ok" and "target" in got["meta"]["refused"]["orders"].lower()


@pytest.fixture
def studio(client):
    """Two saved strategies in a Studio store of their own, on the same made-up prices."""
    from app.services.studio_v3.core import store as studio_store
    from app.services.studio_v3.core.spec import Strategy

    rules = (("Trend", "close > sma(close, 50)", "close < sma(close, 50)"), ("Dip", "rsi(close, 5) < 35", "rsi(close, 5) > 60"))
    return [studio_store.create(Strategy(name=n, entry_long=a, exit_long=b))["id"] for n, a, b in rules]


def test_names_inside_strategies_are_the_engines_own_exposure(client, studio):
    from app.services.portfolio_v2.core import inside

    p = client.post(f"{BASE}/portfolios", json={"name": "Both", "value": 100000, "holdings": [{"ref": f"s:{studio[0]}", "weight": 0.5}, {"ref": f"s:{studio[1]}", "weight": 0.3}, {"ref": "AAA", "weight": 0.1}]}).json()
    book = panel.book(p["id"])
    for w, one in inside.members(book):
        prep, run, _ = panel.strategy_run(one.ref)
        np.testing.assert_allclose(np.abs(one.held).sum(axis=1), run.gross_exposure, atol=1e-9)
        assert one.held.shape[0] == len(prep.panel.dates)
    names = inside.names(book)
    assert sum(x["weight"] for x in names if not x["through"]) == pytest.approx(0.1)
    got = pages.run("risk", {"portfolio_id": p["id"]})
    assert not {"names", "together", "capacity", "name_limits"} & set(got["meta"]["refused"])
    assert got["meta"]["detail"]["names"]["net"] == pytest.approx(sum(x["weight"] for x in names))
    plain = _make(client)
    assert "strategy" in pages.run("risk", {"portfolio_id": plain["id"]})["meta"]["refused"]["together"]


def test_paper_keeps_the_weights_and_versions_of_its_first_day(client, studio):
    from app.services.studio_v3.core import store as studio_store
    from app.services.studio_v3.core.spec import Strategy

    p = client.post(f"{BASE}/portfolios", json={"name": "Paper", "holdings": [{"ref": f"s:{studio[0]}", "weight": 0.5}, {"ref": "AAA", "weight": 0.5}]}).json()
    close = panel.prices(["AAA"])["AAA"]
    since = str(close.index[-100].date())
    assert client.post(f"{BASE}/portfolios/{p['id']}/paper", json={"since": since}, headers={"X-Studio-Actor": "agent:x"}).status_code == 403
    paper = client.post(f"{BASE}/portfolios/{p['id']}/paper", json={"since": since}).json()["paper"]
    assert set(paper["weights"]) == {f"s:{studio[0]}@1", "AAA"}
    ask = lambda: client.post(f"{BASE}/ask/paper", json={"page": "rebalance", "payload": {"portfolio_id": p["id"]}}).json()
    first = ask()
    own = {r["name"]: r for r in first["tables"]["paper_by"]}["AAA"]
    assert own["return"] == pytest.approx(close.iloc[-1] / close.iloc[-101] - 1)  # bought at the close before
    assert sum(r["added"] for r in first["tables"]["paper_by"]) == pytest.approx(first["detail"]["paper"]["return"], abs=1e-9)
    studio_store.save_version(studio[0], Strategy(name="Trend", entry_long="close > sma(close, 10)", exit_long="close < sma(close, 10)"))
    client.put(f"{BASE}/portfolios/{p['id']}", json=client.get(f"{BASE}/portfolios/{p['id']}").json() | {"holdings": [{"ref": "AGG", "weight": 1}]})
    assert ask()["detail"]["paper"]["return"] == pytest.approx(first["detail"]["paper"]["return"])
    assert client.delete(f"{BASE}/portfolios/{p['id']}/paper").json()["paper"] is None


def test_studio_sets_and_old_runs_open_as_portfolios(client, studio, tmp_path, monkeypatch):
    from app.services.studio_v3.core import book as studio_book

    kept = studio_book.freeze([{"strategy_id": s, "version": 1, "weight": w} for s, w in zip(studio, (3, 1))], "My set", "2023-01-03", "human")
    for _ in range(2):  # brought once, however often the list is read
        cards = [c for c in client.get(f"{BASE}/portfolios").json()["portfolios"] if c["name"] == "My set"]
        assert [c["id"] for c in cards] == [f"b{kept['id']}"]
    doc = client.get(f"{BASE}/portfolios/b{kept['id']}").json()
    assert [h["weight"] for h in doc["holdings"]] == [0.75, 0.25] and doc["paper"]["since"] == "2023-01-03"
    monkeypatch.setattr(data_loader, "BACKEND_DATA", tmp_path)
    (tmp_path / "studio_v3" / "results").mkdir(parents=True)
    meta = {"member_ids": [{"strategy_id": s, "version": 1, "weight": w} for s, w in zip(studio, (0.6, 0.4))], "settings": {"capital": 50000}}
    (tmp_path / "studio_v3" / "results" / "abc123def456.json").write_text(json.dumps({"meta": meta}))
    run = client.post(f"{BASE}/portfolios/from-run/abc123def456").json()
    assert run["value"] == 50000 and [h["target"] for h in run["holdings"]] == [0.6, 0.4]
    assert client.post(f"{BASE}/portfolios/from-run/abc123def456").json()["id"] == run["id"]
    assert client.post(f"{BASE}/portfolios/from-run/nothere").status_code == 404
