"""The reader's papers: found by DOI, arXiv number, title or PDF, brought in from a .bib, .ris or Zotero file, read, noted and checked against open records (OpenAlex)."""

from __future__ import annotations

import io
import json
import re
import time
from typing import Any
from urllib.parse import quote

import requests

from ..studies.base import Cannot
from . import store

ALEX = "https://api.openalex.org/works"
FIELDS = "id,doi,title,display_name,publication_year,publication_date,type,authorships,primary_location,biblio,open_access,best_oa_location,is_retracted,cited_by_count,abstract_inverted_index,referenced_works,related_works,locations"
HEAD = {"User-Agent": "Mozilla/5.0 (compatible; research-library)"}
MINE = ("why", "state", "tags", "note", "question", "data", "years", "method", "result", "size", "view", "marks")
_SMALL = {"a", "an", "the", "on", "of", "in", "and", "for", "to", "is", "are", "do", "does", "how", "what", "why", "when"}


def _ask(url: str, **params: Any) -> dict[str, Any]:
    try:
        r = requests.get(url, params=params, headers=HEAD, timeout=12)
    except requests.RequestException as e:
        raise Cannot("The open record of papers did not answer. Try again, or add the paper by hand") from e
    if r.status_code == 404:
        raise KeyError("No open record has this paper. Add it by hand")
    if r.status_code != 200:
        raise Cannot("The open record of papers is busy. Try again in a minute")
    return r.json()


def _name(full: str) -> dict[str, str]:
    """Jegadeesh, Narasimhan or Narasimhan Jegadeesh."""
    if "," in full:
        family, _, given = full.partition(",")
        return {"family": family.strip(), "given": given.strip()}
    parts = full.split()
    at = next((i for i, p in enumerate(parts) if i and p.lower() in ("de", "van", "von", "der", "la", "del", "di", "da")), len(parts) - 1)
    return {"family": " ".join(parts[at:]), "given": " ".join(parts[:at])} if len(parts) > 1 else {"family": full.strip(), "given": ""}


def from_alex(w: dict[str, Any]) -> dict[str, Any]:
    """A record of OpenAlex as the library shows and cites it."""
    place, b = (w.get("primary_location") or {}).get("source") or {}, w.get("biblio") or {}
    pages = "-".join(dict.fromkeys(p for p in (b.get("first_page"), b.get("last_page")) if p))
    kind = {"article": "article-journal", "book": "book", "book-chapter": "chapter", "dissertation": "thesis", "report": "report", "preprint": "article"}.get(w.get("type") or "", "article-journal")
    words = w.get("abstract_inverted_index") or {}
    abstract = " ".join(t for _, t in sorted((i, t) for t, at in words.items() for i in at))
    oa = (w.get("best_oa_location") or {}).get("pdf_url") or (w.get("open_access") or {}).get("oa_url")
    csl = {"type": kind, "title": re.sub(r"<[^>]+>", "", w.get("title") or w.get("display_name") or "Untitled"), "author": [_name(a["author"]["display_name"]) for a in w.get("authorships") or [] if (a.get("author") or {}).get("display_name")], "issued": {"date-parts": [[w["publication_year"]]]} if w.get("publication_year") else None, "container-title": place.get("display_name"), "volume": b.get("volume"), "issue": b.get("issue"), "page": pages or None, "DOI": (w.get("doi") or "").replace("https://doi.org/", "") or None}
    return {"csl": {k: v for k, v in csl.items() if v}, "alex": (w.get("id") or "").rsplit("/", 1)[-1], "abstract": abstract[:4000], "free": oa, "cited": w.get("cited_by_count") or 0, "withdrawn": bool(w.get("is_retracted"))}


