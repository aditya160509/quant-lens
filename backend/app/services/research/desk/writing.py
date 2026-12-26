"""The paper: a document of words, live tables and charts, linked numbers and citations, set as PDF, Word or LaTeX.

`settle` turns the document into plain blocks once, with every number, caption and citation in place. The three writers only lay those out, so they always say the same."""

from __future__ import annotations

import html
import io
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

from ..studies.base import Cannot
from . import figures

Run = tuple[str, frozenset[str], str]  # words, marks, link. The mark "math" holds TeX

TEMPLATES: dict[str, dict[str, Any]] = {
    "college": {"name": "College project (BBA, B.Com, MBA)", "font": "Times New Roman", "size": 12, "spacing": 1.5, "left": 1.5, "margin": 1.0, "chapters": True, "front": True, "justify": True, "style": "apa"},
    "thesis": {"name": "Thesis (M.Phil, PhD)", "font": "Times New Roman", "size": 12, "spacing": 1.5, "left": 1.5, "margin": 1.0, "chapters": True, "front": True, "justify": True, "style": "apa"},
    "article": {"name": "Working paper", "font": "Times New Roman", "size": 11, "spacing": 1.25, "left": 1.1, "margin": 1.1, "chapters": False, "front": False, "justify": True, "style": "chicago-author-date"},
    "blind": {"name": "Paper for review, no names", "font": "Times New Roman", "size": 12, "spacing": 2.0, "left": 1.0, "margin": 1.0, "chapters": False, "front": False, "justify": False, "style": "apa", "blind": True},
    "plain": {"name": "Report", "font": "Arial", "size": 11, "spacing": 1.3, "left": 1.0, "margin": 1.0, "chapters": False, "front": False, "justify": False, "style": "apa"},
}


@dataclass
class Block:
    kind: str  # h, p, list, quote, code, math, table, figure, break, lines
    runs: list[Run] = field(default_factory=list)
    level: int = 0
    number: str = ""
    items: list[list[Block]] = field(default_factory=list)
    ordered: bool = False
    label: str = ""  # "Table 5.1"
    caption: str = ""
    head: list[str] = field(default_factory=list)
    rows: list[list[str]] = field(default_factory=list)
    foot: int = 0  # rows at the end that stand under a rule
    note: str = ""
    chart: dict[str, Any] | None = None
    width: float = 6.0
    center: bool = False
    big: float = 1.0


@dataclass
class Paper:
    setup: dict[str, Any]
    front: list[Block]
    body: list[Block]
    notes: list[str]  # what is wrong, in words

    def words(self) -> int:
        return sum(len(r[0].split()) for b in self.body for r in b.runs)


def looks(setup: dict[str, Any]) -> dict[str, Any]:
    return {**TEMPLATES.get(setup.get("template") or "college", TEMPLATES["college"]), **{k: v for k, v in setup.items() if v not in (None, "")}}


# --- citations -------------------------------------------------------------------


@lru_cache(maxsize=16)
def _style(name: str) -> Any:
    from citeproc import CitationStylesStyle
    from citeproc_styles import get_style_filepath
    from citeproc_styles.errors import StyleNotFoundError

    if not re.fullmatch(r"[a-z0-9-]{2,120}", name):
        raise Cannot(f"There is no citation style called {name}")
    try:
        return CitationStylesStyle(get_style_filepath(name), validate=False)
    except StyleNotFoundError as e:
        raise Cannot(f"There is no citation style called {name}") from e


@lru_cache(maxsize=1)
def styles() -> tuple[tuple[str, str], ...]:
    """Every style, id and name."""
    import citeproc_styles

    out = []
    for p in sorted(Path(citeproc_styles.__file__).parent.rglob("*.csl")):
        with p.open(encoding="utf-8", errors="ignore") as f:
            m = re.search(r"<title>([^<]+)</title>", f.read(1500))
        out.append((p.stem, html.unescape(m.group(1)) if m else p.stem))
    return tuple(out)


class Cites:
    def __init__(self, refs: dict[str, dict[str, Any]], style: str):
        from citeproc import CitationStylesBibliography, formatter
        from citeproc.source.json import CiteProcJSON

        clean = []
        for k, r in refs.items():
            csl = {q: v for q, v in r.items() if q in ("type", "title", "author", "editor", "issued", "container-title", "volume", "issue", "page", "DOI", "URL", "publisher", "publisher-place", "edition", "genre") and v}
            clean.append({**csl, "id": k.lower(), "type": csl.get("type") or "article-journal"})
        self.known, self.used = {k.lower() for k in refs}, []
        self.book = CitationStylesBibliography(_style(style), CiteProcJSON(clean), formatter.html)

    def register(self, ids: list[str], page: str = "") -> Any:
        from citeproc import Citation, CitationItem, Locator

        here = [i.lower() for i in ids if i.lower() in self.known]
        if not here:
            return None
        self.used += [i for i in here if i not in self.used]
        c = Citation([CitationItem(i, **({"locator": Locator("page", page)} if page and n == len(here) - 1 else {})) for n, i in enumerate(here)])
        self.book.register(c)
        return c

    def text(self, c: Any) -> str:
        return str(self.book.cite(c, lambda _: None))

    def listed(self) -> list[list[Run]]:
        self.book.sort()
        return [marked(str(x)) for x in self.book.bibliography()] if self.used else []


