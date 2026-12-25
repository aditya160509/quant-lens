"""Factor and Library, further: years, costs, room for money, the pure version, other countries, funds that follow it, its story, several side by side, and where the figures come from."""

from __future__ import annotations

import json
from dataclasses import replace

import numpy as np
import pandas as pd

from ..core import build as B
from ..core import combine as K
from ..core import own, record, stories
from ..core.own import Design, Part
from ..core.scores import SD, Scores
from ..core.statements import FILED, ranks, source
from .base import (
    BOOL,
    COUNT,
    DATE,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    library,
    market,
    out,
    published,
)
from .shelf import _costed, _months, _of, scored


@card("factor", "fl_years", {"fl_years": out("Year by year", "faYears", year=("Year", TEXT, "x"), made=("Return", PCT, "value"), kind=("When", TEXT, "group"))})
def years(c: Ctx, o: dict) -> Answer:
    """The return of each calendar year, and whether it was in its paper's years or after them. The first and the last year may not be whole."""
    a = Answer()
    r, dates, _, sample, year, is_published = _of(c)
    y = pd.Series(np.nan_to_num(r), dates).groupby(dates.year).apply(lambda q: (1 + q).prod() - 1)
    a.tables["fl_years"] = [{"year": str(i), "made": float(v), "kind": "" if c.own_line else "In its paper's years" if sample[0] and sample[0] <= i <= sample[1] else "Since it was published" if i > year else "Between"} for i, v in y.items()]
    whole = y.iloc[1:-1] if len(y) > 4 else y
    a.detail = {"best": [int(whole.idxmax()), float(whole.max())], "worst": [int(whole.idxmin()), float(whole.min())], "up": int((y > 0).sum()), "of": len(y), "published": is_published, "from": str(dates[0].date()), "to": str(dates[-1].date())}
    return a


def _made(c: Ctx) -> own.Made:
    """The page's factor with its scores kept, for what needs the weight of each name."""
    b = c.built
    at = b.starts + len(market.market().dates) - len(b.dates) - b.recipe.delay
    return own.Made(b, scored(c), at, [], None, [], [b])


@card("factor", "fl_costs", {"fl_costs": out("What costs leave", "faCosts", way=("Cost", TEXT, "group"), each=("Of each trade", RATIO, "value"), yearly=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), sharpe=("Sharpe", RATIO, "value"))}, (Opt("yours", "Your cost", 5.0, 0, 200, 1, unit="bps"), Opt("money", "Money that follows it", 100.0, 1, 100_000, 1, unit="$M")))
def costs(c: Ctx, o: dict) -> Answer:
    """The return before costs and after four: yours; the 10 bps a large manager really paid (Frazzini, Israel and Moskowitz 2018); half the spread of each name, by how much it trades and swings; and that with the price moved by the trades of a fund of the size you give (Kyle and Obizhaeva 2016)."""
    a, got = Answer(), _made(c)
    b = got.built
    m = market.market()
    at = b.starts + len(m.dates) - len(b.dates)
    k = b.recipe.groups - 1
    x, g = got.score, b.group[: len(at)]
    w = B.weigh(g, np.nan_to_num(ranks(x), nan=0.5), m.traded[at - b.recipe.delay], b.recipe, x) * np.where((g == k) | (g == 0), 1.0, 0.0)
    with np.errstate(all="ignore"):
        swing, day = Scores(m, at - b.recipe.delay).window(63, SD), np.asarray(m.traded[at - b.recipe.delay], float)

    def mean_cost(money: float) -> float:
        lost = K.cost_of(w * money, day, swing)
        return float((w * lost).sum() / w.sum())

    rows = [("Before any cost", 0.0), (f"Yours, {o['yours']:g} bps", o["yours"] / 1e4), ("What a large manager paid", 0.0010), ("Half the spread of each name", mean_cost(0.0)), (f"With ${o['money']:,.0f} m following", mean_cost(o["money"] * 1e6))]
    for said, cost in rows:
        f = record.figures(_costed(b, cost))
        a.tables.setdefault("fl_costs", []).append({"way": said, "each": cost * 1e4, "yearly": f["yearly"], "low": f["low"], "high": f["high"], "sharpe": f["sharpe"]})
    traded = float(b.traded[1:, [0, k]].sum() / (len(b.dates) / 252))
    a.detail = {"traded": traded, "alive": sum(x["yearly"] > 0 for x in a.tables["fl_costs"][1:]), "from": str(b.dates[0].date()), "to": str(b.dates[-1].date())}
    return a


