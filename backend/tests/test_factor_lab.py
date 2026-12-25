"""Factors: every number against something independent: a case worked by hand, statsmodels, a planted signal, or the published series."""

from __future__ import annotations

import json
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
    monkeypatch.setattr(statements, "source", lambda: None)
    monkeypatch.setattr(market, "FILES", tmp_path)
    monkeypatch.setattr("app.services.factor_lab.pages.now.FILES", tmp_path)
    from app.services.factor_lab.core import combine, ideas
    from app.services.factor_lab.core import risk_model as R

    for name, what in (("market", lambda which="share": world), ("version", lambda: ("made",)), ("source", lambda: None)):
        monkeypatch.setattr(R, name, what)
    monkeypatch.setattr(combine, "source", lambda: None)
    monkeypatch.setattr("app.services.factor_lab.pages.watch.source", lambda: None)
    monkeypatch.setattr(ideas, "DB_PATH", tmp_path / "ideas.sqlite")
    monkeypatch.setattr("app.services.portfolio_v2.core.store.listing", list)
    R._MODELS.clear()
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
    monkeypatch.setattr(statements, "quoted", lambda: None)
    assert f.value[4, 0] == pytest.approx(9 * world.close[at[4], 0], rel=1e-5)
    months = world.dates.to_period("M").unique().to_timestamp()
    monkeypatch.setattr(statements, "quoted", lambda: pd.DataFrame({"N000": 50.0}, index=months))  # quoted at 50 at every month's end
    end = np.flatnonzero(world.dates < world.dates[at[4]].to_period("M").to_timestamp())[-1]
    assert f.value[4, 0] == pytest.approx(9 * 50 * world.close[at[4], 0] / world.close[end, 0], rel=1e-4)


def test_counts_filed_in_the_wrong_unit():
    m = 1e6
    grown = [10 * m, 25 * m, 60 * m, 150 * m, 400 * m]  # forty times as many, honestly
    x = pd.Series([100 * m, 101 * m, 102_000 * m, 103 * m, 104 * m, 30 * m, 31 * m, 32 * m, 33_000 * m, 34_000 * m, *grown, 3000.0, 3100, 3 * m])
    got = statements.honest(x, pd.Series(["A"] * 5 + ["B"] * 5 + ["C"] * 5 + ["D"] * 3))
    wrong = [2, 8, 9, 15, 16]
    assert got[wrong].isna().all() and got.drop(wrong).tolist() == x.drop(wrong).tolist()


def test_figures_that_cannot_be_right(tmp_path, monkeypatch):
    row = lambda i, **o: {"ticker": "A", "end": pd.Timestamp("2020-01-01") + pd.DateOffset(months=3 * i), "known": pd.Timestamp("2020-02-01") + pd.DateOffset(months=3 * i), "shares": 1e8, "assets": 5e9, "equity": 2e9, "revenue": 1e9, "gross_profit": 4e8, **o}
    t = pd.DataFrame([row(0), row(1, assets=5e6, equity=2e6), row(2), row(3, revenue=-1.0), row(4), row(5, gross_profit=2e9), row(6)])
    t.to_parquet(tmp_path / "statements.parquet")
    monkeypatch.setattr(statements, "FILED", tmp_path / "statements.parquet")
    monkeypatch.setattr(statements, "QUOTED", tmp_path / "none.parquet")
    assert [(x["end"], x["why"]) for x in statements.failed()] == [("2021-04-01", "Gross profit above sales"), ("2020-10-01", "Sales below zero"), ("2020-04-01", "Assets in the wrong unit")]
    got = statements.table()
    assert np.isnan(got["assets"][1]) and np.isnan(got["revenue"][3]) and np.isnan(got["gross_profit"][5]) and got["assets"][2] == 5e9


def test_every_card_answers(client):
    got = client.get(f"{BASE}/features").json()["features"]
    assert [f["id"] for f in got] == ["fanow", "falibrary", "fatest", "faexposure", "farisk", "facombine", "fahidden", "fafactor"]
    keys = [o["key"] for f in got for o in f["outputs"]]
    assert len(keys) == len(set(keys)) and all(len(o["how"]) > 20 and o["how"].endswith(".") for f in got for o in f["outputs"])
    for f in (x for x in got if x["id"] not in ("faexposure", "fahidden", "fatest", "farisk", "facombine")):  # these have their own tests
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
            assert m["headline"] and (key != "mom_12" or not set(m["refused"]) - {"f_cheap", "f_mine", "f_caught", "f_held", "fl_funds", "fl_world"}), m["refused"]  # these need company figures, a portfolio or other files
            fields = {o["key"]: o["fields"] for o in f["outputs"]}
            for k, rows in tables.items():
                assert k in ("f_news", "f_alerts", "fl_changed", "fl_jumps", "fl_failed", "fl_twin_why") or (rows and not set(fields[k]) - set(rows[0])), (k, set(fields[k]) - set(rows[0]))
    # a published factor has no names here, and says so
    assert "not one this app builds" in m["refused"]["fl_names"] and "fl_record" in m["detail"]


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


def walk(days: int = 1200, names: int = 60, factors: int = 3, seed: int = 21) -> tuple[np.ndarray, np.ndarray]:
    """Names moved by so many hidden factors, each stronger than the next, and by themselves."""
    rng = np.random.default_rng(seed)
    b = np.zeros((names, factors))
    b[:, 0] = rng.uniform(0.7, 1.3, names)
    for k in range(1, factors):
        b[(k - 1) * 20 : k * 20, k] = 1.0
    f = rng.normal(0, 0.01, (days, factors))
    return f @ b.T + rng.normal(0, 0.012, (days, names)), f


def test_hidden_factors_are_counted_and_found():
    from app.services.factor_lab.core import hidden as H

    r, f = walk()
    m = H.fit(r)
    n = H.count(m, 20)
    assert n.fair == n.bai_ng == 3 and n.textbook >= 3 and m.value.sum() == pytest.approx(60)
    left = f - m.moves[:, :3] @ np.linalg.lstsq(m.moves[:, :3], f, rcond=None)[0]
    assert (left.var(0) / f.var(0) < 0.15).all() and m.moves.std(0)[:3] == pytest.approx([1, 1, 1])
    assert np.abs(np.corrcoef(m.left(3).T)[np.triu_indices(60, 1)]).mean() < 0.05
    wide = H.fit(r[:40])  # fewer days than names gives the same factors by the shorter way
    direct = np.linalg.eigvalsh(np.cov(wide.x.T, bias=True))[::-1]
    assert wide.value[:10] == pytest.approx(direct[:10]) and H.repeated(r, m, 3, 20).min() > 0.9


def test_noise_with_wild_days_fools_only_the_textbook():
    from app.services.factor_lab.core import hidden as H

    rng = np.random.default_rng(5)
    wild = np.exp(np.cumsum(rng.normal(0, 0.12, 504)) * 0.5)
    r = rng.standard_t(4, (504, 120)) * (0.01 * wild / wild.mean())[:, None]  # no links at all, but calm and wild months
    n = H.count(H.fit(r), 20)
    assert n.fair <= 1 < n.textbook


def test_stretched_names_come_back():
    from app.services.factor_lab.core import hidden as H

    rng = np.random.default_rng(9)
    x = np.zeros((400, 30))
    for i in range(1, 400):
        x[i] = 0.9 * x[i - 1] + rng.normal(0, 0.01, 30)
    f = rng.normal(0, 0.01, 399)
    r = np.diff(x, axis=0) + f[:, None]
    s = H.stretch(r, f[:, None])
    assert np.nanmedian(s.half) == pytest.approx(-math.log(2) / math.log(0.9), rel=0.35)
    assert np.corrcoef(s.score, x[-1])[0, 1] > 0.8 and np.corrcoef(s.gap, -x[-1])[0, 1] > 0.8 and s.beta[0] == pytest.approx(np.ones(30), abs=0.15)
    good = H.trade(np.tile(r, (3, 1))[:1100], 1, 252, cost=0.0)
    noise = H.trade(rng.normal(0, 0.01, (1100, 30)), 1, 252, cost=0.0)
    assert record.figures(good.returns)["sharpe"] > 3 and abs(record.figures(noise.returns)["sharpe"]) < 1.6


def test_trading_sees_only_the_past():
    from app.services.factor_lab.core import hidden as H

    r = walk(500, 40, 2)[0]
    whole, cut = H.trade(r, 2, 252), H.trade(r[:420], 2, 252)
    assert np.allclose(whole.returns[: len(cut.returns)], cut.returns)


@pytest.fixture
def mine(client, world, monkeypatch):
    """A mix of two names of the made world, read as Portfolio reads prices."""
    from app.services.portfolio_v2.core import panel

    p = pd.DataFrame(world.close.astype(float), index=world.dates, columns=list(world.names))
    monkeypatch.setattr(panel, "prices", lambda refs, inside=(): p[refs])
    monkeypatch.setattr(panel, "known", lambda: set(world.names))
    monkeypatch.setattr(panel, "cash_returns", lambda days: np.zeros(len(days)))
    monkeypatch.setattr(panel, "label", lambda r: r)
    r = p.pct_change()
    french = pd.DataFrame({"Mkt-RF": r.mean(axis=1), "SMB": np.random.default_rng(1).normal(0, 0.004, len(r)), "Mom": r["N100"] - r["N003"], "RF": 0.0}).dropna()
    monkeypatch.setattr(published, "table", {"french": french}.get)
    return client, french, r


