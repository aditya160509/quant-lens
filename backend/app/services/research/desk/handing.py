"""Handing work in: the plan for a registry, answers to a referee, a poster, made-up data of the same shape, a fixed copy, statements, and one search over the project."""

from __future__ import annotations

import datetime as dt
import hashlib
import io
import json
import re
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from ..studies.base import STUDIES, Cannot
from . import figures, judge, store, work, writing

# --- one search ---------------------------------------------------------------------------


def words_of(n: dict[str, Any]) -> str:
    return n.get("text", "") + "".join(words_of(c) for c in n.get("content") or [])


def search(project: str, text: str) -> list[dict[str, Any]]:
    """Everything in the project that holds these words: results, data, papers, the draft, notes and comments."""
    want = text.lower().split()
    hit = lambda t: all(w in t.lower() for w in want)  # noqa: E731
    out: list[dict[str, Any]] = []

    def add(kind: str, name: str, said: str, go: str, **more: Any) -> None:
        low = said.lower()
        at = max(0, min((low.find(w) for w in want if w in low), default=0) - 50)
        out.append({"kind": kind, "name": name[:120], "said": ("…" if at else "") + said[at : at + 170].strip(), "go": go, **more})

    p = store.one("projects", project)
    for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created DESC", project):
        v = work.shown(r)
        if hit(" ".join((v["name"], r["title"] or "", v["question"], r["answer"]["said"], r["note"] or ""))):
            add("Result", r["title"] or v["name"], r["answer"]["said"] + (f" {r['note']}" if r["note"] else ""), f"{v['page']}/{r['study']}", run=r["id"])
    for t in store.rows("SELECT * FROM tables WHERE project = ?", project):
        f, _ = store.frame(t["id"])
        cols = [f.label(c) for c in f.df if hit(f.label(c)) or hit(c)]
        if hit(t["name"]) or cols:
            add("Data", t["name"], ", ".join(cols[:6]) or f"{len(f.df):,} rows", "data", table=t["id"])
    for r in store.rows("SELECT * FROM refs WHERE project = ?", project):
        said = " ".join(str(x) for x in [r["csl"].get("title", ""), *(a.get("family", "") for a in r["csl"].get("author") or []), *(v for v in r["mine"].values() if isinstance(v, str))])
        if hit(said):
            add("Paper", str(r["csl"].get("title") or r["key"]), said, "library", ref=r["id"])
    under = ""
    for n in (work.paper(project)["doc"].get("content")) or []:
        t = words_of(n)
        if n["type"] == "heading":
            under = t
        if t and hit(t):
            add("Draft", under or "The paper", t if t != under else "A heading of the paper", "paper")
    for d in (p["state"].get("diary") or []):
        if hit(d["text"]):
            add("Diary", dt.datetime.fromtimestamp(d["at"]).strftime("%d %B %Y"), d["text"], "")
    for c in store.rows("SELECT * FROM comments WHERE project = ? ORDER BY at DESC", project):
        if hit(c["text"]):
            add("Comment", c["who"], c["text"], "")
    for c in p["state"].get("claims") or []:
        if hit(c["text"]):
            add("Claim", c["text"], c["text"], "")
    return out[:60]


# --- a plan for a registry ------------------------------------------------------------------------------

HEADS = {
    "osf": ("OSF preregistration", ("Study information", "Hypotheses", "Design plan", "Sampling plan", "Variables", "Analysis plan", "Inference criteria", "Data exclusion", "Other")),
    "aea": ("AEA RCT Registry", ("Abstract", "Hypotheses", "Intervention and design", "Randomisation and unit", "Primary outcomes", "Sample size and power", "Analysis plan", "Institutional review", "Other")),
}