def find(text: str, n: int = 8) -> list[dict[str, Any]]:
    """A DOI, a link, an arXiv number or words of the title."""
    t = text.strip()
    if m := re.search(r"10\.\d{4,9}/[^\s\"<>]+", t):
        return [from_alex(_ask(f"{ALEX}/doi:{quote(m.group(0).rstrip('.,;)'), safe='/')}", select=FIELDS))]
    if m := re.search(r"(?:arxiv\.org/(?:abs|pdf)/|arxiv:\s*|^)(\d{4}\.\d{4,5})", t, re.I):
        return [from_alex(_ask(f"{ALEX}/doi:10.48550/arxiv.{m.group(1)}", select=FIELDS))]
    if len(t) < 3:
        raise Cannot("Type a title, a DOI or a link")
    return [from_alex(w) for w in _ask(ALEX, search=re.sub(r"[,:|]", " ", t)[:300], per_page=n, select=FIELDS)["results"]]


def around(alex: str, way: str) -> list[dict[str, Any]]:
    """Whom a paper cites, who cites it, or what is like it. The most cited first."""
    if way == "citing":
        return [from_alex(w) for w in _ask(ALEX, filter=f"cites:{alex}", sort="cited_by_count:desc", per_page=25, select=FIELDS)["results"]]
    w = _ask(f"{ALEX}/{alex}", select="referenced_works,related_works")
    ids = [x.rsplit("/", 1)[-1] for x in w["referenced_works" if way == "cited" else "related_works"]][:50]
    if not ids:
        return []
    return [from_alex(x) for x in _ask(ALEX, filter=f"openalex:{'|'.join(ids)}", sort="cited_by_count:desc", per_page=50, select=FIELDS)["results"]]


def fresh(project: str, days: int = 30) -> list[dict[str, Any]]:
    """Papers of the last weeks close to those in the library."""
    refs = store.rows("SELECT csl FROM refs WHERE project = ?", project)
    words = [w for r in refs for w in re.findall(r"[a-z]{4,}", r["csl"].get("title", "").lower()) if w not in _SMALL]
    top = sorted(set(words), key=lambda w: -words.count(w))[:4]
    if not top:
        raise Cannot("Add a few papers first, so that it is known what is close to them")
    since = time.strftime("%Y-%m-%d", time.gmtime(time.time() - days * 86400))
    return [from_alex(w) for w in _ask(ALEX, search=" ".join(top), filter=f"from_publication_date:{since},to_publication_date:{time.strftime('%Y-%m-%d')}", per_page=20, select=FIELDS)["results"]]


# --- keeping ----------------------------------------------------------------------


def short(csl: dict[str, Any]) -> str:
    """Fama and French 1993"""
    a = [x.get("family") or x.get("literal") or "" for x in csl.get("author") or []]
    who = f"{a[0]} and others" if len(a) > 2 else " and ".join(a) if a else csl.get("title", "Untitled")[:60]
    return f"{who} {year(csl) or ''}".strip()


def year(csl: dict[str, Any]) -> int | None:
    try:
        return int(csl["issued"]["date-parts"][0][0])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def new_key(project: str, csl: dict[str, Any]) -> str:
    a = csl.get("author") or []
    who = re.sub(r"[^a-z]", "", ((a[0].get("family") or a[0].get("literal") or "") if a else "").lower()) or "anon"
    word = next((w for w in re.findall(r"[a-z]+", csl.get("title", "").lower()) if w not in _SMALL), "")
    base, taken = f"{who}{year(csl) or ''}{word}", {r["key"] for r in store.rows("SELECT key FROM refs WHERE project = ?", project)}
    return next(k for k in (base, *(f"{base}{c}" for c in "bcdefghijklmnopqrstuvwxyz"), f"{base}{store.new_id()}") if k not in taken)