def marked(t: str) -> list[Run]:
    """Words with <i>, <b> and <sup> as runs."""
    out, now = [], set()
    for part in re.split(r"(</?(?:i|b|sup|sub|em|strong|span|div)[^>]*>)", t):
        if m := re.fullmatch(r"<(/?)(\w+)[^>]*>", part):
            mark = {"i": "italic", "em": "italic", "b": "bold", "strong": "bold", "sup": "superscript", "sub": "subscript"}.get(m.group(2))
            if mark:
                (now.discard if m.group(1) else now.add)(mark)
        elif part:
            out.append((html.unescape(part), frozenset(now), ""))
    return out


# --- the document made plain --------------------------------------------------------


def settle(doc: dict[str, Any], setup: dict[str, Any], run_of: Callable[[str], dict[str, Any] | None], refs: dict[str, dict[str, Any]]) -> Paper:
    """Every exhibit filled, every number read from its run, headings and captions numbered, citations written."""
    s = looks(setup)
    cites, notes, body = Cites(refs, s["style"]), [], []
    count, chapter, seen = {"table": 0, "figure": 0}, [0, 0, 0], {}

    # Numbers first, so that a sentence can name a table that comes later.
    def walk(n: dict[str, Any]) -> None:
        a = n.get("attrs") or {}
        if n["type"] == "heading" and s["chapters"] and a.get("level") == 1 and not a.get("plain"):
            chapter[0] += 1
            count.update(table=0, figure=0)
        if n["type"] in ("exhibit", "handtable", "table"):
            kind = "figure" if str(a.get("part", "")).startswith("chart") else "table"
            count[kind] += 1
            name = f"{chapter[0]}.{count[kind]}" if s["chapters"] and chapter[0] else str(count[kind])
            seen.setdefault((a.get("run"), a.get("part")), []).append(f"{'Table' if kind == 'table' else 'Chart' if s.get('template') == 'college' else 'Figure'} {name}")
        for c in n.get("content") or []:
            walk(c)

    walk(doc)
    left = {k: list(v) for k, v in seen.items()}
    chapter[:] = [0, 0, 0]
    pending: list[tuple[list[Run], int, Any]] = []

    def runs(n: dict[str, Any]) -> list[Run]:
        out: list[Run] = []
        for c in n.get("content") or []:
            a, t = c.get("attrs") or {}, c["type"]
            if t == "text":
                marks = {m["type"] for m in c.get("marks") or []}
                link = next((m["attrs"].get("href", "") for m in c.get("marks") or [] if m["type"] == "link"), "")
                out.append((c["text"], frozenset(marks - {"link"}), link))
            elif t == "hardBreak":
                out.append(("\n", frozenset(), ""))
            elif t == "number":
                r = run_of(a.get("run", ""))
                f = ((r or {}).get("answer") or {}).get("facts", {}).get(a.get("fact"))
                if f is None:
                    notes.append(f"A linked number ({a.get('fact')}) has lost its run")
                    out.append(("[missing number]", frozenset({"bold"}), ""))
                else:
                    out.append((figures.show(f["value"], a.get("as") or f["as"]), frozenset(), ""))
            elif t == "cite":
                got = cites.register(a.get("ids") or [], str(a.get("page") or ""))
                if got is None:
                    notes.append(f"The citation {', '.join(a.get('ids') or []) or '(empty)'} is not in the library")
                    out.append(("[?]", frozenset({"bold"}), ""))
                else:
                    out.append(("", frozenset(), ""))
                    pending.append((out, len(out) - 1, got))
            elif t == "ref":
                name = (seen.get((a.get("run"), a.get("part"))) or [None])[0]
                if not name:
                    notes.append("A sentence points to a table or chart that is not in the paper")
                out.append((name or "[missing table]", frozenset() if name else frozenset({"bold"}), ""))
            elif t == "math":
                out.append((a.get("tex", ""), frozenset({"math"}), ""))
        return out

    def block(n: dict[str, Any]) -> list[Block]:
        a, t = n.get("attrs") or {}, n["type"]
        if t == "heading":
            lv, no = int(a.get("level", 1)), ""
            if not a.get("plain"):
                chapter[lv - 1] += 1
                chapter[lv:] = [0] * (3 - lv)
                no = ".".join(map(str, chapter[:lv])) if chapter[0] or not s["chapters"] else ""
            return [Block("h", runs(n), level=lv, number=no)]
        if t == "paragraph":
            return [Block("p", runs(n), center=a.get("textAlign") == "center")]
        if t in ("bulletList", "orderedList"):
            return [Block("list", ordered=t == "orderedList", items=[[b for c in i.get("content") or [] for b in block(c)] for i in n.get("content") or []])]
        if t == "blockquote":
            return [Block("quote", [r for c in n.get("content") or [] for r in [*runs(c), ("\n", frozenset(), "")]][:-1])]
        if t == "codeBlock":
            return [Block("code", [("".join(c.get("text", "") for c in n.get("content") or []), frozenset(), "")])]
        if t == "mathBlock":
            return [Block("math", [(a.get("tex", ""), frozenset({"math"}), "")])]
        if t in ("horizontalRule", "pageBreak"):
            return [Block("break")]
        if t == "table":
            grid = [["".join(r[0] for p in cell.get("content") or [] for r in runs(p)) for cell in row.get("content") or []] for row in n.get("content") or []]
            return [Block("table", label=left[(None, None)].pop(0), caption=a.get("caption") or "", head=grid[0], rows=grid[1:], note=a.get("note") or "")] if grid else []
        if t == "exhibit":
            return [exhibit(a)]
        if t == "bibliography":
            return []
        return [Block("p", runs(n))] if n.get("content") else []

    def exhibit(a: dict[str, Any]) -> Block:
        r, part = run_of(a.get("run", "")), str(a.get("part") or "")
        name = left.get((a.get("run"), a.get("part"))) or ["Table"]
        label = name.pop(0) if name else "Table"
        kind, _, id = part.partition(":")
        got = next((x for x in ((r or {}).get("answer") or {}).get("tables" if kind == "table" else "charts", []) if x["id"] == id), None)
        if not got:
            notes.append(f"{label} has lost its run. Put it in again")
            return Block("p", [(f"[{label} is missing]", frozenset({"bold"}), "")])
        if r.get("stale"):
            notes.append(f"{label} was made from data that has changed since. Run it again")
        caption = a.get("caption") or got["title"]
        if kind == "chart":
            return Block("figure", label=label, caption=caption, chart=got, width=float(a.get("width") or 6), note=a.get("note") or "")
        hide = set(a.get("hide") or [])
        t = {**got, "cols": [c for c in got["cols"] if c["key"] not in hide]}
        star = a.get("stars", s.get("stars", True)) is not False
        note = got.get("note", "")
        if not star:
            note = re.sub(r"\s*\* p < \.05, \*\* p < \.01, \*\*\* p < \.001\.", "", note)
        if (a.get("under") or s.get("under")) == "t":
            note = note.replace("Standard errors in brackets", "t-values in brackets")
        rows = figures.grid(t, star=star, under=a.get("under") or s.get("under") or "se")
        ends = [q for q in got["rows"] if q.get("_foot") or q.get("_total")]
        return Block("table", label=label, caption=caption, head=[c["label"] for c in t["cols"]], rows=rows, foot=len(ends) if ends and got["rows"][-len(ends) :] == ends else 0, note=" ".join(x for x in (note, a.get("note") or "") if x))

    for n in doc.get("content") or []:
        body += block(n)
    books = cites.listed()  # sorted before the citations are written, for styles that number them
    for out, i, c in pending:
        parts = marked(cites.text(c))
        out[i] = (parts[0][0], parts[0][1], "") if len(parts) == 1 else ("".join(p[0] for p in parts), parts[0][1] if parts else frozenset(), "")
    if books:
        body += [Block("h", [("References", frozenset(), "")], level=1, number=""), Block("lines", items=[[Block("p", r)] for r in books])]
    if len(body) > 12:  # a finished paper names each of its tables and charts
        prose = " ".join(r[0] for b in body for r in [*b.runs, *(q for i in b.items for x in i for q in x.runs)])
        silent = [b.label for b in body if b.kind in ("table", "figure") and b.label not in prose]
        if silent:
            notes.append(f"{', '.join(silent[:6])}{f' and {len(silent) - 6} more' if len(silent) > 6 else ''} {'is' if len(silent) == 1 else 'are'} never named in the text")
    return Paper(s, front(s, body) if s.get("front") else [], body, list(dict.fromkeys(notes)))