def plan(project: str, study: str, style: str) -> bytes:
    """The signed claim and the settings under the headings that the registry asks for. What only the reader knows is left as a line to fill in."""
    p, s = store.one("projects", project), STUDIES.get(study)
    mine = (p["state"].get("plans") or {}).get(study) or {}
    if not s or not mine.get("claim"):
        raise Cannot("Write what you expect on the Plan tab first")
    run = next(iter(store.rows("SELECT * FROM runs WHERE project = ? AND study = ? ORDER BY created DESC", project, study)), None)
    f = store.frame(run["tab"])[0] if run and run["tab"] else None
    name = lambda c: f.label(c) if f is not None and isinstance(c, str) and c in f.df else str(c)  # noqa: E731
    used = [(i.label, ", ".join(name(c) for c in (v if isinstance(v, list) else [v]))) for i in s.inputs if run and (v := run["options"].get(i.key)) not in (None, "", [])]
    sees = judge.sees(run["tab"]) if run and run["tab"] else None
    setup = work.paper(project)["setup"]
    title, heads = HEADS[style]
    fill = "[To be filled in]"
    signed = mine.get("signed")
    when = f"This plan was signed on {dt.datetime.fromtimestamp(signed['at']):%d %B %Y}, after {signed['looks']} look{'s' if signed['looks'] != 1 else ''} at the data with this study." if signed else "This plan has not been signed."
    settings = [f"{a}: {b}" for a, b in used]
    size = f"The data hold {sees['rows']:,} rows. With 80% power at the 5% level that shows a difference of {sees['difference']:.2f} standard deviations between two equal groups, or a correlation of {sees['link']:.2f}." if sees else fill
    steps = [x["said"] for x in store.frame(run["tab"])[1] if x.get("said")] if run and run["tab"] else []
    claim, who, wrong = [mine["claim"]], [mine.get("who") or fill], [f"The claim is given up if: {mine.get('wrong') or fill}"]
    small = [f"The smallest effect that would matter: {mine.get('smallest') or fill}"]
    method = [f"{s.method}. {s.about}", *settings]
    if style == "osf":
        said = [[f"{setup.get('title') or p['name']}", f"{setup.get('author') or fill}"], claim, [fill, *who], [size, "The data were already collected when this plan was written." if f is not None else fill], settings or [fill], method, ["Two-sided tests at the 5% level.", *wrong, *small], steps or ["No rows were left out."], [when]]
    else:
        said = [[f"{setup.get('title') or p['name']}. {setup.get('abstract') or ''}".strip()], claim, [fill, *who], [fill], [b for a, b in used if "explain" in a.lower() or "result" in a.lower()][:3] or [fill], [size, *small], [*method, "Two-sided tests at the 5% level.", *wrong], [fill], [when]]
    nodes = [work.heading(title, 1)]
    for h, ps in zip(heads, said, strict=True):
        nodes += [work.heading(h, 2), *map(work.text, ps)]
    return writing.docx(writing.settle({"type": "doc", "content": nodes}, {"template": "plain", "title": title}, lambda _: None, {}))


# --- answers to a referee ----------------------------------------------------------------------------


def split_letter(text: str) -> list[dict[str, str]]:
    """A letter as its separate points. Numbered points are kept as numbered, else each paragraph is one."""
    who, out = "", []
    for line in re.split(r"\n\s*\n|\n(?=\s*(?:\(?\d{1,2}[.)]|[-•*]|(?:Major|Minor)?\s*(?:Comment|Point)\s*#?\d+)\s)", text.replace("\r", "")):
        t = " ".join(line.split())
        if not t:
            continue
        if re.fullmatch(r"(reviewer|referee|examiner|editor|guide)\s*#?\s*\w{0,3}\s*:?", t, re.I):
            who = t.rstrip(":").strip()
            continue
        if m := re.match(r"((?:reviewer|referee|examiner)\s*#?\d+)\s*[:.]\s*", t, re.I):
            who, t = m.group(1), t[m.end() :]
        numbered = re.match(r"\(?\d{1,2}[.)]\s*|[-•*]\s*|(?:Major|Minor)?\s*(?:Comment|Point)\s*#?\d+\s*[:.]?\s*", t, re.I)
        t = t[numbered.end() :] if numbered else t
        if len(t) > 8:
            out.append({"who": who, "text": t})
    if not out:
        raise Cannot("There is nothing in it that reads like a comment")
    return out[:200]