def add(project: str, csl: dict[str, Any], extra: dict[str, Any] | None = None, mine: dict[str, Any] | None = None, key: str = "") -> dict[str, Any]:
    """Kept once: the same DOI, or the same title and year, gives back the one that is there."""
    store.one("projects", project)
    plain = lambda t: re.sub(r"\W", "", t.lower())  # noqa: E731
    for r in store.rows("SELECT * FROM refs WHERE project = ?", project):
        if (csl.get("DOI") and r["csl"].get("DOI", "").lower() == csl["DOI"].lower()) or (plain(r["csl"].get("title", "")) == plain(csl.get("title", "")) and year(r["csl"]) == year(csl)):
            return view(r)
    taken = {r["key"] for r in store.rows("SELECT key FROM refs WHERE project = ?", project)}
    r = {"id": store.new_id(), "project": project, "key": key if key and key not in taken else new_key(project, csl), "csl": csl, "mine": {"state": "to read", **(mine or {}), "about": {k: v for k, v in (extra or {}).items() if k in ("alex", "abstract", "free", "cited", "withdrawn")}}, "file": "", "text": "", "created": time.time()}
    store.put("refs", r)
    store.tell(project, "library", f"Added {short(csl)}, {csl.get('title', '')[:120]}")
    return view(r)


def view(r: dict[str, Any]) -> dict[str, Any]:
    return {"id": r["id"], "key": r["key"], "csl": r["csl"], "short": short(r["csl"]), "year": year(r["csl"]), "mine": {k: v for k, v in r["mine"].items() if k != "about"}, "about": r["mine"].get("about") or {}, "pdf": bool(r["file"]), "created": r["created"]}


def listed(project: str) -> list[dict[str, Any]]:
    return [view(r) for r in store.rows("SELECT id, key, csl, mine, file, created FROM refs WHERE project = ? ORDER BY created DESC", project)]


def change(id: str, mine: dict[str, Any] | None = None, csl: dict[str, Any] | None = None) -> dict[str, Any]:
    r = store.one("refs", id)
    if mine:
        r["mine"] |= {k: v for k, v in mine.items() if k in MINE}
    if csl:
        r["csl"] = {k: v for k, v in {**r["csl"], **csl}.items() if v not in (None, "", [])}
    store.change("refs", id, mine=r["mine"], csl=r["csl"])
    return view(r)


def remove(id: str) -> None:
    r = store.one("refs", id)
    if r["file"]:
        (store.ROOT / "library" / r["file"]).unlink(missing_ok=True)
    store.run_sql("DELETE FROM refs WHERE id = ?", id)


# --- PDFs ------------------------------------------------------------------------------


def attach(project: str, data: bytes, name: str, id: str | None = None) -> dict[str, Any]:
    """Keeps a PDF with its words. Without a paper to put it on, the DOI on its first pages or its title says which it is."""
    from pypdf import PdfReader

    if not data[:1024].lstrip().startswith(b"%PDF"):
        raise Cannot("This is not a PDF")
    try:
        pdf = PdfReader(io.BytesIO(data))
        pages = [(p.extract_text() or "") for p in pdf.pages[:400]]
        title = str((pdf.metadata or {}).get("/Title") or "")
    except Exception as e:
        raise Cannot("The PDF could not be opened. It may be locked or damaged") from e
    if id is None:
        head, found = " ".join(pages[:2]), None
        m = re.search(r"10\.\d{4,9}/[^\s\"<>]+", head) or re.search(r"arXiv:\s*\d{4}\.\d{4,5}", head, re.I)
        guess = title if len(title) > 12 and not re.search(r"\.(docx?|tex|dvi)|microsoft|untitled", title, re.I) else next((ln.strip() for ln in head.splitlines() if len(ln.strip()) > 20), name)
        for q in filter(None, (m.group(0) if m else None, guess)):
            try:
                got = find(q, 1)
            except (KeyError, ValueError):
                continue
            words = set(re.findall(r"[a-z]{4,}", got[0]["csl"]["title"].lower())) if got else set()
            if got and words and len(words & set(re.findall(r"[a-z]{4,}", head.lower()))) >= 0.7 * len(words):
                found = got[0]
                break
        id = (add(project, found["csl"], found) if found else add(project, {"type": "article-journal", "title": guess[:300]}))["id"]
    r = store.one("refs", id)
    folder = store.ROOT / "library"
    folder.mkdir(parents=True, exist_ok=True)
    if r["file"]:
        (folder / r["file"]).unlink(missing_ok=True)
    (folder / f"{id}.pdf").write_bytes(data)
    store.change("refs", id, file=f"{id}.pdf", text="\f".join(pages))
    return view(store.one("refs", id))


