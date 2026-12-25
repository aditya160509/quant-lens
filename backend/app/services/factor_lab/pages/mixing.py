"""Combine: which mix of factors, and should it change?"""

from __future__ import annotations

import re

import numpy as np
import pandas as pd

from ..core import combine as K
from ..core import ideas, own, record
from ..core import risk_model as R
from ..core.build import Recipe
from ..core.market import label
from ..core.own import Design, Part
from .base import (
    BOOL,
    COUNT,
    DATE,
    DAYS,
    INPUTS,
    PCT,
    RATIO,
    TEXT,
    Answer,
    Ctx,
    Opt,
    card,
    dated,
    inp,
    library,
    market,
    out,
    published,
)

USUAL = "french:HML, french:RMW, french:CMA, french:Mom, aqr:BAB"
MODES = (("long", "Long only"), ("some", "130/30"), ("neutral", "Neutral"))
INPUTS["combine"] = (
    inp("Mix", "factors", "Factors", USUAL, kind="text", help="From the library, built here or published, each with a weight if you type your own"),
    inp("Mix", "fixed", "Weights that never change", "equal", kind="choice", choices=tuple(K.FIXED.items()), help="Equal is hard to beat, so it is what every other way has to beat"),
    inp("Mix", "since", "Since", 1963, 1926, 2020, 1), inp("Trading", "late", "Trade", 1, 0, 21, 1, unit="days late"), inp("Trading", "cost", "Cost of a trade", 10.0, 0, 200, 1, unit="bps"),
    inp("Holdings", "portfolio_id", "Orders from", "", kind="text"), inp("Holdings", "money", "Money", 100_000.0, 1000, 1e10, 1000, unit="$"),
)


def parsed(text: str) -> tuple[list[str], np.ndarray]:
    names = {f.name.lower(): k for k, f in library.ALL.items()}
    keys, w = [], []
    for piece in filter(None, (p.strip() for p in re.split(r"[;\n]+|,(?!\s*\d+ months)", text))):
        m = re.fullmatch(r"(.+?)(?:\s+(-?\d+(?:\.\d+)?))?", piece)
        k = m[1] if ":" in m[1] or m[1] in library.ALL else names.get(m[1].lower(), m[1])
        if k in keys:
            raise ValueError(f"{piece} is there twice")
        if k not in library.ALL:
            published.series(k)  # says which one is not known
        keys.append(k)
        w.append(float(m[2] or 1))
    if not 2 <= len(keys) <= 15:
        raise ValueError("Give two to fifteen factors")
    return keys, np.array(w)


def base(c: Ctx) -> tuple[K.Panel, np.ndarray, K.Run]:
    if "_base" not in c.__dict__:
        keys, typed = parsed(c.p["factors"])
        if gone := [k for k in keys if k in library.ALL and k not in c.usable]:
            raise ValueError(f"{library.ALL[gone[0]].name} needs company figures, which are not on this computer yet")
        p = K.panel(keys, c.p["since"])
        w = K.fixed(p, c.p["fixed"], typed)
        c.__dict__["_base"] = p, w, K.run(p, w, c.p["late"], c.p["cost"] / 1e4)
    return c.__dict__["_base"]


def mine(c: Ctx) -> tuple[list[str], np.ndarray]:
    """The factors built here that stand for the mix, for what needs names."""
    keys, typed = parsed(c.p["factors"])
    got: dict[str, float] = {}
    for k, w in zip(keys, typed if c.p["fixed"] == "typed" else np.ones(len(keys)), strict=True):
        t = K.twin_of(k)
        if t in c.usable:
            got[t] = got.get(t, 0) + w
    if not got:
        raise ValueError("None of these factors is built here, so there are no names to hold. Add one that is")
    return list(got), np.array(list(got.values()))


def headline(c: Ctx, d: dict) -> str:
    t, m = d.get("fc_timing"), d.get("fc_mix")
    if t:
        return f"{t['best']} led the mix that never changes by {t['lead']:+.1%} a year at the same risk, {'more than luck explains' if t['luck'] < 0.05 else 'which could be luck'}" if t["lead"] > 0 else "No way of timing beat the mix that never changes"
    return f"The mix made {m['yearly']:+.1%} a year with a Sharpe ratio of {m['sharpe']:.2f}" if m else ""