def front(s: dict[str, Any], body: list[Block]) -> list[Block]:
    """Cover, certificate, declaration and thanks, as a college project has them."""
    g = lambda k, d: str(s.get(k) or d)  # noqa: E731
    line = lambda t, big=1.0, bold=False: Block("p", [(t, frozenset({"bold"} if bold else set()), "")], center=True, big=big)  # noqa: E731
    title, me, guide = g("title", "Title of the project"), g("author", "Name of the student"), g("guide", "Name of the guide")
    college, uni, degree, year = g("college", "Name of the college"), g("university", ""), g("degree", "Master of Business Administration"), g("year", "")
    roll = f" (Roll No. {s['roll']})" if s.get("roll") else ""
    out = [line(title, 1.6, True), line("A project report submitted" + (f" to {uni}" if uni else "") + " in partial fulfilment of the requirements for the degree of"), line(degree, 1.15, True), line("Submitted by"), line(me + roll, 1.15, True), line("Under the guidance of"), line(guide, 1.15, True), line(college, 1.15, True), *([line(year)] if year else []), Block("break")]
    para = lambda t: Block("p", [(t, frozenset(), "")])  # noqa: E731
    out += [line("Certificate", 1.3, True), para(f"This is to certify that the project report titled \"{title}\" is the work of {me}{roll}, carried out under my guidance in partial fulfilment of the requirements for the degree of {degree}. To the best of my knowledge it has not been submitted for any other degree."), para(f"{guide}\n{college}"), para("Date:\nPlace:"), Block("break")]
    out += [line("Declaration", 1.3, True), para(f"I declare that this project report titled \"{title}\" is my own work, carried out under the guidance of {guide}. The data was collected by me or is named in the text, and every source used is listed."), para(f"{me}{roll}"), para("Date:\nPlace:"), Block("break")]
    if s.get("thanks"):
        out += [line("Acknowledgement", 1.3, True), *map(para, str(s["thanks"]).split("\n\n")), Block("break")]
    if s.get("abstract"):
        out += [line("Abstract", 1.3, True), *map(para, str(s["abstract"]).split("\n\n")), Block("break")]
    return out


# --- PDF -------------------------------------------------------------------------------


def _t(s: str) -> str:
    """Words made safe for Typst."""
    return re.sub(r"([\\#$*_`<>@\[\]~=/\-+'\"])", r"\\\1", s)