def fetch_free(id: str) -> dict[str, Any]:
    """The free legal copy, where its publisher or an archive gives one."""
    r = store.one("refs", id)
    alex = (r["mine"].get("about") or {}).get("alex") or ""
    # Asked again, so that only an address from the open record is ever opened.
    url = from_alex(_ask(f"{ALEX}/{alex}", select=FIELDS))["free"] if re.fullmatch(r"W\d+", alex) else None
    if not url or not url.startswith("https://"):
        raise Cannot("No free copy is known. Drop the PDF here if you have it")
    try:
        got = requests.get(url, headers=HEAD, timeout=25)
    except requests.RequestException as e:
        raise Cannot("The free copy did not answer. Open its page and save it from there") from e
    if got.status_code != 200 or not got.content[:1024].lstrip().startswith(b"%PDF"):
        raise Cannot("The free copy is on a web page, not a file. Open it, save the PDF and drop it here")
    return attach(r["project"], got.content, "", id)


def search(project: str, text: str) -> list[dict[str, Any]]:
    """Which paper said that: every word must be there, in the PDF, the notes, the marks or the title."""
    words = [w.lower() for w in re.findall(r"\w+", text) if len(w) > 1]
    if not words:
        return []
    out = []
    for r in store.rows("SELECT * FROM refs WHERE project = ?", project):
        m = r["mine"]
        places = [("Title", r["csl"].get("title", "")), ("Your note", " ".join(str(m.get(k) or "") for k in MINE if k not in ("marks", "tags", "state"))), *((f"Mark, page {x.get('page')}", f"{x.get('text', '')} {x.get('note', '')}") for x in m.get("marks") or []), ("Abstract", (m.get("about") or {}).get("abstract") or ""), *((f"Page {i + 1}", t) for i, t in enumerate((r["text"] or "").split("\f")))]
        hits = []
        for where, body in places:
            low = body.lower()
            if all(w in low for w in words):
                at = low.find(words[0])
                hits.append({"where": where, "page": int(where.split()[-1]) if "age " in where else None, "text": " ".join(body[max(0, at - 90) : at + 170].split())})
        if hits:
            out.append({"id": r["id"], "short": short(r["csl"]), "title": r["csl"].get("title"), "hits": hits[:5], "n": len(hits)})
    return sorted(out, key=lambda x: -x["n"])


# --- files of references --------------------------------------------------------------------


_TEX = {r"\"a": "ä", r"\"o": "ö", r"\"u": "ü", r"\'e": "é", r"\'a": "á", r"\'o": "ó", r"\'i": "í", r"\'u": "ú", r"\`e": "è", r"\^e": "ê", r"\c c": "ç", r"\~n": "ñ", r"\ss": "ß", r"\&": "&", "--": "-", "~": " "}


def _clean(v: str) -> str:
    v = re.sub(r"\\(['\"`^~c])\s*\{?\\?([A-Za-z])\}?", lambda m: _TEX.get(f"\\{m.group(1)}{' ' if m.group(1) == 'c' else ''}{m.group(2)}", m.group(2)), v)
    for a, b in _TEX.items():
        v = v.replace(a, b)
    return " ".join(re.sub(r"[{}]|\\(emph|textit|textbf|url)\b", "", v).split())


