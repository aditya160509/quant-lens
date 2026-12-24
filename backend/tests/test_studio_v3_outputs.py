"""Outputs as data, scripts on a run's tables, and cards kept for every device."""

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from main import app

from app.api import studio_v3 as studio
from app.services.studio_v3.core import fields, store, strategy_tests

client = TestClient(app)
RUN = {"feature_id": "st03", "tables": {"mcpt": [{"run": i + 1, "sharpe": i / 10} for i in range(12)], "none": [], "notes": [{"text": "=1+1"}]}, "charts": {"edge": [{"date": f"2020-01-0{i + 1}", "skill": 1 + i / 10, "market": 1.0} for i in range(5)]}, "meta": {}}


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, "RESULTS_DIR", tmp_path)
    (tmp_path / "abc.json").write_text(json.dumps(RUN))
    kept = store.kv_get("cards")
    yield "abc"
    store.kv_set("cards", kept or {})


def test_outputs_say_what_they_hold_and_come_as_files(job):  # VF-82, VF-98
    listed = {o["key"]: o for o in client.get(f"/api/studio-v3/jobs/{job}/outputs").json()}
    assert set(listed) == {"mcpt", "edge", "notes"} and listed["mcpt"]["rows"] == 12 and listed["edge"]["fields"]["skill"] == {"label": "Skill", "unit": "times", "part": "value"}
    assert client.get(f"/api/studio-v3/jobs/{job}/outputs/mcpt").json() == RUN["tables"]["mcpt"]
    assert client.get(f"/api/studio-v3/jobs/{job}/outputs/notes?format=csv").text.splitlines()[1] == "'=1+1"
    assert client.get(f"/api/studio-v3/jobs/{job}/outputs/mcpt?format=xlsx").content[:2] == b"PK"
    assert client.get(f"/api/studio-v3/jobs/{job}/outputs/other").status_code == 404 and client.get("/api/studio-v3/jobs/..%2Fx/outputs").status_code == 404


def test_a_script_reads_the_tables_and_nothing_else(job):  # VF-93
    ask = lambda code: client.post(f"/api/studio-v3/jobs/{job}/outputs/python", json={"code": code}).json()
    got = ask('d = tables["edge"].assign(gap=lambda f: f.skill - f.market)\nd[["date", "gap"]]')
    assert got["error"] is None and got["rows"][-1] == {"date": "2020-01-05", "gap": pytest.approx(0.4)}
    assert ask('out = tables["mcpt"].groupby(tables["mcpt"].run > 6).sharpe.mean()')["rows"][0]["sharpe"] == pytest.approx(0.25)
    assert ask("print('x')")["error"] == "The last line gave no table" and "KeyError" in ask('tables["nope"]')["error"]
    assert ask("import os\nos.listdir('/')")["error"] and ask("open('/etc/passwd').read()")["error"]
    assert strategy_tests._records(pd.Series([1.0, float("nan")], index=pd.to_datetime(["2020-01-01", "2020-01-02"]), name="v"))[1] == {"index": "2020-01-02", "v": None}


def test_a_chart_made_through_the_api_lands_on_a_board(job):  # VF-86, VF-94, VF-98
    client.put("/api/studio-v3/cards", json={"configs": {"mine": {"kind": "bars"}}, "pins": []})
    made = client.post("/api/studio-v3/cards/boards/Review", json={"job_id": job, "title": "Skill", "config": {"kind": "line", "source": "edge", "x": "date", "ys": ["skill"]}}).json()
    kept = client.get("/api/studio-v3/cards").json()
    assert kept["pins"]["value"][0]["board"] == "Review" and kept["configs"]["value"][f"st03:{made['card']}:"]["name"] == "Skill" and kept["configs"]["value"]["mine"] == {"kind": "bars"}
    for config, says in (({"kind": "pie", "source": "edge"}, "kind is one of"), ({"kind": "line", "source": "x"}, "source is one of"), ({"kind": "line", "source": "edge", "ys": ["alpha"]}, "no column alpha")):
        r = client.post("/api/studio-v3/cards/boards/Review", json={"job_id": job, "config": config})
        assert r.status_code == 422 and says in r.json()["detail"]
    assert client.put("/api/studio-v3/cards", json={"other": 1}).status_code == 422


def test_every_named_column_has_a_unit_and_a_part():
    for output in fields.OWN:
        for f in fields.of(output).values():
            assert f["unit"] in ("ratio", "pct", "money", "price", "count", "days", "p", "times", "year", "date", "text", "bool") and f["part"] in ("x", "value", "low", "high", "group", "was") and f["label"]