def _tex_typst(tex: str, block: bool) -> str:
    fence = "`" * (max((len(m) for m in re.findall("`+", tex)), default=0) + 1)
    return f"#{'mitex' if block else 'mi'}({fence}{tex}{fence})"


def _runs_typst(runs: list[Run]) -> str:
    out = ""
    for t, m, link in runs:
        if "math" in m:
            out += _tex_typst(t, False)
            continue
        x = _t(t).replace("\n", " \\\n")
        lead, core, end = re.match(r"(\s*)(.*?)(\s*)$", x, re.S).groups()
        for k, fn in (("code", "raw-ish"), ("bold", "strong"), ("italic", "emph"), ("underline", "underline"), ("strike", "strike"), ("superscript", "super"), ("subscript", "sub")):
            if k in m and core:
                core = f"#text(font: \"DejaVu Sans Mono\", size: 0.88em)[{core}]" if k == "code" else f"#{fn}[{core}]"
        if link and core:
            core = f"#link(\"{re.sub(r'[\"\\\\]', '', link)}\")[{core}]"
        out += lead + core + end
    return out


# The named font where the machine has it, else the nearest free one.
FONTS = {"Times New Roman": ("Times New Roman", "Liberation Serif", "STIXGeneral"), "Arial": ("Arial", "Liberation Sans", "DejaVu Sans"), "Computer Modern": ("New Computer Modern",)}


def typst_source(p: Paper) -> tuple[str, dict[str, bytes]]:
    s, art = p.setup, {}
    lead = {1.0: 0.55, 1.25: 0.8, 1.3: 0.85, 1.5: 1.05, 2.0: 1.6}.get(float(s["spacing"]), 0.55 + (float(s["spacing"]) - 1) * 1.05)
    a4 = "us-letter" if s.get("paper") == "letter" else "a4"
    out = []
    if any("math" in r[1] for b in [*p.front, *p.body] for r in b.runs) or any(b.kind == "math" for b in p.body):
        out.append('#import "@preview/mitex:0.2.8": *')
    out.append(f"""#set page(paper: "{a4}", margin: (left: {s['left']}in, rest: {s['margin']}in), numbering: none)
#set text(font: ({', '.join(f'"{x}"' for x in (*FONTS.get(s['font'], (s['font'],)), 'Libertinus Serif'))}), size: {s['size']}pt, lang: "{s.get('lang', 'en')}", hyphenate: {str(bool(s['justify'])).lower()})
#set par(leading: {lead}em, spacing: {lead + 0.45}em, justify: {str(bool(s['justify'])).lower()})
#show heading: set block(above: 1.6em, below: 1em)
#show heading: set text(hyphenate: false)
#show heading: set par(justify: false, leading: 0.5em)
#show heading.where(level: 1): set text(size: {1.35 if s['chapters'] else 1.2}em)
#show heading.where(level: 2): set text(size: 1.12em)
#show heading.where(level: 3): set text(size: 1em)
#set figure.caption(separator: [. ])
#show figure.where(kind: table): set figure.caption(position: top)
#show figure: set block(above: 1.6em, below: 1.6em)
#set table(stroke: none, inset: (x: 5pt, y: 3.6pt))""")
    if p.front:
        out.append("#set page(numbering: \"i\")\n" + _cover(p.front[: next((i for i, b in enumerate(p.front) if b.kind == "break"), 0)], s))
        out += [_block_typst(b, s, art) for b in p.front[next((i for i, b in enumerate(p.front) if b.kind == "break"), 0) :]]
        tables, figs = any(b.kind == "table" for b in p.body), any(b.kind == "figure" for b in p.body)
        toc = "\n".join(f"#outline(title: [{n}], target: figure.where(kind: {k}))\n#pagebreak()" for n, k, on in (("List of tables", "table", tables), (f"List of {'charts' if s.get('template') == 'college' else 'figures'}", "image", figs)) if on)
        out.append(f"#outline(title: [Contents], depth: 3)\n#pagebreak()\n{toc}\n#set page(numbering: \"1\")\n#counter(page).update(1)")
    else:
        who = "" if s.get("blind") else f"\n#v(0.6em)\n{_t(str(s.get('author') or ''))}" + (f"\\\n#emph[{_t(str(s['college']))}]" if s.get("college") else "")
        if s.get("title"):
            out.append(f"#align(center)[#text(size: 1.5em, weight: \"bold\")[{_t(str(s['title']))}]{who}\n#v(0.4em)\n{_t(str(s.get('date') or ''))}]\n#v(1em)")
        if s.get("abstract"):
            out.append(f"#pad(x: 2em)[#align(center)[*Abstract*]\n{_t(str(s['abstract']))}]\n#v(1em)")
        out.append('#set page(numbering: "1")')
    first = True
    for b in p.body:
        if b.kind == "h" and b.level == 1 and s["chapters"]:
            if not first:
                out.append("#pagebreak(weak: true)")
            first = False
        out.append(_block_typst(b, s, art))
    return "\n\n".join(out), art


def room_for(b: Block) -> list[int]:
    """Letters each column needs: its longest number, or the longest word of its heading. Names wrap after 38."""
    out = []
    for i, h in enumerate(b.head):
        cells = [len(r[i]) for r in b.rows]
        words = max((len(w) for w in h.split()), default=1)
        out.append(max(words + 2, min(38 if i == 0 else 26, max(cells, default=1) + 2)))
    return out