def test_exposure_by_hand(mine):
    import statsmodels.api as sm

    client, french, r = mine
    ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "exposure", "payload": {"list": "N100 60, N003 40", "model": "own", "factors": "french:Mkt-RF, french:SMB, french:Mom", "days": 1000}, "options": o}).json()
    got = ask("fe_returns")
    y = (0.6 * r["N100"] + 0.4 * r["N003"]).iloc[-1000:]
    x = french.iloc[-1000:][["Mkt-RF", "SMB", "Mom"]]
    f = sm.OLS(y.to_numpy(), sm.add_constant(x.to_numpy())).fit()
    rows, d = {q["key"]: q for q in got["tables"]["fe_returns"]}, got["detail"]["fe_returns"]
    assert [rows[f"french:{k}"]["beta"] for k in x] == pytest.approx(f.params[1:], rel=1e-3) and d["explained"] == pytest.approx(f.rsquared, rel=1e-3)
    assert d["left"] + sum(q["made"] for q in rows.values()) == pytest.approx(d["total"]) and sum(q["risk"] for q in rows.values()) + d["own_risk"] == pytest.approx(1)
    assert "Size (SMB)" in ask("fe_returns", choose=True)["detail"]["fe_returns"]["dropped"]
    parts = ask("fe_split", span="1")["tables"]["fe_split"]
    assert parts[-1]["made"] == pytest.approx(np.prod(1 + y.iloc[-252:]) - 1, rel=1e-3) and sum(q["made"] for q in parts[:-1]) == pytest.approx(parts[-1]["made"])
    styles = {q["key"]: q for q in ask("fe_styles", by="factor")["tables"]["fe_styles"]}
    holds = {(q["name"], q["key"]): q["place"] for q in ask("fe_styles", by="factor")["tables"]["fe_holds"]}
    by_theme = {q["key"]: q["mine"] for q in ask("fe_styles")["tables"]["fe_styles"]}
    assert by_theme["Reversal"] == pytest.approx((styles["rev_1m"]["mine"] + styles["rev_long"]["mine"]) / 2)
    assert styles["low_beta"]["mine"] == pytest.approx(0.6 * holds["N100", "low_beta"] + 0.4 * holds["N003", "low_beta"]) and holds["N100", "low_beta"] < 40 < holds["N003", "low_beta"]
    assert ask("fe_both")["detail"]["fe_both"]["of"] >= 15 and len(ask("fe_time", window=252)["tables"]["fe_time"]) > 100
    assert "Could not read" in client.post(f"{BASE}/ask/fe_returns", json={"page": "exposure", "payload": {"list": "N1 a b"}}).json()["detail"]