@card("combine", "fc_mix", {"fc_mix": out("The mix that never changes", "faMix", date=("Date", DATE, "x"), mix=("The mix", RATIO, "value")), "fc_fixed": out("Ways to weigh it", "faFixed", way=("Weights", TEXT, "group"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), wait=("Longest wait", RATIO, "value"), mine=("Yours", BOOL, "group")), "fc_weights": out("Weights now", "faMixNow", name=("Factor", TEXT, "group"), weight=("Weight", PCT, "value"), risk=("Share of the risk", PCT, "value"), yearly=("Return a year", PCT, "value"), sharpe=("Sharpe alone", RATIO, "value"))})
def the_mix(c: Ctx, o: dict) -> Answer:
    """The factors at weights that never change, after the cost of getting there. Equal swings, equal risk and least risk look at the past five years only, once a month, and so change slowly. Published factors are as published, before the cost of holding them; ours are after it."""
    a = Answer()
    p, w, r = base(c)
    line = pd.DataFrame({"mix": np.cumprod(1 + r.r)} | {f"f{i}": np.cumprod(1 + p.r[k].reindex(r.dates).to_numpy()) for i, k in enumerate(p.keys)}, index=r.dates)
    a.tables["fc_mix"] = [{"date": str(d.date()), **{k: float(v) for k, v in row.items()}} for d, row in line.iloc[dated(line.index, 900)].iterrows()]
    typed = parsed(c.p["factors"])[1]
    for k, said in K.FIXED.items():
        if k == "typed" and c.p["fixed"] != "typed" and np.ptp(typed) == 0:
            continue
        q = K.run(p, K.fixed(p, k, typed), c.p["late"], c.p["cost"] / 1e4)
        f = record.figures(q.r, p.per_year)
        a.tables.setdefault("fc_fixed", []).append({"way": said, **{x: f[x] for x in ("yearly", "volatility", "sharpe", "fall", "wait")}, "mine": k == c.p["fixed"]})
    cov = np.cov(p.r.to_numpy()[-5 * p.per_year :].T)
    now = w[-1]
    share = now * (cov @ now) / (now @ cov @ now)
    for i, k in enumerate(p.keys):
        f = record.figures(p.r[k].to_numpy(), p.per_year)
        a.tables.setdefault("fc_weights", []).append({"key": k, "name": p.names[i], "weight": float(now[i]), "risk": float(share[i]), "yearly": f["yearly"], "sharpe": f["sharpe"]})
    f = record.figures(r.r, p.per_year)
    alone = max(x["sharpe"] or 0 for x in a.tables["fc_weights"])
    a.detail = {"names": p.names, "yearly": f["yearly"], "low": f["low"], "high": f["high"], "sharpe": f["sharpe"], "fall": f["fall"], "alone": alone, "from": str(r.dates[0].date()), "to": str(r.dates[-1].date())}
    return a


def _months(r: K.Run, per: int) -> pd.Series:
    return pd.Series(r.r, r.dates) if per == 12 else record.monthly(r.r, r.dates)


@card("combine", "fc_timing", {"fc_timing": out("Should it change?", "faTiming", way=("Way", TEXT, "group"), lead=("Lead a year, same risk", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), sharpe=("Sharpe", RATIO, "value"), luck=("Chance it is luck", PCT, "value"), picked=("Allowing for all ways tried", PCT, "value"), traded=("Traded a year", RATIO, "value"), after=("Lead in the last ten years", PCT, "value"), tilt=("Of the lead, a fixed tilt", PCT, "value")), "fc_lead": out("Lead through time", "faLead", date=("Date", DATE, "x")), "fc_now": out("What each way holds now", "faTiltNow", way=("Way", TEXT, "x"), name=("Factor", TEXT, "group"), tilt=("Of the usual amount", RATIO, "value"))})
def timing(c: Ctx, o: dict) -> Answer:
    """Each way changes how much of every factor to hold once a month, from nothing to twice the usual, by what was known then. It is traded as late as you set and pays for its trades. Its return is set to the same risk as the fixed mix, so a lead is not just more risk. A fixed tilt is the part of a lead that holding the way's average weights all along would also have made. The second chance allows for the best of all ways having been picked."""
    a = Answer()
    p, w, fixed = base(c)
    late, cost, per = c.p["late"], c.p["cost"] / 1e4, p.per_year
    m0 = _months(fixed, per)
    leads, rows, lost = {}, [], {}
    for k, said in K.RULES.items():
        t, gaps = K.tilts(p, k)
        if len(gaps) == len(p.keys):
            lost[said] = gaps[0] if gaps[0].endswith("them") else "Needs company figures of factors built here"
            continue
        v = K.same_risk(p, w * t, w)
        q = K.run(p, v, late, cost)
        m = _months(q, per)
        m, z = m.align(m0, join="inner")
        size = z.std() / m.std() if m.std() > 0 else 0
        d = m * size - z
        still = K.run(p, np.tile(v[K.WARM :].mean(0), (len(v), 1)), late, 0.0)
        s = _months(still, per).reindex(z.index)
        tilt = float((s * z.std() / s.std() - z).mean() * 12) if s.std() > 0 else 0.0
        leads[said] = d
        se = record.error(d.to_numpy())
        lead = float(d.mean() * 12)
        rows.append({"way": said, "lead": lead, "low": lead - 1.645 * se * 12, "high": lead + 1.645 * se * 12, "sharpe": float(m.mean() / m.std() * np.sqrt(12)), "traded": q.traded, "after": float(d[d.index > d.index[-1] - pd.DateOffset(years=10)].mean() * 12), "tilt": tilt})
        for i, n in enumerate(p.names):
            a.tables.setdefault("fc_now", []).append({"way": said, "name": n, "tilt": float(t[-1, i])})
    if not rows:
        raise ValueError(next(iter(lost.values())))
    x = pd.concat(leads, axis=1).dropna()
    alone, picked = K.by_luck(x.to_numpy())
    for r, u, v in zip(rows, alone, picked, strict=True):
        r["luck"], r["picked"] = float(u), float(v)
    rows.sort(key=lambda r: -r["lead"])
    a.tables["fc_timing"] = rows
    line = x.cumsum()
    a.tables["fc_lead"] = [{"date": str(d.date()), **{f"w{i}": float(v) for i, v in enumerate(row)}} for d, row in zip(line.index, line.to_numpy(), strict=True)]
    a.detail = {"ways": list(x.columns), "best": rows[0]["way"], "lead": rows[0]["lead"], "luck": rows[0]["picked"], "beat": sum(r["picked"] < 0.05 and r["lead"] > 0 for r in rows), "of": len(rows), "lost": lost, "from": str(x.index[0].date()), "to": str(x.index[-1].date())}
    return a


