"""Finished sweeps: the list, out-of-date marks, repeats, tries over time, why a setting was kept, files out and in, the Python client."""

import io
import json
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import pytest

from app.api import studio_sweeps, studio_v3
from app.services.studio_v3.client import Studio, StudioError
from app.services.studio_v3.core import data, optimise, store, sweeps
from tests.test_studio_v3_backtest import SETTINGS, SMA, studio  # noqa: F401  (fixture)

API = "/api/studio-v3"
SPEC = {**SMA, "params": {"fast": {"value": 10, "min": 5, "max": 20, "step": 5}, "slow": {"value": 30, "min": 25, "max": 45, "step": 10}}}
SWEEP = {**SETTINGS, "holdout": 0, "method": "grid", "max_cells": 50, "unseen": 0.3}


@pytest.fixture
def client(studio):  # noqa: F811
    studio.app.include_router(studio_sweeps.router, prefix="/api")
    return studio


def _run(client, sid, **extra):
    job = client.post(f"{API}/feature/st02/jobs", json={"payload": {**SWEEP, "strategy_id": sid, **extra}}).json()["job_id"]
    for _ in range(1000):
        out = client.get(f"{API}/jobs/{job}").json()
        if out["status"] == "completed":
            return job, out["result"]
        assert out["status"] != "failed", out["error"]
        time.sleep(0.02)
    raise AssertionError("sweep did not finish")


def _use(result):
    p = result["meta"]["plateau"]
    return p["centre"] if p["status"] == "plateau" else p["best"]


@pytest.fixture
def swept(client):
    sid = client.post(f"{API}/strategies", json={"spec": SPEC}).json()["id"]
    return client, sid, *_run(client, sid)


def test_the_list_opens_every_sweep_and_marks_what_changed(swept, monkeypatch):  # O-133, O-139
    client, sid, job, result = swept
    other, _ = _run(client, sid, method="random", max_cells=6)
    rows = client.get(f"{API}/strategies/{sid}/sweeps").json()["sweeps"]
    assert [r["job_id"] for r in rows] == [other, job] and rows[1]["tried"] == 12 and rows[1]["changed"] == []
    assert rows[1]["setting"] == _use(result) and rows[1]["ranges"]["fast"] == [5, 20, 5]
    changed = lambda: client.get(f"{API}/strategies/{sid}/sweeps").json()["sweeps"][1]["changed"]
    kept = {**SPEC, "params": {**SPEC["params"], "fast": {**SPEC["params"]["fast"], "value": 15}}}
    client.put(f"{API}/strategies/{sid}", json={"spec": kept})
    assert changed() == []  # keeping another setting does not make the sweep out of date
    client.put(f"{API}/strategies/{sid}", json={"spec": {**kept, "exit_long": "close < sma(close, slow)"}})
    assert changed() == ["rules"]
    monkeypatch.setattr(data, "data_version", lambda: "newer")
    assert changed() == ["rules", "prices"]


def test_a_repeat_runs_every_setting_again_and_uses_the_rules_of_the_day(swept, monkeypatch):  # O-138
    client, sid, job, _ = swept
    client.put(f"{API}/strategies/{sid}", json={"spec": {**SPEC, "exit_long": "close < sma(close, slow)"}})
    monkeypatch.setattr(optimise, "_cell", lambda *a, **k: pytest.fail("a remembered result was read"))
    out = client.post(f"{API}/sweeps/{job}/repeat").json()
    assert out["match"] is True and out["repeated"] == out["cells"] == 12 and out["prices_changed"] is False
    path = studio_v3.RESULTS_DIR / f"{job}.json"
    stored = json.loads(path.read_text())
    stored["tables"]["cells"][3]["sharpe"] += 1e-6
    path.write_text(json.dumps(stored))
    out = client.post(f"{API}/sweeps/{job}/repeat").json()
    assert out["match"] is False and out["differ"] == 1


def test_the_luck_bar_rises_with_tries(tmp_path, monkeypatch):  # O-137
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "studio.sqlite")
    rng, clock = np.random.default_rng(1), iter(range(0, 10_000_000, 1000))
    monkeypatch.setattr(store.time, "time", lambda: next(clock))
    for i in range(40):
        store.record_trial("s", f"h{i}", "human", "backtest", 0.1 * (i % 7), rng.normal(0, 0.04, 48))
    out = sweeps.tries("s")
    assert [r["tries"] for r in out] == list(range(1, 41)) and out[0]["luck"] is None
    assert out[-1]["best"] == pytest.approx(0.6) and [r["best"] for r in out] == sorted(r["best"] for r in out)
    assert out[4]["luck"] < out[15]["luck"] < out[-1]["luck"]
    assert sweeps.tries("nobody") == []


