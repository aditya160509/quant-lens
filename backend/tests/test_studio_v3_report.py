"""A strategy's own results page: what it can draw, what it is refused, and that it never touches the run."""

import pytest

from app.services.studio_v3.core import backtest, templates
from app.services.studio_v3.core.spec import Settings, Strategy

RULE = {"entry_long": "close > sma(close, 20)", "exit_long": "close < sma(close, 20)"}
RUN = Settings(symbols=["SPY", "QQQ"], start="2019-01-01")


def run(code=None, **files):
    return backtest.run_backtest(Strategy(**RULE, files={**({"results.py": code} if code is not None else {}), **files}), RUN)


@pytest.mark.parametrize("page", templates.RESULTS_PAGES, ids=lambda p: p["name"])
def test_every_results_starter_draws(page):
    out = run(**{page["file"]: page["code"]})
    assert out["report"]["error"] is None and out["report"]["items"]


def test_a_page_never_changes_the_run_or_its_identity():
    plain, paged = backtest.run_backtest(Strategy(**RULE), RUN), run("def on_finish(result, report):\n    result.equity.iloc[:] = 0\n    report.metric('x', result.equity.sum())")
    assert paged["meta"]["result_hash"] == plain["meta"]["result_hash"] and paged["meta"]["run_hash"] == plain["meta"]["run_hash"]
    assert "report" not in plain and paged["report"]["items"][0]["value"] == 0


def test_positions_match_the_engine_s_exposure():
    out = run("def on_finish(result, report):\n    gap = (result.positions.sum(axis=1) / result.equity - result.exposure['net']).abs().max()\n    report.metric('gap', gap)")
    assert out["report"]["error"] is None and out["report"]["items"][0]["value"] < 0.02


def test_an_error_keeps_what_was_drawn_and_names_the_line():
    out = run("def on_finish(result, report):\n    report.text('Kept', 'yes')\n    result.missing\n")
    assert [i["title"] for i in out["report"]["items"]] == ["Kept"] and out["report"]["error"]["line"] == 3 and out["meta"]["headline"]


@pytest.mark.parametrize(("code", "says"), [
    ("import os\ndef on_finish(result, report): pass", "os"), ("def on_finish(result, report):\n    open('x')", "open"),
    ("def on_finish(result, report):\n    result._z", "_z"), ("x = 1", "on_finish"),
    ("def on_finish(result, report):\n    report.html('p', 'x', libs='jquery')", "libs"),
])
def test_refusals_say_why(code, says):
    assert says in run(code)["report"]["error"]["message"]


def test_limits_and_odd_values_stay_plain_json():
    import json
    out = run("import pandas as pd\nimport numpy as np\ndef on_finish(result, report):\n"
              "    report.table('t', pd.DataFrame({'a': range(9000), 'b': [np.nan] * 9000}))\n    report.metric('inf', float('inf'))\n"
              "    report.plot('p', pd.Series(np.arange(50000.0)))\n    report.heatmap('h', result.returns)")
    table, metric, plot, heat = out["report"]["items"]
    assert len(table["rows"]) == 5000 and table["total"] == 9000 and table["rows"][0] == {"a": 0, "b": None} and metric["value"] is None
    assert len(plot["x"]) <= 2002 and plot["series"][0]["values"][-1] == 49999 and heat["cols"][0] == "Jan"
    json.dumps(out["report"], allow_nan=False)


def test_trade_notes_and_a_page_of_html_with_its_data():
    out = run("def on_trade(trade):\n    return 'big' if trade['return'] > 0.05 else None", **{"report.html": "<script>const d = {{ result_json }}</script>"})
    assert {t.get("note") for t in out["tables"]["trades"]} == {None, "big"}
    page = out["report"]["items"][0]
    assert page["kind"] == "html" and '"equity": [{"date"' in page["html"] and page["html"].count("</script>") == 1
