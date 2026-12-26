"""Runs, the analysis chapter, ready data and the example: what the pages ask for."""

from __future__ import annotations

import hashlib
import re
import time
from typing import Any

import numpy as np
import pandas as pd

from .. import studies
from ..studies.base import STUDIES, Cannot, clean
from . import advice, faults, reading, store, writing


def view(id: str) -> dict[str, Any]:
    """A table as the page shows it: columns, steps and what they did, faults, and what it can answer."""
    t = store.one("tables", id)
    f, log = store.frame(id)
    return clean({"id": id, "project": t["project"], "name": t["name"], "source": t["source"], "sheets": t["sheets"], "sheet": t["sheet"], "file": bool(t["file"]), "rows": len(f.df), "raw_rows": len(store.raw(id)), "columns": [faults.column(f, c) for c in f.df], "steps": [{**s, "did": d} for s, d in zip(t["steps"], log, strict=True)], "faults": faults.find(f), "shape": faults.shape(f), "aims": advice.objectives(f), "print": store.print_of(t)})


def page(id: str, start: int, n: int, sort: str = "", down: bool = False, find: str = "", only: list[int] | None = None) -> dict[str, Any]:
    f, _ = store.frame(id)
    d = f.df.assign(_row=np.arange(len(f.df)))
    if only is not None:
        d = d[d["_row"].isin(only)]
    if find:
        hit = np.zeros(len(d), bool)
        for c in f.df:
            hit |= d[c].astype("string").str.contains(find, case=False, regex=False, na=False).to_numpy()
        d = d[hit]
    if sort in f.df:
        d = d.sort_values(sort, ascending=not down, kind="stable", na_position="last")
    part = d.iloc[start : start + n]
    cols = {}
    for c in f.df:
        s = part[c]
        cols[c] = s.dt.strftime("%Y-%m-%d").tolist() if pd.api.types.is_datetime64_any_dtype(s) else clean(s.astype(object).where(s.notna(), None).tolist())
    return {"total": len(d), "start": start, "index": part["_row"].tolist(), "cols": cols}


def go(project: str, study: str, table: str | None, options: dict[str, Any], keep: bool = True) -> dict[str, Any]:
    """One run. The same question on the same data is not a new try: the first answer comes back."""
    s = STUDIES.get(study)
    if not s:
        raise KeyError(f"There is no study called {study}")
    store.one("projects", project)
    t = store.one("tables", table) if table else None
    if t and t["project"] != project:
        raise KeyError("This table is not here")
    mark = store.print_of(t) if t else ""
    options = {k: v for k, v in options.items() if v not in (None, "", [])}
    same = store.rows("SELECT * FROM runs WHERE project = ? AND study = ? AND tab = ? AND print = ? ORDER BY created DESC", project, study, table or "", mark)
    for r in same:
        if r["options"] == options:
            return shown(r)
    at = time.perf_counter()
    answer = studies.run(study, store.frame(table)[0] if table else None, options)
    r = {"id": store.new_id(), "project": project, "study": study, "tab": table or "", "options": options, "answer": answer, "print": mark, "title": "", "note": "", "mark": "", "seconds": round(time.perf_counter() - at, 3), "created": time.time()}
    if keep:
        store.put("runs", r)
        store.tell(project, "run", f"{s.question} {answer['said']}"[:400], r["id"])
    return shown(r)


def keep_answer(project: str, study: str, options: dict[str, Any], answer: dict[str, Any]) -> dict[str, Any]:
    """Keeps an answer that was made from other answers, not from a table."""
    r = {"id": store.new_id(), "project": project, "study": study, "tab": "", "options": options, "answer": answer, "print": "", "title": "", "note": "", "mark": "check", "seconds": 0, "created": time.time()}
    store.put("runs", r)
    return shown(r)