def _cover(blocks: list[Block], s: dict[str, Any]) -> str:
    return "#page(numbering: none)[#align(center + horizon)[" + "\n#v(1.1em)\n".join(f"#text(size: {b.big}em)[{_runs_typst(b.runs)}]" for b in blocks) + "]]"


def _block_typst(b: Block, s: dict[str, Any], art: dict[str, bytes]) -> str:
    if b.kind == "h":
        no = f"{'Chapter ' if s['chapters'] and b.level == 1 else ''}{b.number}{'.' if b.level == 1 and not s['chapters'] else ''}#h(0.6em)" if b.number else ""
        return f"#heading(level: {b.level})[{no}{_runs_typst(b.runs)}]"
    if b.kind == "p":
        t = f"#text(size: {b.big}em)[{_runs_typst(b.runs)}]" if b.big != 1 else _runs_typst(b.runs)
        return f"#align(center)[{t}]" if b.center else t
    if b.kind == "list":
        return "\n".join(f"#{'enum' if b.ordered else 'list'}.item[{chr(10).join(_block_typst(x, s, art) for x in i)}]" if not b.ordered else f"#enum.item({n + 1})[{chr(10).join(_block_typst(x, s, art) for x in i)}]" for n, i in enumerate(b.items))
    if b.kind == "lines":
        return "\n".join(f"#par(hanging-indent: 2em)[{_runs_typst(i[0].runs)}]" for i in b.items)
    if b.kind == "quote":
        return f"#pad(x: 2em)[{_runs_typst(b.runs)}]"
    if b.kind == "code":
        return f"#raw({_str(b.runs[0][0])}, block: true)"
    if b.kind == "math":
        return _tex_typst(b.runs[0][0], True)
    if b.kind == "break":
        return "#pagebreak(weak: true)"
    label, cap = b.label.split(), _t(b.caption)
    note = f"\n#align(left)[#text(size: 0.84em)[#emph[Note.] {_t(b.note)}]]" if b.note else ""
    if b.kind == "figure":
        name = f"c{len(art)}.svg"
        art[name] = figures.draw(b.chart or {}, "svg", b.width)
        inner, kind = f"#image(\"{name}\", width: {min(100, figures.across(b.chart or {}, b.width) / 6 * 100):.0f}%)", "image"
    else:
        n, need = len(b.head), room_for(b)
        room = 88 * 12 / float(s["size"])
        size = 0.9 if sum(need) < room else max(0.62, 0.9 * room / sum(need))
        long = max(len(r[0]) for r in b.rows) > need[0] if b.rows else False
        cols = f"({', '.join(f'{w}fr' for w in need)})" if long or sum(need) >= room else str(n)
        text = {i for i in range(n) if any(re.search(r"[A-Za-z]{3}", r[i]) for r in b.rows)} | {0}
        cells = "".join(f"[{_t(c)}]," for r in b.rows[: len(b.rows) - b.foot] for c in r)
        foot = ("table.hline(stroke: 0.4pt)," + "".join(f"[{_t(c)}]," for r in b.rows[len(b.rows) - b.foot :] for c in r)) if b.foot else ""
        inner = f"#text(size: {size:.2f}em)[#set par(leading: 0.5em, justify: false)\n#table(columns: {cols}, align: ({', '.join('left' if i in text else 'right' for i in range(n))},), table.hline(stroke: 0.8pt), table.header({''.join(f'[*{_t(h)}*],' if h else '[],' for h in b.head)}), table.hline(stroke: 0.4pt), {cells}{foot} table.hline(stroke: 0.8pt))]"
        kind = "table"
    keep = "breakable: false" if b.kind == "figure" or len(b.rows) <= 18 else "breakable: true"
    return f"#show figure: set block({keep})\n#figure(kind: {kind}, supplement: [{label[0]}], numbering: _ => \"{label[-1]}\", caption: [{cap}])[{inner}{note}]"


def _str(t: str) -> str:
    return '"' + t.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'


def pdf(p: Paper, png: bool = False) -> Any:
    import matplotlib
    import typst

    src, art = typst_source(p)
    try:
        return typst.compile({"main.typ": src.encode(), **art}, font_paths=[str(Path(matplotlib.get_data_path()) / "fonts" / "ttf")], format="png" if png else "pdf", **({"ppi": 110} if png else {}))
    except Exception as e:
        said = str(e)
        raise Cannot("An equation could not be read. Check its brackets" if "mitex" in said or "equation" in said else f"The page could not be set: {said[:200]}") from e


# --- Word ---------------------------------------------------------------------------------