def read_bib(text: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        kind, key, i, depth, f = m.group(1).lower(), m.group(2), m.end(), 1, {}
        if kind in ("comment", "string", "preamble"):
            continue
        j = i
        while j < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[j], 0)
            j += 1
        body = text[i : j - 1]
        for q in re.finditer(r"([\w-]+)\s*=\s*", body):
            a = q.end()
            if a >= len(body) or q.group(1).lower() in f:
                continue
            if body[a] == "{":
                d, b = 1, a + 1
                while b < len(body) and d:
                    d += {"{": 1, "}": -1}.get(body[b], 0)
                    b += 1
                f[q.group(1).lower()] = body[a + 1 : b - 1]
            elif body[a] == '"':
                f[q.group(1).lower()] = body[a + 1 : body.find('"', a + 1)]
            else:
                f[q.group(1).lower()] = re.split(r"[,\s}]", body[a:], maxsplit=1)[0]
        g = lambda *ks: next((_clean(f[k]) for k in ks if f.get(k)), None)  # noqa: E731
        yr = re.search(r"\d{4}", g("year", "date") or "")
        csl = {"type": {"article": "article-journal", "book": "book", "incollection": "chapter", "inproceedings": "paper-conference", "phdthesis": "thesis", "mastersthesis": "thesis", "techreport": "report"}.get(kind, "article-journal" if f.get("journal") else "article"), "title": g("title"), "author": [_name(_clean(a)) for a in re.split(r"\s+and\s+", f.get("author", "")) if a.strip()], "issued": {"date-parts": [[int(yr.group(0))]]} if yr else None, "container-title": g("journal", "journaltitle", "booktitle"), "volume": g("volume"), "issue": g("number", "issue"), "page": g("pages"), "DOI": (g("doi") or "").replace("https://doi.org/", "") or None, "publisher": g("publisher", "institution", "school"), "URL": g("url")}
        if csl["title"]:
            out.append((key, {k: v for k, v in csl.items() if v}))
    return out


def read_ris(text: str) -> list[tuple[str, dict[str, Any]]]:
    out = []
    for block in re.split(r"(?m)^ER\s+-.*$", text):
        f: dict[str, list[str]] = {}
        for m in re.finditer(r"(?m)^([A-Z][A-Z0-9])\s+-\s?(.*)$", block):
            f.setdefault(m.group(1), []).append(m.group(2).strip())
        g = lambda *ks: next((f[k][0] for k in ks if f.get(k) and f[k][0]), None)  # noqa: E731
        yr = re.search(r"\d{4}", g("PY", "Y1", "DA") or "")
        if title := g("TI", "T1"):
            csl = {"type": {"JOUR": "article-journal", "BOOK": "book", "CHAP": "chapter", "THES": "thesis", "RPRT": "report", "CONF": "paper-conference"}.get(g("TY") or "", "article-journal"), "title": title, "author": [_name(a) for a in f.get("AU", []) + f.get("A1", [])], "issued": {"date-parts": [[int(yr.group(0))]]} if yr else None, "container-title": g("JO", "JF", "T2", "JA"), "volume": g("VL"), "issue": g("IS"), "page": "-".join(x for x in (g("SP"), g("EP")) if x) or None, "DOI": g("DO"), "publisher": g("PB"), "URL": g("UR")}
            out.append(("", {k: v for k, v in csl.items() if v}))
    return out


def bring(project: str, name: str, data: bytes) -> dict[str, Any]:
    """A .bib, .ris or CSL JSON file, as Zotero, Mendeley and EndNote write them."""
    text = data.decode("utf-8-sig", errors="replace")
    if name.lower().endswith(".json") or text.lstrip().startswith("["):
        try:
            got = [(str(x.get("id") or ""), {k: v for k, v in x.items() if k != "id"}) for x in json.loads(text) if x.get("title")]
        except (ValueError, AttributeError) as e:
            raise Cannot("The file is not a list of references") from e
    else:
        got = read_ris(text) if re.search(r"(?m)^TY\s+-", text) else read_bib(text)
    if not got:
        raise Cannot("No reference was found. Export from Zotero or Mendeley as BibTeX, RIS or CSL JSON")
    before = len(store.rows("SELECT id FROM refs WHERE project = ?", project))
    for key, csl in got[:3000]:
        add(project, csl, key=re.sub(r"[^\w:-]", "", key)[:80])
    now = len(store.rows("SELECT id FROM refs WHERE project = ?", project))
    return {"read": len(got), "added": now - before}


