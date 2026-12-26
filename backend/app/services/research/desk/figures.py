"""Charts of an answer drawn for print: vector, readable in grey, one plain style. And the numbers of its tables as text."""

from __future__ import annotations

import io
import json
import threading
from functools import lru_cache
from typing import Any

import numpy as np

_DRAW = threading.Lock()  # pyplot is not made for several threads
INK, SOFT, FAINT = "#1a1a1a", "#6b6b6b", "#d9d9d9"
TONES = ["#2f5d8a", "#c2703d", "#5b8c5a", "#8a5a83", "#b59a3b", "#4f8a8b", "#a34a4a", "#7a7a7a"]
DASH = ["-", "--", "-.", ":", (0, (5, 1)), (0, (3, 1, 1, 1))]


def show(v: Any, form: str) -> str:
    """A value as a table prints it. The page has the same rules (`show` in format.ts)."""
    if v is None or v == "":
        return ""
    if isinstance(v, str):
        return v
    if form == "tick":
        return "Yes" if v else "No"
    if form == "p":
        return "< .001" if v < 0.001 else f"{v:.3f}".lstrip("0")
    if form == "n":
        return f"{v:,.0f}"
    if form in ("pct", "pct0"):
        return f"{v * 100:.{0 if form == 'pct0' else 1}f}%"
    if form[:1] == "f" and form[1:].isdigit():
        return _zero(f"{v:,.{form[1:]}f}")
    small = form[:1] == "d" and form[1:].isdigit() and 0 < abs(v) < 0.5 * 10 ** -int(form[1:])  # not written as nothing
    if form == "g" or small:
        a = abs(v)
        t = "0" if a == 0 else f"{v:,.0f}" if a >= 10000 else f"{v:,.{max(0, 2 - int(np.floor(np.log10(a))))}f}" if a >= 0.0001 else f"{v:.2e}"
        return _zero(t)
    if form[:1] == "d" and form[1:].isdigit():
        return _zero(f"{v:,.{form[1:]}f}")
    return str(v)


def _zero(t: str) -> str:
    return t[1:] if t.startswith("-") and not t.strip("-0.,") else t


def stars(p: float | None) -> str:
    return "" if p is None else "***" if p < 0.001 else "**" if p < 0.01 else "*" if p < 0.05 else ""


def column_form(rows: list[dict[str, Any]], key: str, form: str) -> str:
    """Every row of a column with the same decimals, enough that its largest number shows three figures."""
    if form[:1] != "d" or not form[1:].isdigit():
        return form
    top = max((abs(r[key]) for r in rows if isinstance(r.get(key), (int, float)) and not isinstance(r.get(key), bool) and not r.get("_as")), default=0)
    return f"f{min(7, max(int(form[1:]), 2 - int(np.floor(np.log10(top))))) if 0 < top < 1 else form[1:]}"


def grid(t: dict[str, Any], star: bool = True, under: str = "se") -> list[list[str]]:
    """A table as rows of text. A coefficient takes a second line for its error, or its t."""
    out, forms = [], {c["key"]: column_form(t["rows"], c["key"], c["as"]) for c in t["cols"]}
    for r in t["rows"]:
        line, below = [], []
        for c in t["cols"]:
            v = r.get(c["key"])
            if isinstance(v, dict):
                b = v.get("b")
                line.append((show(b, "d2" if t["id"] == "corr" else "d3" if b is not None and 0.01 <= abs(b) < 100 or b == 0 else "g") if b is not None else "") + (stars(v.get("p")) if star else ""))
                e = v.get(under)
                below.append("" if e is None else f"({show(e, 'd2' if under == 't' else 'd3' if 0.001 <= abs(e) < 100 else 'g')})")
            else:
                line.append(show(v, r.get("_as", forms[c["key"]]) if c["as"] != "text" else "text") if not isinstance(v, bool) else show(v, "tick"))
                below.append("")
        out.append(line)
        if any(below):
            out.append(below)
    return out


def draw(chart: dict[str, Any], kind: str = "svg", width: float = 6.0) -> bytes:
    """One chart as svg, pdf or png. A paper is set again after every pause in typing, so a chart that has not changed is not drawn again."""
    return _drawn(json.dumps(chart, sort_keys=True), kind, width)