def named(r: dict[str, Any], labels: dict[str, dict[str, Any]]) -> str:
    """What a run is called until the reader names it: the method and the columns it used."""
    if r["study"] == "side_by_side":
        return "Results side by side"
    s, used = STUDIES.get(r["study"]), []
    for i in s.inputs if s else ():
        v = r["options"].get(i.key)
        if i.kind in ("column", "columns", "names") and v:
            used += [str(labels.get(c, {}).get("label") or c) for c in (v if isinstance(v, list) else [v])]
    used = list(dict.fromkeys(used))
    return (s.method if s else r["study"]) + (f": {', '.join(used[:3])}" + (f" and {len(used) - 3} more" if len(used) > 3 else "") if used else "")


def shown(r: dict[str, Any]) -> dict[str, Any]:
    s = STUDIES.get(r["study"])
    now = store.rows("SELECT * FROM tables WHERE id = ?", r["tab"]) if r["tab"] else []
    return {**r, "table": r["tab"] or None, "name": named(r, store.frame(r["tab"])[0].info if now else {}), "question": s.question if s else r["study"], "method": s.method if s else "", "page": s.page if s else "", "stale": bool(r["tab"]) and (not now or store.print_of(now[0]) != r["print"]), "table_name": now[0]["name"] if now else ""}


def package(r: dict[str, Any]) -> dict[str, bytes]:
    """The script of one result and the files it reads, on the data as it is now."""
    scripts, files = studies.code_with_data(r["study"], store.frame(r["tab"])[0] if r["tab"] else None, r["options"])
    return {**{k: v.encode() for k, v in scripts.items()}, **{f"{k}.csv": v.to_csv(index=False).encode() for k, v in files.items()}}


def again(id: str) -> dict[str, Any]:
    """The same question on the data as it is now, in the same place, so that the paper follows. Says which numbers moved."""
    r = store.one("runs", id)
    if not r["tab"]:
        return shown(r)
    t = store.one("tables", r["tab"])
    new = studies.run(r["study"], store.frame(r["tab"])[0], r["options"])
    old = r["answer"]["facts"]
    moved = [{"label": v["label"], "as": v["as"], "was": old[k]["value"], "now": v["value"]} for k, v in new["facts"].items() if k in old and old[k]["value"] != v["value"]]
    store.change("runs", id, answer=new, print=store.print_of(t))
    store.tell(r["project"], "again", f"{STUDIES[r['study']].question} was run on the changed data", id)
    return {**shown(store.one("runs", id)), "moved": moved}


def listed(project: str) -> list[dict[str, Any]]:
    """Every run without its tables."""
    out = []
    for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created DESC", project):
        v = shown(r)
        a = v.pop("answer")
        out.append({**v, "said": a["said"], "p": (a["facts"].get("p") or {}).get("value"), "tables": [{"id": x["id"], "title": x["title"]} for x in a["tables"]], "charts": [{"id": x["id"], "title": x["title"]} for x in a["charts"]], "facts": a["facts"]})
    return out


# --- the paper -----------------------------------------------------------------------


def text(t: str) -> dict[str, Any]:
    return {"type": "paragraph", "content": [{"type": "text", "text": t}]} if t else {"type": "paragraph"}


def heading(t: str, level: int) -> dict[str, Any]:
    return {"type": "heading", "attrs": {"level": level}, "content": [{"type": "text", "text": t}]}


def named_reading(run: dict[str, Any], parts: list[str], said: str) -> dict[str, Any]:
    """The words under an exhibit, which name it, so that no table stands alone."""
    content: list[dict[str, Any]] = [{"type": "text", "text": "Interpretation of "}]
    for i, p in enumerate(parts):
        content += [*([{"type": "text", "text": ", " if i < len(parts) - 1 else " and "}] if i else []), {"type": "ref", "attrs": {"run": run["id"], "part": p}}]
    return {"type": "paragraph", "content": [*content, {"type": "text", "text": f": {said}"}]}


def put_in(run: dict[str, Any], table: str | None, chart: str | None, caption: str = "") -> list[dict[str, Any]]:
    out = []
    if table:
        out.append({"type": "exhibit", "attrs": {"run": run["id"], "part": f"table:{table}", "caption": caption}})
    if chart:
        out.append({"type": "exhibit", "attrs": {"run": run["id"], "part": f"chart:{chart}", "caption": caption}})
    return out