def docx(p: Paper) -> bytes:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH as AL
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    s, d = p.setup, Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = (Inches(8.5), Inches(11)) if s.get("paper") == "letter" else (Inches(8.27), Inches(11.69))
    sec.left_margin, sec.right_margin = Inches(s["left"]), Inches(s["margin"])
    sec.top_margin = sec.bottom_margin = Inches(s["margin"])
    room = (sec.page_width - sec.left_margin - sec.right_margin) / 914400
    for name in ("Normal", "Heading 1", "Heading 2", "Heading 3", "Caption", "List Bullet", "List Number"):
        st = d.styles[name]
        st.font.name = s["font"]
        st.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), s["font"])
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            st.element.rPr.rFonts.attrib.pop(qn(a), None)
        if name != "Normal":
            st.font.color.rgb, st.font.italic = RGBColor(0, 0, 0), False
    base = d.styles["Normal"]
    base.font.size, base.paragraph_format.line_spacing, base.paragraph_format.space_after = Pt(s["size"]), float(s["spacing"]), Pt(8)
    for n, k in ((1, 1.35), (2, 1.12), (3, 1.0)):
        d.styles[f"Heading {n}"].font.size = Pt(round(s["size"] * k))
        d.styles[f"Heading {n}"].font.bold = True

    def fieldcode(par: Any, code: str, shown: str = "") -> None:
        for kind, text in (("begin", ""), ("", code), ("separate", ""), ("t", shown), ("end", "")):
            r = par.add_run()
            if kind == "t":
                r.text = text
                continue
            e = OxmlElement("w:fldChar" if kind else "w:instrText")
            if kind:
                e.set(qn("w:fldCharType"), kind)
            else:
                e.set(qn("xml:space"), "preserve")
                e.text = text
            r._r.append(e)

    def add(par: Any, runs: list[Run], scale: float = 1.0) -> Any:
        for t, m, link in runs:
            if "math" in m:
                par.add_run().add_picture(io.BytesIO(_math_png(t)), height=Pt(s["size"] * 1.25 * _lines(t)))
                continue
            r = par.add_run(t)
            r.bold, r.italic, r.underline = ("bold" in m) or None, ("italic" in m) or None, ("underline" in m or bool(link)) or None
            r.font.superscript, r.font.subscript, r.font.strike = ("superscript" in m) or None, ("subscript" in m) or None, ("strike" in m) or None
            if "code" in m:
                r.font.name = "Consolas"
            if scale != 1:
                r.font.size = Pt(s["size"] * scale)
        return par

    def rule(cell: Any, **edges: int) -> None:
        pr = cell._tc.get_or_add_tcPr()
        box = pr.find(qn("w:tcBorders"))
        if box is None:
            box = OxmlElement("w:tcBorders")
            pr.append(box)
        for side, size in edges.items():
            e = OxmlElement(f"w:{side}")
            for k, v in (("val", "single"), ("sz", str(size)), ("space", "0"), ("color", "000000")):
                e.set(qn(f"w:{k}"), v)
            box.append(e)

    def caption(b: Block) -> None:
        par = d.add_paragraph(style="Caption")
        par.alignment, par.paragraph_format.keep_with_next = AL.CENTER, b.kind == "table"
        word, _, no = b.label.rpartition(" ")
        par.add_run(f"{word} ")
        fieldcode(par, f' SEQ {word} \\* ARABIC \\r {no.split(".")[-1]} ' if "." not in no else f' QUOTE "{no}" ', no)
        par.add_run(f". {b.caption}")
        for r in par.runs:
            r.font.size = Pt(s["size"] - 1)

    def note(b: Block) -> None:
        if b.note:
            par = d.add_paragraph()
            par.paragraph_format.line_spacing, par.paragraph_format.space_before = 1.0, Pt(3)
            par.add_run("Note. ").italic = True
            par.add_run(b.note)
            for r in par.runs:
                r.font.size = Pt(s["size"] - 2.5)

    def put(b: Block, style: str | None = None) -> None:
        if b.kind == "h":
            t = f"{'Chapter ' if s['chapters'] and b.level == 1 else ''}{b.number}  " if b.number else ""
            add(d.add_paragraph(t, style=f"Heading {b.level}"), b.runs)
        elif b.kind in ("p", "quote"):
            par = add(d.add_paragraph(style=style), b.runs, b.big)
            par.alignment = AL.CENTER if b.center else AL.JUSTIFY if s["justify"] and not style and not any("\n" in r[0] for r in b.runs) else None
            if b.kind == "quote":
                par.paragraph_format.left_indent = par.paragraph_format.right_indent = Inches(0.4)
        elif b.kind == "list":
            for i in b.items:
                for x in i:
                    put(x, "List Number" if b.ordered else "List Bullet")
        elif b.kind == "lines":
            for i in b.items:
                par = add(d.add_paragraph(), i[0].runs)
                par.paragraph_format.left_indent, par.paragraph_format.first_line_indent = Inches(0.4), Inches(-0.4)
        elif b.kind == "code":
            par = d.add_paragraph()
            r = par.add_run(b.runs[0][0])
            r.font.name, r.font.size, par.paragraph_format.line_spacing = "Consolas", Pt(s["size"] - 2), 1.0
        elif b.kind == "math":
            par = d.add_paragraph()
            par.alignment = AL.CENTER
            par.add_run().add_picture(io.BytesIO(_math_png(b.runs[0][0])), height=Pt(s["size"] * 1.5 * _lines(b.runs[0][0])))
        elif b.kind == "break":
            d.add_page_break()
        elif b.kind == "figure":
            par = d.add_paragraph()
            par.alignment, par.paragraph_format.keep_with_next = AL.CENTER, True
            par.add_run().add_picture(io.BytesIO(figures.draw(b.chart or {}, "png", b.width)), width=Inches(min(room, figures.across(b.chart or {}, b.width))))
            caption(b)
            note(b)
        elif b.kind == "table":
            caption(b)
            n = len(b.head)
            t = d.add_table(rows=1 + len(b.rows), cols=n)
            t.alignment, t.autofit = WD_TABLE_ALIGNMENT.CENTER, False
            wide = room_for(b)
            words = {i for i in range(n) if any(re.search(r"[A-Za-z]{3}", r[i]) for r in b.rows)} | {0}
            pt = max(7, min(s["size"] - 1.5, room * 72 / (sum(wide) * 0.52)))
            span = min(room, sum(wide) * pt * 0.6 / 72)
            for j, w in enumerate(wide):
                t.columns[j].width = Inches(span * w / sum(wide))
            for i, line in enumerate([b.head, *b.rows]):
                cells = t.rows[i].cells
                for j, text in enumerate(line):
                    par = cells[j].paragraphs[0]
                    par.paragraph_format.line_spacing, par.paragraph_format.space_after = 1.0, Pt(1.5)
                    par.alignment = AL.LEFT if j in words else AL.RIGHT
                    r = par.add_run(text)
                    r.font.size, r.bold = Pt(pt), i == 0 or None
                    cells[j].width = Inches(span * wide[j] / sum(wide))
                    par.paragraph_format.keep_with_next = len(b.rows) <= 18 and i < len(b.rows)
                    if i == 0:
                        rule(cells[j], top=8, bottom=4)
                    if i == len(b.rows):
                        rule(cells[j], bottom=8)
                    if b.foot and i == len(b.rows) - b.foot + 1:
                        rule(cells[j], top=4)
            head = OxmlElement("w:tblHeader")
            t.rows[0]._tr.get_or_add_trPr().append(head)
            note(b)
            d.add_paragraph().paragraph_format.space_after = Pt(2)

    if p.front:
        for b in p.front:
            put(b)
        for title, code in (("Contents", ' TOC \\o "1-3" \\h \\z \\u '), ("List of tables", ' TOC \\h \\z \\c "Table" ') if any(b.kind == "table" for b in p.body) and not s["chapters"] else (None, "")):
            if title:
                par = d.add_paragraph()
                par.alignment = AL.CENTER
                par.add_run(title).bold = True
                fieldcode(d.add_paragraph(), code, "\n".join(f"{b.number}  {''.join(r[0] for r in b.runs)}".strip() for b in p.body if b.kind == "h") if title == "Contents" else "")
                d.add_page_break()
        for title, kind in (("List of tables", "table"), ("List of charts", "figure")):
            if s["chapters"] and any(b.kind == kind for b in p.body):
                par = d.add_paragraph()
                par.alignment = AL.CENTER
                par.add_run(title).bold = True
                for b in p.body:
                    if b.kind == kind:
                        d.add_paragraph(f"{b.label}  {b.caption}").paragraph_format.line_spacing = 1.0
                d.add_page_break()
    else:
        if s.get("title"):
            put(Block("p", [(str(s["title"]), frozenset({"bold"}), "")], center=True, big=1.5))
            for k in () if s.get("blind") else ("author", "college", "date"):
                if s.get(k):
                    put(Block("p", [(str(s[k]), frozenset(), "")], center=True))
        if s.get("abstract"):
            put(Block("p", [("Abstract", frozenset({"bold"}), "")], center=True))
            put(Block("quote", [(str(s["abstract"]), frozenset(), "")]))
    first = True
    for b in p.body:
        if b.kind == "h" and b.level == 1 and s["chapters"]:
            if not first:
                d.add_page_break()
            first = False
        put(b)
    ask = OxmlElement("w:updateFields")  # Word fills in the page numbers of the contents when the file is opened
    ask.set(qn("w:val"), "true")
    d.settings.element.append(ask)
    sec.different_first_page_header_footer = bool(p.front)
    foot = sec.footer.paragraphs[0]
    foot.alignment = AL.CENTER
    fieldcode(foot, " PAGE ", "1")
    d.core_properties.title, d.core_properties.author = str(s.get("title") or ""), "" if s.get("blind") else str(s.get("author") or "")
    out = io.BytesIO()
    d.save(out)
    return out.getvalue()