def test_why_a_setting_was_kept_comes_from_the_sweep(swept):  # O-152
    client, sid, job, result = swept
    centre = _use(result)
    note = client.post(f"{API}/sweeps/{job}/chosen", json={"params": centre, "version": 1}).json()
    cell = next(c for c in result["tables"]["cells"] if all(c[k] == v for k, v in centre.items()))
    assert note["score"] == cell["score"] and note["unseen_sharpe"] == cell["unseen_sharpe"] and note["tries"] == 12
    assert client.get(f"{API}/strategies/{sid}/chosen").json()["1"]["rule"] == note["rule"]
    assert client.post(f"{API}/sweeps/{job}/chosen", json={"params": centre, "version": 9}).status_code == 404


def test_differing_trades_are_the_ones_only_one_setting_made(swept):  # O-117
    client, _, job, _ = swept
    a, b = {"fast": 5, "slow": 25}, {"fast": 20, "slow": 45}
    same = client.post(f"{API}/sweeps/{job}/trades", json={"a": a, "b": a}).json()
    assert same["rows"] == [] and same["same"] > 0
    out = client.post(f"{API}/sweeps/{job}/trades", json={"a": a, "b": b}).json()
    assert out["a"]["trades"] + out["b"]["trades"] == len(out["rows"]) and out["same"] + out["a"]["trades"] == same["same"]
    assert out["a"]["pnl"] == pytest.approx(sum(r["pnl"] for r in out["rows"] if r["in"] == "a"))


def test_one_parameter_ahead_matches_the_sweep_and_counts_as_tries(swept):  # O-147, O-148
    client, sid, _, result = swept
    before = client.get(f"{API}/strategies/{sid}/ledger").json()["raw"]
    out = client.post(f"{API}/sweeps/ahead", json={"payload": {**SETTINGS, "holdout": 0, "strategy_id": sid}, "parameter": "fast", "values": [5, 15]}).json()
    assert [r["value"] for r in out["rows"]] == [5, 10, 15] and out["now"] == 10
    line = next(c["v"] for c in result["charts"]["curves"] if (cell := next(x for x in result["tables"]["cells"] if x["trial"] == c["trial"])) and (cell["fast"], cell["slow"]) == (15, 30)) if any(c["slow"] == 30 for c in result["tables"]["cells"]) else None
    assert line is None or line == out["rows"][2]["v"]
    assert all(r["v"][0] == 1 and len(r["v"]) == len(out["dates"]) for r in out["rows"])
    assert client.get(f"{API}/strategies/{sid}/ledger").json()["raw"] == before + 3
    last = client.post(f"{API}/sweeps/ahead", json={"payload": {"spec": SPEC, "symbols": ["AAA"], "years": 1}, "parameter": "fast", "values": [10]}).json()
    seen = client.post(f"{API}/preview", json={"spec": SPEC, "symbol": "AAA", "years": 1}).json()
    assert last["dates"][0] == seen["bars"][0]["date"] and last["rows"][0]["total_return"] == pytest.approx(last["rows"][0]["v"][-1] - 1, abs=1e-3)
    assert client.post(f"{API}/sweeps/ahead", json={"payload": {**SETTINGS, "strategy_id": sid}, "parameter": "nope", "values": [1]}).status_code == 422


def test_every_file_carries_the_setup_and_data_version(swept):  # O-156
    client, _, job, result = swept
    get = lambda f: client.get(f"{API}/sweeps/{job}/export", params={"format": f})
    asked = json.loads(get("json").content)
    assert asked["setup"]["data_version"] == "fixture" and len(asked["settings"]) == 12 and len(asked["equity"]["by_trial"]) == 12
    table = pq.read_table(io.BytesIO(get("parquet").content))
    assert table.num_rows == 12 and json.loads(table.schema.metadata[b"setup"])["run_hash"] == result["meta"]["run_hash"]
    assert table.to_pandas()["score"].iloc[0] == result["tables"]["cells"][0]["score"]
    book = get("xlsx")
    assert book.content[:2] == b"PK" and "sma-cross-sweep.xlsx" in book.headers["content-disposition"]
    assert get("doc").status_code == 422


MT5 = """<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet"><Worksheet><Table>
<Row><Cell><Data>Pass</Data></Cell><Cell><Data>Result</Data></Cell><Cell><Data>Profit</Data></Cell><Cell><Data>Sharpe Ratio</Data></Cell><Cell><Data>Equity DD %</Data></Cell><Cell><Data>Trades</Data></Cell><Cell><Data>InpFast</Data></Cell><Cell><Data>InpSlow</Data></Cell></Row>
{}</Table></Worksheet></Workbook>"""