@card("combine", "fc_swings", {"fc_swings": out("Scaling by swings", "faScaling", way=("Way", TEXT, "group"), yearly=("Return a year", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), times=("Held on average", RATIO, "value"), most=("At most", RATIO, "value"), borrowed=("Of the time above one", PCT, "value")), "fc_scale": out("How much would be held", "faScale", date=("Date", DATE, "x"), free=("As much as it takes", RATIO, "value"), capped=("Never more than all of it", RATIO, "value"))},
      (Opt("days", "Swing of the last", 63, 10, 252, 1, unit="days"), Opt("top", "At most", 3.0, 1, 5, 0.5, unit="times")))
def scaled(c: Ctx, o: dict) -> Answer:
    """The whole mix held smaller when it has swung more than usual and larger when less, so that its risk stays the same. Without borrowing it can only be made smaller, and most of what is written about this way needs the borrowing."""
    a = Answer()
    p, w, fixed = base(c)
    n = max(o["days"] // (252 // p.per_year), 3)
    r = pd.Series(fixed.gross, fixed.dates)
    recent = r.rolling(n).std()
    usual = recent.expanding(2 * n).median()
    late = 1 + (c.p["late"] if p.per_year == 252 else 0)
    want = (usual / recent).clip(0, o["top"])
    month = pd.Series(r.index.to_period("M"), r.index)
    want = want.where(month != month.shift(-1)).ffill().shift(late)  # changed once a month
    keep = want.notna()
    ways = {"Always the same": pd.Series(1.0, r.index), "Never more than all of it": want.clip(upper=1), f"Up to {o['top']:g} times": want}
    for said, h in ways.items():
        got = (h * r - 2 * np.abs(w[-1]).sum() * h.diff().abs().fillna(0) * c.p["cost"] / 1e4)[keep]
        f = record.figures(got.to_numpy(), p.per_year)
        a.tables.setdefault("fc_swings", []).append({"way": said, **{x: f[x] for x in ("yearly", "volatility", "sharpe", "fall")}, "times": float(h[keep].mean()), "most": float(h[keep].max()), "borrowed": float((h[keep] > 1.0001).mean())})
    at = dated(r.index[keep], 600)
    a.tables["fc_scale"] = [{"date": str(d.date()), "free": float(u), "capped": float(min(u, 1))} for d, u in want[keep].iloc[at].items()]
    rows = a.tables["fc_swings"]
    a.detail = {"gain": rows[2]["sharpe"] - rows[0]["sharpe"], "gain_capped": rows[1]["sharpe"] - rows[0]["sharpe"], "now": float(want.iloc[-1])}
    return a


STATES = {"low_vol": "Calm", "transition": "Between", "high_vol": "Wild"}


@card("combine", "fc_states", {"fc_states": out("Returns in calm and wild markets", "faStates", name=("Factor", TEXT, "group"), state=("State", TEXT, "x"), yearly=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), sharpe=("Sharpe", RATIO, "value")), "fc_chance": out("Chance of a wild market", "faChance", date=("Date", DATE, "x"), wild=("Chance, average of the quarter", PCT, "value")), "fc_spells": out("The states", "faSpells", state=("State", TEXT, "group"), days=("Of the days", PCT, "value"), spells=("Separate spells", COUNT, "value"), length=("Usual length", DAYS, "value"), late=("Called this late", DAYS, "value"))},
      (Opt("states", "States", 2, 2, 3, 1),))
