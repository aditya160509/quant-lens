"""Factors: every number against something independent: a case worked by hand, statsmodels, a planted signal, or the published series."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api import factor_lab as api
from app.services.factor_lab.core import (
    build,
    library,
    market,
    published,
    record,
    scores,
    statements,
)
from app.services.factor_lab.core.build import Recipe

BASE = "/labs/factors/v3"
FREE = Recipe(dollars=0, cost=0.0)


def made(close: np.ndarray, start: str = "2015-01-01", volume: float = 1e6, sectors: int = 0) -> market.Market:
    t, n = close.shape
    c = np.asfortranarray(close.astype(np.float32))
    m = market.Market(pd.bdate_range(start, periods=t), tuple(f"N{i:03d}" for i in range(n)), c, c * np.float32(1.01), c * np.float32(0.99), c, c * np.float32(volume))
    if sectors:
        m.__dict__["sectors"], m.__dict__["sector_names"] = np.arange(n) % sectors, [f"S{i}" for i in range(sectors)]
    return m


@pytest.fixture(scope="module")
def world() -> market.Market:
    """120 names for six years: one market, own moves, and nothing to find."""
    rng = np.random.default_rng(3)
    mk = rng.normal(0.0003, 0.01, 1512)
    beta = np.linspace(0.4, 1.8, 120)
    r = mk[:, None] * beta + rng.normal(0, 0.015, (1512, 120))
    return made(100 * np.cumprod(1 + r, 0), sectors=3)


@pytest.fixture
def client(world, monkeypatch, tmp_path):
    monkeypatch.setattr(market, "market", lambda which="share": world)
    monkeypatch.setattr(build, "market", lambda which="share": world)
    monkeypatch.setattr(market, "version", lambda: ("made",))
    monkeypatch.setattr(build, "version", lambda: ("made",))
    monkeypatch.setattr(market, "sector_of", lambda: {n: "S" for n in world.names})
    rng, days, months = np.random.default_rng(5), pd.bdate_range("1960-01-01", "2020-12-31"), pd.date_range("1960-01-31", "2020-12-31", freq="ME")
    french = pd.DataFrame(rng.normal(0.0002, 0.006, (len(days), 8)), index=days, columns=["Mkt-RF", "SMB", "HML", "RMW", "CMA", "Mom", "ST_Rev", "LT_Rev"]).assign(RF=0.0001)
    jkp = pd.DataFrame(rng.normal(0.002, 0.03, (len(months), 3)), index=months, columns=["ret_6_1", "be_me", "beta_60m"])
    monkeypatch.setattr(published, "table", {"french": french, "jkp_usa": jkp}.get)
    monkeypatch.setattr(published, "details", lambda: {"be_me": ("Book to market", "Value", "Rosenberg (1985)", 1973, 1984)})
    monkeypatch.setattr(published, "log", lambda: {"french": {"downloaded": "2020-12-31"}})
    monkeypatch.setattr(api, "RESULTS", tmp_path)
    build._BUILT.clear()
    app = FastAPI()
    app.include_router(api.router)
    yield TestClient(app)
    build._BUILT.clear()


def test_clean_returns():
    x = np.array([10, 11, np.nan, 12.1, 1210, 12.1, 12.1, *[np.nan] * 8, 13, 13], float)[:, None]
    m = made(x)
    r = m.r[:, 0]
    assert r[1] == pytest.approx(0.1) and np.isnan(r[2]) and r[3] == pytest.approx(0.1)  # a short gap is bridged
    assert np.isnan(r[4]) and np.isnan(r[5])  # a print a hundred times too high is thrown out both ways
    assert m.level[6, 0] == pytest.approx(1.21) and np.isnan(m.level[14, 0]) and m.level[15, 0] == 1  # and a long silence starts again


def test_prices_are_kept_ready(world, monkeypatch, tmp_path):
    reads = []
    monkeypatch.setattr(market, "COPIES", tmp_path)
    monkeypatch.setattr(market, "_load", lambda v, w: reads.append(v) or world)
    monkeypatch.setattr(market.data_loader, "source_version", lambda: (("a", 1),))
    first, again = market._kept((("a", 1),), "share"), market._kept((("a", 1),), "share")
    assert len(reads) == 1 and again.names == first.names and (again.dates == first.dates).all() and np.array_equal(again.close, first.close, equal_nan=True) and again.close.flags.f_contiguous
    monkeypatch.setattr(market.data_loader, "source_version", lambda: (("a", 2),))
    market._kept((("a", 2),), "share")
    assert len(reads) == 2 and len(list(tmp_path.iterdir())) == 1  # new prices, a new copy, and the old one gone


def test_scores_by_hand(world):
    at = np.array([300, 900, 1500])
    s, c = scores.Scores(world, at), world.close.astype(float)
    assert s.past(252, 21) == pytest.approx(c[at - 21] / c[at - 252] - 1, rel=1e-4)
    j, mk = 7, scores.average(world)
    for a, i in enumerate(at):
        x, y = world.r[i - 251 : i + 1, j].astype(float), mk[i - 251 : i + 1]
        line = np.polyfit(y, x, 1)
        left = x - np.polyval(line, y)
        assert s.window(252, scores.BETA)[a, j] == pytest.approx(line[0], rel=1e-6)
        assert s.window(252, scores.OWN)[a, j] == pytest.approx(left.std(), rel=1e-6) and s.window(252, scores.SD)[a, j] == pytest.approx(x.std(ddof=1), rel=1e-6)
        assert s.window(21, scores.TOP5)[a, j] == pytest.approx(np.sort(world.r[i - 20 : i + 1, j])[-5:].mean(), rel=1e-5)
        low = y < y.mean()
        assert s.window(252, scores.DOWN)[a, j] == pytest.approx(np.polyfit(y[low], x[low], 1)[0], rel=1e-5)
        assert s.peak()[a, j] == pytest.approx(c[i, j] / c[i - 252 : i + 1, j].max(), rel=1e-4)
    assert s.window(252, scores.BETA)[1, -1] - s.window(252, scores.BETA)[1, 0] > 0.8


def test_no_score_sees_the_future(world):
    at = np.array([800, 1100])
    cut = made(world.close[:1101].astype(float), sectors=3)
    for key, f in library.ALL.items():
        if f.needs != "statements":
            whole, part = f.make(scores.Scores(world, at), None), f.make(scores.Scores(cut, at), None)
            assert np.allclose(whole, part, equal_nan=True), key


def test_groups_by_hand():
    rng = np.random.default_rng(1)
    r = rng.normal(0, 0.02, (90, 40))
    m = made(100 * np.cumprod(1 + r, 0))
    at, score = np.array([20, 50]), np.vstack([np.arange(40), np.arange(40)[::-1]]).astype(float)
    b = build.grouped(score, m, at, replace(FREE, cost=0.001))
    top = m.level[21:52, 32:].astype(float)  # bought at the close after the score, held until the close after the next one
    want = (top / top[0]).mean(1)
    assert b.returns[1:31, -1] == pytest.approx(want[1:] / want[:-1] - 1, rel=1e-5)
    assert b.traded[0] == pytest.approx(1) and b.traded[1, 0] == pytest.approx(2) and b.dates[0] == m.dates[21]  # the second score turns everything over
    assert b.side(net=True)[1] == pytest.approx(b.side()[1] - 0.002) and b.side("long") + b.side("short") == pytest.approx(b.side())


def test_weights_and_caps():
    g = np.array([[1] * 10 + [0] * 2]).astype(np.int8)
    traded = np.array([[100.0, *[1.0] * 9, 5, 5]])
    w = build.weigh(g, np.linspace(0, 1, 12)[None], traded, Recipe(groups=2, weight="traded", cap=0.2))
    assert w[0, :10].sum() == pytest.approx(1) and w[0, 0] == pytest.approx(0.2) and w[0, 1:10] == pytest.approx(0.8 / 9) and w[0, 10:].sum() == pytest.approx(1)


def test_a_planted_signal_is_found_and_noise_is_not():
    rng = np.random.default_rng(11)
    hidden = rng.permutation(np.linspace(-1, 1, 150))
    r = rng.normal(0, 0.015, (1500, 150)) + hidden * 0.0008
    m = made(100 * np.cumprod(1 + r, 0))
    at = build.changes(m.dates, "month")
    good = build.grouped(np.tile(hidden, (len(at), 1)), m, at, FREE)
    assert record.figures(good.side())["luck"] < 0.01 and record.rising(good.returns)[0] and np.nanmean(good.ic) > 0.05
    hits = sum(record.figures(build.grouped(rng.normal(size=(len(at), 150)), m, at, FREE).side())["luck"] < 0.05 for _ in range(100))
    assert hits <= 12  # five in a hundred by design


def test_taking_a_lean_out(world):
    at = np.array([600, 1200])
    s = scores.Scores(world, at)
    beta = s.window(252, scores.BETA)
    left = build.neutral(beta + np.random.default_rng(2).normal(0, 0.3, beta.shape), "beta", s)
    assert abs(np.corrcoef(statements.ranks(beta)[1], left[1])[0, 1]) < 1e-9
    inside = build.neutral(beta, "sector", s)
    assert [np.nanmean(inside[1, world.sectors == k]) for k in range(3)] == pytest.approx([0.5] * 3)


def test_quick_way_agrees_with_the_days(world):
    at = build.changes(world.dates, "month")
    at = at[at >= 260]
    score = scores.Scores(world, at).past(126, 21)
    b = build.grouped(score, world, at, FREE)
    gap, traded = build.quick(statements.ranks(score), build.between(world, at, 1), world.traded[at].astype(float), 5, "equal")
    ends = np.r_[b.starts[1:], len(b.dates) - 1]
    want = [np.prod(1 + b.returns[s + 1 : e + 1, -1]) - np.prod(1 + b.returns[s + 1 : e + 1, 0]) for s, e in zip(b.starts, ends, strict=True)]
    assert gap[: len(want)] == pytest.approx(want, abs=1e-6) and traded[1:-1] == pytest.approx(b.traded[1:, [0, -1]].sum(1)[: len(traded) - 2], abs=1e-3)


def test_figures():
    import statsmodels.api as sm

    r = np.random.default_rng(4).normal(0.0005, 0.01, 1000)
    f = record.figures(r)
    fit = sm.OLS(r, np.ones(1000)).fit(cov_type="HAC", cov_kwds={"maxlags": int(4 * 10 ** (2 / 9))})
    assert f["yearly"] == pytest.approx(r.mean() * 252) and (f["high"] - f["yearly"]) / 252 / 1.645 == pytest.approx(fit.bse[0], rel=1e-6)
    v = np.r_[1, np.cumprod(1 + r)]
    run = longest = 0
    for x, top in zip(v, np.maximum.accumulate(v), strict=True):
        run = 0 if x >= top else run + 1
        longest = max(longest, run)
    assert f["wait"] * 252 == pytest.approx(longest) and f["fall"] == pytest.approx((v / np.maximum.accumulate(v) - 1).min())


def test_place():
    r = np.zeros(800)
    r[100:105], r[-5:] = -0.02, -0.01
    p = record.place(r, pd.bdate_range("2020-01-01", periods=800), 5)
    assert p.now == pytest.approx(0.99**5 - 1) and p.since == "2020-05-28" and p.worse == 5 and p.of == 791


def test_average_link_holds_every_pair(world):
    from app.services.factor_lab.pages.now import _together

    own, group = np.asfortranarray(np.nan_to_num(world.r)), np.where(np.arange(120) < 20, 0, np.where(np.arange(120) >= 90, 4, 2))[None]
    c = np.corrcoef(own[638:701].T)
    want = np.mean([c[:20, :20][~np.eye(20, dtype=bool)].mean(), c[90:, 90:][~np.eye(30, dtype=bool)].mean()])
    assert _together(own, np.array([700]), group, 4)[0] == pytest.approx(want, abs=1e-5)


def test_statements_as_known(world, monkeypatch):
    t = pd.DataFrame({"ticker": ["N000"] * 4, "end": pd.to_datetime(["2016-12-31", "2017-12-31", "2017-12-31", "2018-12-31"]), "known": pd.to_datetime(["2017-02-15", "2018-02-15", "2018-11-01", "2019-02-15"]), "assets": [100.0, 120.0, 90.0, 180.0], "shares": [10.0, 10.0, 10.0, 9.0]})
    monkeypatch.setattr(statements, "table", lambda: t)
    at = world.dates.searchsorted(pd.to_datetime(["2017-01-10", "2018-02-14", "2018-03-01", "2018-12-03", "2019-06-03"]))
    f = statements.Statements(world, at)
    assert np.allclose(f("assets")[:, 0], [np.nan, 100, 120, 90, 180], equal_nan=True)  # as first filed, then as corrected
    assert f.growth("assets")[2, 0] == pytest.approx(0.2) and f.growth("assets")[4, 0] == pytest.approx(1.0) and np.isnan(f("assets")[:, 1]).all()
    assert f.value[4, 0] == pytest.approx(9 * world.close[at[4], 0], rel=1e-5)


def test_every_card_answers(client):
    got = client.get(f"{BASE}/features").json()["features"]
    assert [f["id"] for f in got] == ["fanow", "falibrary", "fafactor"]
    keys = [o["key"] for f in got for o in f["outputs"]]
    assert len(keys) == len(set(keys)) and all(len(o["how"]) > 20 and o["how"].endswith(".") for f in got for o in f["outputs"])
    for f in got:
        for key in ("mom_12", "jkp_usa:be_me") if f["id"] == "fafactor" else ("mom_12",):
            job = client.post(f"{BASE}/feature/{f['id']}/jobs", json={"payload": {"factor": key, "dollars": 0}}).json()
            for _ in range(200):
                now = client.get(f"{BASE}/jobs/{job['job_id']}").json()
                if now["status"] in ("completed", "failed"):
                    break
                import time

                time.sleep(0.1)
            assert now["status"] == "completed", now["error"]
            m, tables = now["result"]["meta"], now["result"]["tables"]
            assert m["headline"] and not {"f_crowd"} & set(m["refused"]) and (key != "mom_12" or not m["refused"]), m["refused"]
            fields = {o["key"]: o["fields"] for o in f["outputs"]}
            for k, rows in tables.items():
                assert rows and not set(fields[k]) - set(rows[0]), (k, set(fields[k]) - set(rows[0]))
    # a published factor has no names here, and says so
    assert "published by" in m["refused"]["fl_names"] and "fl_record" in m["detail"]


def test_settings_change_the_answer(client):
    ask = lambda card, payload=None, **o: client.post(f"{BASE}/ask/{card}", json={"page": "factor", "payload": {"factor": "mom_6", "dollars": 0, **(payload or {})}, "options": o}).json()
    assert len(ask("fl_groups")["tables"]["fl_groups"]) == 5 and len(ask("fl_groups", {"groups": 3})["tables"]["fl_groups"]) == 3
    assert "Fewer than" in ask("fl_groups", {"most": 20})["detail"]
    adds = ask("fl_adds", model="ff3")
    assert len(adds["tables"]["fl_adds"]) == 3 and adds["detail"]["fl_adds"]["left"] + sum(r["made"] for r in adds["tables"]["fl_adds"]) == pytest.approx(adds["detail"]["fl_adds"]["total"])
    assert client.post(f"{BASE}/ask/fl_groups", json={"page": "now"}).status_code == 404 and client.get(f"{BASE}/factors/nobody").status_code == 404
    found = client.get(f"{BASE}/factors?q=book").json()["factors"]
    assert {"book", "jkp_usa:be_me"} <= {f["key"] for f in found}


@pytest.mark.skipif(not (market.FILES / "french.parquet").exists() or not (market.FILES / "names.parquet").exists(), reason="needs the downloaded factor files")
def test_ours_move_with_the_published_ones():
    if len(market.market().names) < 1000:
        pytest.skip("needs a market of a thousand names")
    for key, least in (("mom_12", 0.9), ("near_high", 0.9), ("low_vol", 0.85), ("rev_long", 0.8)):
        b, s = build.one(key, Recipe()), published.twin(key)
        x, y = record.monthly(b.side(), b.dates), record.monthly(s.r, s.dates) if s.per_year == 252 else pd.Series(s.r, s.dates)
        assert pd.concat([x, y], axis=1, sort=True).dropna().corr().iloc[0, 1] > least, key


def test_luck_of_many_tries():
    r = np.random.default_rng(8).normal(0.0006, 0.01, 2520)
    assert record.deflated(r, 1) > record.deflated(r, 10) > record.deflated(r, 1000) and math.isfinite(record.error(r))


def test_indian_factors_are_judged_by_indian_ones(client):
    fake = published.table
    days = pd.bdate_range("2000-01-01", "2020-12-31")
    x = pd.DataFrame(np.random.default_rng(6).normal(0.0003, 0.008, (len(days), 5)), index=days, columns=["SMB", "HML", "WML", "MF", "RF"])
    months = record.monthly(x["WML"].to_numpy(), days)
    with pytest.MonkeyPatch.context() as p:
        p.setattr(published, "table", lambda g: {"india": x, "jkp_ind": pd.DataFrame({"be_me": 0.5 * months.to_numpy()}, index=months.index)}.get(g) if "ind" in g else fake(g))
        ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "factor", "payload": {"factor": "jkp_ind:be_me"}, "options": o}).json()
        got = {r["driver"]: r["beta"] for r in ask("fl_adds")["tables"]["fl_adds"]}
        assert got["India, momentum"] == pytest.approx(0.5) and abs(got["India, market"]) < 1e-9 and len(got) == 4
        assert ask("fl_where")["detail"]["fl_where"]["by"] == "years" and len(ask("fl_where", by="market")["tables"]["fl_where"]) >= 2