OUTLINE = {
    "college": (("Introduction", ("Background of the study", "Need for the study", "Objectives of the study", "Scope of the study", "Limitations of the study")), ("Review of literature", ()), ("Research methodology", ("Research design", "Sample and how it was chosen", "Questionnaire", "Tools used")), ("Profile of the industry and company", ()), ("Data analysis and interpretation", ()), ("Findings, suggestions and conclusion", ("Findings", "Suggestions", "Conclusion"))),
    "thesis": (("Introduction", ()), ("Literature and hypotheses", ()), ("Data and method", ()), ("Results", ()), ("Discussion", ()), ("Conclusion", ())),
    "article": (("Introduction", ()), ("Related work", ()), ("Data", ()), ("Method", ()), ("Results", ()), ("Robustness", ()), ("Conclusion", ())),
}


def outline(template: str) -> dict[str, Any]:
    """An empty paper with its parts."""
    out: list[dict[str, Any]] = []
    for h, subs in OUTLINE.get(template, OUTLINE["article"]):
        out += [heading(h, 1), *([x for s in subs for x in (heading(s, 2), text(""))] or [text("")])]
    return {"type": "doc", "content": out}


def paper(project: str) -> dict[str, Any]:
    p = store.one("projects", project)
    got = store.rows("SELECT * FROM papers WHERE project = ?", project)
    template = {"college": "college", "thesis": "thesis"}.get(p["kind"], "article" if p["kind"] != "quick" else "plain")
    return got[0] if got else {"project": project, "doc": outline(template), "setup": {"template": template, "title": p["name"]}, "updated": 0}


def save_paper(project: str, doc: dict[str, Any], setup: dict[str, Any], seen: float | None = None) -> dict[str, Any]:
    store.one("projects", project)
    old = store.rows("SELECT updated, doc FROM papers WHERE project = ?", project)
    if old and seen is not None and old[0]["updated"] - seen > 0.001:
        raise ValueError("The paper was changed in another window. Reload to see it")
    now, words = time.time(), count(doc)
    store.put("papers", {"project": project, "doc": doc, "setup": setup, "updated": now})
    last = store.rows("SELECT id, at FROM versions WHERE project = ? ORDER BY at DESC LIMIT 1", project)
    if not last or now - last[0]["at"] > 300:
        store.put("versions", {"project": project, "doc": doc, "words": words, "at": now})
    else:
        store.change("versions", last[0]["id"], doc=doc, words=words)
    store.tell(project, "write", f"The paper has {words:,} words", "paper")
    return {"updated": now, "words": words}


def count(n: dict[str, Any]) -> int:
    return len(n.get("text", "").split()) + sum(count(c) for c in n.get("content") or [])


def settled(project: str) -> writing.Paper:
    p = paper(project)
    held: dict[str, Any] = {}

    def run_of(id: str) -> dict[str, Any] | None:
        if id not in held:
            got = store.rows("SELECT * FROM runs WHERE id = ? AND project = ?", id, project)
            held[id] = shown(got[0]) if got else None
        return held[id]

    refs = {r["key"]: r["csl"] for r in store.rows("SELECT key, csl FROM refs WHERE project = ?", project)}
    return writing.settle(p["doc"], p["setup"], run_of, refs)


_pages: dict[str, list[bytes]] = {}


def kept(mark: str) -> list[bytes] | None:
    return _pages.get(mark)


def pages(project: str) -> tuple[str, list[bytes]]:
    """The paper as pictures of its pages, kept until something in it changes."""
    p = settled(project)
    src, art = writing.typst_source(p)
    mark = hashlib.sha256(src.encode() + b"".join(art.values())).hexdigest()[:16]
    if mark not in _pages:
        got = writing.pdf(p, png=True)
        while len(_pages) >= 6:
            _pages.pop(next(iter(_pages)))
        _pages[mark] = got if isinstance(got, list) else [got]
    return mark, _pages[mark]