@lru_cache(maxsize=200)
def _drawn(text: str, kind: str, width: float) -> bytes:
    chart = json.loads(text)
    import matplotlib as mpl

    mpl.use("Agg")
    import matplotlib.pyplot as plt

    rc = {"font.family": "serif", "font.serif": ["Libertinus Serif", "STIXGeneral", "DejaVu Serif"], "font.size": 9, "axes.edgecolor": SOFT, "axes.linewidth": 0.6, "axes.spines.top": False, "axes.spines.right": False, "xtick.color": SOFT, "ytick.color": SOFT, "axes.labelcolor": INK, "text.color": INK, "legend.frameon": False, "legend.fontsize": 8, "svg.fonttype": "path", "axes.unicode_minus": True}
    width = across(chart, width)
    with _DRAW, mpl.rc_context(rc):
        fig, ax = plt.subplots(figsize=(width, height(chart, width)), layout="constrained")
        try:
            PAINT[chart["kind"]](ax, chart, plt)
            out = io.BytesIO()
            fig.savefig(out, format=kind, dpi=220 if kind == "png" else None, **({"metadata": {"Date": None}} if kind == "svg" else {}))
            return out.getvalue()
        finally:
            plt.close(fig)


def across(c: dict[str, Any], width: float) -> float:
    """Few bars, a small picture."""
    return min(width, 1.8 + len(c["items"]) * 0.8) if c["kind"] == "bars" and len(c["items"]) <= 4 and not flat(c) else width


def height(c: dict[str, Any], width: float) -> float:
    many = {"bars": len(c.get("items", [])), "stacked": len(c.get("rows", [])), "forest": len(c.get("rows", [])), "spread": len(c.get("groups", [])), "heat": len(c.get("rows", []))}.get(c["kind"], 0)
    if c["kind"] in ("stacked", "forest", "spread") or (c["kind"] == "bars" and flat(c)):
        return min(8.5, 0.9 + 0.32 * many)
    if c["kind"] == "heat":
        return min(8.5, 1.0 + 0.34 * many)
    return 3.4 if c["kind"] in ("specs", "model") else max(2.5, min(3.1, width * 0.52))


def flat(c: dict[str, Any]) -> bool:
    """Bars lie down when their names are long."""
    names = [str(i["label"]) for i in c["items"]]
    return len(names) > 8 or max(map(len, names), default=0) > 14


def cut(t: Any, n: int = 42) -> str:
    t = str(t)
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def _bars(ax: Any, c: dict[str, Any], plt: Any) -> None:
    v = [i["value"] or 0 for i in c["items"]]
    form = c.get("as", "d2")
    err = None
    if any(i.get("lo") is not None for i in c["items"]):
        err = np.array([[x - (i.get("lo") if i.get("lo") is not None else x), (i.get("hi") if i.get("hi") is not None else x) - x] for x, i in zip(v, c["items"], strict=True)]).T
    names = [cut(i["label"]) for i in c["items"]]
    at = np.arange(len(v))
    if flat(c):
        ax.barh(at, v, color=TONES[0], height=0.62, xerr=err, error_kw={"lw": 0.8, "ecolor": INK, "capsize": 2})
        ax.set_yticks(at, names)
        ax.invert_yaxis()
        ax.set_xlabel(c.get("ylabel", ""))
        for y, x in zip(at, v, strict=True):
            ax.annotate(show(x, form), (x, y), xytext=(3 if x >= 0 else -3, 7 if err is not None else 0), textcoords="offset points", va="center", ha="left" if x >= 0 else "right", fontsize=8)
        ax.margins(x=0.12)
    else:
        ax.bar(at, v, color=TONES[0], width=0.56, yerr=err, error_kw={"lw": 0.8, "ecolor": INK, "capsize": 2})
        ax.set_xticks(at, names)
        ax.set_ylabel(c.get("ylabel", ""))
        for x, y in zip(at, v, strict=True):
            ax.annotate(show(y, form), (x, y), xytext=(12 if err is not None else 0, 3 if y >= 0 else -3), textcoords="offset points", ha="center", va="bottom" if y >= 0 else "top", fontsize=8)
        ax.margins(y=0.12)
    (ax.xaxis if flat(c) else ax.yaxis).set_major_formatter(lambda x, _: show(x, "pct0") if form == "pct" else f"{x:g}")
    (ax.axvline if flat(c) else ax.axhline)(0, color=SOFT, lw=0.6)