def bib(project: str) -> str:
    """The library as BibTeX."""
    out = []
    for r in store.rows("SELECT key, csl FROM refs WHERE project = ? ORDER BY key", project):
        c = r["csl"]
        kind = {"article-journal": "article", "book": "book", "chapter": "incollection", "thesis": "phdthesis", "report": "techreport", "paper-conference": "inproceedings"}.get(c.get("type", ""), "misc")
        f = {"title": f"{{{c.get('title', '')}}}", "author": " and ".join(f"{a.get('family') or a.get('literal', '')}, {a.get('given', '')}".strip(", ") for a in c.get("author") or []), "year": year(c), {"incollection": "booktitle", "inproceedings": "booktitle"}.get(kind, "journal"): c.get("container-title"), "volume": c.get("volume"), "number": c.get("issue"), "pages": str(c.get("page") or "").replace("-", "--"), "doi": c.get("DOI"), "publisher": c.get("publisher"), "url": c.get("URL")}
        out.append(f"@{kind}{{{r['key']},\n" + ",\n".join(f"  {k} = {{{v}}}" for k, v in f.items() if v) + "\n}")
    return "\n\n".join(out) + "\n"


def check(project: str) -> list[dict[str, Any]]:
    """Each reference against the open record: is it there, is it withdrawn, do the year and the names agree, has it been published since."""
    out = []
    for r in store.rows("SELECT * FROM refs WHERE project = ?", project):
        c, said, fix = r["csl"], [], {}
        try:
            got = find(c.get("DOI") or c.get("title", ""), 8)
        except KeyError:
            got = []
        words = lambda t: set(re.findall(r"[a-z]{4,}", t.lower()))  # noqa: E731
        mine = words(c.get("title", ""))
        first = (c.get("author") or [{}])[0].get("family", "").lower()

        def near(g: dict[str, Any], mine: set[str] = mine, first: str = first, yr: int | None = year(c)) -> float:
            """Titles that share most words, then the same first author, then the same year."""
            t = words(g["csl"]["title"])
            same = len(mine & t) / max(1, len(mine | t))
            return (same if same >= 0.5 or mine <= t else 0) + (0.5 if first and first in " ".join(a.get("family", "") for a in g["csl"].get("author") or []).lower() else 0) + (0.2 if yr == year(g["csl"]) else 0)

        best = max(got, key=near, default=None)
        # A like title by someone else in another year is another paper.
        best = best if best and near(best) >= 0.75 else None
        if not best:
            said.append("No open record has it. It may still be real, such as a book or a report. Look it up before you hand in")
        else:
            if best["withdrawn"]:
                said.append("It has been withdrawn. Do not lean on it")
            yr, theirs = year(c), year(best["csl"])
            if yr and theirs and abs(yr - theirs) > 1:
                said.append(f"The record says {theirs}, you have {yr}")
                fix["issued"] = best["csl"].get("issued")
            a, b = [x.get("family", "").lower() for x in c.get("author") or []], [x.get("family", "").lower() for x in best["csl"].get("author") or []]
            if a and b and a[0].split()[-1] not in " ".join(b):
                said.append(f"The first author on record is {best['csl']['author'][0]['family']}")
                fix["author"] = best["csl"]["author"]
            if not c.get("container-title") and best["csl"].get("container-title") and best["csl"]["type"] == "article-journal":
                said.append(f"It has come out in {best['csl']['container-title']}")
                fix = {k: v for k, v in best["csl"].items() if k != "title"}
            if not c.get("DOI") and best["csl"].get("DOI"):
                fix["DOI"] = best["csl"]["DOI"]
            store.change("refs", r["id"], mine={**r["mine"], "about": {**(r["mine"].get("about") or {}), "withdrawn": best["withdrawn"], "alex": best["alex"], "free": best["free"], "abstract": best["abstract"], "cited": best["cited"]}})
        out.append({"id": r["id"], "short": short(c), "title": c.get("title"), "said": said, "fix": fix, "ok": not said})
    return sorted(out, key=lambda x: x["ok"])