def chapter(project: str, table: str, questions: list[str], aims: list[dict[str, Any]], replace: bool = False) -> dict[str, Any]:
    """The analysis chapter: a table, a chart and a reading for each question, then each objective with its test, then the findings, each tied to its table."""
    f, _ = store.frame(table)
    if not questions and not aims:
        raise Cannot("Choose at least one question or objective")
    body: list[dict[str, Any]] = []
    findings: list[tuple[str, dict[str, Any], str]] = []
    failed: list[str] = []
    if questions:
        body.append(heading("What the respondents answered", 2))
    for c in questions:
        try:
            r = go(project, "answers", table, {"col": c})
        except Cannot as e:
            failed.append(f"{f.label(c)}: {e}")
            continue
        a = r["answer"]
        body += [heading(f.label(c), 3), *put_in(r, a["tables"][0]["id"], a["charts"][0]["id"], a["tables"][0]["title"]), named_reading(r, [f"table:{a['tables'][0]['id']}", f"chart:{a['charts'][0]['id']}"], a["write"])]
        findings.append((a["write"].split(". ")[0].rstrip(".") + ".", r, a["tables"][0]["id"]))
    limits: list[str] = []
    for i, g in enumerate(aims):
        try:
            r = go(project, g["study"], table, g.get("settings") or {})
        except Cannot as e:
            failed.append(f"{g.get('said') or g['study']}: {e}")
            continue
        a = r["answer"]
        main = a["tables"][-1 if r["study"] in ("two_groups", "two_groups_ranks", "before_after", "before_after_ranks") else 0]["id"]
        first = a["tables"][0]["id"]
        body += [heading(f"Objective {i + 1}: {g.get('said') or r['question']}", 2), text(f"{r['method']} was used."), *put_in(r, first, None), *(put_in(r, main, None) if main != first else []), *(put_in(r, None, a["charts"][0]["id"]) if a["charts"] else []), named_reading(r, [f"table:{first}", *([f"table:{main}"] if main != first else []), *([f"chart:{a['charts'][0]['id']}"] if a["charts"] else [])], a["said"]), *([text(a["write"])] if a["write"] != a["said"] else [])]
        findings.append((a["said"], r, main))
        limits += a["limits"]
    if not body:
        raise Cannot("; ".join(failed)[:300])
    items = [{"type": "listItem", "content": [{"type": "paragraph", "content": [{"type": "text", "text": f"{said} ("}, {"type": "ref", "attrs": {"run": r["id"], "part": f"table:{t}"}}, {"type": "text", "text": ")"}]}]} for said, r, t in findings]
    found = [{"type": "orderedList", "content": items}]
    p = paper(project)
    doc = p["doc"]["content"]
    doc = _into(doc, r"analysis|results", body, replace)
    doc = _into(doc, r"^findings$", found, True) if any(_named(n, r"^findings$") for n in doc) else [*doc, heading("Findings", 1), *found]
    save_paper(project, {"type": "doc", "content": doc}, p["setup"])
    return {"added": len(findings), "failed": failed, "limits": list(dict.fromkeys(limits))}


def _named(n: dict[str, Any], pattern: str) -> bool:
    return n["type"] == "heading" and bool(re.search(pattern, "".join(c.get("text", "") for c in n.get("content") or []).strip(), re.I))


def _into(doc: list[dict[str, Any]], pattern: str, new: list[dict[str, Any]], replace: bool) -> list[dict[str, Any]]:
    """Under the heading that fits, after what is there or in its place. A new chapter when there is none."""
    at = next((i for i, n in enumerate(doc) if _named(n, pattern)), None)
    if at is None:
        return [*doc, heading("Data analysis and interpretation", 1), *new]
    level = doc[at]["attrs"]["level"]
    end = next((i for i in range(at + 1, len(doc)) if doc[i]["type"] == "heading" and doc[i]["attrs"]["level"] <= level), len(doc))
    held = [] if replace else [n for n in doc[at + 1 : end] if n != {"type": "paragraph"}]
    return [*doc[: at + 1], *held, *new, *doc[end:]]


