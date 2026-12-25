"""The real answers the home page shows, worked out by the labs themselves and kept in one small file with their date.

    .venv/bin/python scripts/home_page.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
IDEA, SAID, PAPER = "mom_12", "Buy last year's winners", "french:Mom"


def main() -> None:
    from app.services.factor_lab import pages
    from app.services.factor_lab.pages.base import Ctx, answer

    test, factor = Ctx("test", {"parts": IDEA}), Ctx("factor", {"factor": PAPER})
    v, g = answer(test, "ft_verdict", {}), answer(test, "ft_growth", {})
    year, record = pages.about(PAPER)["year"], answer(factor, "fl_record", {})["tables"]["fl_record"]
    then, since = next(r for r in record if r["period"].startswith("In its paper")), next(r for r in record if r["period"].startswith("Since it was published"))
    out = {
        "to": str(g["tables"]["ft_growth"][-1]["date"]), "said": SAID, "sentence": v["detail"]["ft_verdict"]["sentence"],
        "passed": [r["passed"] for r in v["tables"]["ft_verdict"]],
        "momentum": {"year": year, "then": round(then["yearly"], 4), "since": round(since["yearly"], 4)},
    }
    (ROOT / "frontend/src/modules/home/answers.json").write_text(json.dumps(out) + "\n")


if __name__ == "__main__":
    main()