@card("factor", "fl_room", {"fl_room": out("How much money it can hold", "faRoomFor", money=("Money", RATIO, "x"), net=("Return a year after impact", PCT, "value"), out=("Days to get out", RATIO, "value"))}, (Opt("part", "Getting out, of a day's volume at most", 0.1, 0.01, 0.5, 0.01, kind="share"),))
def room(c: Ctx, o: dict) -> Answer:
    """The return after the spread and the price its own trades move, as more money follows it (Kyle and Obizhaeva 2016). Days to get out are for nine tenths of the money."""
    a, got = Answer(), _made(c)
    r = K.room(got, np.array([1e6, 3e6, 1e7, 3e7, 1e8, 3e8, 1e9, 3e9, 1e10]), o["part"])
    a.tables["fl_room"] = [{"money": float(x), "net": float(n), "out": float(d)} for x, n, d in zip(r.money, r.net, r.out, strict=True)]
    a.detail = {"gross": r.gross, "most": r.most, "small": float(r.net[0]), "from": str(got.built.dates[0].date()), "to": str(got.built.dates[-1].date())}
    return a


@card("factor", "fl_pure", {"fl_pure": out("The pure version", "faPure", date=("Date", DATE, "x"), plain=("Plain", RATIO, "value"), pure=("Pure", RATIO, "value")), "fl_pure_table": out("Plain and pure", "faPureTable", way=("Version", TEXT, "group"), yearly=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"))}, (Opt("even", "Both at the same swings", True, kind="switch"),))
def pure(c: Ctx, o: dict) -> Answer:
    """The factor with sector, beta, dollars traded and one factor of every other theme taken out of its score each month by regression (after Fama and MacBeth), beside the plain one. What the pure one makes is its own; the rest it shared with others."""
    a = Answer()
    b, me = c.built, library.ALL[c.key]
    others, seen = [], {me.theme, "Liquidity", "Low risk" if me.theme == "Market risk" else ""}
    lead = {"Momentum": "mom_12", "Reversal": "rev_1m", "Low risk": "low_vol", "Value": "cheap", "Profitability": "gross_profit", "Quality": "low_accruals", "Investment": "slow_assets"}
    for k in lead.values():
        if library.ALL[k].theme not in seen and k in c.usable:
            others.append(k)
    got = own.make(Design((Part("lib", c.key),), replace(c.recipe, neutral="none"), out="all", out_factors=tuple(others))).built
    t = pd.DataFrame({"plain": pd.Series(b.side(), b.dates), "pure": pd.Series(got.side(), got.dates)}).dropna()
    if len(t) < 252:
        raise ValueError("Less than a year of both")
    show = t * (0.1 / np.sqrt(252) / t.std()) if o["even"] else t
    line = (1 + show).cumprod()
    a.tables["fl_pure"] = [{"date": str(line.index[i].date()), "plain": float(line["plain"].iloc[i]), "pure": float(line["pure"].iloc[i])} for i in dated(line.index, 900)]
    for said, k in (("Plain", "plain"), ("Pure", "pure")):
        f = record.figures(t[k].to_numpy())
        a.tables.setdefault("fl_pure_table", []).append({"way": said, **{x: f[x] for x in ("yearly", "low", "high", "volatility", "sharpe", "fall")}})
    p, q = a.tables["fl_pure_table"]
    a.detail = {"plain": p["yearly"], "pure": q["yearly"], "plain_sharpe": p["sharpe"], "pure_sharpe": q["sharpe"], "taken": [library.ALL[k].name for k in others], "together": float(t.corr().iloc[0, 1]), "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


WORLD = {"french:HML": "be_me", "french:SMB": "market_equity", "french:RMW": "ope_be", "french:CMA": "at_gr1", "french:Mom": "ret_12_1", "french:LT_Rev": "ret_60_12", "french:ST_Rev": "ret_1_0", "aqr:QMJ": "qmj", "aqr:BAB": "betabab_1260d", "aqr:HML Devil": "be_me"}
REGIONS = {"world": "World", "world_ex_us": "World without the US", "developed": "Developed", "emerging": "Emerging", "frontier": "Frontier"}


@card("factor", "fl_world", {"fl_world": out("In other countries", "faWorld", place=("Country", TEXT, "group"), yearly=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), sharpe=("Sharpe", RATIO, "value"), years=("Years", RATIO, "group"), region=("Region", BOOL, "group"))}, (Opt("since", "Since", 1990, 1926, 2020, 1), Opt("least", "Years at least", 10, 3, 40, 1)))
def world(c: Ctx, o: dict) -> Answer:
    """The same factor in every country and region of Global Factor Data, by month, before costs. A factor that works in most places it was not found in is harder to call luck."""
    a = Answer()
    key = c.key if c.key not in library.ALL else ":".join(library.ALL[c.key].twin)
    name = WORLD.get(key) or (key.split(":", 1)[1] if key.startswith("jkp_") else None)
    if name is None:
        raise ValueError("Global Factor Data does not have this factor")
    if (t := published.world(name)) is None:
        raise ValueError("The file of all countries is not on this computer. Run scripts/factor_files.py world to download it, about 180 MB")
    t = t[t.index.year >= o["since"]][: market.view().end or None]
    for place in t.columns:
        x = t[place].dropna()
        if len(x) >= 12 * o["least"]:
            f = record.figures(x.to_numpy(float), 12)
            if f["sharpe"] is not None:
                a.tables.setdefault("fl_world", []).append({"place": REGIONS.get(place) or COUNTRIES.get(place.upper(), place.upper()), "yearly": f["yearly"], "low": f["low"], "high": f["high"], "sharpe": f["sharpe"], "years": len(x) / 12, "region": place in REGIONS})
    if "fl_world" not in a.tables:
        raise ValueError("No country has that many years")
    a.tables["fl_world"].sort(key=lambda x: (not x["region"], -x["yearly"]))
    land = [x for x in a.tables["fl_world"] if not x["region"]]
    a.detail = {"up": sum(x["yearly"] > 0 for x in land), "clear": sum(x["low"] > 0 for x in land), "of": len(land), "from": str(t.index[0].date()), "to": str(t.index[-1].date()), "downloaded": published.log().get("world", {}).get("downloaded", "")}
    return a


COUNTRIES = {"USA": "United States", "GBR": "United Kingdom", "JPN": "Japan", "DEU": "Germany", "FRA": "France", "CAN": "Canada", "AUS": "Australia", "CHE": "Switzerland", "ITA": "Italy", "ESP": "Spain", "NLD": "Netherlands", "SWE": "Sweden", "NOR": "Norway", "DNK": "Denmark", "FIN": "Finland", "BEL": "Belgium", "AUT": "Austria", "IRL": "Ireland", "PRT": "Portugal", "GRC": "Greece", "POL": "Poland", "CZE": "Czechia", "HUN": "Hungary", "TUR": "Turkey", "RUS": "Russia", "ISR": "Israel", "SAU": "Saudi Arabia", "ARE": "United Arab Emirates", "QAT": "Qatar", "KWT": "Kuwait", "EGY": "Egypt", "ZAF": "South Africa", "NGA": "Nigeria", "KEN": "Kenya", "MAR": "Morocco", "IND": "India", "CHN": "China", "HKG": "Hong Kong", "TWN": "Taiwan", "KOR": "South Korea", "SGP": "Singapore", "MYS": "Malaysia", "THA": "Thailand", "IDN": "Indonesia", "PHL": "Philippines", "VNM": "Vietnam", "PAK": "Pakistan", "BGD": "Bangladesh", "LKA": "Sri Lanka", "NZL": "New Zealand", "BRA": "Brazil", "MEX": "Mexico", "CHL": "Chile", "COL": "Colombia", "PER": "Peru", "ARG": "Argentina", "ROU": "Romania", "BGR": "Bulgaria", "HRV": "Croatia", "SVN": "Slovenia", "EST": "Estonia", "LTU": "Lithuania", "LVA": "Latvia", "ISL": "Iceland", "LUX": "Luxembourg", "CYP": "Cyprus", "JOR": "Jordan", "OMN": "Oman", "BHR": "Bahrain", "LBN": "Lebanon", "TUN": "Tunisia", "MUS": "Mauritius", "BWA": "Botswana", "GHA": "Ghana", "ZWE": "Zimbabwe", "JAM": "Jamaica", "TTO": "Trinidad and Tobago", "UKR": "Ukraine", "SRB": "Serbia", "PSE": "Palestine", "CIV": "Ivory Coast", "ZMB": "Zambia", "IRN": "Iran", "SVK": "Slovakia", "MLT": "Malta", "NAM": "Namibia", "TZA": "Tanzania", "UGA": "Uganda", "VEN": "Venezuela"}


@card("factor", "fl_funds", {"fl_funds": out("Funds that follow it", "faFollow", name=("Fund", TEXT, "group"), together=("Moves with it", RATIO, "value"), beta=("Exposure", RATIO, "value"), low=("Low", RATIO, "low"), high=("High", RATIO, "high"), made=("Return a year against the market", PCT, "value"), cost=("Costs a year", PCT, "value"))}, (Opt("days", "Days", 1260, 252, 5040, 21, unit="days"), Opt("count", "Shown", 10, 3, 40, 1)))
def follow(c: Ctx, o: dict) -> Answer:
    """Every fund with prices here, less the market at the fund's own beta, against the factor day by day. A fund that only buys can follow a factor half way at best. What each costs a year is what it says today."""
    a = Answer()
    r, dates, per, *_ = _of(c)
    m = market.market("fund")
    if "SPY" not in m.at:
        raise ValueError("There are no prices of funds on this computer")
    f = pd.DataFrame(np.asarray(m.r), m.dates, m.names).iloc[-o["days"] :]
    y = pd.Series(r, dates)
    if per == 12:
        f = pd.DataFrame({k: record.monthly(f[k].to_numpy(), f.index) for k in f.columns if f[k].notna().mean() > 0.9})
    for name in f.columns:
        t = pd.concat({"y": f[name], "x": y, "m": f["SPY"]}, axis=1, sort=True).dropna()
        if len(t) < (24 if per == 12 else 252) or name in ("SPY", "VTI", "VOO", "IVV"):
            continue
        z = np.column_stack([np.ones(len(t)), t["m"]])
        u, v = (t[k] - z @ np.linalg.lstsq(z, t[k].to_numpy(), rcond=None)[0] for k in ("y", "x"))
        b = float(u @ v / (v @ v))
        se = float(np.sqrt(((v * (u - b * v)) ** 2).sum()) / (v @ v))
        a.tables.setdefault("fl_funds", []).append({"name": name, "together": float(np.corrcoef(u, v)[0, 1]), "beta": b, "low": b - 1.645 * se, "high": b + 1.645 * se, "made": float((t["y"] - t["m"]).mean() * per), "cost": (market.about().get(name) or {}).get("cost")})
    if "fl_funds" not in a.tables:
        raise ValueError("No fund here has as many days in common with it")
    rows = sorted(a.tables["fl_funds"], key=lambda x: -x["together"])
    a.tables["fl_funds"] = rows[: o["count"]]
    a.detail = {"best": rows[0]["name"], "together": rows[0]["together"], "against": rows[-1]["name"], "against_by": rows[-1]["together"], "of": len(rows)}
    return a


@card("factor", "fl_story", {"fl_story": out("Its story", "faStory", part=("Part", TEXT, "group"), said=("Said", TEXT, "value"))})
def story(c: Ctx, o: dict) -> Answer:
    """What is said to cause it, the case against, and what would show that it is gone. Written by hand from the papers named in the library."""
    a = Answer()
    theme = library.ALL[c.key].theme if c.key in library.ALL else c.series.theme
    got = stories.story(c.key, theme)
    if got is None:
        raise ValueError(f"Nothing is written yet about {theme.lower()}")
    a.tables["fl_story"] = [{"part": p, "said": got[k] + (f" {got['own']}" if k == "why" and got["own"] else "")} for p, k in (("Why it might work", "why"), ("The case against", "against"), ("What would show it is gone", "gone"))]
    a.detail = {"theme": theme}
    return a


@card("factor", "fl_compare", {"fl_compare": out("Side by side", "faCompare", name=("Factor", TEXT, "group"), record=("Record", TEXT, "group"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), wait=("Longest wait", RATIO, "value"), since=("Since it was published", PCT, "value"), ten=("Last ten years", PCT, "value"), traded=("Traded a year", RATIO, "value"), net=("After 10 bps", PCT, "value"), together=("Moves with the first", RATIO, "value")), "fl_compare_line": out("Growth of each", "faCompareLine", date=("Date", DATE, "x"))}, (Opt("with_", "Compared with", "", kind="text"), Opt("even", "All at the same swings", True, kind="switch")))
def compare(c: Ctx, o: dict) -> Answer:
    """Up to six factors over the months all of them have, by every main figure. It begins with others of the same theme. Trading is known for those built here. The published records are used, unless two of the factors share one."""
    a = Answer()
    keys = list(dict.fromkeys([c.key, *(k.strip() for k in o["with_"].split(",") if k.strip())]))[:6]
    if len(keys) < 2:  # to begin with, others of its theme
        theme = library.ALL[c.key].theme if c.key in library.ALL else c.series.theme
        keys += [k for k, f in library.ALL.items() if f.theme == theme and k != c.key and k in c.usable][:3] or [k for k in ("low_vol", "rev_1m") if k in c.usable]
    lines, about = {}, {}
    twins = [t.key if k in library.ALL and (t := published.twin(k)) else k for k in keys]
    here = len(set(twins)) < len(twins)  # two stand beside the same published one, so what is built here tells them apart
    for k in keys:
        q = Ctx("factor", {**c.payload, "factor": k})
        r, dates, per, _, year, known = _of(q)
        if here and k in library.ALL and k in c.usable:
            r, dates, per, known = q.built.side(), q.built.dates, 252, False
        lines[k] = record.monthly(r, dates) if per == 252 else pd.Series(r, dates)
        b = q.built if k in library.ALL and k in c.usable else None
        about[k] = (q.name, year, "Published" if known else "Built here", float(b.traded[1:, [0, -1]].sum() / (len(b.dates) / 252)) if b is not None else None)
    t = pd.concat(lines, axis=1, sort=True).dropna()
    if len(t) < 24:
        raise ValueError("These have fewer than two years in common")
    for k in keys:
        f = record.figures(t[k].to_numpy(), 12)
        name, year, source_, traded = about[k]
        late, ten = t[k][t.index.year > year], t[k].iloc[-120:]
        a.tables.setdefault("fl_compare", []).append({"key": k, "name": name, "record": source_, **{x: f[x] for x in ("yearly", "volatility", "sharpe", "fall", "wait")}, "since": float(late.mean() * 12) if len(late) >= 12 else None, "ten": float(ten.mean() * 12), "traded": traded, "net": f["yearly"] - traded * 0.001 if traded is not None else None, "together": float(t[k].corr(t[c.key]))})
    show = t * (0.1 / np.sqrt(12) / t.std()) if o["even"] else t
    line = (1 + show).cumprod()
    a.tables["fl_compare_line"] = [{"date": str(d.date()), **{f"f{i}": float(v) for i, v in enumerate(row)}} for d, row in zip(line.index, line.to_numpy(), strict=True)]
    a.detail = {"names": [about[k][0] for k in keys], "keys": keys, "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


# --- the library as a whole --------------------------------------------------


@card("library", "fl_links", {"fl_links": out("How themes move together", "faThemeLinks", a=("Theme", TEXT, "group"), b=("With", TEXT, "x"), link=("Correlation", RATIO, "value")), "fl_space": out("Map of factors", "faSpace", name=("Factor", TEXT, "group"), theme=("Theme", TEXT, "group"), x=("Across", RATIO, "x"), y=("Up", RATIO, "value"), yearly=("Return a year", PCT, "group"))}, (Opt("since", "Since", 1990, 1930, 2015, 1),))
def links(c: Ctx, o: dict) -> Answer:
    """Themes by the average of their factors, each set to equal swings, and the correlation of those averages month by month. On the map, factors that move together stand close; the directions themselves mean nothing."""
    a = Answer()
    t = _months(published.version(), "usa") if published.factors("usa") else pd.DataFrame()
    if t.empty:
        raise ValueError(f"The factor files are not on this computer. {published.HOW}")
    t = t[t.index.year >= o["since"]]
    t = t[[k for k in t.columns if k.startswith(("french:", "aqr:", "q5:", "jkp_usa:")) and t[k].notna().mean() > 0.9]].dropna()
    themes = {k: published.series(k).theme for k in t.columns}
    z = t / t.std()
    by = pd.DataFrame({q: z[[k for k in t.columns if themes[k] == q]].mean(axis=1) for q in dict.fromkeys(themes.values()) if sum(v == q for v in themes.values()) >= 2 or q == "Market"})
    from scipy.cluster.hierarchy import leaves_list, linkage
    from scipy.spatial.distance import squareform

    link = by.corr().to_numpy()
    gap = np.clip(1 - link, 0, 2)
    np.fill_diagonal(gap, 0)
    order = [by.columns[i] for i in leaves_list(linkage(squareform((gap + gap.T) / 2, checks=False), "average"))]
    a.tables["fl_links"] = [{"a": p, "b": q, "link": float(by[p].corr(by[q]))} for p in order for q in order]
    corr = np.corrcoef(z.to_numpy().T)
    d2 = 2 * (1 - corr)
    n = len(d2)
    j = np.eye(n) - 1 / n
    value, vector = np.linalg.eigh(-0.5 * j @ d2 @ j)
    at = vector[:, -2:][:, ::-1] * np.sqrt(np.maximum(value[-2:][::-1], 0))
    a.tables["fl_space"] = [{"key": k, "name": published.series(k).name, "theme": themes[k], "x": float(at[i, 0]), "y": float(at[i, 1]), "yearly": float(t[k].mean() * 12)} for i, k in enumerate(t.columns)]
    pairs = sorted(((by[p].corr(by[q]), p, q) for i, p in enumerate(order) for q in order[:i]), key=lambda x: x[0])
    a.detail = {"apart": [pairs[0][1], pairs[0][2], float(pairs[0][0])], "close": [pairs[-1][1], pairs[-1][2], float(pairs[-1][0])], "shown": float(value[-2:].sum() / np.maximum(value, 0).sum()), "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


FILES_SAID = {"french": "Kenneth French, five factors, momentum and reversal", "industries": "Kenneth French, industries", "aqr": "AQR, quality, low beta and value now", "q5": "Hou, Xue and Zhang, q-factors", "jkp_usa": "Global Factor Data, United States", "jkp_ind": "Global Factor Data, India", "osap": "Open Source Asset Pricing, 212 signals, CC BY 4.0", "india": "IIM Ahmedabad, India", "invespar": "Invespar, India", "world": "Global Factor Data, every country", "macro": "FRED, rates, prices and growth", "shorts": "FINRA, shares sold short", "assets": "FRED, currencies, yields, oil, gas and crypto", "managers": "SEC, large managers' reports"}


@card("library", "fl_files", {"fl_files": out("Files", "faFiles", file=("File", TEXT, "group"), downloaded=("Downloaded", DATE, "value"), start=("From", DATE, "group"), end=("To", DATE, "value"), columns=("Series", COUNT, "value"), kept=("Older ones kept", COUNT, "group")), "fl_changed": out("What a new download changed", "faChanged", name=("Series", TEXT, "group"), before=("Dollar became, before", RATIO, "was"), after=("And now", RATIO, "value"), year=("Year that moved most", TEXT, "group"), by=("By", PCT, "value"), when=("Downloaded", DATE, "group"), days=("Days changed", COUNT, "value"))})
def files(c: Ctx, o: dict) -> Answer:
    """Every file the lab reads, the day it was downloaded, and what each new download said differently about days the old one had. The publishers do change the past: a dollar in the French value factor from 1926 to 2005 is $25 in one file and $40 in a later one (Akey, Robertson and Simutin)."""
    a = Answer()
    seen = published.log()
    if not seen:
        raise ValueError(f"The factor files are not on this computer. {published.HOW}")
    folder = market.FILES
    for k, v in seen.items():
        raw = folder / "raw" / k.split("_")[0]
        a.tables.setdefault("fl_files", []).append({"file": FILES_SAID.get(k, k), "downloaded": v.get("downloaded"), "start": v.get("from"), "end": v.get("to"), "columns": v.get("columns"), "kept": max(len([x for x in raw.iterdir() if x.is_dir()]) - 1, 0) if raw.is_dir() else 0})
    if source() == "filed":
        a.tables["fl_files"].append({"file": "SEC, company figures as first filed", "downloaded": str(pd.Timestamp(FILED.stat().st_mtime, unit="s").date()), "start": None, "end": None, "columns": None, "kept": 0})
    path = folder / "changes.json"
    said = json.loads(path.read_text()) if path.exists() else []
    a.tables["fl_changed"] = [{"name": f"{published.SETS.get(x['set'], x['set'])}, {x['column']}", "before": x["old"], "after": x["new"], "year": str(x["year"]), "by": x["by"], "when": x["after"], "days": x["days"]} for x in sorted(said, key=lambda x: -abs(np.log(max(x["new"], 1e-9) / max(x["old"], 1e-9))))[:60]]
    a.detail = {"files": len(a.tables["fl_files"]), "changed": len(said), "oldest": min(v.get("downloaded") or "9" for v in seen.values())}
    return a


@card("library", "fl_checks", {"fl_checks": out("Checks on the prices and figures", "faChecks", what=("Check", TEXT, "group"), count=("Found", COUNT, "value"), example=("The latest", TEXT, "group"), done=("What is done", TEXT, "group")), "fl_jumps": out("Days a factor moved more than a tenth", "faJumps", name=("Factor", TEXT, "group"), date=("Day", DATE, "x"), made=("Return", PCT, "value"), who=("Names that did it", TEXT, "group")), "fl_failed": out("Company figures left out", "faFailed", name=("Name", TEXT, "group"), end=("Period", DATE, "x"), what=("Figure", TEXT, "group"), value=("Filed as", RATIO, "value"), why=("Why", TEXT, "group"))}, (Opt("line", "A move of", 0.1, 0.03, 0.5, 0.01, kind="share"),))
def checks(c: Ctx, o: dict) -> Answer:
    """What is wrong in the files and what is done about it. A price that moves more than eight times in a day, or stays the same for fifteen, is not used. A factor's day of more than a tenth is shown with the names behind it, since one bad print can make it."""
    from ..core import statements

    a, m = Answer(), market.market()
    close = np.asarray(m.close)
    with np.errstate(all="ignore"):
        day = close[1:] / close[:-1] - 1
    wild = np.argwhere((day < -0.875) | (day > 7))
    still = np.asarray(m.stale)
    begun = still & ~np.vstack([np.zeros((1, still.shape[1]), bool), still[:-1]])
    end = np.array([np.flatnonzero(np.isfinite(close[:, j]))[-1] for j in range(close.shape[1])])
    gone = int((end < len(m.dates) - 6).sum())
    late = lambda where: f"{market.label(m.names[where[-1][1]])}, {m.dates[where[-1][0]]:%-d %b %Y}" if len(where) else ""
    a.tables["fl_checks"] = [
        {"what": "Moves of more than eight times in a day", "count": len(wild), "example": late(wild + [1, 0] if len(wild) else wild), "done": "Left out both ways"},
        {"what": "Prices the same for fifteen days", "count": int(begun.sum()), "example": late(np.argwhere(begun)), "done": "The name does not count while it lasts"},
        {"what": "Names that stopped trading", "count": gone, "example": market.label(m.names[int(np.argmin(end))]) if gone else "None here, though many did", "done": "Kept to their last day" if gone else "Returns look better than they were"},
    ]
    r = np.asarray(m.r)
    a.tables["fl_jumps"] = []
    for k, b in c.all.items():
        x = b.side()
        for i in np.flatnonzero(np.abs(x) > o["line"])[-5:]:
            d = i + len(m.dates) - len(b.dates)
            g = b.group[np.searchsorted(b.starts, i, side="left") - 1]
            push = np.nan_to_num(r[d]) * np.where(g == b.recipe.groups - 1, 1.0, np.where(g == 0, -1.0, 0.0)) * np.sign(x[i])
            top = np.argsort(-push)[:3]
            a.tables["fl_jumps"].append({"key": k, "name": library.ALL[k].name, "date": str(b.dates[i].date()), "made": float(x[i]), "who": ", ".join(f"{market.label(m.names[j])} {r[d, j]:+.0%}" for j in top)})
    a.tables["fl_jumps"].sort(key=lambda x: x["date"], reverse=True)
    a.tables["fl_failed"] = []
    if source():
        bad = statements.failed()
        a.tables["fl_failed"] = bad[:200]
        for why, n in pd.Series([x["why"] for x in bad]).value_counts().items():
            a.tables["fl_checks"].append({"what": f"Company figures: {why[0].lower()}{why[1:]}", "count": int(n), "example": next(f"{x['name']}, {pd.Timestamp(x['end']):%-d %b %Y}" for x in bad if x["why"] == why), "done": "Left out"})
    a.detail = {"names": len(m.names), "gone": gone, "days": len(m.dates), "from": str(m.dates[0].date()), "to": str(m.dates[-1].date())}
    return a