# --- ready data -----------------------------------------------------------------------------


SHELF = (
    {"id": "companies", "name": "US companies, year by year", "about": "Return on assets, Tobin's Q, debt, margin, growth and size of the names you choose, from their filings, with the day they became known.", "source": "Company filings at the SEC", "asks": ("names", "from")},
    {"id": "stocks", "name": "Stocks, month by month", "about": "Return, size of moves and volume of the names you choose, with the market and factors beside them.", "source": "Prices held by ATLAS, factors from Kenneth French", "asks": ("names", "from", "freq")},
    {"id": "factors", "name": "Factor returns", "about": "Market, size, value, profitability, investment, momentum and cash.", "source": "Kenneth French's data library", "asks": ("from", "freq")},
    {"id": "signals", "name": "Published signals", "about": "Monthly return of 153 known signals in the US since 1926, each long the good side and short the bad.", "source": "Global Factor Data (Jensen, Kelly and Pedersen)", "asks": ("from",)},
    {"id": "india", "name": "India, factor returns", "about": "Market, size, value and winners less losers, day by day or month by month.", "source": "IIM Ahmedabad, as held by ATLAS", "asks": ("from", "freq")},
    {"id": "macro", "name": "The economy", "about": "Rates, inflation, jobs, spreads and fear.", "source": "FRED, as held by ATLAS", "asks": ("from", "freq")},
)


def shelf(project: str, id: str, names: list[str], since: str = "", freq: str = "month") -> dict[str, Any]:
    from app.services.shared.french import factor_returns
    from app.services.shared.market import by_quotes, matrix
    from app.services.shared.prices import BACKEND_DATA, normalize_symbol

    from ..data_loader import load_macro

    rule = {"day": None, "month": "ME", "quarter": "QE", "year": "YE"}.get(freq, "ME")
    held = BACKEND_DATA / "factor_files"
    if id == "companies":
        out = companies(held / "statements.parquet", [normalize_symbol(n) for n in names], since)
    elif id in ("signals", "india"):
        d = pd.read_parquet(held / ("jkp_usa.parquet" if id == "signals" else "india.parquet"))
        d["date"] = pd.to_datetime(d["date"])
        d = d.set_index("date").loc[since or None :].dropna(how="all")
        out = ((1 + d).resample(rule).prod(min_count=1) - 1 if id == "india" and rule else d).dropna(how="all").rename_axis("date").reset_index()
    elif id == "macro":
        d = load_macro().set_index("Date")
        d = d.select_dtypes("number").loc[lambda x: x.notna().any(axis=1)]
        d = d.resample(rule).last() if rule else d
        out = d.loc[since or None :].dropna(how="all").reset_index()
    else:
        fac = factor_returns()
        fac.index = pd.to_datetime(fac.index)
        fac.columns = [str(c).lower().replace("-", "_") for c in fac]
        fac = (1 + fac).resample(rule).prod(min_count=1) - 1 if rule else fac
        fac = fac.loc[since or None :].dropna(how="all")
        if id == "factors":
            out = fac.rename_axis("date").reset_index()
        elif id == "stocks":
            syms, known = [normalize_symbol(n) for n in names], set(by_quotes()[0])
            if not syms:
                raise Cannot("Choose at least one name")
            if missing := [s for s in syms if s not in known]:
                raise Cannot(f"There are no prices for {', '.join(missing[:5])}")
            px, vol = matrix(syms, "Close"), matrix(syms, "Volume")
            px.index, vol.index = pd.to_datetime(px.index), pd.to_datetime(vol.index)
            day = px.pct_change(fill_method=None)
            if rule:
                r, sw, v = px.resample(rule).last().pct_change(fill_method=None), day.resample(rule).std(), (px * vol).resample(rule).mean()
            else:
                r, sw, v = day, day.rolling(21).std(), px * vol
            long = pd.concat({"return": r.stack(), "swings": sw.stack(), "traded": v.stack()}, axis=1).rename_axis(["date", "ticker"]).reset_index()
            out = long[long["date"] >= (since or "1900")].merge(fac, left_on="date", right_index=True, how="left").dropna(subset=["return"])
        else:
            raise KeyError("This is not on the shelf")
    if out.empty:
        raise Cannot("There is nothing after that date")
    out.columns = reading.short_names([str(c) for c in out.columns])
    info = {c: {"label": c.replace("_", " ")} for c in out}
    info, steps = reading.look(out, info)
    item = next(s for s in SHELF if s["id"] == id)
    syms = [normalize_symbol(n) for n in names]
    if id == "signals":
        about = pd.read_parquet(held / "jkp_names.parquet").set_index("key")
        for c in out.columns[1:]:
            if c in about.index:
                info[c]["label"] = f"{about.at[c, 'name']} ({about.at[c, 'paper']})"
    return store.add_table(project, item["name"] if id not in ("stocks", "companies") else ", ".join(syms[:4]) + (" and more" if len(syms) > 4 else ""), out.reset_index(drop=True), info, steps, source=item["source"])