def _stacked(ax: Any, c: dict[str, Any], plt: Any) -> None:
    order, n = c["order"], len(c["order"])
    left, at = np.zeros(len(c["rows"])), np.arange(len(c["rows"]))
    # From light to dark, so an ordered answer reads in grey too.
    tones = plt.get_cmap("Blues")(np.linspace(0.18, 0.85, n))
    for k, tone in zip(order, tones, strict=True):
        v = np.array([r["parts"].get(k) or 0 for r in c["rows"]])
        ax.barh(at, v, left=left, color=tone, height=0.66, label=cut(k, 24), edgecolor="white", lw=0.5)
        for y, (x, w) in enumerate(zip(left, v, strict=True)):
            if w >= 0.07:
                ax.text(x + w / 2, y, f"{w:.0%}", ha="center", va="center", fontsize=7.5, color="white" if np.mean(tone[:3]) < 0.55 else INK)
        left += v
    ax.set_yticks(at, [cut(r["label"]) for r in c["rows"]])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.xaxis.set_major_formatter(lambda x, _: f"{x:.0%}")
    ax.legend(ncols=n if sum(min(len(str(k)), 24) + 5 for k in order) < 62 else 3, loc="lower left", bbox_to_anchor=(0, 1), handlelength=1, columnspacing=1.2)


def _hist(ax: Any, c: dict[str, Any], plt: Any) -> None:
    v = np.array([x for x in c["values"] if x is not None], float)
    few = np.unique(v)
    bins: Any = np.append(few - 0.5, few[-1] + 0.5) if len(few) <= 15 and np.allclose(few, few.round()) else "auto" if len(v) < 5000 else 60
    n, edge, _ = ax.hist(v, bins=bins, color=TONES[0], edgecolor="white", lw=0.5)
    if c.get("normal") and v.std() > 0:
        x = np.linspace(edge[0], edge[-1], 200)
        ax.plot(x, len(v) * np.diff(edge).mean() * np.exp(-0.5 * ((x - v.mean()) / v.std()) ** 2) / (v.std() * np.sqrt(2 * np.pi)), color=TONES[1], lw=1.2)
    if c.get("mark") is not None:
        ax.axvline(c["mark"], color=INK, lw=0.9, ls="--")
    ax.set_xlabel(c.get("xlabel", ""))
    ax.set_ylabel("Count")


def _xy(ax: Any, c: dict[str, Any], plt: Any) -> None:
    if c.get("band"):
        b = c["band"]
        ax.fill_between([q["x"] for q in b], [q["lo"] for q in b], [q["hi"] for q in b], color=TONES[0], alpha=0.16, lw=0)
    groups: dict[str, list[dict[str, Any]]] = {}
    for q in c["points"]:
        groups.setdefault(str(q.get("group") or ""), []).append(q)
    for i, (g, q) in enumerate(groups.items()):
        ax.scatter([k["x"] for k in q], [k["y"] for k in q], s=8, color=TONES[i % 8], alpha=0.55, lw=0, label=g or None, rasterized=len(q) > 2000)
    for i, ln in enumerate(c.get("lines") or []):
        ax.plot([q["x"] for q in ln["points"]], [q["y"] for q in ln["points"]], color=INK if c["points"] else TONES[i % 8], lw=1.2, ls="--" if ln.get("dash") else DASH[i % 6] if len(c.get("lines") or []) > 1 else "-", label=cut(ln["label"], 30))
    for q in c.get("refx") or []:
        ax.axvline(q["x"], color=SOFT, lw=0.8, ls=":")
        ax.annotate(q.get("label", ""), (q["x"], 1), xycoords=("data", "axes fraction"), xytext=(3, -8), textcoords="offset points", fontsize=8)
    ax.set_xlabel(cut(c.get("xlabel", ""), 80))
    ax.set_ylabel(cut(c.get("ylabel", ""), 44))
    if len(groups) > 1 or len(c.get("lines") or []) > 1:
        ax.legend()