def answers(project: str) -> bytes:
    """The letter back: each comment, what was done, and the result it rests on."""
    p = store.one("projects", project)
    rows = p["state"].get("referee") or []
    if not rows:
        raise Cannot("Put in their comments first")
    nodes, who = [work.heading("Answers to the comments", 1), work.text(str(work.paper(project)["setup"].get("title") or p["name"]))], None
    for i, r in enumerate(rows):
        if r.get("who") and r["who"] != who:
            who = r["who"]
            nodes.append(work.heading(who, 2))
        nodes += [{"type": "paragraph", "content": [{"type": "text", "text": f"{i + 1}. ", "marks": [{"type": "bold"}]}, {"type": "text", "text": r["text"], "marks": [{"type": "italic"}]}]}, work.text(r.get("answer") or "[Not answered yet]")]
        if r.get("run"):
            got = store.rows("SELECT * FROM runs WHERE id = ? AND project = ?", r["run"], project)
            if got:
                nodes.append({"type": "exhibit", "attrs": {"run": r["run"], "part": f"table:{got[0]['answer']['tables'][0]['id']}", "caption": ""}})
        if r.get("where"):
            nodes.append(work.text(f"In the paper: {r['where']}."))

    def run_of(id: str) -> dict[str, Any] | None:
        got = store.rows("SELECT * FROM runs WHERE id = ? AND project = ?", id, project)
        return work.shown(got[0]) if got else None

    return writing.docx(writing.settle({"type": "doc", "content": nodes}, {"template": "article", "title": "Answers to the comments"}, run_of, {}))


# --- a poster -----------------------------------------------------------------------------------------