def companies(path: Any, names: list[str], since: str) -> pd.DataFrame:
    """One row a company and year, with the ratios theses use. The last twelve months are added up from quarters as they were first filed."""
    if not names:
        raise Cannot("Choose at least one company")
    d = pd.read_parquet(path)
    d = d[d["ticker"].isin(names)]
    if missing := [n for n in names if n not in set(d["ticker"])]:
        raise Cannot(f"There are no filings for {', '.join(missing[:5])}")
    d = d.assign(end=pd.to_datetime(d["end"]), known=pd.to_datetime(d["known"])).sort_values(["ticker", "end"]).drop_duplicates(["ticker", "end"], keep="first")
    d["year"] = d["end"].dt.year
    y = d.groupby(["ticker", "year"], as_index=False).last().sort_values(["ticker", "year"])
    g, rat = y.groupby("ticker"), lambda a, b: (a / b.where(b > 0)).replace([np.inf, -np.inf], np.nan)
    out = pd.DataFrame({"ticker": y["ticker"], "year": y["year"], "known": y["known"], "assets": y["assets"], "revenue": y["revenue"], "net_income": y["net_income"], "return_on_assets": rat(y["net_income"], y["assets"]), "return_on_equity": rat(y["net_income"], y["equity"]), "debt_to_assets": rat(y["liabilities"], y["assets"]), "cash_to_assets": rat(y["cash"], y["assets"]), "margin": rat(y["net_income"], y["revenue"]), "log_assets": np.log(y["assets"].where(y["assets"] > 0)), "revenue_growth": rat(y["revenue"], g["revenue"].shift()) - 1, "asset_growth": rat(y["assets"], g["assets"].shift()) - 1})
    # Market value on the day the year's last figures became known, from the price that was quoted at the end of that month.
    from app.services.factor_lab.core import statements

    if (q := statements.quoted()) is not None:
        t = statements.table()
        n = y[["ticker", "end", "known"]].merge(t[["ticker", "end", "known", "shares"]], on=["ticker", "end", "known"], how="left")["shares"].to_numpy(float)
        month = y["known"].dt.to_period("M").dt.to_timestamp()
        price = np.array([q.at[m, s] if s in q and m in q.index else np.nan for m, s in zip(month, y["ticker"], strict=True)], float)
        value = pd.Series(n * price, index=y.index)
        out = out.assign(market_value=value, book_to_market=rat(y["equity"], value), tobins_q=rat(value + y["assets"] - y["equity"], y["assets"]))
    return out[out["year"] >= int((since or "1900")[:4])].dropna(axis=1, how="all").reset_index(drop=True)


# --- the example --------------------------------------------------------------------------------