def _line(ax: Any, c: dict[str, Any], plt: Any) -> None:
    import matplotlib.dates as md

    x = np.array([r["date"] for r in c["rows"]], dtype="datetime64[D]")
    get = lambda k: np.array([np.nan if r.get(k) is None else r[k] for r in c["rows"]], float)  # noqa: E731
    if b := c.get("band"):
        ax.fill_between(x, get(b["lo"]), get(b["hi"]), color=TONES[0], alpha=0.16, lw=0)
    for i, s in enumerate(c["series"]):
        ax.plot(x, get(s["key"]), color=FAINT if s.get("muted") else TONES[i % 8], lw=0.7 if s.get("muted") else 1.2, ls="--" if s.get("dash") else "-", label=cut(s["label"], 30), zorder=1 if s.get("muted") else 3)
    for m in c.get("marks") or []:
        ax.axvline(np.datetime64(m["date"]), color=SOFT, lw=0.8, ls=":")
        ax.annotate(m.get("label", ""), (np.datetime64(m["date"]), 1), xycoords=("data", "axes fraction"), xytext=(3, -8), textcoords="offset points", fontsize=8)
    ax.xaxis.set_major_formatter(md.ConciseDateFormatter(ax.xaxis.get_major_locator()))
    ax.set_ylabel(cut(c.get("ylabel", ""), 44))
    if sum(not s.get("muted") for s in c["series"]) > 1:
        ax.legend(handles=[h for h, s in zip(ax.get_lines(), c["series"], strict=False) if not s.get("muted")])


def _path(ax: Any, c: dict[str, Any], plt: Any) -> None:
    many = len(c["series"])
    for i, s in enumerate(c["series"]):
        x = np.array([q["x"] for q in s["points"]], float)
        get = lambda k, q=s["points"]: np.array([np.nan if p.get(k) is None else p[k] for p in q], float)  # noqa: E731
        y, lo, hi = get("y"), get("lo"), get("hi")
        off = (i - (many - 1) / 2) * 0.12 if many > 1 and not c.get("ribbon") and np.isfinite(lo).any() else 0
        if np.isfinite(lo).any():
            if c.get("ribbon"):
                ax.fill_between(x, lo, hi, color=TONES[i % 8], alpha=0.16, lw=0)
            else:
                ax.vlines(x + off, lo, hi, color=TONES[i % 8], lw=1)
        ax.plot(x + off, y, color=TONES[i % 8], lw=1.2, marker=None if len(x) > 30 else "os^Dv"[i % 5], ms=3.5, ls=DASH[i % 6], label=cut(s["label"], 30))
    ax.axhline(0, color=SOFT, lw=0.6)
    if e := c.get("event"):
        ax.axvline(e["x"], color=SOFT, lw=0.8, ls=":")
        ax.annotate(e.get("label", ""), (e["x"], 1), xycoords=("data", "axes fraction"), xytext=(3, -8), textcoords="offset points", fontsize=8)
    ax.set_xlabel(cut(c.get("xlabel", ""), 80))
    ax.set_ylabel(cut(c.get("ylabel", ""), 44))
    if many > 1:
        ax.legend()


def _forest(ax: Any, c: dict[str, Any], plt: Any) -> None:
    rows = c["rows"]
    for i, r in enumerate(rows):
        if r.get("lo") is not None and r.get("hi") is not None:
            ax.hlines(i, r["lo"], r["hi"], color=TONES[0], lw=1.2)
        ax.plot(r["estimate"], i, "o", color=TONES[0], ms=4.5)
        ax.annotate(show(r["estimate"], "g"), (1, i), xycoords=("axes fraction", "data"), xytext=(4, 0), textcoords="offset points", va="center", fontsize=8)
    if c.get("ref") is not None:
        ax.axvline(c["ref"], color=SOFT, lw=0.8, ls="--")
    ax.set_yticks(range(len(rows)), [cut(r["label"]) for r in rows])
    ax.set_ylim(len(rows) - 0.4, -0.6)
    ax.set_xlabel(c.get("xlabel", ""))


def _spread(ax: Any, c: dict[str, Any], plt: Any) -> None:
    g = [q for q in c["groups"] if q["values"]]
    ax.boxplot([q["values"] for q in g], orientation="horizontal", widths=0.5, patch_artist=True, boxprops={"facecolor": "#dce6ef", "edgecolor": TONES[0], "lw": 0.8}, medianprops={"color": INK, "lw": 1.2}, whiskerprops={"color": TONES[0], "lw": 0.8}, capprops={"color": TONES[0], "lw": 0.8}, flierprops={"marker": ".", "ms": 3, "markeredgecolor": SOFT})
    ax.set_yticks(range(1, len(g) + 1), [cut(q["label"]) for q in g])
    ax.invert_yaxis()
    ax.set_xlabel(c.get("xlabel", ""))


