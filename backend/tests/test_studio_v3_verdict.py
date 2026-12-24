"""Validate's verdict: skill apart from the market, and a grade that is measured, not assumed (V-51 to V-79)."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from app.services.studio_v3.core import edge as E
from app.services.studio_v3.core import store, validations, verdict
from app.services.studio_v3.core import validate as V
from app.services.studio_v3.core.spec import Settings, Strategy

P = lambda v, a, b, s: {"value": v, "min": a, "max": b, "step": s}
TREND = Strategy(hypothesis="Large funds take weeks to trade, so moves carry on", entry_long="sma(close, fast) > sma(close, slow)", exit_long="sma(close, fast) < sma(close, slow)", params={"fast": P(5, 3, 15, 3), "slow": P(30, 20, 60, 10)})
DIP = Strategy(hypothesis=TREND.hypothesis, entry_long="rsi(close, n) < lo", exit_long="rsi(close, n) > 60", params={"n": P(3, 2, 8, 1), "lo": P(30, 20, 45, 5)})
MANY = Settings(symbols=["SPY", "AAPL", "MSFT", "XOM", "JPM", "KO", "PG", "WMT", "CVX", "MRK"], start="2012-01-01")


@pytest.fixture(autouse=True)
def _own_store(tmp_path, monkeypatch):
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "studio.db")


def _world(seed: int, trend: float = 0.0):
    """Real days in random order, so no rule can have skill; with `trend`, each name drifts up or down for about 80 days at a time."""
    p, rng = V.prepare(MANY), np.random.default_rng(1000 + seed)
    bars = E.shuffled(p.sig_bars, rng)
    if trend:
        flips = rng.random(bars["close"].shape) < 1 / 80
        push = np.exp(np.cumsum(trend * np.where(np.cumsum(flips, 0) % 2, -1, 1), 0))
        bars = bars.like({k: v * push if k in ("open", "high", "low", "close") else v for k, v in bars.items()})
    return replace(p, sig_bars=bars, panel=V._panel_from(p.panel, bars))


def test_the_grade_is_rarely_wrong_and_still_finds_an_edge():  # V-58, V-60
    grade = lambda seed, trend, spec: V.run_validate(spec, MANY.model_copy(update={"seed": seed}), prep=_world(seed, trend), rules={}, profile="check", sims=200)["meta"]["grade"]["grade"]
    nothing = [grade(s, 0.0, (TREND, DIP)[s % 2]) for s in range(16)]
    planted = [grade(100 + s, 0.0022, TREND) for s in range(6)]
    assert sum(g in "AB" for g in nothing) <= 2, nothing  # measured on 48 markets: 2%
    assert sum(g in "AB" for g in planted) >= 5, planted


def test_skill_is_what_is_left_after_the_market():  # V-51, V-52
    rng = np.random.default_rng(0)
    m = rng.normal(0.0006, 0.01, 2500)
    held = 0.6 * m
    skill, beta = E.split(held, m)
    assert beta == pytest.approx(0.6) and abs(E.sharpe(skill)) < 1e-6 and E.p_above_zero(skill)[1] > 0.4
    skill, _ = E.split(held + rng.normal(0.0004, 0.004, 2500), m)
    assert E.sharpe(skill) > 1 and E.p_above_zero(skill)[1] < 0.01
    slow = np.repeat(rng.normal(0, 0.01, 125), 20)  # days that move together are not twenty times the evidence
    assert E.p_above_zero(slow + 0.0008, lags=20)[0] < 0.5 * slow.size**0.5 * (slow.mean() + 0.0008) / slow.std()


def test_best_of_many_has_the_right_error_rate():  # V-18
    ps = [E.spa(np.random.default_rng(s).normal(0, 0.01, (600, 12)), s, runs=200) for s in range(60)]
    assert np.mean(np.array(ps) <= 0.10) <= 0.2
    x = np.random.default_rng(1).normal(0, 0.01, (1500, 12))
    x[:, 4] += 0.0012
    assert E.spa(x, 1) <= 0.05


def test_shuffled_days_stay_whole_and_together():  # V-53
    b = V.prepare(MANY).sig_bars
    s = E.shuffled(b, np.random.default_rng(3))
    moves = lambda x: np.diff(np.log(x["close"]), axis=0)
    assert np.allclose(np.sort(moves(b), 0), np.sort(moves(s), 0), atol=1e-9)
    assert np.allclose(np.corrcoef(moves(b).T), np.corrcoef(moves(s).T), atol=1e-6)  # names fall together as before
    assert np.allclose(np.sort((b["high"] / b["close"])[1:], 0), np.sort((s["high"] / s["close"])[1:], 0)) and np.allclose(s["close"][-1], b["close"][-1])
    c = E.clustered(b, np.random.default_rng(4))
    r = np.abs(moves(c))[:, 0]
    assert np.corrcoef(r[1:], r[:-1])[0, 1] > 0.05 > abs(np.corrcoef(np.abs(moves(s))[1:, 0], np.abs(moves(s))[:-1, 0])[0, 1])


def test_a_full_run_answers_every_question():  # V-61 to V-72
    m = (out := V.run_validate(TREND, MANY))["meta"]
    assert set(m["grade"]["questions"]) == set(verdict.QUESTIONS) and {t["test"] for t in m["tiles"]} >= {"skill", "mcpt", "dsr", "spa", "search", "splits", "exits", "nudge", "fills", "redrawn", "data", "reason"}
    e = m["edge"]
    assert e["total_year"] == pytest.approx(e["skill_year"] + e["market_year"]) and out["charts"]["edge"][0]["skill"] == 1
    assert [a["day"] for a in m["alarm"]] == [21, 63, 126, 252] and all(a["low"] < a["middle"] < a["high"] for a in m["alarm"])
    assert {r["what"] for r in out["tables"].get("breaking", [])} <= {"Entering late", "Costs", "Entries missed", "Prices altered by", "fast", "slow"}
    assert m["fewer_wins"]["rows"][0]["median"] > m["fewer_wins"]["rows"][-1]["median"] and 0 < m["fewer_wins"]["break_even"] < 1
    assert len(out["tables"]["sensitivity"]) == 14 and len(out["tables"]["folds"]) == 5
    # the hold-out, once opened, is drawn against what the test expected
    sid = store.create(TREND)["id"]
    h = V.run_validate(TREND, MANY, sid=sid, version=1, show_holdout=True)
    assert h["meta"]["holdout"]["status"] == "open" and {"actual", "low", "high"} <= set(h["charts"]["holdout"][0])


def test_bad_prices_are_seen():  # V-69
    p = V.prepare(MANY).panel
    assert all(r["ok"] for r in V.data_checks(p, np.arange(5)))
    o, c = p.open.copy(), p.close.copy()
    o[:, 1] = p.low[:, 1] + 0.2 * (p.high[:, 1] - p.low[:, 1])
    c[500:510, 2] = c[500, 2]
    bad = {r["check"]: r["worst"] for r in V.data_checks(replace(p, open=o, close=c), np.arange(5)) if not r["ok"]}
    assert bad["Opens lean to one side of the day"] == p.symbols[1] and bad["Price stuck for 5 days or more"] == p.symbols[2]


def test_the_readers_own_bars():  # V-73
    kept = verdict.save_policy({"bars": {"skill": [0.2, 0.4]}, "off": ["reason", "nonsense"], "gate": "B"})
    assert kept["bars"]["skill"] == [0.2, 0.4] and kept["off"] == ["reason"] and kept["gate"] == "B"
    assert verdict.answer("skill", 0.18, rules=kept)["status"] == "pass" and verdict.answer("skill", 0.18, rules={})["status"] == "fail"
    with pytest.raises(ValueError, match="easier"):
        verdict.save_policy({"bars": {"skill": [0.2, 0.1]}})


def test_history_sign_off_and_the_gate():  # V-35, V-74, V-75
    sid = store.create(TREND)["id"]
    meta = V.run_validate(TREND, MANY, sid=sid, version=1, rules={})["meta"] | {"strategy": {"id": sid, "version": 1}}
    validations.remember("a", meta)
    validations.remember("b", {**meta, "tiles": [{**t, "status": "warn"} if t["test"] == "reason" else t for t in meta["tiles"]]})
    rows = validations.listing(sid)["validations"]
    assert [r["job_id"] for r in rows] == ["b", "a"] and rows[0]["changed"] == [{"test": "A written reason", "from": "pass", "to": "warn"}] and not rows[0]["old"]
    assert validations.may_go_live(sid, 1) is None
    verdict.save_policy({"gate": "A"})
    assert ("needed" in (validations.may_go_live(sid, 1) or "")) == (meta["grade"]["grade"] != "A") and "not been validated" in validations.may_go_live(sid, 2)
    assert validations.sign(sid, 1, "Ada", "read it", "human")["grade"] == meta["grade"]["grade"]
    for who, version, actor in (("Ada", 2, "human"), ("", 1, "human"), ("Bot", 1, "agent:x")):
        with pytest.raises(ValueError):
            validations.sign(sid, version, who, "", actor)


def test_a_trade_list_from_elsewhere():  # V-76
    rng = np.random.default_rng(2)
    days = pd.bdate_range("2020-01-01", periods=300, freq="3B")
    good = "Trade #,Type,Date/Time,Net P&L USD,Cumulative P&L USD\n" + "\n".join(f'{i},{side},{d:%Y-%m-%d},"{v:,.2f}",0' for i, (d, v) in enumerate(zip(days, rng.normal(250, 1000, 300), strict=True)) for side in ("Entry long", "Exit long"))
    a = validations.outside(good)
    assert a["trades"] == 300 and a["column"] == "net p&l usd" and a["grade"] == "B" and a["years"] > 3
    assert validations.outside(good, tries=100_000)["grade"] in "CD"
    assert validations.outside("\n".join(f"{v:.2f}" for v in rng.normal(-5, 100, 80)))["grade"] in "DF"
    assert validations._amount("(1,234.50)") == -1234.5 and validations._amount("1.234,50") == 1234.5 and validations._amount("-2,5%") == -0.025
    with pytest.raises(ValueError, match="10 are needed"):
        validations.outside("1\n2\n3")


def test_everything_can_be_taken_out(tmp_path):  # V-79
    out = V.run_validate(TREND, MANY)
    stored = {**out, "meta": out["meta"] | {"strategy": {"name": "Trend", "version": 3}}}
    (tmp_path / "v.xlsx").write_bytes(validations.export(stored, "xlsx"))
    import json
    import zipfile

    text = zipfile.ZipFile(tmp_path / "v.xlsx").read("xl/sharedStrings.xml").decode()
    assert "Skill beyond the market" in text and out["meta"]["grade"]["reason"][:20] in text
    assert json.loads(validations.export(stored, "json"))["about"]["version"] == 3