def _lines(tex: str) -> float:
    return 2.0 if re.search(r"\\(frac|sum|int|prod|dfrac|sqrt)", tex) else 1.0


@lru_cache(maxsize=256)
def _math_png(tex: str) -> bytes:
    """An equation as a picture for Word, set by the same engine as the PDF."""
    import typst

    src = f'#import "@preview/mitex:0.2.8": *\n#set page(width: auto, height: auto, margin: 1pt)\n{_tex_typst(tex, True)}'
    try:
        return typst.compile(src.encode(), format="png", ppi=300)
    except Exception as e:
        raise Cannot(f"The equation {tex[:60]} could not be read. Check its brackets") from e


# --- LaTeX -----------------------------------------------------------------------------------

_TEX = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}", "<": r"\textless{}", ">": r"\textgreater{}", "→": r"$\rightarrow$", "×": r"$\times$", "²": r"$^2$", "α": r"$\alpha$", "β": r"$\beta$", "χ": r"$\chi$", "η": r"$\eta$", "ε": r"$\varepsilon$", "ω": r"$\omega$", "Δ": r"$\Delta$", "±": r"$\pm$", "₹": r"Rs."}


def _x(t: str) -> str:
    return "".join(_TEX.get(c, c) for c in t)


def _runs_tex(runs: list[Run]) -> str:
    out = ""
    for t, m, link in runs:
        if "math" in m:
            out += f"${t}$"
            continue
        x = _x(t).replace("\n", "\\\\\n")
        for k, fn in (("bold", "textbf"), ("italic", "emph"), ("underline", "underline"), ("code", "texttt"), ("superscript", "textsuperscript"), ("subscript", "textsubscript")):
            if k in m and x.strip():
                x = f"\\{fn}{{{x}}}"
        out += f"\\href{{{link}}}{{{x}}}" if link else x
    return out