def states(c: Ctx, o: dict) -> Answer:
    """The market's state on each day, from days before it only, by a model with hidden states on the market's swings, their trend and its last month. A day counts for the state that was the likeliest at the close before. How late a state is called is against the same model told the whole record. A handful of spells is little to learn from, however many days they hold."""
    from hmmlearn.hmm import GaussianHMM

    from app.services.shared.regimes import filtered_regimes, state_names

    a = Answer()
    p, _, fixed = base(c)
    if p.per_year == 12:
        raise ValueError("States are told by day, and one of these factors is published by month")
    s = published.series("french:Mkt-RF")
    r = pd.Series(s.r, s.dates)
    r = r[r.index >= max(p.r.index[0], pd.Timestamp("1970-01-01"))]
    sd = r.rolling(21).std()
    x = pd.DataFrame({"log_vol": np.log(sd), "vol_trend": r.rolling(5).std() / r.rolling(63).std(), "return_21d": r.rolling(21).sum()}).dropna()
    got = filtered_regimes(x, states=o["states"], min_train=1260, refit_interval=1260, restarts=1, training_window=2520)
    names = state_names(o["states"])
    prob = got["probabilities"][names]
    state = prob.idxmax(axis=1).shift(1).dropna()  # known at the close before
    f = p.r.reindex(state.index).dropna()
    f["_mix"] = pd.Series(fixed.r, fixed.dates).reindex(f.index)
    state = state.reindex(f.index)
    for k, name in [*zip(p.keys, p.names, strict=True), ("_mix", "The mix")]:
        for z in names:
            v = f[k][state == z].dropna().to_numpy()
            if len(v) > 60:
                se = record.error(v)
                a.tables.setdefault("fc_states", []).append({"name": name, "state": STATES[z], "yearly": float(v.mean() * 252), "low": float((v.mean() - 1.645 * se) * 252), "high": float((v.mean() + 1.645 * se) * 252), "sharpe": float(v.mean() / v.std() * np.sqrt(252))})
    z = ((x - x.mean()) / x.std()).to_numpy()
    whole = GaussianHMM(o["states"], covariance_type="diag", n_iter=100, random_state=0).fit(z)
    order = np.argsort(np.argsort(whole.means_[:, 0]))
    truth = pd.Series(np.array(names)[order[whole.predict(z)]], x.index).reindex(state.index)
    for n in names:
        run_ = (state != state.shift()).cumsum()[state == n]
        length = run_.value_counts()
        turns = truth.index[(truth == n) & (truth.shift() != n)]
        late = []
        for t in turns:
            on, off = state[t:], truth[t:]
            hit = np.flatnonzero((on == n).to_numpy())
            end = np.flatnonzero((off != n).to_numpy())
            if len(hit) and (not len(end) or hit[0] < end[0]):
                late.append(int(hit[0]))
        a.tables.setdefault("fc_spells", []).append({"state": STATES[n], "days": float((state == n).mean()), "spells": len(length), "length": float(length.median()) if len(length) else None, "late": float(np.median(late)) if late else None})
    wild = prob[names[-1]]
    a.tables["fc_chance"] = [{"date": str(d.date()), "wild": float(v)} for d, v in wild.resample("QE").mean().dropna().items()]
    a.detail = {"now": float(wild.iloc[-1]), "state": STATES[prob.iloc[-1].idxmax()], "spells": sum(x["spells"] for x in a.tables["fc_spells"]), "from": str(f.index[0].date()), "to": str(f.index[-1].date())}
    return a


# the days on which the National Bureau of Economic Research said that a recession had begun, and that it had ended
CALLED = {"start_said": ("1980-06-03", "1982-01-06", "1991-04-25", "2001-11-26", "2008-12-01", "2020-06-08"), "end_said": ("1981-07-08", "1983-07-08", "1992-12-22", "2003-07-17", "2010-09-20", "2021-07-19")}
PEAKS = ("1989-05-31", "1995-02-01", "2000-05-16", "2006-06-29", "2018-12-19", "2023-07-26")  # the last rise of each round by the Federal Reserve


@card("combine", "fc_events", {"fc_events": out("Around events", "faEvents", day=("Months from the event", RATIO, "x"), average=("Average", PCT, "value"), now=("Now", PCT, "value")), "fc_cases": out("Each time", "faCases", event=("Event", TEXT, "group"), before=("Six months before", PCT, "value"), after=("Six months after", PCT, "value"))},
      (Opt("what", "Around", "peaks", kind="choice", choices=(("peaks", "The last rate rise"), ("start", "The start of a recession"), ("end", "The end of a recession"), ("start_said", "The day a recession was announced"), ("end_said", "The day its end was announced"), ("own", "My dates"))), Opt("dates", "My dates", "", kind="text", needs=("what", "own")), Opt("factor", "Factor", "", kind="text"), Opt("months", "Months each side", 6, 1, 24, 1)))
