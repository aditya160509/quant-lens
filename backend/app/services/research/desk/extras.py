"""Around the paper: slides for the viva, a Word file brought in, results side by side, the code book, and how often each test cries wolf."""

from __future__ import annotations

import io
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from .. import studies
from ..studies.base import STUDIES, Answer, Cannot
from . import figures, store, work, writing

# --- several regressions in one table ----------------------------------------------


def side_by_side(project: str, ids: list[str]) -> dict[str, Any]:
    """One table with a column for each result, as papers print them. Only results that have coefficients."""
    runs = [store.one("runs", i) for i in ids[:10]]
    if len(runs) < 2 or any(r["project"] != project for r in runs):
        raise Cannot("Choose at least two results of this project")
    a, rows, order = Answer(), {}, []
    for j, r in enumerate(runs):
        t = next((t for t in r["answer"]["tables"] if t.get("kind") == "coef" and t["id"] != "corr"), None)
        if t is None:
            raise Cannot(f"{work.shown(r)['name']} has no coefficients to put beside the others")
        last = [c["key"] for c in t["cols"] if c["as"] == "coef"][-1]
        for q in t["rows"]:
            name = str(q["name"])
            if name not in rows:
                rows[name] = {"name": name, **({"_foot": True} if q.get("_foot") else {})}
                order.append(name)
            rows[name][f"m{j}"] = q.get(last)
    body = [rows[n] for n in order if not rows[n].get("_foot") and n != "Constant"] + ([rows["Constant"]] if "Constant" in rows else []) + [rows[n] for n in order if rows[n].get("_foot")]
    heads = [r["title"] or next((q for q in [store.frame(r["tab"])[0].label(r["options"].get("y", ""))] if q), f"({j + 1})") if r["tab"] else f"({j + 1})" for j, r in enumerate(runs)]
    a.table("side", "Results side by side", [("name", "", "text"), *((f"m{j}", f"({j + 1}) {h}", "coef") for j, h in enumerate(heads))], body, kind="coef", note="Standard errors in brackets, each as in its own result. * p < .05, ** p < .01, *** p < .001.")
    first = body[0]["name"]
    got = [(j, rows[first].get(f"m{j}")) for j in range(len(runs)) if isinstance(rows[first].get(f"m{j}"), dict)]
    a.said = a.write = f"{first} has " + ", ".join(f"{figures.show(v['b'], 'g')}{figures.stars(v.get('p'))} in ({j + 1})" for j, v in got) + "."
    a.code = "\n\n".join(r["answer"]["code"] for r in runs)
    return work.keep_answer(project, "side_by_side", {"runs": ids}, a.out())


# --- slides --------------------------------------------------------------------------