def example() -> dict[str, Any]:
    """A finished project to open and take apart. The answers are made up, and it says so."""
    rng = np.random.default_rng(11)
    n = 212
    trust = rng.normal(size=n)
    ease = 0.35 * trust + rng.normal(size=n) * 0.95
    sat = 0.45 * trust + 0.35 * ease + rng.normal(size=n) * 0.7
    stay = 0.6 * sat + 0.15 * trust + rng.normal(size=n) * 0.7
    words = ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"]
    ask = {"trust": ["I trust the app to keep my money safe", "The app does what it promises", "I feel my details are safe with the app"], "ease": ["The app is easy to use", "I can find what I need quickly", "Paying takes only a few steps"], "sat": ["I am satisfied with the app", "The app meets my needs", "Using the app is a pleasant experience"], "stay": ["I will go on using this app", "I would recommend this app to a friend", "This app is my first choice"]}
    d = pd.DataFrame({"Timestamp": pd.date_range("2026-08-03 09:12", periods=n, freq="97min").strftime("%d/%m/%Y %H:%M:%S"), "Gender": rng.choice(["Male", "Female"], n, p=[0.52, 0.48]), "Age": rng.choice(["18 to 25", "26 to 35", "36 to 45", "Above 45"], n, p=[0.41, 0.33, 0.17, 0.09]), "Which app do you use most?": rng.choice(["PhonePe", "Google Pay", "Paytm", "Bank's own app"], n, p=[0.38, 0.34, 0.16, 0.12]), "Payments in a month": np.clip(np.round(np.exp(2.6 + 0.35 * stay + rng.normal(size=n) * 0.5)), 1, 150).astype(int).astype(str)})
    for key, x in (("trust", trust), ("ease", ease), ("sat", sat), ("stay", stay)):
        for q in ask[key]:
            d[q] = [words[int(np.clip(np.round(2.35 + 0.85 * v + e), 0, 4))] for v, e in zip(x, rng.normal(size=n) * 0.62, strict=True)]
    d.loc[rng.choice(n, 6, replace=False), "Payments in a month"] = ""
    d.loc[[17, 90], "Gender"] = ["male ", "female"]
    p = store.create("What keeps people with their payment app", "college", example=True)
    t = store.add_file(p["id"], "Payment app survey (made-up answers).csv", d.to_csv(index=False).encode())
    f, _ = store.frame(t["id"])
    cols = [c for c in f.df if f.kind(c) == "scale"]
    named = {"Trust": cols[:3], "Ease of use": cols[3:6], "Satisfaction": cols[6:9], "Loyalty": cols[9:]}
    steps = [*store.one("tables", t["id"])["steps"], {"op": "tidy", "col": "gender"}, *({"op": "score", "name": k, "cols": v, "how": "mean"} for k, v in named.items())]
    store.change("tables", t["id"], steps=steps)
    app = next(c for c in f.df if "app_do_you" in c or f.label(c).startswith("Which app"))
    aims = [
        {"said": "How far do users agree with each statement?", "study": "agreement", "settings": {"cols": cols}},
        {"said": "Are the questions on trust reliable?", "study": "reliability", "settings": {"cols": named["Trust"]}},
        {"said": "Does loyalty differ between men and women?", "study": "two_groups", "settings": {"y": "loyalty", "by": "gender"}},
        {"said": "Does the choice of app depend on age?", "study": "two_answers", "settings": {"row": "age", "col": app}},
        {"said": "What explains loyalty?", "study": "regression", "settings": {"y": "loyalty", "x": ["satisfaction"], "controls": ["trust", "ease_of_use"]}},
    ]
    store.put("papers", {"project": p["id"], "doc": outline("college"), "setup": {"template": "college", "title": p["name"], "author": "Example student", "guide": "Example guide", "college": "Example College of Commerce", "degree": "Master of Business Administration", "year": "2026"}, "updated": time.time()})
    chapter(p["id"], t["id"], ["gender", "age", app], aims)
    return store.one("projects", p["id"])