def events(c: Ctx, o: dict) -> Answer:
    """What a factor, or the mix, made before and after each event, set to zero on its day, with the average and the months up to today laid over. A recession's start and end were announced many months later, on days that can be chosen too. Nobody knew on the day that a rate rise was the last."""
    a = Answer()
    p, _, fixed = base(c)
    keys = dict(zip(p.keys, p.names, strict=True))
    if o["factor"] and o["factor"] not in keys:
        o["factor"] = ""
    r = p.r[o["factor"]] if o["factor"] else pd.Series(fixed.r, fixed.dates)
    if o["what"] == "own":
        try:
            days = [pd.Timestamp(x.strip()) for x in re.split(r"[,;\s]+", o["dates"]) if x.strip()]
        except ValueError as e:
            raise ValueError("Write dates as 2020-02-19, with commas between them") from e
        if not days:
            raise ValueError("Write one date or more")
    elif o["what"] == "peaks":
        days = [pd.Timestamp(x) for x in PEAKS]
    elif o["what"] in CALLED:
        days = [pd.Timestamp(x) for x in CALLED[o["what"]]]
    else:
        t = published.table("macro")
        if t is None:
            raise ValueError(f"The economic series are not on this computer. {published.HOW}")
        u = t.rename(columns=str.lower)["usrec"].dropna()
        turn = u.diff()
        days = list(u.index[turn == (1 if o["what"] == "start" else -1)])
    n = o["months"] * (p.per_year // 12)
    total = np.r_[0, np.cumsum(r.to_numpy())]
    paths = {}
    for d in days:
        i = int(r.index.searchsorted(d, side="right"))
        if i - n < 0 or i + n > len(r):
            continue
        paths[str(d.date())] = total[i - n : i + n + 1] - total[i]
    if not paths:
        raise ValueError("None of these dates has enough days on both sides")
    grid = np.arange(-n, n + 1)
    mean = np.mean(list(paths.values()), 0)
    near = total[-n - 1 :] - total[-1]
    at = grid[:: max(len(grid) // 200, 1)]
    a.tables["fc_events"] = [{"day": float(g / (p.per_year / 12)), "average": float(mean[g + n]), "now": float(near[g + n]) if g <= 0 else None, **{f"e{j}": float(v[g + n]) for j, v in enumerate(paths.values())}} for g in at]
    a.tables["fc_cases"] = [{"event": k, "before": float(-v[0]), "after": float(v[-1])} for k, v in paths.items()]
    after = np.array([v[-1] for v in paths.values()])
    a.detail = {"events": list(paths), "after": float(after.mean()), "up": int((after > 0).sum()), "of": len(after), "name": keys.get(o["factor"], "The mix"), "choices": [["", "The mix"], *([k, v] for k, v in keys.items())], "error": float(after.std(ddof=1) / np.sqrt(len(after))) if len(after) > 1 else None, "from": str(r.index[0].date()), "to": str(r.index[-1].date())}
    return a


@card("combine", "fc_economy", {"fc_economy": out("Growth and inflation", "faEconomy", name=("Factor", TEXT, "group"), corner=("When", TEXT, "x"), yearly=("Return a year", PCT, "value"), low=("Low", PCT, "low"), high=("High", PCT, "high"), months=("Months", COUNT, "group")), "fc_corners": out("The four corners", "faCorners", corner=("When", TEXT, "group"), months=("Months", COUNT, "value"), spells=("Separate spells", COUNT, "value"), now=("Now", BOOL, "group"))})
def economy(c: Ctx, o: dict) -> Answer:
    """Months are put in a corner by whether production and prices were growing faster than half a year before, as the figures already out when the month began said. The figures are today's, corrected since; those first published could have put some months elsewhere."""
    a = Answer()
    p, _, fixed = base(c)
    m = p.r if p.per_year == 12 else pd.DataFrame({k: record.monthly(p.r[k].to_numpy(), p.r.index) for k in p.keys})
    m["_mix"] = _months(fixed, p.per_year).reindex(m.index)
    code = K.corners(m.index)
    if code is None:
        raise ValueError(f"The economic series are not on this computer. {published.HOW}")
    known = code.dropna()
    for k, name in [*zip(p.keys, p.names, strict=True), ("_mix", "The mix")]:
        for z, said in K.CORNERS.items():
            v = m[k][code == z].dropna().to_numpy()
            if len(v) >= 12:
                se = record.error(v)
                a.tables.setdefault("fc_economy", []).append({"name": name, "corner": said, "yearly": float(v.mean() * 12), "low": float((v.mean() - 1.645 * se) * 12), "high": float((v.mean() + 1.645 * se) * 12), "months": len(v)})
    for z, said in K.CORNERS.items():
        its = known == z
        a.tables.setdefault("fc_corners", []).append({"corner": said, "months": int(its.sum()), "spells": int((its & ~its.shift(fill_value=False)).sum()), "now": bool(known.iloc[-1] == z)})
    rows = a.tables["fc_economy"]
    a.detail = {"now": K.CORNERS[int(known.iloc[-1])], "clear": sum(x["low"] > 0 or x["high"] < 0 for x in rows), "of": len(rows), "from": str(known.index[0].date()), "to": str(known.index[-1].date())}
    return a


# --- from factors to names ---------------------------------------------------


def _holdings(c: Ctx, o: dict, mode: str) -> dict:
    """The names with the most of the wanted scores for a given distance from the market."""
    from app.services.portfolio_v2.core.construction import Infeasible, Limits, quad

    key = ("_hold", mode, o["most"], o["apart"], o["sector"], o["names"], o["trade"])
    if key in c.__dict__:
        return c.__dict__[key]
    keys, weight = mine(c)
    model = R.model(R.Spec())
    day = len(model.m.dates) - 1
    fc, m = model.forecasts(np.array([day])), model.m
    at = np.array([day])
    from ..core.scores import Scores
    from ..core.statements import Statements, ranks

    s, f, ok = Scores(m, at), Statements(m, at), model.ok[-1] & np.isfinite(fc.own[0])
    with np.errstate(all="ignore"):
        place = np.stack([ranks(np.where(ok, library.ALL[k].make(s, f), np.nan))[0] - 0.5 for k in keys]) / 0.2887
    z = np.nan_to_num(place)
    whole = weight @ z / np.abs(weight).sum()
    whole = np.where(ok, whole, 0)
    whole = whole / whole[ok].std()
    its = np.flatnonzero(ok)
    # the names that can matter: the strongest both ways and the largest, which hold most of the market
    pick = np.unique(np.r_[its[np.argsort(-whole[its])][: o["names"]], its[np.argsort(whole[its])][: o["names"] if mode != "long" else 0], its[np.argsort(-model.size[-1][its])][: o["names"] // 2]])
    x = model.exposures(len(model.at) - 1, pick)
    cov = (x @ fc.cov[0] @ x.T + np.diag(fc.own[0][pick])) * 252
    size, n = model.size[-1][pick], len(pick)
    bench = size / size.sum() if mode != "neutral" else np.zeros(n)
    sectors = m.sectors[pick]
    room_ = {f"{m.sector_names[g]}": (sectors == g, float(bench[sectors == g].sum()) - o["sector"], float(bench[sectors == g].sum()) + o["sector"]) for g in np.unique(sectors[sectors >= 0])}
    least, net, gross = (0.0, 1.0, None) if mode == "long" else (-o["most"], 1.0, 1.6) if mode == "some" else (-o["most"], 0.0, 2.0)
    most = np.minimum(o["most"], o["trade"] * 0.1 * np.nan_to_num(m.traded[-1][pick]) / c.p["money"])  # a tenth of a day's volume each day
    limits = Limits(np.maximum(least, -most) if least else np.zeros(n), most, net, gross, room_)
    score = whole[pick]

    def best(calm: float) -> np.ndarray:
        return quad(cov * calm, score + calm * cov @ bench, limits)

    try:
        lo, hi, w = 0.05, 5000.0, None
        for _ in range(14):  # how much weight on risk brings it to the distance asked for
            mid = np.sqrt(lo * hi)
            w = best(mid)
            far = float(np.sqrt((w - bench) @ cov @ (w - bench)))
            if abs(far / o["apart"] - 1) < 1e-3:
                break  # a thousandth off the distance asked for
            lo, hi = (mid, hi) if far > o["apart"] else (lo, mid)
    except Infeasible as e:
        raise ValueError(str(e)) from e
    w = np.where(np.abs(w) < 1e-4, 0, w)
    d = w - bench
    far = float(np.sqrt(d @ cov @ d))
    free = np.linalg.solve(cov + np.eye(n) * 1e-9, score - score.mean())
    ideal = float(free @ score / np.sqrt(free @ cov @ free))
    c.__dict__[key] = got = {"names": pick, "w": w, "score": score, "place": place[:, pick], "far": far, "swing": float(np.sqrt(w @ cov @ w)), "reach": float(d @ score / far) / ideal if far else 0.0, "gross": float(np.abs(w).sum()), "short": float(-w[w < 0].sum()), "keys": keys, "bench": bench, "lean": [float(d @ np.nan_to_num(q)) for q in place[:, pick]]}
    return got


HOLD = (Opt("mode", "Book", "long", kind="choice", choices=MODES), Opt("apart", "Distance from the market", 0.05, 0.01, 0.3, 0.005, kind="share"), Opt("most", "Most in one name", 0.03, 0.005, 0.2, 0.005, kind="share"), Opt("sector", "Sectors within", 0.05, 0, 0.5, 0.01, kind="share"), Opt("names", "Names looked at", 150, 30, 500, 10), Opt("trade", "Each traded within", 5, 0.1, 60, 0.1, unit="days"), Opt("borrow", "Cost of borrowing shares", 0.01, 0, 0.3, 0.0025, kind="share"))


@card("combine", "fc_hold", {"fc_hold": out("From factors to names", "faHold", name=("Name", TEXT, "group"), company=("Company", TEXT, "group"), sector=("Sector", TEXT, "group"), weight=("Weight", PCT, "value"), apart=("Against the market", PCT, "value"), shares=("Shares", COUNT, "value"), money=("Money", RATIO, "value"), days=("Days to trade", RATIO, "value"), score=("Score", RATIO, "value")), "fc_lean": out("What it leans on", "faLean", name=("Factor", TEXT, "group"), lean=("Exposure", RATIO, "value")), "fc_modes": out("What each kind of book gives up", "faModes", mode=("Book", TEXT, "group"), reach=("Of what is possible", PCT, "value"), swing=("Volatility", PCT, "value"), gross=("Bought and sold", PCT, "value"), borrow=("Borrowing a year", PCT, "value"), names=("Names", COUNT, "value"), mine=("Yours", BOOL, "group"))}, HOLD)
def hold(c: Ctx, o: dict) -> Answer:
    """Names picked for the most of the wanted scores at the distance from the market you set, with the risk model's links and your limits on names and sectors, in whole shares. What is possible is what a book with no limits would reach for the same risk. A published factor stands here by the one we build beside it."""
    a = Answer()
    m = market.market()
    g = _holdings(c, o, o["mode"])
    price = np.asarray(m.close)[-1][g["names"]].astype(float)
    traded = np.asarray(m.traded)[-1][g["names"]].astype(float)
    company, sectors = market.known_names(), [*m.sector_names, ""]
    money = c.p["money"]
    shares = np.trunc(g["w"] * money / price)
    order = np.argsort(-np.abs(g["w"]))
    a.tables["fc_hold"] = [{"ref": m.names[g["names"][j]], "name": label(m.names[g["names"][j]]), "company": company.get(m.names[g["names"][j]], ("",))[0], "sector": sectors[m.sectors[g["names"][j]]], "weight": float(g["w"][j]), "apart": float(g["w"][j] - g["bench"][j]), "shares": int(shares[j]), "money": float(shares[j] * price[j]), "days": float(abs(g["w"][j]) * money / (0.1 * traded[j])), "score": float(g["score"][j])} for j in order if g["w"][j]]
    a.tables["fc_lean"] = [{"name": library.ALL[k].name, "lean": v} for k, v in zip(g["keys"], g["lean"], strict=True)]
    for k, said in MODES:
        try:
            q = _holdings(c, o, k)
        except ValueError:
            continue
        a.tables.setdefault("fc_modes", []).append({"mode": said, "reach": q["reach"], "swing": q["swing"], "gross": q["gross"], "borrow": q["short"] * o["borrow"], "names": int((q["w"] != 0).sum()), "mine": k == o["mode"]})
    a.detail = {"names": len(a.tables["fc_hold"]), "swing": g["swing"], "far": g["far"], "reach": g["reach"], "cash": float(money - (shares * price).sum()) if o["mode"] == "long" else None, "asked": o["apart"], "mode": o["mode"], "as_of": str(m.dates[-1].date())}
    return a


@card("combine", "fc_orders", {"fc_orders": out("Orders", "faOrders", side=("Side", TEXT, "group"), name=("Name", TEXT, "group"), shares=("Shares", RATIO, "value"), price=("Last price", RATIO, "value"), money=("Money", RATIO, "value"), days=("Days to trade", RATIO, "value"))}, (*HOLD[1:6], Opt("smallest", "Leave out trades under", 100.0, 0, 1e6, 50, unit="$")))
def orders(c: Ctx, o: dict) -> Answer:
    """What to sell and buy to get from a saved portfolio to the long-only list, in whole shares. Without one, everything is bought with the money you set."""
    from app.services.portfolio_v2.core import panel
    from app.services.portfolio_v2.core.orders import plan

    a = Answer()
    g = _holdings(c, o, "long")
    m = market.market()
    want = {m.names[j]: float(w) for j, w in zip(g["names"], g["w"], strict=True) if w > 0}
    have, cash = {}, float(c.p["money"])
    if pid := c.p["portfolio_id"].strip():
        b = panel.book(pid)
        value = float(b.value)
        have = {k: float(w) * value for k, w in zip(b.refs, b.weights, strict=True) if w}
        cash = value - sum(have.values())
    refs = list(dict.fromkeys([*have, *want]))
    known = panel.prices(refs).iloc[-1]
    price = known.reindex(refs).to_numpy(float)
    ok = np.isfinite(price) & (price > 0)
    refs, price = [r for r, k in zip(refs, ok, strict=True) if k], price[ok]
    held = np.array([have.get(r, 0.0) for r in refs]) / price
    target = np.array([want.get(r, 0.0) for r in refs])
    got = plan(held, price, cash, target / target.sum(), smallest=o["smallest"], cost=c.p["cost"] / 1e4)
    traded = panel.dollars_traded(refs)
    rows = [{"side": "Buy" if s > 0 else "Sell", "ref": r, "name": panel.label(r), "shares": float(abs(s)), "price": float(q), "money": float(abs(s) * q), "days": float(abs(s) * q / (0.1 * t)) if t > 0 else None} for r, s, q, t in zip(refs, got.shares, price, traded, strict=True) if s]
    if not rows:
        raise ValueError("Nothing to trade: it holds this already")
    a.tables["fc_orders"] = sorted(rows, key=lambda x: (x["side"] == "Buy", -x["money"]))
    a.detail = {"buys": sum(x["money"] for x in rows if x["side"] == "Buy"), "sells": sum(x["money"] for x in rows if x["side"] == "Sell"), "cost": got.cost, "cash": got.cash, "count": len(rows), "from_portfolio": bool(pid)}
    return a


def _parts(c: Ctx) -> tuple[Part, ...]:
    keys, w = mine(c)
    return tuple(Part("lib", k, float(v)) for k, v in zip(keys, w, strict=True))


@card("combine", "fc_order", {"fc_order": out("Mix first or pick first", "faOrder", date=("Date", DATE, "x"), mixed=("Mix the scores, then pick", RATIO, "value"), picked=("Pick for each, then mix", RATIO, "value")), "fc_order_table": out("The two side by side", "faOrderTable", way=("Way", TEXT, "group"), yearly=("Return a year, after costs", PCT, "value"), volatility=("Volatility", PCT, "value"), sharpe=("Sharpe", RATIO, "value"), fall=("Worst fall", PCT, "value"), traded=("Traded a year", RATIO, "value"))})
def order(c: Ctx, o: dict) -> Answer:
    """One book of names that score well on all factors together, against a book for each factor with the money split between them. Both are built here, monthly, in five equal groups, and pay for their trades. Trades that cancel between the separate books are not netted, so those pay a little too much."""
    a = Answer()
    parts = _parts(c)
    if len(parts) < 2:
        raise ValueError("Only one of these factors is built here. Add another to compare the two ways")
    r = Recipe(cost=c.p["cost"] / 1e4)
    one = own.make(Design(parts, r, "rank"), ideas.file).built
    each = [own.make(Design((Part("lib", p.what, 1.0 if p.weight > 0 else -1.0),), r), ideas.file).built for p in parts]
    w = np.abs([p.weight for p in parts]) / np.abs([p.weight for p in parts]).sum()
    x = pd.concat([pd.Series(b.side(net=True), b.dates) for b in each], axis=1, sort=True).dropna()
    t = pd.DataFrame({"mixed": pd.Series(one.side(net=True), one.dates), "picked": x @ w}).dropna()
    level = t * (0.1 / np.sqrt(252) / t.std())  # both at a swing of ten percent a year
    line = (1 + level).cumprod()
    a.tables["fc_order"] = [{"date": str(line.index[i].date()), "mixed": float(line["mixed"].iloc[i]), "picked": float(line["picked"].iloc[i])} for i in dated(line.index, 900)]
    traded = lambda b: float(b.traded[1:, [0, -1]].sum() / (len(b.dates) / 252))
    for said, k, n in (("Mix the scores, then pick", "mixed", traded(one)), ("Pick for each, then mix", "picked", float(sum(v * traded(b) for v, b in zip(w, each, strict=True))))):
        f = record.figures(t[k].to_numpy())
        a.tables.setdefault("fc_order_table", []).append({"way": said, **{q: f[q] for q in ("yearly", "volatility", "sharpe", "fall")}, "traded": n})
    d = level["mixed"] - level["picked"]
    f = record.figures(d.to_numpy())
    a.detail = {"won": "Mix the scores, then pick" if f["yearly"] > 0 else "Pick for each, then mix", "lead": abs(f["yearly"]), "luck": f["luck"] if f["yearly"] > 0 else 1 - f["luck"], "from": str(t.index[0].date()), "to": str(t.index[-1].date())}
    return a


@card("combine", "fc_money", {"fc_money": out("How much money it can hold", "faMoney", money=("Money", RATIO, "x"), net=("Return a year after impact", PCT, "value"), out=("Days to get out", RATIO, "value"))}, (Opt("part", "Getting out, of a day's volume at most", 0.1, 0.01, 0.5, 0.01, kind="share"), Opt("push", "Strength of the price impact", 1.0, 0.1, 3, 0.1)))
def money(c: Ctx, o: dict) -> Answer:
    """The mix of scores as one book, its return after the spread and the price its own trades move, as more money follows it. Both come from a formula fitted to large orders (Kyle and Obizhaeva 2016), by each name's dollars traded and swing on the day. Days to get out are for nine tenths of the money."""
    a = Answer()
    got = own.make(Design(_parts(c), Recipe(cost=0.0), "rank"), ideas.file)
    amounts = np.array([1e6, 3e6, 1e7, 3e7, 1e8, 3e8, 1e9, 3e9, 1e10])
    r = K.room(got, amounts, o["part"], o["push"])
    a.tables["fc_money"] = [{"money": float(x), "net": float(n), "out": float(d)} for x, n, d in zip(r.money, r.net, r.out, strict=True)]
    a.detail = {"gross": r.gross, "most": r.most, "best": r.best, "small": float(r.net[0]), "from": str(got.built.dates[0].date()), "to": str(got.built.dates[-1].date())}
    return a