def test_hidden_page_answers(client):
    got = client.post(f"{BASE}/feature/fahidden/jobs", json={"payload": {"many": 100, "days": 504}}).json()
    import time

    for _ in range(300):
        now = client.get(f"{BASE}/jobs/{got['job_id']}").json()
        if now["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert now["status"] == "completed", now.get("error")
    r = now["result"]
    assert now["status"] == "completed" and set(r["meta"]["refused"]) <= {"fh_priced", "fh_groups", "fh_named"} and r["meta"]["detail"]["fh_strength"]["fair"] == 1  # the made world has a market and nothing else
    assert r["tables"]["fh_what"][0]["name"] == "The market" and "stand above noise" in r["meta"]["headline"]


# --- Test: a factor of the reader's own --------------------------------------


@pytest.fixture
def desk(client, tmp_path, monkeypatch):
    from app.services.factor_lab.core import ideas, own

    monkeypatch.setattr(ideas, "DB_PATH", tmp_path / "ideas.sqlite")
    monkeypatch.setattr(own, "market", market.market)
    monkeypatch.setattr(own, "version", market.version)
    own._MADE.clear()
    ideas._file.cache_clear()
    yield client
    own._MADE.clear()


def asked(client, payload: dict, card: str, **o) -> dict:
    r = client.post(f"{BASE}/ask/{card}", json={"page": "test", "payload": {"dollars": 0, "cost": 0, **payload}, "options": o}).json()
    assert "tables" in r, r
    return r


def test_a_formula_is_the_factor_it_spells(desk, world):
    from app.services.factor_lab.core import own
    from app.services.factor_lab.core.own import Design, Part

    r = Recipe(dollars=0)
    lib, text = own.make(Design((Part("lib", "mom_12"),), r)).built, own.make(Design((Part("formula", "delay(close, 21) / delay(close, 252) - 1"),), r)).built
    assert np.allclose(lib.side()[-1000:], text.side()[-1000:]) and np.allclose(lib.side(), build.build(["mom_12"], r)["mom_12"].side())
    turned = own.make(Design((Part("lib", "mom_12", -1),), r)).built
    assert np.allclose(turned.side(), -lib.side(), atol=5e-4)  # the edges of groups fall one name apart
    for bad, why in (("close[1]", "Look-ahead"), ("5", "same number"), ("nothing(close)", "formula")):
        with pytest.raises(ValueError, match=why):
            own.make(Design((Part("formula", bad),), r))


def test_steps_by_hand():
    from app.services.factor_lab.core import own
    from app.services.factor_lab.core.own import Design

    x = np.array([[1.0, 2, 3, 4, 100], [5, np.nan, 7, 8, 9]])
    ok, days = np.ones(x.shape, bool), np.array([0, 30])
    assert own.trimmed(x, Design((), trim="mad", trim_sd=3))[0, 4] == pytest.approx(3 + 3 * 1.4826)
    assert own.trimmed(x, Design((), trim="sd", trim_sd=1))[0, 4] == pytest.approx(22 + np.std(x[0]))
    assert own.trimmed(x, Design((), trim="share", trim_share=0.25))[0].tolist() == [2, 2, 3, 4, 4]
    assert own.fill(x, ok, "last", days, 63, np.zeros(5, int))[1, 1] == 2 and np.isnan(own.fill(x, ok, "last", days, 20, np.zeros(5, int))[1, 1])
    assert own.fill(x, ok, "sector", days, 63, np.array([0, 0, 0, 1, 1]))[1, 1] == 6  # the middle of 5 and 7
    assert own.standard(x)[0] == pytest.approx((x[0] - 22) / x[0].std())
    assert own.smoothed(np.array([[1.0], [3.0]]), np.array([0, 21]), 21)[1, 0] == pytest.approx(2)
    assert own.shifts("month", 3) == [0, 7, 14] and own.shifts("day", 1) == [0]
    assert build.edges(np.arange(10.0)[None], np.r_[np.ones(5), np.full(5, 9.0)][None], 2)[0].tolist() == [0] * 7 + [1] * 3  # the large half has its middle at 7


def test_leans_are_gone_both_ways(world):
    from app.services.factor_lab.core import own
    from app.services.factor_lab.core.own import Design

    at = np.array([700, 1200])
    s = scores.Scores(world, at)
    beta = s.window(252, scores.BETA)
    x = own.scaled(beta + np.random.default_rng(2).normal(0, 0.3, beta.shape), "z", world.sectors)
    line = own.taken_out(x, Design((), out="all"), s, None, np.isfinite(x))
    assert abs(np.corrcoef(statements.ranks(beta)[1], line[1])[0, 1]) < 1e-9 and [line[1, world.sectors == k].mean() for k in range(3)] == pytest.approx([0] * 3, abs=1e-9)
    groups = own.taken_out(x, Design((), out="beta", how="groups"), s, None, np.isfinite(x))
    assert abs(np.corrcoef(beta[1], groups[1])[0, 1]) < 0.15 < np.corrcoef(beta[1], x[1])[0, 1]


@pytest.mark.parametrize("mix", ["rank", "ic", "adds", "steps"])
def test_no_design_sees_the_future(world, monkeypatch, mix):
    from app.services.factor_lab.core import own
    from app.services.factor_lab.core.own import Design, Part

    d = Design((Part("lib", "mom_6"), Part("lib", "low_vol"), Part("formula", "zscore(roc(close, 20))")), Recipe(dollars=0, weight="score", breaks="large"), mix, "last", trim="mad", out="all", smooth=21)
    cut = made(world.close[:1101].astype(float), sectors=3)
    at = build.changes(cut.dates, "month")
    at = at[at >= 60]
    whole, part = own.prepare(d, world, at, own.no_files)[0], own.prepare(d, cut, at, own.no_files)[0]
    assert np.isfinite(part[-1]).any() and np.allclose(whole, part, equal_nan=True)


def test_random_factors_and_a_real_one():
    from app.services.factor_lab.core import own

    rng = np.random.default_rng(4)
    group = np.tile(np.repeat(np.arange(5), 20), (120, 1))
    noise = rng.normal(0, 0.05, group.shape)
    mine, others = own.by_chance(group, noise + 0.01 * (group == 4), 4, 1000)
    assert mine == pytest.approx((noise + 0.01 * (group == 4))[:, 80:].mean(1) - noise[:, :20].mean(1))
    s = others.mean(1) / others.std(1)
    assert abs(s.mean()) < 0.02 and (s < mine.mean() / mine.std()).mean() > 0.99
    # a factor of random numbers beats 95 in 100 random ones five times in a hundred, not more
    hits = 0
    for k in range(200):
        mine, others = own.by_chance(group, rng.normal(0, 0.05, group.shape), 4, 200, seed=k)
        hits += (others.mean(1) / others.std(1) < mine.mean() / mine.std()).mean() > 0.95
    assert hits <= 20


def test_every_test_card_answers(desk, world):
    mine = {"parts": "mom_12, low_vol 2", "formula": "0 - roc(close, 21)", "mix": "ic", "have": "mom_6, rev_1m"}
    keys = {"ft_verdict", "ft_groups", "ft_growth", "ft_steps", "ft_random", "ft_alike", "ft_adds", "ft_names", "ft_agree", "ft_smooth", "ft_days", "ft_two", "ft_mixes", "ft_many"}
    got = {k: asked(desk, mine, k, **({"list": "all"} if k == "ft_many" else {"shown": 5000} if k == "ft_names" else {})) for k in keys}
    fields = {o["key"]: o["fields"] for f in desk.get(f"{BASE}/features").json()["features"] if f["id"] == "fatest" for o in f["outputs"]}
    for k, r in got.items():
        for t, rows in r["tables"].items():
            assert rows and not set(fields[t]) - set(rows[0]), (k, t)
    names = got["ft_names"]
    assert names["detail"]["ft_names"]["all"] == pytest.approx(sum(r["made"] for r in names["tables"]["ft_names"])) and names["detail"]["ft_names"]["without"] < names["detail"]["ft_names"]["all"]
    assert len(got["ft_mixes"]["tables"]["ft_mixes"]) == 5 + 3 and got["ft_two"]["detail"]["ft_two"]["of"] == 5
    assert "nothing to be put together" in desk.post(f"{BASE}/ask/ft_mixes", json={"page": "test", "payload": {"dollars": 0}}).json()["detail"]
    copy = asked(desk, {"formula": "delay(close, 21) / delay(close, 252)", "parts": " ;"}, "ft_alike")["detail"]["ft_alike"]
    assert copy["closest"] == "Momentum, 12 months" and copy["by"] > 0.99  # the same thing under another name


def test_verdicts():
    from app.services.factor_lab.pages.trial import verdict

    j = lambda yearly=0.08, net=0.07, luck=0.001, sure=0.99, near=0.2: {"gross": {"yearly": yearly}, "net": {"yearly": net, "luck": luck}, "near": {"name": "Value", "together": near}, "sure": sure, "tries": 3}
    assert [verdict(x, f)[0] for x, f in ((j(), []), (j(), ["Worked in both halves"]), (j(sure=0.8), []), (j(near=-0.9), []), (j(net=-0.01), []), (j(luck=0.2), []), (j(yearly=-0.1), []))] == ["Works", "Shaky", "Too weak to tell", "A copy", "Gone after costs", "Too weak to tell", "Loses"]


def test_tries_versions_and_following(desk):
    import time

    def run(**p):
        got = desk.post(f"{BASE}/feature/fatest/jobs", json={"payload": {"dollars": 0, **p}}).json()
        for _ in range(600):
            now = desk.get(f"{BASE}/jobs/{got['job_id']}").json()
            if now["status"] in ("completed", "failed"):
                break
            time.sleep(0.1)
        assert now["status"] == "completed", now["error"]
        return now["result"]["meta"]["detail"]["ft_verdict"]

    first, again, other = run(), run(have="low_vol"), run(groups=3)
    assert [first["tries"], again["tries"], other["tries"]] == [1, 1, 2]  # what it is judged against is not another factor
    kept = desk.post(f"{BASE}/ideas", json={"name": " Mine ", "payload": {"groups": 3}}).json()
    assert kept["name"] == "Mine" and kept["tries"] == 2 and run()["tries"] == 1  # the tries go with the idea, and the next one starts afresh
    more = desk.put(f"{BASE}/ideas/{kept['id']}", json={"payload": {"groups": 10, "idea": kept["id"]}}).json()
    assert more["version"] == 2 and more["versions"][0]["changed"] == [{"key": "groups", "was": 3, "now": 10}]
    assert desk.put(f"{BASE}/ideas/{kept['id']}", json={"payload": {"groups": 10}}).json()["version"] == 2  # nothing changed, no version
    assert desk.post(f"{BASE}/ideas/{kept['id']}/freeze").json()["frozen"] and desk.put(f"{BASE}/ideas/{kept['id']}", json={"payload": {"groups": 4}}).status_code == 409
    assert "not in the prices yet" in desk.post(f"{BASE}/ask/ft_since", json={"page": "test", "payload": {"dollars": 0, "idea": kept["id"]}}).json()["detail"]
    from app.services.factor_lab.core import ideas

    with ideas.db() as con:
        con.execute("UPDATE ideas SET frozen = ?", (pd.Timestamp("2020-01-06").timestamp(),))
    assert asked(desk, {"idea": kept["id"]}, "ft_since")["detail"]["ft_since"]["days"] > 100
    desk.delete(f"{BASE}/ideas/{kept['id']}")
    assert desk.get(f"{BASE}/ideas").json()["ideas"] == [] and desk.post(f"{BASE}/ideas/{kept['id']}/restore").status_code == 200
    assert desk.post(f"{BASE}/ideas", json={"name": " ", "payload": {}}).status_code == 422


def test_scores_from_a_file(desk, world):
    rng, days = np.random.default_rng(3), world.dates[::21]
    x = pd.DataFrame(rng.normal(size=(len(days), 40)), index=days, columns=list(world.names[:40]))
    long = x.rename_axis("Date").reset_index().melt("Date", var_name="Ticker", value_name="Score")
    long["Date"] = long["Date"].dt.strftime("%Y-%m-%d")
    text = long.to_csv(index=False) + "2020-01-01,NOBODY,1\nnever,N001,2\n2020-01-02,N001,high\n"
    a = desk.post(f"{BASE}/files", files={"file": ("a.csv", text.encode())}).json()
    assert a["kind"] == "scores" and a["names"] == 40 and a["problem_count"] == 3 and a["problems"][0]["row"] == len(long) + 2 and "NOBODY" in a["problems"][0]["why"]
    b = desk.post(f"{BASE}/files", files={"file": ("b.csv", x.rename_axis("Date").to_csv().encode())}).json()
    ask = lambda f: asked(desk, {"parts": " ;", "file": f["id"]}, "ft_groups")["tables"]["ft_groups"]
    assert b["rows"] == a["rows"] and [r["yearly"] for r in ask(a)] == pytest.approx([r["yearly"] for r in ask(b)])
    r = desk.post(f"{BASE}/files", files={"file": ("r.csv", b"Month,Return\n2020-01-31,1.5%\n2020-02-29,-0.5%\n")}).json()
    assert r["kind"] == "returns" and r["rows"] == 2
    from app.services.factor_lab.core import ideas

    assert ideas.file(r["id"])["score"].tolist() == [0.015, -0.005]
    assert "No column holds dates" in desk.post(f"{BASE}/files", files={"file": ("c.csv", b"a,b\nx,y\nz,w\n")}).json()["detail"]


def test_handed_to_the_other_labs(desk, world, monkeypatch, tmp_path):
    from app.services.factor_lab import send
    from app.services.factor_lab.core import own
    from app.services.factor_lab.core.own import Design, Part

    r = Recipe(dollars=0)
    for key, text in send.SPELLED.items():  # what Studio is told is the same ranking
        a, b = own.make(Design((Part("lib", key),), r)), own.make(Design((Part("formula", text),), r))
        x, y = statements.ranks(a.score[-1:])[0], statements.ranks(b.score[-1:])[0]
        both = np.isfinite(x) & np.isfinite(y)
        assert both.sum() > 100 and np.corrcoef(x[both], y[both])[0, 1] > 0.97, key
    held = send.buys({"parts": "mom_12", "dollars": 0})
    assert len(held) == 24 and sum(w for _, w in held) == pytest.approx(1)
    csv = desk.post(f"{BASE}/scores", json={"to": "portfolio", "payload": {"dollars": 0}}).text.splitlines()
    assert csv[0].startswith("name,") and len(csv) == 121
    from app.services.studio_v3.core import store as studio

    monkeypatch.setattr(studio, "DB_PATH", tmp_path / "studio.sqlite")
    got = desk.post(f"{BASE}/send", json={"to": "studio", "name": "M", "payload": {"parts": "mom_12, low_vol -1", "neutral": "sector"}}).json()
    spec = studio.get(got["strategy"])
    assert "what is taken out" in got["said"] and "rank" in str(spec)
    assert "cannot be written" in desk.post(f"{BASE}/send", json={"to": "studio", "payload": {"parts": "mom_left"}}).json()["detail"]


def test_weights_by_value(desk, world, monkeypatch):
    from app.services.factor_lab.core import own
    from app.services.factor_lab.core.own import Design, Part

    d = Design((Part("lib", "low_vol"),), Recipe(dollars=0, weight="value"))
    monkeypatch.setattr(own, "source", lambda: None)
    with pytest.raises(ValueError, match="company figures"):
        own.make(d)
    own._MADE.clear()
    big = np.where(np.arange(120) == 0, 1e12, 1.0)
    monkeypatch.setattr(own, "source", lambda: "made")
    monkeypatch.setattr(own, "Statements", type("S", (), {"__init__": lambda s, m, at: setattr(s, "value", np.tile(big, (len(at), 1)))}))
    b = own.make(d).built
    k = int(np.flatnonzero(b.group[:, 0] == 4)[3])  # a change at which the giant is bought: the group is that name alone
    s = b.starts[k] + len(world.dates) - len(b.dates)
    assert b.returns[b.starts[k] + 1, 4] == pytest.approx(world.r[s + 1, 0], abs=1e-6)


# --- Risk model ----------------------------------------------------------------


@pytest.fixture(scope="module")
def ruled():
    """200 names for eight years ruled by a market, three sectors and beta, whose returns are known, and by themselves. Swings double half way."""
    rng, t, n = np.random.default_rng(17), 2016, 200
    loud = np.where(np.arange(t) < t // 2, 1.0, 2.0)[:, None]
    beta = rng.permutation(np.linspace(0.5, 1.5, n))
    mk = rng.normal(0.0003, 0.008, (t, 1)) * loud
    sec = rng.normal(0, 0.005, (t, 3)) * loud
    own = np.exp(rng.normal(np.log(0.012), 0.3, n))
    r = mk * beta + sec[:, np.arange(n) % 3] + rng.normal(0, 1, (t, n)) * own * loud
    return made(100 * np.cumprod(1 + r, 0), sectors=3), mk[:, 0], sec


@pytest.fixture
def modelled(ruled, monkeypatch):
    from app.services.factor_lab.core import risk_model as R

    monkeypatch.setattr(R, "source", lambda: None)
    return R.make(R.Spec(styles=("beta", "momentum"), dollars=0), ruled[0]), ruled


def test_factor_returns_are_found(modelled):
    o, (_, mk, sec) = modelled
    f = o.f[o.begin :]
    assert o.names == ["Market", "S0", "S1", "S2", "Beta", "Momentum"]
    assert np.corrcoef(f[:, 0], mk[o.begin :] + sec[o.begin :].mean(1))[0, 1] > 0.97
    apart = sec[o.begin :] - sec[o.begin :].mean(1, keepdims=True)
    assert min(np.corrcoef(f[:, 1 + k], apart[:, k])[0, 1] for k in range(3)) > 0.9
    assert np.corrcoef(f[:, 4], mk[o.begin :])[0, 1] > 0.9  # high beta gains with the market
    size = np.array([(o.size[-1] * (o.m.sectors == k)).sum() for k in range(3)])
    assert o.f[-1, 1:4] @ size == pytest.approx(0, abs=1e-10 * size.sum())  # sectors add to nothing against the market
    clear = (np.abs(o.sure[o.begin :]) > 2).mean(0)
    assert clear[0] > 0.8 and clear[5] < 0.12  # momentum was never there: near one day in twenty


def test_one_day_by_statsmodels(modelled):
    import statsmodels.api as sm

    o, (m, *_) = modelled
    d = len(m.dates) - 1
    a = o.change(d - 1)
    x, w = o.exposures(a), np.sqrt(o.size[a])
    size = np.array([(o.size[a] * (m.sectors == k)).sum() for k in range(3)])
    free = np.column_stack([x[:, 0], x[:, 1] - size[0] / size[2] * x[:, 3], x[:, 2] - size[1] / size[2] * x[:, 3], x[:, 4:]])
    fit = sm.WLS(m.r[d].astype(float), free, weights=w).fit()
    assert o.f[d, [0, 1, 2, 4, 5]] == pytest.approx(fit.params, rel=1e-4, abs=1e-8) and o.sure[d, [0, 1, 2, 4, 5]] == pytest.approx(fit.tvalues, rel=1e-3)
    assert o.left[d] == pytest.approx(fit.resid, abs=1e-6)


def test_forecasts_are_right_where_the_truth_is_known(modelled):
    from app.services.factor_lab.core import risk_model as R

    o, _ = modelled
    days = R.periods(o, warm=252)
    kinds, give = R.sample_mixes(o, 30)
    rec = R.follow(o, o.forecasts(days), give)
    b, band = rec.bias(), 1.96 * np.sqrt(2 / len(days))
    mean = {k: np.sqrt(np.nanmean(b[[i for i, x in enumerate(kinds) if x == k]] ** 2)) for k in R.KINDS}
    assert all(abs(v - 1) < band + 0.05 for v in mean.values()), mean
    plain = R.follow(o, o.forecasts(days, regime=False, mixes=False), give)
    after = (days > 1008) & (days < 1008 + 126)  # just after swings doubled the correction must help
    assert rec.loss(after).mean() < plain.loss(after).mean()


def test_forecasts_see_only_the_past(modelled, ruled, monkeypatch):
    from app.services.factor_lab.core import risk_model as R

    o, (m, *_) = modelled
    cut = made(m.close[:1501].astype(float), sectors=3)
    short = R.make(R.Spec(styles=("beta", "momentum"), dollars=0), cut)
    a, b = o.forecasts(np.array([1490])), short.forecasts(np.array([1490]))
    assert np.allclose(a.cov, b.cov) and np.allclose(a.own, b.own, equal_nan=True)


def test_undoing_a_covariance_without_building_it():
    from app.services.factor_lab.core import risk_model as R

    rng = np.random.default_rng(1)
    x, own, a = rng.normal(size=(30, 4)), rng.uniform(1, 2, 30), rng.normal(size=(4, 6))
    cov, want = a @ a.T, rng.normal(size=(3, 30))
    whole = x @ cov @ x.T + np.diag(own)
    assert R.solve(x, cov, own, want) == pytest.approx(np.linalg.solve(whole, want.T).T, rel=1e-6)
    lifted = R.for_mixes(cov[None], 60)[0]
    old, new = np.linalg.eigvalsh(cov), np.linalg.eigvalsh(lifted)
    assert new[0] > old[0] and new[-1] == pytest.approx(old[-1], rel=0.15)  # the smallest directions are the ones lifted


def test_pulling_own_risk():
    from app.services.factor_lab.core import risk_model as R

    var = np.full((1, 100), 0.0004)
    var[0, 0], count = 0.0100, np.full((1, 100), 1000.0)
    young = count.copy()
    young[0, 0] = 21
    old, new = R.pulled(var, count, np.ones((1, 100)) * np.arange(1, 101), 84), R.pulled(var, young, np.ones((1, 100)) * np.arange(1, 101), 84)
    assert 0.0004 < new[0, 0] < old[0, 0] < 0.01 and old[0, 50] == pytest.approx(0.0004)


@pytest.fixture
def risky(mine, world, monkeypatch):
    from app.services.factor_lab.core import risk_model as R

    for name, what in (("market", lambda which="share": world), ("version", lambda: ("made",)), ("source", lambda: None)):
        monkeypatch.setattr(R, name, what)
    R._MODELS.clear()
    yield mine[0]
    R._MODELS.clear()


def test_risk_page_adds_up(risky):
    payload = {"list": "N100 60, N003 40", "dollars": 0}
    ask = lambda card, **o: risky.post(f"{BASE}/ask/{card}", json={"page": "risk", "payload": payload, "options": o}).json()
    now = ask("fr_now", count=40)
    rows, d = now["tables"]["fr_now"], now["detail"]["fr_now"]
    assert sum(r["share"] for r in rows) == pytest.approx(1) and sum(r["swing"] for r in rows) == pytest.approx(d["yearly"])
    a = ask("fr_shock", moves="Market -10", follow=False)
    by = {r["name"]: r for r in a["tables"]["fr_shock_by"]}
    assert a["detail"]["fr_shock"]["total"] == pytest.approx(-0.1 * by["Market"]["exposure"]) and sum(r["made"] for r in a["tables"]["fr_shock"]) == pytest.approx(a["detail"]["fr_shock"]["total"])
    back = ask("fr_back", loss=0.1)["tables"]["fr_back"]
    assert sum(r["made"] for r in back) == pytest.approx(-0.1, abs=2e-3)
    for card in ("fr_right", "fr_check", "fr_models", "fr_explains", "fr_misses", "fr_past", "fr_days", "fr_budget"):
        got = ask(card, **({"names": 40} if card == "fr_models" else {}))
        assert "tables" in got, (card, got)
    assert "Could not read" in ask("fr_shock", moves="Luck 5")["detail"] and "No style" in risky.post(f"{BASE}/ask/fr_now", json={"page": "risk", "payload": {**payload, "styles": "luck"}}).json()["detail"]
    over = ask("fr_budget", budget="Market 1, Own 100")["tables"]["fr_budget"]
    assert [r["over"] for r in over] == [True, False]
    for what, columns in (("exposures", 9), ("covariance", 13), ("own", 3), ("returns", 9)):
        text = risky.post(f"{BASE}/model/{what}", json={"payload": payload}).text.splitlines()
        assert text[0].startswith(f"# {what}, prices to") and len(text) > 10 and len(text[1].split(",")) >= columns


# --- Combine -------------------------------------------------------------------


def mixed(r: np.ndarray, start: str = "1990-01-01"):
    from app.services.factor_lab.core import combine as K

    t = pd.DataFrame(r, pd.bdate_range(start, periods=len(r)), [f"f{i}" for i in range(r.shape[1])])
    month = t.index.to_period("M")
    return K.Panel(list(t.columns), list(t.columns), t, 252, np.flatnonzero(month[1:] != month[:-1]))


def test_a_run_by_hand():
    from app.services.factor_lab.core import combine as K

    p = mixed(np.random.default_rng(1).normal(0.0002, 0.01, (1300, 2)))
    w = np.tile([0.5, 0.5], (len(p.ends), 1))
    w[40] = [1.0, 0.0]
    q = K.run(p, w, late=1, cost=0.001)
    x, a, b = p.r.to_numpy(), p.ends[40] + 2, p.ends[41] + 2  # known at the month's last close, traded at the next, earning from the day after that
    first = p.ends[K.WARM] + 2
    assert q.gross[a - first : b - first] == pytest.approx(x[a:b, 0]) and q.gross[a - first - 1] == pytest.approx(x[a - 1].mean())
    assert q.gross[a - first] - q.r[a - first] == pytest.approx(2 * 1.0 * 0.001) and q.r[5] == q.gross[5]


@pytest.mark.parametrize("rule", ["momentum", "swings", "season"])
def test_no_timing_sees_the_future(rule):
    from app.services.factor_lab.core import combine as K

    r = np.random.default_rng(2).normal(0.0002, 0.01, (3800, 3))
    whole, part = mixed(r), mixed(r[:3001])
    n = len(part.ends)
    assert np.allclose(K.tilts(whole, rule)[0][:n], K.tilts(part, rule)[0]) and np.ptp(K.tilts(whole, rule)[0]) > 0.5
    for how in ("equal", "swings", "risk", "least"):
        assert np.allclose(K.fixed(whole, how)[:n], K.fixed(part, how)), how
    base = K.fixed(whole, "equal")
    assert np.allclose(K.same_risk(whole, base * K.tilts(whole, rule)[0], base)[:n], K.same_risk(part, base[:n] * K.tilts(part, rule)[0], base[:n]))


def test_timing_wins_only_where_there_is_something_to_time():
    from app.services.factor_lab.core import combine as K

    rng = np.random.default_rng(5)
    noise = rng.normal(0.0002, 0.005, (9000, 4))
    slow = np.repeat(rng.choice([-1, 1], (9000 // 500, 4)), 500, 0) * 0.0006  # each factor good for two years, then bad
    lead = {}
    for name, r in (("noise", noise), ("slow", noise + slow)):
        p = mixed(r)
        w = K.fixed(p, "equal")
        a, b = K.run(p, K.same_risk(p, w * K.tilts(p, "momentum")[0], w), cost=0), K.run(p, w, cost=0)
        d = (a.r * b.r.std() / a.r.std() - b.r).reshape(-1)
        d = d[: len(d) // 21 * 21].reshape(-1, 21).sum(1)
        lead[name] = K.by_luck(np.column_stack([d, rng.normal(0, d.std(), (len(d), 4))]), draws=500)
    assert lead["slow"][1][0] < 0.02 and 0.1 < lead["noise"][0][0] <= lead["noise"][1][0]  # and picking the best of five makes luck likelier


def test_what_a_trade_costs():
    from app.services.factor_lab.core import combine as K

    one = lambda size, traded, swing: float(K.cost_of(np.array([size]), np.array([traded]), np.array([swing]))[0]) * 1e4
    assert one(0, 40e6, 0.02) == pytest.approx(8.21) and one(0.4e6, 40e6, 0.02) == pytest.approx(8.21 + 2.50)
    assert one(0, 8 * 40e6, 0.02) == pytest.approx(8.21 / 2) and one(8 * 0.4e6, 8 * 40e6, 0.02) == pytest.approx(8.21 / 2 + 2 * 2.50)
    assert 0.5 < one(1e4, 1e10, 0.017) < 3 and 20 < one(1e4, 1e6, 0.03) < 60  # a giant and a small one


@pytest.fixture
def blender(risky, desk, world, monkeypatch):
    from app.services.factor_lab.core import combine as K
    from app.services.portfolio_v2.core import panel

    monkeypatch.setattr(K, "source", lambda: None)
    monkeypatch.setattr(panel, "dollars_traded", lambda refs, days=60: np.full(len(refs), 1e8))
    return risky


def test_combine_page_answers(blender, world):
    payload = {"factors": "mom_6, little_traded, rev_1m", "since": 1926, "money": 1_000_000}
    ask = lambda card, **o: blender.post(f"{BASE}/ask/{card}", json={"page": "combine", "payload": payload, "options": o}).json()
    mix = ask("fc_mix")
    assert "tables" in mix, mix
    assert sum(r["weight"] for r in mix["tables"]["fc_weights"]) == pytest.approx(1) and sum(r["risk"] for r in mix["tables"]["fc_weights"]) == pytest.approx(1)
    timing = ask("fc_timing")["detail"]["fc_timing"]
    assert timing["of"] + len(timing["lost"]) == 6 and "Cheapness" in timing["lost"]
    ev = ask("fc_events", what="own", dates="2018-01-02, 2019-06-03", factor="mom_6", months=3)
    b = build.build(["mom_6"], Recipe())["mom_6"]
    r = pd.Series(b.side(net=True), b.dates)
    i = r.index.searchsorted(pd.Timestamp("2018-01-02"), side="right")
    assert ev["tables"]["fc_cases"][0]["after"] == pytest.approx(r.iloc[i : i + 63].sum()) and ev["tables"]["fc_cases"][0]["before"] == pytest.approx(r.iloc[i - 63 : i].sum())
    for card in ("fc_swings", "fc_order", "fc_money"):
        got = ask(card)
        assert "tables" in got, (card, got)
    assert "not on this computer" in ask("fc_economy")["detail"] and "two to fifteen" in blender.post(f"{BASE}/ask/fc_mix", json={"page": "combine", "payload": {"factors": "mom_6"}}).json()["detail"]


def test_names_keep_the_limits(blender, world):
    ask = lambda card, **o: blender.post(f"{BASE}/ask/{card}", json={"page": "combine", "payload": {"factors": "mom_6, low_vol", "money": 1_000_000}, "options": o}).json()
    for mode, net, gross in (("long", 1, 1), ("some", 1, 1.6), ("neutral", 0, 2)):
        got = ask("fc_hold", mode=mode, most=0.05, sector=0.02, apart=0.04)
        w = np.array([r["weight"] for r in got["tables"]["fc_hold"]])
        by = pd.DataFrame(got["tables"]["fc_hold"]).groupby("sector")["weight"].sum()
        assert w.sum() == pytest.approx(net, abs=2e-3) and np.abs(w).sum() <= gross + 2e-3 and np.abs(w).max() <= 0.05 + 1e-6, mode
        assert (w.min() >= 0) == (mode == "long") and got["detail"]["fc_hold"]["far"] == pytest.approx(0.04, rel=0.05), mode
        assert mode != "neutral" or by.abs().max() <= 0.02 + 1e-4  # each sector as much bought as sold
    modes = {r["mode"]: r["reach"] for r in got["tables"]["fc_modes"]}
    assert modes["Long only"] < modes["130/30"] <= 1.001 and all(r["lean"] > 0 for r in ask("fc_hold")["tables"]["fc_lean"])
    o = ask("fc_orders")
    d, rows = o["detail"]["fc_orders"], o["tables"]["fc_orders"]
    assert all(r["side"] == "Buy" and r["shares"] == int(r["shares"]) for r in rows) and d["buys"] + d["cost"] + d["cash"] == pytest.approx(1_000_000)


# --- Exposure on the risk model ------------------------------------------------


def test_exposure_adds_up_every_way(risky, world):
    payload = {"list": "N100 60, N003 25, N050 15"}
    ask = lambda card, **o: risky.post(f"{BASE}/ask/{card}", json={"page": "exposure", "payload": payload, "options": o}).json()
    rows = {r["name"]: r["made"] for r in ask("fe_ledger", span="1")["tables"]["fe_ledger"]}
    j, w = [100, 3, 50], np.array([0.6, 0.25, 0.15])
    r = world.r[-252:][:, j].astype(float) @ w
    assert rows["In all"] == pytest.approx(np.prod(1 + r) - 1, rel=1e-6) and sum(v for k, v in rows.items() if k != "In all") == pytest.approx(rows["In all"], abs=1e-3)
    line = ask("fe_ledger", span="1")["tables"]["fe_ledger_line"][-1]
    assert line["market"] + line["sectors"] + line["styles"] + line["own"] == pytest.approx(line["total"]) == pytest.approx(rows["In all"], rel=1e-6)
    names = ask("fe_names")
    assert sum(q["risk"] for q in names["tables"]["fe_names"]) == pytest.approx(1) and all(q["factors"] + q["own"] == pytest.approx(q["risk"]) for q in names["tables"]["fe_names"])
    inside = ask("fe_sector")
    d = inside["detail"]["fe_sector"]
    assert sum(q["adds"] for q in inside["tables"]["fe_sector"] if q["factor"] == d["factor"]) == pytest.approx(d["lean"])
    bets = ask("fe_bets", meant="Beta")
    lean = {q["name"]: q for q in bets["tables"]["fe_bets"]}
    assert lean["Beta"]["meant"] and sum(q["risk"] for q in lean.values()) == pytest.approx(1, abs=0.05)
    assert abs(lean[d["factor"]]["exposure"] - d["lean"]) < 1e-6 if d["factor"] in lean else True
    moved = ask("fe_moved", days=252)["tables"]["fe_moved"]
    assert all(q["prices"] + q["trades"] + q["scores"] == pytest.approx(q["now"] - q["was"], abs=1e-9) for q in moved)
    share = ask("fe_share", name="n100")
    place = {q["key"]: q for q in share["tables"]["fe_share"]}
    assert place["low_beta"]["all"] < 35 and share["detail"]["fe_share"]["name"] == "N100" and "No figures" in ask("fe_share", name="NOBODY")["detail"]
    theme = ask("fe_baskets", baskets="High beta | N110, N111, N112 | | Moves most\nLow | N001 N002", days=500)["tables"]["fe_baskets"]
    assert [t["name"] for t in theme] == ["High beta", "Low"] and theme[0]["why"] == "Moves most" and theme[0]["held"] == 0
    assert "tickers" in ask("fe_baskets")["detail"] and "tables" in ask("fe_dry")


def test_smallest_change_reaches_the_goal(risky, world):
    ask = lambda card, **o: risky.post(f"{BASE}/ask/{card}", json={"page": "exposure", "payload": {"list": "N100 60, N003 25, N050 15"}, "options": o}).json()
    got = ask("fe_goal", want="Beta 0.1", most=0.7, hold=2)
    after = {r["name"]: r for r in got["tables"]["fe_goal_left"]}
    moves = got["tables"]["fe_goal"]
    assert after["Beta"]["after"] == pytest.approx(0.1, abs=0.006) and sum(m["change"] for m in moves) == pytest.approx(0, abs=1e-3) and min(m["then"] for m in moves) >= -1e-9
    assert "Could not read" in ask("fe_goal", want="Luck")["detail"]


def test_a_bet_comes_off_and_nothing_else_moves():
    from app.services.factor_lab.pages.holdings import hedge

    tools = np.array([[1.0, 0.0, 0.0], [1.0, 0.8, 0.0], [1.0, 0.0, 0.9], [1.0, 0.1, 0.1]])  # the market, one with the bet, one with another, one with little of either
    picked, w = hedge(0.4, np.diag([4e-4, 1e-4, 1e-4]), tools, np.full(4, 1e-6), 1, 2)
    left = np.array([0, 0.4, 0]) + w @ tools[picked]
    assert picked == [1, 0] and w == pytest.approx([-0.5, 0.5], abs=0.02) and left[1] == pytest.approx(0) and abs(left[0]) < 0.01


# --- Overview, further -----------------------------------------------------------


def test_overview_by_hand(client, world):
    ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "now", "payload": {"dollars": 0}, "options": o}).json()
    b = build.build(["mom_6"], Recipe(dollars=0))["mom_6"]
    r = pd.Series(b.side(), b.dates)
    got = ask("f_ranked", span="own", start="2019-01-02", end="2019-03-29", pin="low_vol")
    assert "tables" in got, got
    got = got["tables"]["f_ranked"]
    assert got[0]["key"] == "low_vol" and got[0]["pinned"]
    assert next(x for x in got if x["key"] == "mom_6")["made"] == pytest.approx(np.prod(1 + r["2019-01-03":"2019-03-29"]) - 1)
    lead = ask("f_lead", days=63, back=504)
    lines = pd.concat({k: pd.Series(v.side(), v.dates) for k, v in build.build([x.key for x in library.ALL.values() if x.needs != "statements"], Recipe(dollars=0)).items()}, axis=1, sort=True)
    assert lead["detail"]["f_lead"]["leader"]["key"] == np.log1p(lines).iloc[-63:].sum().idxmax()
    share = {(x["name"], x["length"]): x["share"] for x in ask("f_lengths")["tables"]["f_lengths"]}
    v = r.pow(2).rolling(21).sum().dropna().to_numpy()
    assert share["Momentum, 6 months", "A month"] == pytest.approx((v[:-1] < v[-1]).mean())
    rows = ask("f_before", fall=0.02)["tables"]["f_before"]
    assert sum(x["cases"] for x in rows) > 100 and all(0 <= x["low"] <= x["fell"] <= x["high"] <= 1 for x in rows)


def test_lines_the_reader_sets(client):
    put = lambda *rules: client.put(f"{BASE}/alerts", json={"rules": list(rules)})
    assert put({"what": "luck", "key": "mom_6", "line": 1}).status_code == 422 and put({"what": "move", "key": "nobody", "line": 1}).status_code == 422
    assert put({"what": "move", "key": "mom_6", "days": 5, "line": -0.01}, {"what": "swing", "key": "mom_6", "days": 21, "line": 9}).json()["rules"][0]["made"]
    ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "now", "payload": {"dollars": 0}, "options": o}).json()
    fall, never = ask("f_alerts")["tables"]["f_alerts"]
    b = build.build(["mom_6"], Recipe(dollars=0))["mom_6"]
    week = np.expm1(pd.Series(np.log1p(b.side()), b.dates).rolling(5).sum())
    assert fall["now"] == pytest.approx(week.iloc[-1]) and fall["on"] == bool(week.iloc[-1] <= -0.01) and 0 < fall["times"] < (week <= -0.01).sum() and never["times"] == 0 and not never["on"]
    crossed = week.index[(week <= -0.01) & ~(week.shift() <= -0.01)][-1]
    news = ask("f_news", since=str((crossed - pd.Timedelta(days=1)).date()))["tables"]["f_news"]
    assert any(x["kind"] == "line" and str(crossed.date()) in x["what"] for x in news)
    assert ask("f_news", since="2030-01-01")["detail"]["f_news"]["days"] == 0


def test_factors_as_symbols(client, world, monkeypatch):
    from app.services.factor_lab.core import symbols
    from app.services.portfolio_v2.core import panel
    from app.services.portfolio_v2.pages.construct import refs_of
    from app.services.studio_v3.core import data

    symbols._all.cache_clear()
    for name in ("market", "sector_of"):
        monkeypatch.setattr(symbols.market, name, (lambda which="share": world) if name == "market" else dict)
    line = symbols.line("f:mom_6")
    b = build.build(["mom_6"], Recipe())["mom_6"]
    assert line.pct_change().dropna().to_numpy() == pytest.approx(b.side()[1:]) and symbols.label("F:MOM_6") == "Momentum, 6 months"
    assert [x["symbol"] for x in symbols.matching("6 months")] == ["F:MOM_6"] and refs_of("f:mom_6") == ["F:MOM_6"]
    p = data.panel(["f:mom_6"])  # on the days the market file has
    seen = line.reindex(p.dates).dropna()
    got = pd.Series(p.close[:, 0], p.dates)[seen.index]
    assert len(seen) > 100 and (got / got.iloc[0]).to_numpy() == pytest.approx((seen / seen.iloc[0]).to_numpy())
    assert panel.kind("F:MOM_6") == "factor" and panel.label("F:NOTHING") == "Missing factor"
    with pytest.raises(ValueError, match="No factor called"):
        symbols.line("F:NOTHING")
    symbols._all.cache_clear()


def test_trading_less(client):
    ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "factor", "payload": {"dollars": 0, "factor": "rev_1m"}, "options": o}).json()
    got = ask("fl_trading")["tables"]
    full, half, whole, part, third = got["fl_band"]
    month = next(x for x in got["fl_less"] if x["way"] == "Every month")
    assert (full["gross"], full["traded"]) == pytest.approx((month["gross"], month["traded"])) and full["traded"] > half["traded"] > whole["traded"] and full["traded"] > part["traded"] > third["traded"]
    costs = ask("fl_costs", yours=0)["tables"]["fl_costs"]
    assert costs[0]["yearly"] == pytest.approx(costs[1]["yearly"]) == pytest.approx(full["gross"]) and costs[-1]["each"] > costs[-2]["each"] > 0
    assert costs[0]["yearly"] - costs[2]["yearly"] == pytest.approx(full["traded"] * 0.001, rel=0.02)
    years = ask("fl_years")["tables"]["fl_years"]
    b = build.build(["rev_1m"], Recipe(dollars=0))["rev_1m"]
    r = pd.Series(b.side(), b.dates)
    assert {x["year"]: x["made"] for x in years}["2019"] == pytest.approx(np.prod(1 + r["2019"]) - 1)