def test_files_from_other_programs_are_read(client):  # O-158
    row = lambda *v: "<Row>" + "".join(f"<Cell><Data>{x}</Data></Cell>" for x in v) + "</Row>"
    mt5 = sweeps.bring_in(MT5.format("".join(row(i, 100 + f + s, f + s, 0.5, 12.5, 40, f, s) for i, (f, s) in enumerate([(f, s) for f in (5, 10, 15) for s in (50, 100)]))).encode(), "run.xml")
    m, cells = mt5["meta"], mt5["tables"]["cells"]
    assert m["parameters"] == ["inpfast", "inpslow"] and m["ranges"]["inpfast"] == [5, 15, 5] and m["objective_label"] == "Result" and m["source"]["program"] == "MetaTrader 5"
    assert cells[0]["score"] == 215 and cells[0]["max_drawdown"] == -0.125 and cells[0]["trades"] == 40

    tv = sweeps.bring_in(b'Fast,Slow,Net Profit %,Percent Profitable,Profit Factor,Total Trades\n10,50,"1,012.5%",45%,1.5,30\n20,50,-4%,40%,0.9,20\n30,50,8%,50%,1.2,25', "tv.csv")
    assert tv["meta"]["parameters"] == ["fast"] and tv["meta"]["objective"] == "profit_factor"  # slow never moved
    assert tv["tables"]["cells"][0]["total_return"] == 10.125 and tv["tables"]["cells"][0]["win_rate"] == 0.45

    ninja = sweeps.bring_in(b"Parameters;Performance;Max. drawdown\n10 (Fast) 25 (Slow);1,5;($1.200,00)\n20 (Fast) 25 (Slow);2,5;($900,00)\n20 (Fast) 50 (Slow);0,5;($100,00)", "n.csv")
    assert ninja["tables"]["cells"][0] | {"fast": 20, "slow": 25, "score": 2.5, "money_fall": -900} == ninja["tables"]["cells"][0]

    optuna = sweeps.bring_in(b"number,value,params_lr,params_on,state\n0,0.5,0.1,True,COMPLETE\n1,0.2,0.2,False,COMPLETE\n2,,0.3,True,FAIL", "o.csv", less_is_better=True)
    top = optuna["tables"]["cells"]
    assert (top[0]["score"], top[0]["lr"], top[0]["on"]) == (-0.2, 0.2, 0.0) and top[-1]["excluded"] == "fail in Optuna"
    for bad in (b"a,b\n", b"name,x\nq,w\nq,e", b"<!DOCTYPE x [<!ENTITY a 'b'>]><x/>", b"fast,color\n1,red\n2,blue"):
        with pytest.raises(ValueError):
            sweeps.bring_in(bad, "bad")


def test_a_brought_in_file_opens_like_a_sweep(client):  # O-158
    sid = client.post(f"{API}/strategies", json={"spec": SPEC}).json()["id"]
    body = "fast,slow,sharpe\n" + "\n".join(f"{f},{s},{1 + f / 100}" for f in (5, 10, 15) for s in (25, 35))
    got = client.post(f"{API}/sweeps/import", params={"name": "tv.csv", "strategy_id": sid}, content=body.encode()).json()
    result = client.get(f"{API}/jobs/{got['job_id']}").json()["result"]
    assert result["meta"]["plateau"]["best"]["fast"] == 15 and result["charts"]["curves"] == [] and result["meta"]["run"]["id"] == got["job_id"]
    rows = client.get(f"{API}/strategies/{sid}/sweeps").json()["sweeps"]
    assert rows[0]["source"] == {"program": "a file", "file": "tv.csv", "matches": True} and rows[0]["changed"] == []
    assert client.post(f"{API}/sweeps/{got['job_id']}/repeat").status_code == 422
    assert client.get(f"{API}/sweeps/{got['job_id']}/export", params={"format": "xlsx"}).status_code == 200
    assert client.post(f"{API}/sweeps/import", params={"name": "x"}, content=b"").status_code == 422


def test_a_whole_sweep_from_python(client):  # O-154
    client.post(f"{API}/strategies", json={"spec": SPEC})
    desk = Studio("http://testserver", session=client)
    seen = []
    sweep = desk.sweep("SMA cross", **SWEEP).wait(progress=lambda p, m: seen.append(p), every=0.01, timeout=60)
    assert isinstance(sweep.settings, pd.DataFrame) and len(sweep.settings) == 12 and sweep.settings["score"].iloc[0] == sweep.settings["score"].max()
    assert sweep.equity.shape[1] == 12 and (sweep.equity.iloc[0] == 1).all() and set(sweep.chosen) == {"fast", "slow"} and seen
    assert desk.open(sweep.job_id).meta["cells"] == 12
    with pytest.raises(StudioError, match="No saved strategy"):
        desk.sweep("Nothing")
    assert b"class Studio" in client.get(f"{API}/client.py").content