def slides(project: str) -> bytes:
    """A title, then one finding a slide with its chart or table, then the limits. Made from what is in the paper, else from the results."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt

    p, doc = store.one("projects", project), work.paper(project)
    s = doc["setup"]
    used: list[tuple[str, str]] = []

    def walk(n: dict[str, Any]) -> None:
        if n.get("type") == "exhibit":
            used.append((n["attrs"]["run"], n["attrs"]["part"]))
        for c in n.get("content") or []:
            walk(c)

    walk(doc["doc"])
    runs = {r["id"]: r for r in store.rows("SELECT * FROM runs WHERE project = ? ORDER BY created", project)}
    ids = [i for i in dict.fromkeys(i for i, _ in used) if i in runs] or [i for i, r in runs.items() if r["mark"] not in ("mistake", "check")]
    if not ids:
        raise Cannot("There are no results to show yet")
    ink, soft = RGBColor(0x1A, 0x1A, 0x1A), RGBColor(0x6B, 0x6B, 0x6B)
    d = Presentation()
    d.slide_width, d.slide_height = Inches(13.333), Inches(7.5)

    def write(slide: Any, text: str, x: float, y: float, w: float, h: float, size: int, bold: bool = False, tone: Any = ink) -> Any:
        f = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h)).text_frame
        f.word_wrap = True
        for i, line in enumerate(text.split("\n")):
            par = f.paragraphs[0] if i == 0 else f.add_paragraph()
            r = par.add_run()
            r.text, r.font.size, r.font.bold, r.font.color.rgb, r.font.name = line, Pt(size), bold, tone, "Calibri"
            par.space_after = Pt(8)
        return f

    new = lambda: d.slides.add_slide(d.slide_layouts[6])  # noqa: E731
    first = new()
    write(first, str(s.get("title") or p["name"]), 0.9, 2.5, 11.5, 1.6, 40, True)
    write(first, "\n".join(str(s[k]) for k in ("author", "guide", "college", "year") if s.get(k)), 0.9, 4.4, 11.5, 2, 20, tone=soft)
    for i in ids[:24]:
        r, slide = runs[i], new()
        a = r["answer"]
        head = r["title"] or a["said"].split(". ")[0].rstrip(".") + "."
        write(slide, head, 0.7, 0.45, 11.9, 1.2, 26 if len(head) < 110 else 21, True)
        parts = [q for k, q in used if k == i]
        chart = next((c for c in a["charts"] if f"chart:{c['id']}" in parts), a["charts"][0] if a["charts"] else None)
        if chart:
            pic = slide.shapes.add_picture(io.BytesIO(figures.draw(chart, "png", 7.4)), Inches(0.7), Inches(1.85), height=Inches(4.9))
            if pic.width > Inches(7.6):
                pic.height, pic.width = int(pic.height * Inches(7.6) / pic.width), Inches(7.6)
            left = 8.6
        else:
            t = a["tables"][0]
            grid = [[c["label"] for c in t["cols"]], *figures.grid(t)][:12]
            shape = slide.shapes.add_table(len(grid), len(grid[0]), Inches(0.7), Inches(1.9), Inches(7.6), Inches(0.36 * len(grid)))
            for y, line in enumerate(grid):
                for x, v in enumerate(line):
                    cell = shape.table.cell(y, x)
                    cell.text = v
                    for par in cell.text_frame.paragraphs:
                        for q in par.runs:
                            q.font.size, q.font.name = Pt(12), "Calibri"
            left = 8.6
        facts = "\n".join(f"{f['label']}: {figures.show(f['value'], f['as'])}" for f in list(a["facts"].values())[:4])
        write(slide, facts, left, 1.9, 4.1, 2.4, 18)
        write(slide, studies.STUDIES[r["study"]].method if r["study"] in STUDIES else "", left, 6.1, 4.1, 0.8, 13, tone=soft)
        slide.notes_slide.notes_text_frame.text = a["write"] + "\n\n" + "\n".join(a["limits"])
    end = new()
    limits = list(dict.fromkeys(x for i in ids for x in runs[i]["answer"]["limits"]))[:5]
    write(end, "What this does not show", 0.7, 0.6, 11.9, 1, 28, True)
    write(end, "\n".join(limits), 0.7, 1.9, 11.5, 4.8, 20)
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


# --- a Word file as a paper -----------------------------------------------------------------


def from_word(data: bytes) -> dict[str, Any]:
    """Headings, words with their bold and italics, lists and tables. Pictures stay in the Word file."""
    from docx import Document
    from docx.table import Table
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph
    from docx.text.run import Run

    try:
        d = Document(io.BytesIO(data))
    except Exception as e:
        raise Cannot("This is not a Word file (.docx)") from e
    out: list[dict[str, Any]] = []

    def words(p: Any) -> list[dict[str, Any]]:
        got = []
        # Words added with changes tracked count as written; words struck out are gone.
        for r in (Run(e, p) for e in p._p.iter(qn("w:r"))):
            if r.text:
                marks = [{"type": k} for k, on in (("bold", r.bold), ("italic", r.italic), ("underline", r.underline)) if on]
                got.append({"type": "text", "text": r.text, **({"marks": marks} if marks else {})})
        return got

    for el in d.element.body.iterchildren():
        if el.tag.endswith("}p"):
            p = Paragraph(el, d)
            style, run = (p.style.name or "") if p.style else "", words(p)
            if style.startswith("Heading") and p.text.strip():
                level = int(style.split()[-1]) if style.split()[-1].isdigit() else 1
                out.append({"type": "heading", "attrs": {"level": min(3, level)}, "content": [{"type": "text", "text": p.text.strip()}]})
            elif "List" in style and run:
                kind = "orderedList" if "Number" in style else "bulletList"
                item = {"type": "listItem", "content": [{"type": "paragraph", "content": run}]}
                if out and out[-1]["type"] == kind:
                    out[-1]["content"].append(item)
                else:
                    out.append({"type": kind, "content": [item]})
            elif run:
                out.append({"type": "paragraph", "content": run})
        elif el.tag.endswith("}tbl"):
            rows = []
            for i, r in enumerate(Table(el, d).rows):
                cells = [{"type": "tableHeader" if i == 0 else "tableCell", "content": [{"type": "paragraph", **({"content": [{"type": "text", "text": c.text}]} if c.text else {})}]} for c in r.cells]
                rows.append({"type": "tableRow", "content": cells})
            if rows:
                out.append({"type": "table", "content": rows})
    if not out:
        raise Cannot("The Word file is empty")
    # What each comment was written on, so that it still makes sense here.
    on: dict[str, list[str]] = {}
    live: set[str] = set()
    for e in d.element.body.iter():
        if e.tag == qn("w:commentRangeStart"):
            live.add(e.get(qn("w:id")))
        elif e.tag == qn("w:commentRangeEnd"):
            live.discard(e.get(qn("w:id")))
        elif e.tag == qn("w:t"):
            for i in live:
                on.setdefault(i, []).append(e.text or "")
    said = [{"who": c.author or "Guide", "text": c.text.strip(), "place": "".join(on.get(str(c.comment_id), []))[:110]} for c in d.comments if c.text.strip()]
    return {"type": "doc", "content": out, "said": said}


# --- the code book -----------------------------------------------------------------------------


def codebook(table: str) -> pd.DataFrame:
    f, _ = store.frame(table)
    kinds = {"number": "Number", "scale": "Ordered answer", "group": "Groups", "yesno": "Yes or no", "date": "Date", "text": "Text", "id": "Name of the row"}
    out = []
    for c in f.df:
        i, x = f.info[c], f.df[c]
        plain = pd.api.types.is_numeric_dtype(x) and f.kind(c) in ("number", "scale")
        out.append({"Name": c, "Question or meaning": f.label(c), "Holds": kinds.get(f.kind(c), ""), "Codes": "; ".join(f"{k} = {v}" for k, v in (i.get("words") or {}).items()), "Made from": ", ".join(f.label(q) for q in i.get("from") or []) or i.get("formula") or "", "Turned round": "Yes" if i.get("reversed") else "", "Rows with a value": int(x.notna().sum()), "Missing": int(x.isna().sum()), "Lowest": round(float(x.min()), 4) if plain and x.notna().any() else "", "Highest": round(float(x.max()), 4) if plain and x.notna().any() else ""})
    return pd.DataFrame(out)


# --- how often a test cries wolf ------------------------------------------------------------------


@lru_cache(maxsize=1)
def alarms() -> dict[str, dict[str, Any]]:
    """Measured on made-up data with nothing in it: how often each test said there was something, at the 5% setting."""
    p = Path(__file__).with_name("alarms.json")
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


__all__ = ["alarms", "codebook", "from_word", "side_by_side", "slides", "writing"]