def test_nothing_left_by_the_others():
    """The test of Gibbons, Ross and Shanken, against the F test of one line, and on returns that hold nothing of their own."""
    import statsmodels.api as sm

    from app.services.factor_lab.pages.shelf import unexplained

    g = np.random.default_rng(1)
    x = g.normal(0.005, 0.04, (400, 3))
    y = x @ g.normal(size=(3, 5)) + g.normal(0, 0.02, (400, 5))
    one = sm.OLS(y[:, 0] + 0.002, sm.add_constant(x)).fit()
    assert unexplained(y[:, :1] + 0.002, x)["luck"] == pytest.approx(one.pvalues[0], abs=1e-9)
    nothing = [unexplained(x @ g.normal(size=(3, 5)) + g.normal(0, 0.02, (400, 5)), x)["luck"] < 0.05 for _ in range(400)]
    assert 0.025 < np.mean(nothing) < 0.08 and unexplained(y + 0.004, x)["luck"] < 0.05


# --- hidden factors, further -----------------------------------------------------


def _planted(seed=0, days=600, names=90):
    g = np.random.default_rng(seed)
    b = np.column_stack([np.ones(names), *(np.where(np.arange(names) // 30 == i, 1.0, 0.0) for i in range(2))])
    return 0.01 * (g.normal(size=(days, 3)) @ (b * [1.2, 1.5, 1.3]).T + g.normal(size=(days, names))), b


def test_every_rule_counts_planted_factors():
    from app.services.factor_lab.core import hidden as H

    r, _ = _planted()
    n = H.count(H.fit(r))
    assert (n.fair, n.textbook, n.bai_ng, n.onatski) == (3, 3, 3, 3)
    noise = [H.onatski(H.fit(np.random.default_rng(s).normal(size=(400, 80))).value, 20) for s in range(20)]
    assert np.mean([x == 0 for x in noise]) >= 0.8
    for how in ("robust", "recent", "shrunk"):
        m = H.fit(r, how, half=200)
        assert H.angle(m.vector[:, :3], H.fit(r).vector[:, :3]) < 0.1 and (m.weight is None or m.weight.mean() == pytest.approx(1))
    wild = r.copy()
    wild[5, 3] = 5.0
    assert H.angle(H.fit(wild, "robust").vector[:, :3], H.fit(r).vector[:, :3]) < 0.03 < H.angle(H.fit(wild, scale="covariance").vector[:, :3], H.fit(r).vector[:, :3])


def test_turning_and_matching_keep_the_same_factors():
    from app.services.factor_lab.core import hidden as H

    r, _ = _planted()
    m = H.fit(r)
    x = H.turned(m.loads[:, :3], "varimax")
    assert (x**2).sum(1) == pytest.approx((m.loads[:, :3] ** 2).sum(1)) and H.angle(np.linalg.qr(x)[0], m.vector[:, :3]) < 1e-6
    assert (np.abs(x) > 0.3).sum() <= (np.abs(m.loads[:, :3]) > 0.3).sum()
    turned = H.Model(m.value, m.vector * -1, m.x, m.swing)
    assert (H.steady(turned, m).vector[:, :3] * m.vector[:, :3]).sum(0) == pytest.approx(np.ones(3))
    col, link = H.paired(m.vector[:, [2, 0, 1]], m.vector[:, :3])
    assert col.tolist() == [1, 2, 0] and link == pytest.approx(np.ones(3))
    r2 = r.copy()
    r2[:300, 60:] += 0.01 * 1.5 * np.random.default_rng(5).normal(size=(300, 1))  # a third group's factor that ends
    t = H.trace(r2, 3, 200)
    assert np.isfinite(t.value).all() and t.alike[:, 0].min() > 0.95 and list(t.at)[-1] == 599
    late = r.copy()
    late[:350] = 0.01 * np.random.default_rng(6).normal(size=(350, 90)) + 0.01 * np.random.default_rng(7).normal(size=(350, 1))
    assert np.isnan(H.trace(late, 3, 150).value[0]).sum() == 2  # only the market was there before
    at, real = H.began(np.r_[np.random.default_rng(1).normal(0, 1, 300), np.random.default_rng(2).normal(1, 1, 200)])
    assert real and abs(at - 300) < 25 and not H.began(np.random.default_rng(3).normal(size=500))[1]


def test_sectors_first_finds_a_small_ones_factor():
    from app.services.factor_lab.core import hidden as H

    g = np.random.default_rng(2)
    group = np.repeat([0, 1, 2], [60, 50, 4])
    f = g.normal(size=(500, 3))
    r = 0.01 * (g.normal(size=(500, 1)) + f[:, group] * 0.9 + g.normal(size=(500, 114)))
    m = H.fit(r)
    tall, own = H.by_group(m, group, 4)
    line = m.x[:, group == 2] @ own[2]
    seen = lambda x: 1 - (line - x @ np.linalg.lstsq(x, line, rcond=None)[0]).var() / line.var()
    assert sorted(own) == [0, 1, 2] and seen(m.x @ tall.vector) > 0.8


def test_loads_tied_to_figures_are_found():
    from app.services.factor_lab.core import hidden as H

    g = np.random.default_rng(4)
    true = np.linalg.qr(g.normal(size=(6, 2)))[0]
    w, x = [], []
    for _ in range(240):
        z = np.column_stack([np.ones(300), g.normal(size=(300, 5))])
        r = z @ true @ (g.normal([0.6, 0.2], 1) * 0.03) + g.normal(0, 0.08, 300)
        w.append(z.T @ z / 300)
        x.append(z.T @ r / 300)
    w, x = np.array(w), np.array(x)
    assert np.linalg.svd(H.ipca(w, x, 2).T @ true, compute_uv=False).min() > 0.98
    got = H.priced(w, x, 2, 120)
    assert all(np.isnan(v[:120]).all() and np.isfinite(v[120:]).all() for v in got.values())
    later = x.copy()
    later[200:] *= -3
    assert all(np.allclose(H.priced(w, later, 2, 120)[k][120:192], v[120:192]) for k, v in got.items())  # nothing from later months


def test_a_factor_of_the_readers_own(client, world, monkeypatch):
    from app.services.factor_lab.core import ideas, mine, published, symbols

    ask = lambda card, **o: client.post(f"{BASE}/ask/{card}", json={"page": "hidden", "payload": {"many": 60, "days": 252}, "options": o}).json()
    for card in ("fh_loads", "fh_lines", "fh_change", "fh_one", "fh_kinds"):
        got = ask(card)
        assert "tables" in got and all(got["tables"].values()), (card, got)
    with pytest.raises(AssertionError):
        assert "tables" in ask("fh_one", name="NOBODY")
    kept = client.post(f"{BASE}/hidden", json={"payload": {"many": 60, "days": 252}, "factor": 1, "name": "All together"}).json()
    s = published.series(kept["key"])
    average = pd.Series(np.nanmean(np.asarray(world.r), 1), world.dates)
    assert s.per_year == 252 and len(s.r) > 500 and np.corrcoef(s.r, average[s.dates])[0, 1] > 0.9
    monkeypatch.setattr(mine.market, "version", lambda: ("cut",))
    cut = replace(world, **{k: getattr(world, k)[:-40] for k in ("dates", "open", "high", "low", "close", "dollars")})
    monkeypatch.setattr(mine.market, "market", lambda which="share": cut)
    again = published.series(kept["key"])
    both = pd.concat([pd.Series(s.r, s.dates), pd.Series(again.r, again.dates)], axis=1, join="inner")
    assert len(both) > 400 and both.corr().iloc[0, 1] > 0.9
    text = "date,return\n" + "\n".join(f"{d.date()},{x}" for d, x in zip(pd.bdate_range("2020-01-01", periods=300), np.random.default_rng(1).normal(0, 0.01, 300), strict=True))
    file = client.post(f"{BASE}/files", files={"file": ("mine.csv", text)}).json()
    f = published.series(f"file:{file['id']}")
    assert f.name == "mine" and len(f.r) == 300 and f.per_year == 252 and {"F:ALL_TOGETHER", "F:MINE"} <= set(symbols.known())
    names = [x["name"] for x in client.get(f"{BASE}/factors").json()["factors"]]
    assert {"All together", "mine"} <= set(names)
    assert client.delete(f"{BASE}/files/{file['id']}").json()["status"] == "ok" and not ideas.files() and client.delete(f"{BASE}/files/nothing").status_code == 404
    assert client.delete(f"{BASE}/hidden/{kept['key']}").json()["status"] == "ok" and not ideas.kv("hidden")


# --- the same names and days on every page ---------------------------------------


def test_what_every_page_looks_at(world, monkeypatch, tmp_path):
    from app.services.factor_lab import pages
    from app.services.factor_lab.core import risk_model as R
    from app.services.factor_lab.core import statements as S

    monkeypatch.setattr(market.data_loader, "source_version", lambda: ("made",))
    monkeypatch.setattr(market, "_kept", lambda version, which: world)
    monkeypatch.setattr(market, "sector_of", lambda: {n: f"S{i % 3}" for i, n in enumerate(world.names)})
    monkeypatch.setattr(S, "source", lambda: None)
    market._KEPT.clear(), market._SEEN.clear(), build._BUILT.clear(), R._MODELS.clear()
    keys = [k for k, f in library.ALL.items() if f.needs == "prices"]
    whole = build.build(keys, Recipe(dollars=0))
    end = str(world.dates[-300].date())
    with market.looking(pages.seen_through({"view": {"end": end}})):
        cut, model = build.build(keys, Recipe(dollars=0)), R.model(R.Spec(dollars=0, mixes=False))
        said = model.forecasts(np.array([len(model.m.dates) - 1]))
    assert market.view() == market.WHOLE and set(cut) <= set(whole) and len(cut) > 15
    for k in cut:  # nothing after the last day changes anything before it
        n = len(cut[k].dates)
        assert str(cut[k].dates[-1].date()) == end and np.array_equal(cut[k].returns[: n - 1], whole[k].returns[: n - 1]), k
    late = R.model(R.Spec(dollars=0, mixes=False))
    then = late.forecasts(np.array([world.dates.get_loc(end)]))
    assert model.change(len(model.m.dates) - 1) == late.change(world.dates.get_loc(end))
    same, its = [late.names.index(x) for x in model.names], [late.m.at[x] for x in model.m.names]  # a sector whose first name came later is not there yet
    assert np.allclose(said.cov[0], then.cov[0][np.ix_(same, same)], rtol=1e-6) and np.allclose(np.nan_to_num(said.own[0]), np.nan_to_num(then.own[0][its]), rtol=1e-6)
    some = ", ".join(world.names[:50])
    with market.looking(pages.seen_through({"view": {"names": "list", "list": some, "start": str(world.dates[700].date())}})):
        b = build.one("mom_6", Recipe(dollars=0, groups=3))
        assert market.market().names == tuple(sorted(world.names[:50])) and b.dates[0] > world.dates[700] and np.isfinite(b.score).sum() <= 50
    dear = np.asarray(world.close)[-1] > np.median(np.asarray(world.close)[-1])
    with market.looking(market.View(price=float(np.median(np.asarray(world.close)[-1])))):
        m = market.market()
        monkeypatch.setattr(S, "quoted", lambda: None)
        assert build.counted(m, np.array([len(m.dates) - 1]), Recipe(dollars=0))[0].sum() == dear.sum()
    for bad in ({"start": "2020-01-01", "end": "2019-01-01"}, {"start": "soon"}, {"names": "list", "list": " "}, {"names": "screen", "screen": "gone"}):
        with pytest.raises(ValueError, match="first day|could not be read|Give the names|not kept"):
            pages.seen_through({"view": bad})
    market._KEPT.clear(), market._SEEN.clear(), build._BUILT.clear(), R._MODELS.clear()


def test_words_and_tools_for_an_assistant(client):
    text = client.post(f"{BASE}/today", json={"payload": {"dollars": 0}}).text
    assert text.startswith("# Factors, ") and "## What moved over the last month" in text and "\u2014" not in text
    say = lambda method, **p: client.post(f"{BASE}/mcp", json={"jsonrpc": "2.0", "id": 7, "method": method, "params": p}).json()
    tools = say("tools/list")["result"]["tools"]
    assert say("initialize")["result"]["serverInfo"]["name"] == "factor-lab" and all(t["annotations"]["readOnlyHint"] for t in tools)
    call = lambda name, **a: say("tools/call", name=name, arguments=a)["result"]
    got = json.loads(call("ask", card="fl_years", settings={"factor": "mom_6", "dollars": 0})["content"][0]["text"])
    page = client.post(f"{BASE}/ask/fl_years", json={"page": "factor", "payload": {"factor": "mom_6", "dollars": 0}}).json()
    assert got["tables"]["fl_years"]["rows"] == page["tables"]["fl_years"] and got["found"] == page["detail"]["fl_years"]
    assert {c["card"] for p in json.loads(call("list_cards", page="now")["content"][0]["text"]) for c in p["cards"]} >= {"f_ranked", "f_crowd"}
    assert call("ask", card="nope")["isError"] and say("tools/call", name="drop")["error"]["code"] == -32602 and say("other")["error"]["code"] == -32601
    look = client.post(f"{BASE}/look", json={"page": "now", "payload": {"dollars": 0}, "cards": ["f_ranked"]}).json()
    assert set(look["tables"]) == {"f_ranked"} and client.post(f"{BASE}/look", json={"page": "now", "cards": ["fl_years"]}).status_code == 404


def test_large_managers_from_the_secs_files(client, world, monkeypatch, tmp_path):
    import sys
    import zipfile

    sys.path.insert(0, "scripts")
    import factor_files as files

    monkeypatch.setattr(files, "HOME", tmp_path)
    monkeypatch.delenv("SEC_CONTACT", raising=False)
    with pytest.raises(ValueError, match="SEC_CONTACT"):
        files.managers()
    raw = tmp_path / "raw" / "managers"
    code = lambda j: f"{j:09d}"
    with zipfile.ZipFile(raw / "cnsfails202001a.zip", "w") as z:
        z.writestr("cnsfails202001a.txt", "SETTLEMENT DATE|CUSIP|SYMBOL|QUANTITY (FAILS)|DESCRIPTION|PRICE\n" + "\n".join(f"20200102|{code(j)}|{n}|5|X|1.0" for j, n in enumerate(world.names)))
    winners = np.argsort(-build.build(["mom_6"], Recipe(dollars=0))["mom_6"].score)
    top = set(winners[: len(world.names) // 5].tolist())
    for end in ("31-MAR-2019", "30-JUN-2019"):
        rows = [f"{i}\t{i}{j}\tX\tCOM\t{code(j)}\t1\t10\t{'SH' if i else 'PRN'}\t{'Put' if i == 1 else ''}" for i in range(10) for j in range(len(world.names)) if j in top or i < 4]
        with zipfile.ZipFile(raw / f"{end}_form13f.zip", "w") as z:
            z.writestr("SUBMISSION.tsv", "ACCESSION_NUMBER\tFILING_DATE\tSUBMISSIONTYPE\tCIK\tPERIODOFREPORT\n" + "\n".join(f"{i}\t01-AUG-2019\t13F-HR\t{100 + i}\t{end}" for i in range(10)))
            z.writestr("INFOTABLE.tsv", "ACCESSION_NUMBER\tINFOTABLE_SK\tNAMEOFISSUER\tTITLEOFCLASS\tCUSIP\tVALUE\tSSHPRNAMT\tSSHPRNAMTTYPE\tPUTCALL\n" + "\n".join(rows))
    files.managers()
    t = pd.read_parquet(tmp_path / "managers.parquet")
    assert set(t["holders"]) == {2, 8} and set(t["managers"]) == {8}  # bonds and options are not shares held
    monkeypatch.setattr(market, "FILES", tmp_path)
    got = client.post(f"{BASE}/ask/f_held", json={"page": "now", "payload": {"dollars": 0}}).json()
    mine = next(x for x in got["tables"]["f_held"] if x["key"] == "mom_6")
    assert mine["buys"] == 1.0 and mine["sells"] == 0.25 and got["detail"]["f_held"]["end"] == "2019-06-30"


def test_noise_is_called_a_factor_as_seldom_as_said():
    from app.services.factor_lab.core import hidden as H

    g = np.random.default_rng(8)
    over = [np.linalg.eigvalsh(np.cov(x.T, bias=True))[-1] > H.fair(x, 40, seed) for seed, x in enumerate(g.normal(size=(600, 60, 6)))]
    assert 0.02 < np.mean(over) < 0.085  # one in twenty, give or take what 600 tries allow


def test_monthly_slopes_by_linearmodels():
    """The slopes that every hidden kind must beat are those of Fama and MacBeth."""
    from linearmodels.panel import FamaMacBeth

    g = np.random.default_rng(9)
    months, names = 40, 80
    z = np.concatenate([np.ones((months, names, 1)), g.normal(size=(months, names, 2))], axis=2)
    y = z @ np.array([0.01, 0.02, -0.01]) + g.normal(0, 0.05, (months, names))
    at = pd.MultiIndex.from_product([range(names), pd.date_range("2020-01-31", periods=months, freq="ME")])
    flat = lambda v: v.transpose(1, 0, 2).reshape(-1, v.shape[2])
    theirs = FamaMacBeth(pd.DataFrame(flat(y[:, :, None]), at, ["y"]), pd.DataFrame(flat(z), at, ["a", "b", "c"])).fit()
    w, x = np.einsum("tni,tnj->tij", z, z) / names, np.einsum("tni,tn->ti", z, y) / names
    slopes = np.linalg.solve(w, x[:, :, None])[:, :, 0]
    assert slopes.mean(0) == pytest.approx(theirs.params.to_numpy(), abs=1e-12)
    assert slopes.mean(0) / (slopes.std(0, ddof=1) / np.sqrt(months)) == pytest.approx(theirs.tstats.to_numpy(), rel=0.02)


def test_a_copy_is_called_a_copy(desk, world):
    got = desk.post(f"{BASE}/ask/ft_alike", json={"page": "test", "payload": {"parts": "", "formula": "delay(close, 21) / delay(close, 252) - 1", "dollars": 0}}).json()
    rows = got["tables"]["ft_alike"]
    assert rows[0]["key"] == "mom_12" and rows[0]["together"] > 0.999 and got["detail"]["ft_alike"]["copies"] >= 1


def test_a_split_changes_nothing_but_the_count(tmp_path, monkeypatch):
    """Prices here have splits taken out. A company of 100 shares at $80 that splits four for one is worth the same after, and paid the same dividend."""
    days = 700
    paid = np.zeros(days)
    paid[[300, 500, 600]] = 0.01
    price = np.full(days, 20.0) * np.cumprod(np.r_[1.0, np.full(days - 1, 1.0002)])  # in today's shares, dividends left in the past
    total = price * np.cumprod(1 + paid)
    m = made(np.column_stack([total / total[-1] * price[-1]] * 2).astype(float))
    split = m.dates[450]
    first = m.dates.to_period("M").to_timestamp().unique()
    rows = pd.DataFrame({"ticker": m.names[0], "date": first, "split": 1.0, "close": [price[m.dates.to_period("M").to_timestamp() == d][-1] for d in first]})
    pd.concat([rows, pd.DataFrame({"ticker": [m.names[0]], "date": [split], "split": [4.0], "close": [price[450]]})]).to_parquet(tmp_path / "actions.parquet")
    filed = pd.DataFrame({"ticker": m.names[0], "end": m.dates[[100, 200, 460]], "known": m.dates[[110, 210, 470]], "shares": [1e8, 1e8, 4e8], "assets": 5e9, "equity": 2e9, "revenue": 1e9, "gross_profit": 4e8})
    filed.to_parquet(tmp_path / "statements.parquet")
    monkeypatch.setattr(statements, "FILED", tmp_path / "statements.parquet")
    monkeypatch.setattr(statements, "QUOTED", tmp_path / "actions.parquet")
    at = np.array([400, 455, 480, 650])
    s = statements.Statements(m, at)
    assert s("shares")[:, 0] == pytest.approx([4e8] * 4) and s.value[:, 0] / price[at] == pytest.approx([4e8] * 4, rel=1e-3)  # also between the split and the next filing
    assert s.paper_price[:, 0] / price[at] == pytest.approx([4, 1, 1, 1], rel=1e-3)
    assert s.paid[2:, 0] == pytest.approx([1.01 - 1, 1.01**2 - 1], abs=2e-3)