def poster(project: str) -> bytes:
    """One A1 sheet: the question, the main finding large, up to four exhibits, how it was done, and what it does not show."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Mm, Pt

    p, doc = store.one("projects", project), work.paper(project)
    s, runs = doc["setup"], {r["id"]: r for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", project)}
    used: list[str] = []

    def walk(n: dict[str, Any]) -> None:
        if n.get("type") == "exhibit" and str(n["attrs"].get("part", "")).startswith("chart"):
            used.append(n["attrs"]["run"])
        for c in n.get("content") or []:
            walk(c)

    walk(doc["doc"])
    good = [r for r in runs.values() if r["mark"] not in ("mistake", "check") and r["answer"]["charts"]]
    order = [r for r in good if r["mark"] == "main"] + [runs[i] for i in dict.fromkeys(reversed(used)) if i in runs] + good[::-1]
    pick = list({r["id"]: r for r in order}.values())[:4]
    if not pick:
        raise Cannot("There is no result with a chart yet")
    ink, soft = RGBColor(0x1A, 0x1A, 0x1A), RGBColor(0x60, 0x60, 0x60)
    d = Presentation()
    d.slide_width, d.slide_height = Mm(594), Mm(841)
    page = d.slides.add_slide(d.slide_layouts[6])

    def write(lines: list[str], x: float, y: float, w: float, h: float, size: int, bold: bool = False, tone: Any = ink) -> None:
        box = page.shapes.add_textbox(Mm(x), Mm(y), Mm(w), Mm(h)).text_frame
        box.word_wrap = True
        for i, t in enumerate(lines):
            par = box.paragraphs[0] if i == 0 else box.add_paragraph()
            r = par.add_run()
            r.text, r.font.size, r.font.bold, r.font.color.rgb, r.font.name = t, Pt(size), bold, tone, "Calibri"
            par.space_after = Pt(size * 0.4)

    title = str(s.get("title") or p["name"])
    write([title], 30, 28, 534, 70, 66 if len(title) < 60 else 52, True)
    write([", ".join(str(s[k]) for k in ("author", "college", "year") if s.get(k))], 30, 98, 534, 18, 26, tone=soft)
    lead = pick[0]["answer"]["said"]
    write([lead], 30, 128, 534, 75, 40 if len(lead) < 170 else 32, True)
    for i, r in enumerate(pick):
        x, y = 30 + 272 * (i % 2), 225 + 235 * (i // 2)
        first, _, rest = r["answer"]["said"].partition(". ")
        write([r["title"] or first.rstrip(".") + "."], x, y, 262, 26, 22, True)
        pic = page.shapes.add_picture(io.BytesIO(figures.draw(r["answer"]["charts"][0], "png", 6.4)), Mm(x), Mm(y + 28), width=Mm(258))
        if pic.height > Mm(150):
            pic.width, pic.height = int(pic.width * Mm(150) / pic.height), Mm(150)
        said = r["answer"]["said"] if r["title"] else rest
        write([said if len(said) < 230 else said[:230].rsplit(". ", 1)[0].rstrip(".") + "."], x, y + 32 + pic.height / 36000, 258, 42, 19, tone=soft)
    how = judge.paragraphs(project)
    write(["How it was done"], 30, 700, 262, 14, 24, True)
    write([t for t in how["method"][:3]], 30, 716, 258, 100, 17, tone=soft)
    write(["What it does not show"], 302, 700, 262, 14, 24, True)
    write(list(dict.fromkeys(x for r in pick for x in r["answer"]["limits"]))[:4], 302, 716, 258, 100, 17, tone=soft)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


# --- data that cannot be shared -----------------------------------------------------------------------


def same_shape(table: str) -> pd.DataFrame:
    """Made-up rows with the same columns, spreads, links and gaps, and no real row among them. Links are kept by rank; numbers are read off a smoothed curve, never copied."""
    f, _ = store.frame(table)
    d, rng = f.df, np.random.default_rng(7)
    n = len(d)
    if n < 20:
        raise Cannot("With fewer than 20 rows made-up data would come too close to the real ones")
    codes = {}
    for c in d:
        k = f.kind(c)
        if k in ("text", "id") or (k != "date" and not pd.api.types.is_numeric_dtype(d[c]) and d[c].nunique() > 60):
            continue
        codes[c] = pd.to_numeric(d[c], errors="coerce") if pd.api.types.is_numeric_dtype(d[c]) else d[c].astype("datetime64[s]").astype("int64").where(d[c].notna()).astype(float) if pd.api.types.is_datetime64_any_dtype(d[c]) else pd.Series(pd.factorize(d[c], sort=True)[0], index=d.index).replace(-1, np.nan).astype(float)
    out = {}
    if codes:
        x = pd.DataFrame(codes)
        r = x.rank(pct=True).corr(min_periods=10).fillna(0).to_numpy(copy=True)
        np.fill_diagonal(r, 1)
        v, q = np.linalg.eigh(2 * np.sin(np.pi * r / 6))
        root = q * np.sqrt(np.clip(v, 1e-6, None))
        z = rng.normal(size=(n, len(codes))) @ root.T
        u = stats.norm.cdf(z / np.sqrt((root**2).sum(1)))
        for j, c in enumerate(codes):
            real = x[c].dropna().sort_values().to_numpy()
            few = len(np.unique(real)) <= 30
            if few:
                vals, cnt = np.unique(real, return_counts=True)
                new = vals[np.searchsorted(np.cumsum(cnt) / cnt.sum(), u[:, j]).clip(0, len(vals) - 1)]
            else:
                grid = np.linspace(0.01, 0.99, 41)
                new = np.interp(u[:, j], grid, np.quantile(real, grid))
                digits = max((len(f"{v_:.10f}".rstrip("0").split(".")[1]) for v_ in real[:200]), default=0)
                new = np.round(new, min(digits, 6))
            if pd.api.types.is_datetime64_any_dtype(d[c]):
                new = pd.to_datetime(new.astype("int64"), unit="s").normalize()
            elif not pd.api.types.is_numeric_dtype(d[c]):
                new = pd.Series(sorted(d[c].dropna().unique()), dtype=object).to_numpy()[new.astype(int)]
            out[c] = pd.Series(new).mask(rng.random(n) < d[c].isna().mean())
    for c in d:
        if c not in out:
            word = f.label(c)[:20]
            ids = d[c].nunique() < n * 0.9
            pick = rng.integers(1, d[c].nunique() + 1, n) if ids else np.arange(1, n + 1)
            out[c] = pd.Series([f"{word} {i}" for i in pick]).mask(rng.random(n) < d[c].isna().mean())
    made = pd.DataFrame({c: out[c] for c in d})
    for c in d:  # a score is still made from its questions
        parts = [q for q in f.info[c].get("from") or [] if q in made]
        if len(parts) > 1 and np.allclose(d[parts].mean(axis=1).fillna(0), d[c].fillna(0), atol=1e-6):
            made[c] = made[parts].mean(axis=1)
    return made


# --- a fixed copy -----------------------------------------------------------------------------------------


def seal_files(project: str, files: dict[str, bytes]) -> dict[str, bytes]:
    """The same files with a list of their fingerprints, a way to cite them, and what Zenodo asks for. One fingerprint stands for all."""
    p, s = store.one("projects", project), work.paper(project)["setup"]
    now = dt.datetime.now(dt.UTC)
    lines = [f"{hashlib.sha256(v).hexdigest()}  {k}" for k, v in sorted(files.items())]
    whole = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    title, who = str(s.get("title") or p["name"]), str(s.get("author") or "")
    family, _, given = who.rpartition(" ")[::-1]
    cff = ["cff-version: 1.2.0", "message: Cite this if you use it.", f"title: {json.dumps(title, ensure_ascii=False)}", "type: dataset", "authors:", f"  - family-names: {json.dumps(family or 'Unknown', ensure_ascii=False)}", f"    given-names: {json.dumps(given, ensure_ascii=False)}", f"date-released: {now:%Y-%m-%d}"]
    zen = {"title": title, "upload_type": "dataset", "description": str(s.get("abstract") or title), "creators": [{"name": f"{family}, {given}".strip(", ") or "Unknown", **({"affiliation": str(s["college"])} if s.get("college") else {})}]}
    store.change("projects", project, state={**p["state"], "fixed": [*(p["state"].get("fixed") or []), {"at": now.timestamp(), "mark": whole, "files": len(files)}]})
    store.tell(project, "fixed", f"A fixed copy of {len(files)} files was made. Its fingerprint is {whole[:16]}")
    return {**files, "FINGERPRINTS.txt": "\n".join([f"# Made {now:%Y-%m-%d %H:%M} UTC. Check with: sha256sum -c FINGERPRINTS.txt", f"# All together: {whole}", *lines, ""]).encode(), "CITATION.cff": ("\n".join(cff) + "\n").encode(), ".zenodo.json": json.dumps(zen, ensure_ascii=False, indent=2).encode()}


# --- what a journal or a college wants said -----------------------------------------------------------


def statements(project: str) -> list[dict[str, str]]:
    """Paragraphs ready to put in, filled from what was done."""
    p = store.one("projects", project)
    st, s = p["state"], work.paper(project)["setup"]
    me = str(s.get("author") or "The author")
    tables = store.rows("SELECT * FROM tables WHERE project = ?", project)
    from_ = "; ".join(f"{t['name']}{' (' + t['source'] + ')' if t['source'] and not t['source'].startswith(t['name']) else ''}" for t in tables)
    q = st.get("sample") or {}
    out = []
    if any(q.get(k) for k in ("who", "where", "when", "how")):
        n = len(store.frame(tables[0]["id"])[0].df) if tables else 0
        out.append({"id": "sample", "name": "Sample", "text": f"The sample holds {n:,} {q.get('who') or 'people'}" + (f" in {q['where']}" if q.get("where") else "") + (f", reached in {q['when']}" if q.get("when") else "") + (f" by {q['how']}" if q.get("how") else "") + ". " + ("They were chosen by chance from a known list, so the results speak for that list." if q.get("random") else f"They were not drawn by chance, so the results describe them and cannot be taken to hold for {q.get('beyond') or 'others'}.")})
    out.append({"id": "data", "name": "Data and code", "text": (f"The study uses {from_}. " if from_ else "") + "The cleaning steps, the code for each result and the data that may be shared come with this paper."})
    ai = st.get("ai")  # only the reader knows, so nothing is written until it is said
    if ai in ("none", "words", "code"):
        out.append({"id": "ai", "name": "Use of AI", "text": {"none": "No generative AI was used to write this paper, to collect its data or to make its results.", "words": "Generative AI was used to improve wording. The author checked every sentence and is responsible for it. It was not used to make data or results.", "code": "Generative AI was used to write some of the code. The author checked and ran it, and every number comes from the data described here."}[ai] + " Statistical results were computed by standard software."})
    if st.get("plans") and any(v.get("signed") for v in st["plans"].values()):
        v = [x for x in st["plans"].values() if x.get("signed")]
        out.append({"id": "plan", "name": "Plan before the results", "text": f"{len(v)} claim{'s were' if len(v) > 1 else ' was'} written down and signed before the final analysis. The first on {dt.datetime.fromtimestamp(min(x['signed']['at'] for x in v)):%d %B %Y}."})
    out.append({"id": "ethics", "name": "Consent", "text": "Those who answered were told the purpose of the study, took part of their own will and could stop at any time. No names were kept."})
    out.append({"id": "conflict", "name": "Interests and money", "text": f"{me} has no interests that could have shaped this work and received no money for it."})
    return out


COMMON = {"USA", "UK", "US", "EU", "UN", "GDP", "CEO", "CFO", "MBA", "PHD", "AND", "THE", "OLS", "SPSS", "SD", "SE", "CI", "TV", "IT", "HR", "ID", "II", "III", "IV", "VI", "AI", "PDF", "SMS", "UPI", "ATM", "BBA", "NSE", "BSE", "RBI", "SEBI", "DV", "VIF", "NA", "OK", "Q1", "Q2", "Q3", "Q4"}


def looked(project: str, p: writing.Paper) -> list[str]:
    """What an editor sends a paper back for, beyond lost numbers: length, short forms never explained, missing statements, names in a blind copy."""
    out: list[str] = []
    s = p.setup
    body = " ".join(r[0] for b in p.body for r in [*b.runs, *(q for i in b.items for x in i for q in x.runs)])
    n, most = p.words(), s.get("most")
    if most and n > float(most):
        out.append(f"It has {n:,} words, {n - int(most):,} more than the {int(most):,} allowed")
    if s.get("abstract") and len(str(s["abstract"]).split()) > 250:
        out.append(f"The abstract has {len(str(s['abstract']).split())} words. Most places take 150 to 250")
    if n > 1500 and not s.get("abstract"):
        out.append("There is no abstract yet. It is written on the Layout tab")
    short = [w for w in dict.fromkeys(re.findall(r"\b[A-Z][A-Z0-9]{1,6}\b", body)) if w not in COMMON and f"({w})" not in body and not re.search(rf"\b{w}\b\s*\(", body) and not any(ch.isdigit() for ch in w)]
    if n > 600 and short:
        out.append(f"{', '.join(short[:6])} {'is' if len(short) == 1 else 'are'} never written out. Give the full words the first time, with the short form in brackets")
    if s.get("template") in ("article", "blind", "thesis") and n > 1500:
        miss = [w for w, k in (("data", r"data (and code|availab)|code (is|are) (at|in|available)"), ("interests", r"interest|conflict"), ("the use of AI", r"generative ai|artificial intelligence|language model")) if not re.search(k, body, re.I)]
        if miss:
            out.append(f"Nothing is said about {', '.join(miss)}. The statements below can be put in")
    if s.get("blind"):
        names = [w for k in ("author", "guide", "college") for w in [str(s.get(k) or "").strip()] if len(w) > 3]
        left = [w for w in names if w.lower() in body.lower() or (" " in w and re.search(rf"\b{re.escape(w.split()[-1])}\b", body))]
        if left:
            out.append(f"This copy is for blind review, and {', '.join(left)} can still be read in it")
        if re.search(r"\b(my|our) (earlier|previous) (work|paper|study)\b", body, re.I):
            out.append("\"Our earlier work\" gives away who wrote it")
    return out