def _heat(ax: Any, c: dict[str, Any], plt: Any) -> None:
    v = np.array([[np.nan if x is None else x for x in r] for r in c["values"]], float)
    top = np.nanmax(np.abs(v)) or 1
    ax.imshow(v, cmap="RdBu_r" if c.get("centered") else "Blues", vmin=-top if c.get("centered") else np.nanmin(v), vmax=top, aspect="auto")
    if v.size <= 260:
        for (i, j), x in np.ndenumerate(v):
            if np.isfinite(x):
                ax.text(j, i, show(x, c.get("as", "d2")), ha="center", va="center", fontsize=7.5, color="white" if abs(x) > 0.6 * top else INK)
    ax.set_yticks(range(len(c["rows"])), [cut(r, 34) for r in c["rows"]])
    long = max(map(lambda q: len(str(q)), c["cols"])) * len(c["cols"]) > 60
    ax.set_xticks(range(len(c["cols"])), [cut(q, 26) for q in c["cols"]], rotation=35 if long else 0, ha="right" if long else "center")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0)


def _specs(ax: Any, c: dict[str, Any], plt: Any) -> None:
    s = sorted(c["specs"], key=lambda q: q["estimate"])
    for i, q in enumerate(s):
        tone = TONES[0] if q.get("significant") else "#9a9a9a"
        if q.get("lo") is not None:
            ax.vlines(i, q["lo"], q["hi"], color=tone, alpha=0.35, lw=1)
        ax.plot(i, q["estimate"], ".", color=tone, ms=4)
    ax.axhline(0, color=SOFT, lw=0.6)
    ax.set_xlabel("Versions, in order")
    ax.set_ylabel(c.get("ylabel", ""))


def places(nodes: list[dict[str, Any]], edges: list[dict[str, Any]]) -> dict[str, tuple[float, float]]:
    """Where each box stands: causes at the left, results at the right, from 0 to 1."""
    level = dict.fromkeys((n["id"] for n in nodes), 0)
    for _ in nodes:
        for e in edges:
            level[e["to"]] = max(level[e["to"]], min(level[e["from"]] + 1, len(nodes)))
    deep = max(level.values(), default=0) or 1
    out = {}
    for lv in set(level.values()):
        here = [n["id"] for n in nodes if level[n["id"]] == lv]
        for i, n in enumerate(here):
            # A single box in a middle column stands off the line, so that the arrow past it can be seen.
            y = (i + 0.5) / len(here) if len(here) > 1 or lv in (0, deep) else 0.22
            out[n] = (lv / deep, y)
    return out


def _model(ax: Any, c: dict[str, Any], plt: Any) -> None:
    from matplotlib.patches import FancyArrowPatch

    at = {k: (0.12 + 0.76 * x, 1 - y) for k, (x, y) in places(c["nodes"], c["edges"]).items()}
    small = len(c["nodes"]) > 12
    for e in c["edges"]:
        a, b = at[e["from"]], at[e["to"]]
        sure = (e.get("p") if e.get("p") is not None else 1) < 0.05
        ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=9, shrinkA=26, shrinkB=30, color=INK if sure else "#a0a0a0", lw=0.9, ls="-" if sure or e.get("value") is None else "--"))
        if e.get("value") is None:
            continue
        t = 0.5 if not small else 0.62
        ax.text(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, f"{show(e['value'], 'd2')}{stars(e.get('p'))}", fontsize=7 if small else 8, ha="center", va="center", bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
    for n in c["nodes"]:
        ax.text(*at[n["id"]], cut(n["label"], 26 if small else 22) + (f"\nR² {n['r2']:.2f}" if n.get("r2") is not None else ""), ha="center", va="center", fontsize=6.5 if small else 8.5, bbox={"boxstyle": "round,pad=0.45", "facecolor": "white", "edgecolor": SOFT, "lw": 0.8})
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.axis("off")


PAINT = {"bars": _bars, "stacked": _stacked, "hist": _hist, "xy": _xy, "line": _line, "path": _path, "forest": _forest, "spread": _spread, "heat": _heat, "specs": _specs, "model": _model}
