"""The real answers the home page shows, worked out by the labs themselves and kept in one small file with their date.

The portfolio comes from the running API, so start that first (port 8000).

    .venv/bin/python scripts/home_page.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
API = "http://localhost:8000/api/labs/portfolio/v2/portfolios"
IDEAS = {"mom_12": "Buy last year's winners", "rev_1m": "Buy what fell last month", "low_beta": "Buy the calmest shares"}
MIX = {"AAPL": 0.12, "MSFT": 0.12, "TLT": 0.12, "JPM": 0.1, "NVDA": 0.08, "XOM": 0.08, "PG": 0.08, "JNJ": 0.08, "GLD": 0.08, "HD": 0.07, "CAT": 0.07}


def call(url: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body else None
    with urlopen(Request(url, data, {"Content-Type": "application/json"}), timeout=60) as r:
        return json.load(r)


def main() -> None:
    from app.services.factor_lab.pages.base import Ctx, answer

    ideas = []
    for key, said in IDEAS.items():
        v = answer(Ctx("test", {"parts": key}), "ft_verdict", {})
        ideas.append({"said": said, "sentence": v["detail"]["ft_verdict"]["sentence"], "checks": [{"value": r["value"], "passed": r["passed"]} for r in v["tables"]["ft_verdict"]]})
    pid = next((p["id"] for p in call(API)["portfolios"] if p["name"] == "Core"), None) or call(API, {"name": "Core", "holdings": [{"ref": k, "weight": w} for k, w in MIX.items()]})["id"]
    own = call(f"{API}/{pid}/overview")
    styles = answer(Ctx("exposure", {"list": ", ".join(f"{k} {w * 100:g}" for k, w in MIX.items())}), "fe_styles", {})["tables"]["fe_styles"]
    line = own["tables"]["value_line"]
    out = {
        "to": line[-1]["date"], "ideas": ideas,
        "cards": {c["key"]: round(c["value"], 4) for c in own["summary_cards"] if c["value"] is not None},
        "line": [[r["date"], round(r["value"]), round(r["benchmark"])] for r in line],
        "holdings": [{"name": h["name"], **{k: round(h[k], 4) for k in ("weight", "day", "risk", "year")}} for h in own["tables"]["holdings"]],
        "styles": [{"name": r["name"], "mine": round(r["mine"]), "usual": round(r["usual"])} for r in styles],
    }
    (ROOT / "frontend/src/modules/home/answers.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
