"""The same verdict for a set of strategies held together (V-34). Members are traded again on every altered past and weighted by the chosen method each time, so the weights are tested with them."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from . import compile as C
from . import edge, engine, paths, portfolio, store, verdict
from . import validate as V
from .backtest import FEW_TRADES, Refusal, prepare, simulate
from .spec import Settings, Strategy


def together(rets: np.ndarray, market: np.ndarray) -> list[dict]:
    """Average correlation between members: over all days, in each half, and on the market's worst tenth of days."""
    n, bad = len(rets), market <= np.quantile(market, 0.10)
    parts = [("All days", slice(None)), ("First half", slice(0, n // 2)), ("Second half", slice(n // 2, n)), ("The market's worst days", bad)]
    upper = np.triu_indices(rets.shape[1], 1)
    out = []
    for label, at in parts:
        r = rets[at]
        live = r.std(0) > 1e-12
        out.append({"when": label, "days": len(r), "correlation": float(np.nanmean(np.where(live[upper[0]] & live[upper[1]], np.corrcoef(np.where(live, r, np.arange(len(r))[:, None] % 2), rowvar=False)[upper], np.nan))) if live.sum() > 1 else 0.0})
    return out


def run(members: list[tuple[str, int, Strategy]], settings: Settings, method: str = "equal", weights: dict[str, float] | None = None, profile: str = "quick", rules: dict | None = None, progress=None, limits: dict | None = None) -> dict:
    """`limits`: max_weight (share of the set one member may have), leverage (times the capital held), every and lookback (days between new weights, and the days they are chosen from)."""
    stage, prof, rules = progress or (lambda *_: None), V.PROFILES.get(profile, V.PROFILES["quick"]), verdict.policy() if rules is None else rules
    stopped = getattr(progress, "cancelled", lambda: False)
    if not 2 <= len(members) <= 12:
        raise Refusal("Choose 2 to 12 strategies.", [f"{len(members)} chosen"])
    if method not in portfolio.METHODS and method != "fixed":
        raise ValueError(f"The method is one of {', '.join(portfolio.METHODS)}, fixed")
    prep, seed, off = prepare(settings), settings.seed, set(rules.get("off") or [])
    p, dates, cap = prep.panel, prep.panel.dates, settings.capital
    sigs = [None if s.code.strip() else C.signals(s, prep.sig_bars, dates) for _, _, s in members]
    fixed = np.array([max(0.0, float((weights or {}).get(sid, 1))) for sid, _, _ in members])
    given = {"max_weight": 1.0, "leverage": 1.0, "every": 63, "lookback": 252, **{k: v for k, v in (limits or {}).items() if v is not None}}
    most, geared, every, lookback = float(given["max_weight"]), float(given["leverage"]), int(given["every"]), int(given["lookback"])
    if not (1 / len(members) <= most <= 1 and 0.1 <= geared <= 5 and 5 <= every <= 504 and 60 <= lookback <= 1260):
        raise ValueError(f"The most one may weigh is {1 / len(members):.0%} to 100%, the leverage 0.1 to 5, new weights every 5 to 504 days from the last 60 to 1260")
    if method == "fixed" and fixed.sum() <= 0:
        raise ValueError("Give at least one member a weight above zero")

    def weigh(r: np.ndarray) -> np.ndarray:
        one = fixed / fixed.sum() if method == "fixed" else portfolio._weights(pd.DataFrame(r), method)
        return geared * (portfolio._cap(one, most) if most < 1 else one)

    def each(world=prep, **how) -> np.ndarray:
        return np.stack([V._daily(simulate(s, world, settings, **how).equity) for _, _, s in members], 1)

    def changed(**how) -> np.ndarray:
        return np.stack([V._daily(V.played(s, prep, settings, sigs[k], seed, **how).equity) for k, (_, _, s) in enumerate(members)], 1)

    base = [simulate(s, prep, settings, sig=sigs[k]) for k, (_, _, s) in enumerate(members)]
    rets = np.stack([V._daily(b.equity) for b in base], 1)
    if (rets.std(0) < 1e-12).any():
        raise Refusal(f"{members[int(np.argmin(rets.std(0)))][2].name} never traded here.", ["the rule never fires on this universe"])
    w, market = weigh(rets), edge.universe_return(p.close)
    daily = rets @ w
    skill, beta = edge.split(daily, market)
    skill_sr, base_sr = edge.sharpe(skill), edge.sharpe(daily)
    by_skill, rng = skill_sr > 0, np.random.default_rng(seed)
    level = skill_sr if by_skill else base_sr
    read = lambda d, m=market: edge.sharpe(edge.split(d, m)[0]) if by_skill else edge.sharpe(d)
    solid = level >= 1 / np.sqrt(len(dates) / 252)  # a skill smaller than its own error moves by chance alone
    kept = lambda v: float(np.nanmedian(v) / level) if solid else None
    tests, nothing, few = [], "the skill is smaller than its own error, so a change in it says nothing", False

    def add(key: str, value, finding: str = "", reason: str = "", **more) -> None:
        if key not in off:
            tests.append(verdict.answer(key, value, finding, reason, rules, **more))

    stage("shuffled prices", 5)
    t, pv = edge.p_above_zero(skill)
    gain = float(skill.mean() * 252)
    add("skill", pv, edge.said("the set", gain, pv), sharpe=skill_sr, t=t)

    def worlds():
        for i in range(prof["mcpt"]):
            if stopped():
                raise Refusal("Stopped.", ["it was cancelled"])
            if i % 8 == 0:
                stage(f"shuffled prices {i} / {prof['mcpt']}", 5 + 45 * i / prof["mcpt"])
            bars = edge.shuffled(prep.sig_bars, rng)
            yield replace(prep, sig_bars=bars, panel=V._panel_from(p, bars))

    def none_there(world) -> float:
        r = each(world)
        return edge.sharpe(edge.split(r @ weigh(r), edge.universe_return(world.panel.close))[0])

    perm = V.cores(none_there, worlds())
    beat = sum(x >= skill_sr for x in perm)
    add("mcpt", (1 + beat) / (1 + len(perm)), f"{beat} of {len(perm)} shuffled histories did as well")

    stage("luck", 52)
    led = [store.ledger(sid) for sid, _, _ in members]
    tries = {"raw": max(1, sum(x["raw"] for x in led)), "effective": max(1.0, sum(float(x["effective"]) for x in led))}
    lk = V.luck(skill, len(dates) / 252, tries, [x["sharpe"] for one in led for x in one.get("trials", []) if x.get("sharpe") is not None], seed)
    dsr = lk["dsr"]
    add("dsr", dsr, f"{dsr or 0:.0%} chance it is real after {tries['raw']:,} tries over the members" if dsr is not None else "", reason="returns too short or flat")
    if method in portfolio.METHODS and len(rets) > lookback + 150:
        ahead, _ = portfolio.rolling(pd.DataFrame(rets, index=dates[1:], columns=[f"{k}" for k in range(len(members))]), method, every, lookback)
        a, b = edge.sharpe(edge.split(ahead[lookback:], market[lookback:])[0]), edge.sharpe(skill[lookback:])
        k = a / b if b > 0.05 else None
        add("walk_forward", k, f"keeps {max(0, k or 0):.0%} of its skill with weights chosen from the year before", reason="there is no skill to keep")
    else:
        add("walk_forward", None, reason="the weights are typed, not chosen from the past" if method == "fixed" else f"needs {lookback + 150} days")

    stage("small changes", 60)
    noisy = V.cores(lambda bars: read(each(replace(prep, sig_bars=bars)) @ w), (V._noisy(prep.sig_bars, rng, 0.25) for _ in range(max(5, prof["noise"] // 3))))
    k = kept(noisy)
    add("noise", k, f"keeps {max(0, k or 0):.0%} on altered prices", reason=nothing, low=float(np.percentile(noisy, 5)), high=float(np.percentile(noisy, 95)))
    k = kept([read(changed(late=1) @ w)])
    add("delay", k, f"keeps {max(0, k or 0):.0%} one bar late", reason=nothing)
    multiples = (1, 1.5, 2, 3, 5, 8)
    ladder = list(zip(multiples, V.cores(lambda m: read((rets if m == 1 else each(cost_multiple=m)) @ w), multiples), strict=True))
    gone = next((i for i, (_, v) in enumerate(ladder) if v <= 0), None)
    even = 8.0 if gone is None else 1.0 if gone == 0 else round(ladder[gone - 1][0] + (ladder[gone][0] - ladder[gone - 1][0]) * ladder[gone - 1][1] / (ladder[gone - 1][1] - ladder[gone][1]), 1)
    add("costs", even, "still ahead at 8 times the costs" if gone is None else f"{'the skill' if by_skill else 'the profit'} is gone at {even:g} times the costs")
    k = kept([read(changed(missed=0.25) @ w) for _ in range(max(3, prof["fills"]))])
    add("fills", k, f"keeps {max(0, k or 0):.0%} with a quarter of entries missed", reason=nothing)

    stage("members", 80)
    apart, alone = together(rets, market), []
    for j, (sid, ver, s) in enumerate(members):
        rest = np.delete(np.arange(len(members)), j)
        wr = w[rest] / w[rest].sum() if method == "fixed" and w[rest].sum() > 0 else weigh(rets[:, rest]) if method != "fixed" else np.ones(len(rest)) / len(rest)
        alone.append({"strategy": sid, "name": s.name, "weight": float(w[j]), "sharpe": edge.sharpe(rets[:, j]), "skill": edge.sharpe(edge.split(rets[:, j], market)[0]), "without": read(rets[:, rest] @ wr)})
    worst = min(alone, key=lambda r: r["without"])
    k = worst["without"] / level if solid else None
    add("members", k, f"keeps {max(0, k or 0):.0%} without {worst['name']}", reason=nothing)
    spread = lambda r: 1 - float((r @ w).std() / max(float(r.std(0) @ w), 1e-12))  # the risk that goes away by holding them at once
    usual, hard = spread(rets), spread(rets[market <= np.quantile(market, 0.10)])
    add("together", hard, f"cuts risk by {usual:.0%}, and by {hard:.0%} on the market's worst days")
    if prep.benchmark is None:
        add("regimes", None, reason="needs a benchmark")
    else:
        lab = paths.regimes(pd.Series(prep.benchmark).bfill().to_numpy(), dates)
        reg = [(r["regime"], edge.sharpe(skill[lab[1:] == r["regime"]])) for r in V.regime_tables(daily, lab, dates)[0] if r["judged"]]
        low = min(reg, key=lambda r: r[1], default=None)
        add("regimes", low[1] if low else None, f"skill {low[1]:.2f} at its weakest, {low[0]}" if low else "", reason="no state lasts 60 days")

    stage("trust", 93)
    closed = sum(int((b.trades[:, engine.T_REASON] != engine.R_OPEN).sum()) for b in base)
    few = closed < FEW_TRADES
    traded = np.unique(np.concatenate([b.trades[:, engine.T_SYM].astype(int) for b in base]))
    look = [r for k, (_, _, s) in enumerate(members) for r in V.lookahead(s, prep, settings, sigs[k], base[k], seed, cuts=3)]
    bad = sum(not r["ok"] for r in look)
    add("lookahead", bad, f"members decided otherwise in {bad} of {len(look)} runs when later prices were hidden" if bad else f"members decide the same in {len(look)} runs with later prices hidden")
    wrong = [r for r in V.data_checks(p, traded) if not r["ok"]]
    add("data", len(wrong), f"{wrong[0]['check'].lower()} in {wrong[0]['names']} of {len(traded)} names" if wrong else f"no fault found in {len(traded)} names")
    add("sample", closed, f"{closed:,} closed trades")
    unsaid = [s.name for _, _, s in members if len(s.hypothesis.strip()) < 20]
    add("reason", 0 if unsaid else 1, f"no reason is written for {unsaid[0]}" if unsaid else "each member has a written reason")
    step = max(1, len(daily) // 400)
    lines = [edge.curve(daily), edge.curve(beta * market), edge.curve(skill)]
    return {"grade": verdict.judge(tests, few), "tiles": tests, "members": alone, "together": apart, "risk_cut": [usual, hard], "method": method, "limits": given, "sharpe": base_sr, "skill": skill_sr, "skill_year": gain, "max_drawdown": float((lines[0] / np.maximum.accumulate(lines[0]) - 1).min()), "return": float(lines[0][-1] - 1), "capital": cap,
            "line": [{"date": str(dates[i].date()), "set": float(lines[0][i]), "market": float(lines[1][i]), "skill": float(lines[2][i])} for i in range(0, len(daily) + 1, step)], "period": [str(dates[0].date()), str(dates[-1].date())]}