def tex(p: Paper) -> tuple[str, dict[str, bytes]]:
    """The source and its figures. Compiles with pdflatex and only common packages."""
    s, art = p.setup, {}
    sect = ("chapter", "section", "subsection") if s["chapters"] else ("section", "subsection", "subsubsection")

    def one(b: Block) -> str:
        if b.kind == "h":
            star = "" if b.number else "*"
            name = sect[min(b.level, 3) - 1]
            return f"\\{name}{star}{{{_runs_tex(b.runs)}}}" + (f"\n\\addcontentsline{{toc}}{{{name}}}{{{_runs_tex(b.runs)}}}" if star else "")
        if b.kind == "p":
            return f"\\begin{{center}}{{{'' if b.big == 1 else chr(92) + 'Large '}{_runs_tex(b.runs)}}}\\end{{center}}" if b.center else _runs_tex(b.runs)
        if b.kind == "list":
            k = "enumerate" if b.ordered else "itemize"
            return f"\\begin{{{k}}}\n" + "\n".join("\\item " + "\n\n".join(map(one, i)) for i in b.items) + f"\n\\end{{{k}}}"
        if b.kind == "lines":
            return "\\begin{hangparas}{2em}{1}\n" + "\n\n".join(_runs_tex(i[0].runs) for i in b.items) + "\n\\end{hangparas}"
        if b.kind == "quote":
            return f"\\begin{{quote}}\n{_runs_tex(b.runs)}\n\\end{{quote}}"
        if b.kind == "code":
            return f"\\begin{{verbatim}}\n{b.runs[0][0]}\n\\end{{verbatim}}"
        if b.kind == "math":
            t = b.runs[0][0]
            return t if t.lstrip().startswith("\\begin{") else f"\\[\n{t}\n\\]"
        if b.kind == "break":
            return "\\clearpage"
        no, key = b.label.rpartition(" ")[2], "t" if b.kind == "table" else "f"
        note = f"\n\\begin{{minipage}}{{0.95\\linewidth}}\\footnotesize\\emph{{Note.}} {_x(b.note)}\\end{{minipage}}" if b.note else ""
        if b.kind == "figure":
            name = f"figure_{no.replace('.', '_')}.pdf"
            art[name] = figures.draw(b.chart or {}, "pdf", b.width)
            return f"\\begin{{figure}}[htbp]\n\\centering\n\\includegraphics[width={min(1, figures.across(b.chart or {}, b.width) / 6):.2f}\\linewidth]{{{name}}}\n\\caption{{{_x(b.caption)}}}\n\\label{{{key}:{no}}}{note}\n\\end{{figure}}"
        words = {i for i in range(len(b.head)) if any(re.search(r"[A-Za-z]{3}", r[i]) for r in b.rows)} | {0}
        row = lambda r: " & ".join(map(_x, r)) + r" \\"  # noqa: E731
        up = len(b.rows) - b.foot
        inner = "\n".join([r"\toprule", row(b.head), r"\midrule", *map(row, b.rows[:up]), *([r"\midrule", *map(row, b.rows[up:])] if b.foot else []), r"\bottomrule"])
        wide = sum(max([len(b.head[i]), *(len(r[i]) for r in b.rows)]) for i in range(len(b.head))) > 85
        t = f"\\begin{{tabular}}{{{''.join('l' if i in words else 'r' for i in range(len(b.head)))}}}\n{inner}\n\\end{{tabular}}"
        return f"\\begin{{table}}[htbp]\n\\centering\n\\caption{{{_x(b.caption)}}}\n\\label{{{key}:{no}}}\n" + (f"\\resizebox{{\\linewidth}}{{!}}{{{t}}}" if wide else t) + f"{note}\n\\end{{table}}"

    font = r"\usepackage{mathptmx}" if s["font"] == "Times New Roman" else ""
    head = f"""\\documentclass[{s['size']}pt,{'letterpaper' if s.get('paper') == 'letter' else 'a4paper'}]{{{'report' if s['chapters'] else 'article'}}}
\\usepackage[utf8]{{inputenc}}
\\usepackage[T1]{{fontenc}}
{font}
\\usepackage[left={s['left']}in,right={s['margin']}in,top={s['margin']}in,bottom={s['margin']}in]{{geometry}}
\\usepackage{{amsmath,amssymb,booktabs,graphicx,setspace,hanging}}
\\usepackage[hidelinks]{{hyperref}}
\\setstretch{{{s['spacing']}}}
\\begin{{document}}"""
    parts = [head]
    if p.front:
        parts += ["\\pagenumbering{roman}", *map(one, p.front), "\\tableofcontents\n\\listoftables\n\\listoffigures\n\\clearpage\n\\pagenumbering{arabic}"]
    elif s.get("title"):
        parts.append(f"\\title{{{_x(str(s['title']))}}}\n\\author{{{'' if s.get('blind') else _x(str(s.get('author') or ''))}}}\n\\date{{{_x(str(s.get('date') or ''))}}}\n\\maketitle")
        if s.get("abstract"):
            parts.append(f"\\begin{{abstract}}\n{_x(str(s['abstract']))}\n\\end{{abstract}}")
    return "\n\n".join([*parts, *map(one, p.body), "\\end{document}\n"]), art
