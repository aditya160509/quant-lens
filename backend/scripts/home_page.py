"""The real answers the home page shows, worked out by the labs themselves and kept as two small files with their date.

    .venv/bin/python scripts/home_page.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
WEB = ROOT / "frontend"
LUCK, PICKED = 400, 50  # made-up factors, and how many shares each side of one holds
IDEAS = {"mom_12": "Buy last year's winners", "cheap": "Buy cheap companies", "rev_1m": "Buy what fell last month", "low_beta": "Buy the calmest shares"}
PAPERS = ("french:SMB", "french:HML", "french:RMW", "french:CMA", "french:Mom", "aqr:QMJ", "aqr:BAB", "jkp_usa:ret_1_0")
MIX = "AAPL 20, JPM 20, XOM 20, PG 20, NVDA 20"


def luck() -> dict:
    """Factors that buy and sell shares drawn from a hat each month, on real prices: what chance alone makes."""
    from app.services.factor_lab.core import build as B
    from app.services.factor_lab.core.market import market

    m = market()
    at = B.changes(m.dates, "month")
    at = at[at >= 252]
    made, ok = B.between(m, at, 1)[:-1], B.counted(m, at, B.Recipe())[:-1]
    rng = np.random.default_rng(11)
    r = np.zeros((LUCK, len(made)))
    for a in range(len(made)):
        its = made[a][ok[a] & np.isfinite(made[a])]
        for i in range(LUCK):
            pick = rng.permutation(len(its))[: 2 * PICKED]
            r[i, a] = its[pick[:PICKED]].mean() - its[pick[PICKED:]].mean()
    line = np.log1p(r).cumsum(1)
    best = int(np.argmax(line[:, -1]))
    keep = np.c_[np.zeros(LUCK), line[:, np.unique(np.linspace(0, len(made) - 1, 120).astype(int))]]
    return {"best": best, "yearly": float(np.expm1(line[best, -1] / len(made) * 12)), "years": round(len(made) / 12, 2), "of": LUCK, "picked": PICKED, "from": str(m.dates[at[0]].year), "to": str(m.dates[-1].year), "paths": np.round(keep * 100).astype(int).tolist()}


def few(rows: list[dict], most: int, *keys: str) -> list[dict]:
    at = np.unique(np.linspace(0, len(rows) - 1, min(most, len(rows))).astype(int))
    return [{k: round(v, 4) if isinstance(v := rows[i].get(k), float) else v for k in keys} for i in at]


def main() -> None:
    from app.services.factor_lab import pages
    from app.services.factor_lab.core import library
    from app.services.factor_lab.pages.base import Ctx, answer

    ideas = []
    for key, said in IDEAS.items():
        c = Ctx("test", {"parts": key})
        v, g = answer(c, "ft_verdict", {}), answer(c, "ft_growth", {})
        ideas.append({"key": key, "said": said, "formula": library.ALL[key].formula, "sentence": v["detail"]["ft_verdict"]["sentence"], "checks": v["tables"]["ft_verdict"], "line": few(g["tables"]["ft_growth"], 140, "date", "net")})
    papers = []
    for key in PAPERS:
        c = Ctx("factor", {"factor": key})
        t = {r["period"]: r for r in answer(c, "fl_record", {})["tables"]["fl_record"]}
        g, about = answer(c, "fl_growth", {}), pages.about(key)
        papers.append({"key": key, "name": about["name"], "paper": about["paper"], "year": about["year"], "sample": about["sample"], "periods": {k: round(r["yearly"], 4) for k, r in t.items()}, "line": few(g["tables"]["fl_growth"], 160, "date", "published")})
    hidden, risk = Ctx("hidden", {}), Ctx("risk", {"list": MIX})
    s, w, n = answer(hidden, "fh_strength", {}), answer(hidden, "fh_what", {}), answer(risk, "fr_now", {})
    out = {
        "to": ideas[0]["line"][-1]["date"], "ideas": ideas, "papers": papers,
        "hidden": {**{k: s["detail"]["fh_strength"][k] for k in ("fair", "textbook", "names", "days", "line")}, "rows": few(s["tables"]["fh_strength"][:14], 14, "factor", "value"), "named": few(w["tables"]["fh_what"], 7, "factor", "name", "share")},
        "risk": {**{k: n["detail"]["fr_now"][k] for k in ("yearly", "bad_day", "own")}, "mix": MIX, "rows": few([r for r in n["tables"]["fr_now"] if r["share"] > 0][:7], 7, "name", "share")},
    }
    (WEB / "src/modules/home").mkdir(parents=True, exist_ok=True)
    (WEB / "public").mkdir(exist_ok=True)
    (WEB / "src/modules/home/answers.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    x = luck()
    (WEB / "public/luck.json").write_text(json.dumps({"best": x["best"], "paths": x.pop("paths")}, separators=(",", ":")))
    (WEB / "src/modules/home/luck.json").write_text(json.dumps(x) + "\n")


if __name__ == "__main__":
    main()
