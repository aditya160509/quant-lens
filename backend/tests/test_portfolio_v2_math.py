"""Portfolio engines against something independent: a closed form, a case worked by hand, a plain loop, or a trusted library."""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm

from app.services.portfolio_v2.core import (
    aims,
    compare,
    construction,
    evidence,
    figures,
    inside,
    ledger,
    methods,
    moves,
    orders,
    plan,
    risk,
    routes,
    stress,
)
from app.services.portfolio_v2.core.construction import Limits
from app.services.portfolio_v2.core.covariance import (
    black_litterman,
    covariance,
    expected,
    implied,
)
from app.services.portfolio_v2.core.simulate import Rules, calendar, simulate
from app.services.portfolio_v2.core.store import Trade


@pytest.fixture(scope="module")
def x():
    rng = np.random.default_rng(3)
    root = np.tril(rng.uniform(-0.2, 0.6, (8, 8)), -1) + np.diag(rng.uniform(0.6, 1.4, 8))
    return rng.standard_normal((900, 8)) @ root.T * 0.01 + rng.uniform(0, 0.0008, 8)


@pytest.fixture(scope="module")
def dates():
    return pd.bdate_range("2015-01-02", periods=900)


# --- weights ----------------------------------------------------------------


def test_minimum_variance_and_tangency_match_their_closed_forms():
    cov = np.array([[0.04, 0.006, 0.002], [0.006, 0.09, 0.01], [0.002, 0.01, 0.16]])
    mu = np.array([0.05, 0.08, 0.1])
    free = Limits.free(3)
    w = np.linalg.solve(cov, np.ones(3))
    np.testing.assert_allclose(construction.weights("min_variance", np.zeros((2, 3)), cov, mu, free), w / w.sum(), atol=1e-9)
    w = np.linalg.solve(cov, mu)
    np.testing.assert_allclose(construction.weights("max_sharpe", np.zeros((2, 3)), cov, mu, free), w / w.sum(), atol=1e-7)


@pytest.mark.parametrize("most", [1.0, 0.2])
@pytest.mark.parametrize("method", ["min_variance", "max_sharpe", "max_diversification", "mean_variance", "min_es", "risk_parity"])
def test_fast_weights_equal_the_general_solver(x, method, most):
    cov = covariance(x)
    mu = expected(x, cov)
    fast = Limits.free(8, most)
    everything = Limits(fast.least, fast.most, groups={"any": (np.arange(8) < 2, 0.0, 1.0)})  # a group limit that never binds goes to the general solver
    a, b = (construction.weights(method, x, cov, mu, limit) for limit in (fast, everything))
    assert not fast.broken(a)
    np.testing.assert_allclose(a, b, atol=2e-4)


@pytest.mark.parametrize("which", ["groups", "gross", "turnover", "all"])
def test_weights_under_every_limit_match_cvxpy(x, which):
    import cvxpy as cp

    cov, current, half = covariance(x), np.arange(1, 9) / 36, np.arange(8) < 4
    mu = expected(x, cov)
    limit = Limits(np.full(8, 0.0 if which in ("groups", "turnover") else -0.15), np.full(8, 0.5), 0.95, gross=1.3 if which in ("gross", "all") else None,
                   groups={"a": (half, 0.55, 0.6)} if which in ("groups", "all") else {}, current=current, turnover=0.35 if which in ("turnover", "all") else None)  # fmt: skip
    v, level = cp.Variable(8), cp.Variable()
    within = [cp.sum(v) == 0.95, v >= limit.least, v <= 0.5]
    within += [cp.norm1(v) <= 1.3] * (which in ("gross", "all")) + [cp.sum(v[:4]) >= 0.55, cp.sum(v[:4]) <= 0.6] * (which in ("groups", "all")) + [cp.norm1(v - current) <= 0.7] * (which in ("turnover", "all"))
    goals = {
        "min_variance": cp.quad_form(v, cp.psd_wrap(cov * 1e4)),
        "mean_variance": 2.5 * cp.quad_form(v, cp.psd_wrap(cov * 1e4)) - 1e4 * mu @ v,
        "min_es": 100 * (level + cp.sum(cp.pos(-x @ v - level)) / (0.05 * len(x))),
    }
    for m, goal in goals.items():
        w = construction.weights(m, x, cov, mu, limit)
        assert not limit.broken(w, 1e-5), m
        best = cp.Problem(cp.Minimize(goal), within).solve(solver="CLARABEL")
        v.value = w
        level.value = -np.quantile(x @ w, 0.05, method="inverted_cdf")
        assert float(goal.value) == pytest.approx(best, rel=1e-5, abs=1e-5), m


def test_methods_match_skfolio(x):
    from skfolio import RiskMeasure
    from skfolio.cluster import HierarchicalClustering, LinkageMethod
    from skfolio.distance import PearsonDistance
    from skfolio.optimization import (
        HierarchicalRiskParity,
        MaximumDiversification,
        MeanRisk,
        ObjectiveFunction,
        RiskBudgeting,
    )

    cov, free = covariance(x, "sample"), Limits.free(8)
    mu = x.mean(axis=0)

    def mine(method, **k):
        return construction.weights(method, x, cov, mu, free, **k)

    tight = {"solver_params": {"tol_gap_abs": 1e-12, "tol_gap_rel": 1e-12, "tol_feas": 1e-12}}
    np.testing.assert_allclose(mine("min_variance"), MeanRisk(**tight).fit(x).weights_, atol=1e-3)
    np.testing.assert_allclose(mine("max_sharpe"), MeanRisk(objective_function=ObjectiveFunction.MAXIMIZE_RATIO, **tight).fit(x).weights_, atol=1e-3)
    np.testing.assert_allclose(mine("max_diversification"), MaximumDiversification(**tight).fit(x).weights_, atol=1e-3)
    np.testing.assert_allclose(mine("risk_parity"), RiskBudgeting(risk_measure=RiskMeasure.VARIANCE).fit(x).weights_, atol=1e-3)
    es = MeanRisk(risk_measure=RiskMeasure.CVAR).fit(x).weights_
    assert risk.tail(x @ mine("min_es"), 0.95)[1] <= risk.tail(x @ es, 0.95)[1] + 1e-6
    for name, link in (("ward", LinkageMethod.WARD), ("single", LinkageMethod.SINGLE)):
        theirs = HierarchicalRiskParity(risk_measure=RiskMeasure.VARIANCE, distance_estimator=PearsonDistance(), hierarchical_clustering_estimator=HierarchicalClustering(linkage_method=link)).fit(x).weights_
        np.testing.assert_allclose(mine("hrp", linkage=name), theirs, atol=1e-6)


def test_equal_risk_and_own_risk_shares(x):
    cov = covariance(x)
    np.testing.assert_allclose(risk.shares(cov, construction.risk_parity(cov)), np.full(8, 1 / 8), atol=1e-8)
    budget = np.array([0.4, 0.2, 0.1, 0.1, 0.1, 0.05, 0.05, 0.0])
    np.testing.assert_allclose(risk.shares(cov, construction.risk_parity(cov, budget)), budget, atol=1e-8)


def test_long_only_answer_is_not_the_unconstrained_one_with_negatives_cut(x):
    """PF-180: what Studio's portfolio did. The cut weights have more variance than the true long-only best."""
    cov = covariance(x, "sample")
    raw = np.linalg.solve(cov, np.ones(8))
    assert (raw < 0).any()
    cut = np.clip(raw, 0, None) / np.clip(raw, 0, None).sum()
    best = construction.weights("min_variance", x, cov, x.mean(axis=0), Limits.free(8))
    assert best @ cov @ best < cut @ cov @ cut * 0.9999


def test_every_limit_holds_and_an_impossible_set_says_so(x):
    cov = covariance(x)
    mu = expected(x, cov)
    current = np.full(8, 1 / 8)
    limit = Limits(np.full(8, 0.02), np.full(8, 0.3), 0.95, groups={"a": (np.arange(8) < 4, 0.2, 0.45)}, current=current, turnover=0.3)
    for m in construction.METHODS:
        w = construction.weights(m, x, cov, mu, limit)
        assert not limit.broken(w, 1e-5), m
    short = Limits(np.full(8, -0.2), np.full(8, 0.5), 1.0, gross=1.4)
    w = construction.weights("min_variance", x, cov, mu, short)
    assert not short.broken(w, 1e-5)
    assert w.min() < 0
    with pytest.raises(construction.Infeasible):
        Limits(np.zeros(8), np.full(8, 0.1))
    with pytest.raises(construction.Infeasible):
        construction.weights("min_variance", x, cov, mu, Limits(np.zeros(8), np.full(8, 0.3), groups={"a": (np.arange(8) < 6, 0.0, 0.1)}))


def test_frontier_is_the_least_risk_for_its_return(x):
    import cvxpy as cp

    cov = covariance(x)
    mu = expected(x, cov)
    path = construction.frontier(cov, mu, Limits.free(8, 0.5), 9)
    for w in path[1:-1:2]:
        v = cp.Variable(8)
        best = cp.Problem(cp.Minimize(cp.quad_form(v, cp.psd_wrap(cov * 1e4))), [cp.sum(v) == 1, v >= 0, v <= 0.5, mu @ v * 1e4 >= mu @ w * 1e4]).solve(solver="CLARABEL")
        assert w @ cov @ w * 1e4 <= best * 1.002


def test_blend_moves_part_of_the_way_to_equal_weight(x):
    cov = covariance(x)
    a = construction.weights("min_variance", x, cov, x.mean(axis=0), Limits.free(8))
    b = construction.weights("min_variance", x, cov, x.mean(axis=0), Limits.free(8), blend=0.25)
    np.testing.assert_allclose(b, 0.75 * a + 0.25 / 8, atol=1e-12)


# --- estimates --------------------------------------------------------------


@pytest.mark.parametrize("goal", ["least", "ratio"])
@pytest.mark.parametrize("risk_", list(aims.RISKS))
def test_no_change_of_weights_beats_the_answer(x, goal, risk_):  # PF-222
    cov, bench, limits, rng = covariance(x), x[:, :3].mean(axis=1) * 1.3, Limits.free(8, 0.5), np.random.default_rng(1)
    mu = expected(x, cov)
    w, _ = aims.solve(aims.Aim(goal, risk_), x, cov, mu, limits, bench)
    score = lambda v: aims.measure(risk_, x, v, cov, 0.95, bench) / (1 if goal == "least" else max(v @ mu, 1e-12))
    assert not limits.broken(w)
    for size in (1, 0.3, 0.05, 0.01):
        for _ in range(150):
            v = (1 - size) * w + size * rng.dirichlet(np.ones(8))
            assert v.max() > 0.5 or score(v) >= score(w) * (1 - 1e-6)


@pytest.mark.parametrize("ours, theirs", [("es", "CVAR"), ("fall", "MAX_DRAWDOWN"), ("average_fall", "AVERAGE_DRAWDOWN"), ("ulcer", "ULCER_INDEX"), ("deep_falls", "CDAR"), ("worst_day", "WORST_REALIZATION")])
def test_least_risk_matches_skfolio(x, ours, theirs):  # PF-222
    from skfolio import RiskMeasure
    from skfolio.optimization import MeanRisk

    w = aims.solve(aims.Aim("least", ours), x, covariance(x), np.zeros(8), Limits.free(8))[0]
    v = MeanRisk(risk_measure=getattr(RiskMeasure, theirs)).fit(x).weights_
    a, b = (aims.measure(ours, x, q, np.eye(8)) for q in (w, v))
    assert a == pytest.approx(b, rel=1e-3) and a <= b * (1 + 1e-6)


def test_limits_on_the_result_hold_and_clashing_ones_are_named(x):  # PF-223, PF-225
    cov = covariance(x)
    mu, limits = expected(x, cov), Limits.free(8)
    least = aims.measure("volatility", x, construction.weights("min_variance", x, cov, mu, limits), cov)
    caps = {"volatility": least * 1.1, "fall": 0.075}
    w = aims.solve(aims.Aim("most", caps=caps), x, cov, mu, limits)[0]
    for k, v in caps.items():
        assert aims.measure(k, x, w, cov) <= v * (1 + 1e-5)
    on_line = construction.frontier(cov, mu, limits, 400)
    fits = [v @ mu for v in on_line if aims.measure("volatility", x, v, cov) <= least * 1.1]
    assert aims.solve(aims.Aim("most", caps={"volatility": least * 1.1}), x, cov, mu, limits)[0] @ mu == pytest.approx(max(fits), rel=2e-3)
    asked = aims.Aim("most", caps={"volatility": least * 0.8})
    with pytest.raises(construction.Infeasible, match="Volatility at most"):
        aims.solve(asked, x, cov, mu, limits)
    asked.bend = "all"
    w, gave = aims.solve(asked, x, cov, mu, limits)
    assert [g.limit for g in gave] == ["Volatility at most"] and gave[0].needs == pytest.approx(least, rel=2e-3)
    held = Limits(np.zeros(8), np.full(8, 0.2))
    tight = aims.measure("volatility", x, construction.weights("min_variance", x, cov, mu, held), cov)
    between = aims.Aim("least", caps={"volatility": (least + tight) / 2}, bend="holdings")
    w, gave = aims.solve(between, x, cov, mu, held)
    assert gave and all("most" in g.limit and "Volatility" not in g.limit for g in gave) and aims.measure("volatility", x, w, cov) <= (least + tight) / 2 * (1 + 1e-4)


@pytest.mark.parametrize("method", ["min_variance", "max_sharpe", "mean_variance"])
def test_a_short_list_is_the_best_one_there_is(x, method):  # PF-224
    from itertools import combinations

    cov = covariance(x)
    mu = expected(x, cov)
    score = construction._score_of(method, cov, mu, 5.0)

    def best(size, smallest=0.0, apart=()):
        out = np.inf
        for k in range(1, size + 1):
            for names in combinations(range(8), k):
                if any(sum(j in s for j in names) > 1 for s in apart):
                    continue
                on = np.isin(np.arange(8), names)
                try:
                    out = min(out, score(construction.weights(method, x, cov, mu, Limits(on * smallest, on * 0.6))))
                except construction.Infeasible:
                    continue
        return out

    for size, smallest, apart in ((3, 0.0, ()), (4, 0.15, ()), (8, 0.0, ((0, 1), (2, 3))), (3, 0.1, ((0, 1, 2),))):
        w = construction.weights(method, x, cov, mu, Limits(np.zeros(8), np.full(8, 0.6), count=size, smallest=smallest, apart=[np.isin(np.arange(8), s) for s in apart]))
        on = np.abs(w) > 1e-9
        assert on.sum() <= size and w.sum() == pytest.approx(1) and w[on].min() >= smallest - 1e-7 and all(on[list(s)].sum() <= 1 for s in apart)
        assert score(w) == pytest.approx(best(size, smallest, apart), rel=1e-6)


@pytest.mark.parametrize("method", [m for m in construction.METHODS if m != "equal"])
def test_every_method_keeps_the_practical_limits(x, method):  # PF-224
    cov = covariance(x)
    mu, now = expected(x, cov), np.full(8, 1 / 8)
    w = construction.weights(method, x, cov, mu, Limits(np.zeros(8), np.full(8, 0.7), count=4, smallest=0.08))
    assert (np.abs(w) > 1e-9).sum() <= 4 and w[w > 1e-9].min() >= 0.08 - 1e-7 and w.sum() == pytest.approx(1)
    w = construction.weights(method, x, cov, mu, Limits(np.zeros(8), np.full(8, 0.7), current=now, step=0.04))
    trade = np.abs(w - now)
    assert ((trade < 1e-7) | (trade > 0.04 - 1e-7)).all() and w.sum() == pytest.approx(1)


def test_nearly_as_good_mixes_are_different_and_no_worse(x):  # PF-237
    cov, limits = covariance(x), Limits.free(8)
    mu = expected(x, cov)
    w = construction.weights("max_sharpe", x, cov, mu, limits)
    low, high, mixes = aims.nearly(w, cov, limits, 0.03, mu)
    vol = lambda v: np.sqrt(v @ cov @ v)
    assert len(mixes) >= 4 and (low <= w + 1e-9).all() and (w <= high + 1e-9).all() and (high - low).max() > 0.05
    for v in mixes:
        assert vol(v) <= vol(w) * 1.03 * (1 + 1e-6) and v @ mu >= w @ mu * 0.97 - 1e-9 and np.abs(v - w).sum() / 2 > 0.02 and (v >= low - 1e-6).all() and (v <= high + 1e-6).all()
    two = np.array([[0.04, 0.0], [0.0, 0.04]]) / 252  # least risk is half and half; 3% worse is where w^2 + (1-w)^2 = 1.03^2 / 2
    low, high, _ = aims.nearly(np.array([0.5, 0.5]), two, Limits.free(2), 0.03, tries=0)
    np.testing.assert_allclose(high, 0.5 + np.sqrt((1.03**2 - 1) / 4), atol=1e-5)


def test_gerber_and_weighted_covariance_match_skfolio_and_pandas(x):
    from skfolio.moments import GerberCovariance

    np.testing.assert_allclose(covariance(x, "gerber"), GerberCovariance(nearest=False).fit(x).covariance_, rtol=2e-3)
    got = covariance(x, "ewma", 30)
    w = 0.5 ** (np.arange(899, -1, -1) / 30)
    np.testing.assert_allclose(got, np.cov(x, rowvar=False, aweights=w, bias=True), rtol=1e-9)


def test_shrunk_mean_is_jorions(x):
    cov = covariance(x)
    mean, inv, one = x.mean(axis=0), np.linalg.inv(cov), np.ones(8)
    base = one @ inv @ mean / (one @ inv @ one)
    gap = mean - base
    phi = 10 / (10 + 900 * gap @ inv @ gap)
    np.testing.assert_allclose(expected(x, cov), (1 - phi) * mean + phi * base, rtol=1e-9)


def test_views_mix_with_what_the_weights_imply(x):
    cov = covariance(x)
    w = np.full(8, 1 / 8)
    prior = implied(cov, w)
    np.testing.assert_allclose(construction.weights("max_sharpe", x, cov, prior, Limits.free(8)), w, atol=1e-6)
    pick = np.eye(8)[[0]]
    sure = black_litterman(cov, prior, pick, np.array([0.001]), np.array([1.0]))
    assert sure[0] == pytest.approx(0.001, rel=1e-6)
    np.testing.assert_allclose(black_litterman(cov, prior, pick, np.array([0.001]), np.array([0.0])), prior, rtol=1e-4)
    tau, omega = 0.05, pick @ (0.05 * cov) @ pick.T  # half sure: omega equals the prior's own spread
    textbook = np.linalg.solve(np.linalg.inv(tau * cov) + pick.T @ np.linalg.inv(omega) @ pick, np.linalg.solve(tau * cov, prior) + pick.T @ np.linalg.inv(omega) @ np.array([0.001]))
    np.testing.assert_allclose(black_litterman(cov, prior, pick, np.array([0.001]), np.array([0.5])), textbook, rtol=1e-6)


# --- simulation -------------------------------------------------------------


def test_simulation_equals_a_plain_loop(x, dates):
    w, cost = np.array([0.5, 0.3, 0.2]), 0.001
    got = simulate(x[:, :3], w, dates, Rules(every="month", cost=cost))
    fills = np.r_[False, calendar(dates, "month")[:-1]]
    h, seen = w / (1 + cost), []
    for t in range(900):
        h = h * (1 + x[t, :3])
        if fills[t]:
            after = h.sum()
            for _ in range(60):
                after = h.sum() - cost * np.abs(w * after - h).sum()
            h = w * after
        seen.append(h.sum())
    np.testing.assert_allclose(got.value[1:], seen, rtol=1e-12)
    np.testing.assert_allclose(got.value[1:] - got.value[:-1], got.profit.sum(axis=1) - got.cost, atol=1e-12)


def test_bands_trade_only_when_broken_and_to_the_edge_or_target():
    days = pd.bdate_range("2020-01-01", periods=4)
    r = np.array([[0.5, 0.0], [0.0, 0.0], [0.0, 0.0], [0.0, 0.0]])
    full = simulate(r, [0.5, 0.5], days, Rules(every="never", band=0.05, cost=0))
    assert full.fills.tolist() == [False, True, False, False]
    np.testing.assert_allclose(full.weights[:2], [[0.6, 0.4], [0.5, 0.5]])
    edge = simulate(r, [0.5, 0.5], days, Rules(every="never", band=0.05, to_edge=True, cost=0))
    np.testing.assert_allclose(edge.weights[1], [0.55, 0.45])
    calm = simulate(r, [0.5, 0.5], days, Rules(every="never", band=0.11, cost=0))
    assert not calm.fills.any()


def test_borrowing_shorts_fees_and_cash_are_charged():
    days = pd.bdate_range("2020-01-01", periods=252)
    flat = np.zeros((252, 1))
    borrowed = simulate(flat, [1.5], days, Rules(every="never", cost=0, borrow=0.02), cash=np.full(252, 0.03 / 252))
    assert borrowed.value[-1] == pytest.approx(1 - 0.5 * ((1 + 0.05 / 252) ** 252 - 1), rel=1e-9)
    short = simulate(flat, [-0.5], days, Rules(every="never", cost=0, short_fee=0.01))
    assert short.value[-1] == pytest.approx(1 - 0.5 * 0.01, rel=1e-9)
    fee = simulate(flat, [1.0], days, Rules(every="day", cost=0, fee=0.01))
    assert fee.value[-1] == pytest.approx((1 - 0.01 / 252) ** 252, rel=1e-6)


def test_tax_by_hand():
    """Half in A, half in B. A doubles in the first year; at the year's end the mix is put back, so a quarter of the start is sold at a gain of half its value."""
    days = pd.DatetimeIndex(["2020-06-01", "2020-06-02", "2020-12-30", "2020-12-31", "2021-01-04"])
    r = np.array([[1.0, 0.0], [0, 0], [0, 0], [0, 0], [0, 0]])
    got = simulate(r, [0.5, 0.5], days, Rules(every="day", cost=0, lag=1, tax_short=0.3, tax_long=0.1), start=1000)
    # worth 1500 after day one; 250 of A is sold on day two, half of it gain, held under a year
    assert got.tax[3] == pytest.approx(125 * 0.3)
    # the 37.5 comes from selling A, a quarter over its target; half of that is gain too, taxed at the next year's end
    assert got.tax.sum() == pytest.approx(37.5 + 18.75 * 0.5 * 0.3)
    late = simulate(r, [0.5, 0.5], pd.DatetimeIndex(["2020-06-01", "2021-06-02", "2021-06-03", "2021-12-31", "2022-01-04"]), Rules(every="day", cost=0, tax_short=0.3, tax_long=0.1), start=1000)
    # held over a year this time (the lag moves the sale to June 2021)
    assert late.tax[3] == pytest.approx(125 * 0.1)


def test_money_in_buys_what_is_short_and_returns_ignore_it():
    days = pd.bdate_range("2020-01-01", periods=2)
    got = simulate(np.array([[0.2, 0.0], [0.0, 0.0]]), [0.5, 0.5], days, Rules(every="never", cost=0), flows=np.array([10.0, 0.0]), start=100)
    np.testing.assert_allclose(got.weights[0], [0.5, 0.5])  # 60 and 50, the ten go to the second
    assert got.returns[0] == pytest.approx(0.1)
    out = simulate(np.zeros((2, 2)), [0.5, 0.5], days, Rules(every="never", cost=0), flows=np.array([-10.0, 0.0]), start=100)
    assert out.value[-1] == pytest.approx(90)


def test_weights_use_only_the_days_before_them(x, dates):
    """Cut the data after any day: the weights chosen up to it, and the value up to it, do not move."""
    recipe = compare.Recipe(window=252)
    methods = list(construction.METHODS)
    whole = compare.walk(x, dates, methods, Limits.free(8), recipe, "month")
    changed = x.copy()
    changed[600:] = np.random.default_rng(1).normal(0, 0.05, changed[600:].shape)
    other = compare.walk(changed, dates, methods, Limits.free(8), recipe, "month")
    for m in methods:
        known = [i for i, t in enumerate(whole[m].days) if t < 600]
        assert len(known) > 10
        np.testing.assert_allclose(whole[m].targets[known], other[m].targets[known], atol=1e-12)
        a, b = (compare.run(data, dates, w[m], Rules(every="month")).value for data, w in ((x, whole), (changed, other)))
        np.testing.assert_allclose(a[:601], b[:601], rtol=1e-12)
        assert np.abs(a[601:] - b[601:]).max() > 1e-3


# --- better, or luck --------------------------------------------------------


def test_luck_test_matches_arch(x):
    from arch.bootstrap import SPA

    excess = x[:, 1:] - x[:, :1]
    mine, _ = evidence.best_by_luck(excess, 4000, 10)
    theirs = SPA(-x[:, 0], -x[:, 1:], block_size=10, reps=4000, bootstrap="stationary", studentize=True, seed=1)
    theirs.compute()
    assert mine == pytest.approx(float(theirs.pvalues["consistent"]), abs=0.05)


def test_luck_test_is_wrong_about_as_often_as_it_says():
    """300 made-up markets in which nine methods are no better than the benchmark: at the 10% level the best one may be called better in about 10%."""
    rng = np.random.default_rng(5)
    called = [evidence.best_by_luck(rng.normal(0, 0.01, (1000, 9)), 300, 5, seed=i)[0] < 0.1 for i in range(300)]
    assert np.mean(called) < 0.14
    edge = [evidence.best_by_luck(rng.normal(0, 0.01, (1000, 9)) + np.r_[0.0012, np.zeros(8)], 300, 5, seed=i)[0] < 0.1 for i in range(60)]
    assert np.mean(edge) > 0.7


def test_best_mix_finds_what_a_full_search_finds_and_scores_the_rest_apart(x):
    from itertools import combinations

    got = compare.best_mix(x, 3, 0.6, keep=5)
    first, rest = x[:540], x[540:]
    ranked = sorted(combinations(range(8), 3), key=lambda c: -np.mean(first[:, c].mean(1)) / np.std(first[:, c].mean(1), ddof=1))
    assert [tuple(p) for p in got.picks] == ranked[:5]
    assert got.tried == 56
    after = rest[:, ranked[0]].mean(1)
    assert got.after[0] == pytest.approx(after.mean() / after.std(ddof=1) * np.sqrt(252), rel=1e-9)
    limited = compare.best_mix(x, 3, 0.6, most_corr=0.3, keep=5)
    corr = np.corrcoef(first, rowvar=False)
    assert all(corr[a, b] <= 0.3 for p in limited.picks for a, b in combinations(p, 2))


# --- risk -------------------------------------------------------------------


def test_loss_limits_and_their_scores():
    rng = np.random.default_rng(11)
    r = rng.normal(0, 0.01, 6500)
    z = 1.6448536
    level, short = risk.loss_now(r, "normal", 0.95, 5000)
    assert level == pytest.approx(z * 0.01, rel=0.03)
    assert short == pytest.approx(0.01 * 2.0627, rel=0.03)
    assert risk.tail(r, 0.95)[0] == pytest.approx(z * 0.01, rel=0.04)
    got = risk.loss_record(r, "normal", 0.95, 500)
    assert got.breaks == pytest.approx(300, abs=45)
    # Kupiec's ratio worked out by hand for 20 breaks in 250 days at 99%
    lr = -2 * (np.log(0.01) * 20 + np.log(0.99) * 230 - np.log(20 / 250) * 20 - np.log(230 / 250) * 230)
    assert lr == pytest.approx(-2 * (risk._loglik(0.01, 20, 250) - risk._loglik(0.08, 20, 250)))


def test_verdict_on_a_loss_limit_is_wrong_about_as_often_as_it_should_be():
    """120 made-up series with known, steady risk: three tests at 5% each may call a right limit wrong in roughly one of seven; a limit on jumpy data must be caught."""
    rng = np.random.default_rng(2)
    calm = [risk.loss_record(rng.normal(0, 0.01, 2500), "past", 0.95, 500).verdict != "Holds" for _ in range(120)]
    assert np.mean(calm) < 0.22
    wild = []
    for _ in range(40):
        vol = np.repeat(rng.choice([0.004, 0.02], 50), 50)
        wild.append(risk.loss_record(rng.normal(0, 1, 2500) * vol, "normal", 0.95, 500).verdict != "Holds")
    assert np.mean(wild) > 0.8


def test_garch_matches_arch(x):
    from arch import arch_model

    rng = np.random.default_rng(4)
    r, v = np.empty(3000), 1e-4
    for t in range(3000):
        r[t] = rng.standard_normal() * np.sqrt(v)
        v = 4e-6 + 0.08 * r[t] ** 2 + 0.88 * v
    fit = arch_model(r[-1512:] * 100, mean="Zero", vol="GARCH", p=1, q=1).fit(disp="off")
    theirs = np.sqrt(fit.forecast(horizon=21).variance.iloc[-1].mean()) / 100 * np.sqrt(252)
    assert risk.forecast(r, "garch", 21) == pytest.approx(theirs, rel=0.03)


def test_risk_shares_drivers_and_bets(x):
    cov = covariance(x, "sample")
    w = np.array([0.5, 0.3, 0.4, -0.2, 0, 0, 0, 0])
    assert risk.shares(cov, w).sum() == pytest.approx(1)
    step = 1e-6
    moved = [(np.sqrt((w + step * e) @ cov @ (w + step * e)) - np.sqrt(w @ cov @ w)) / step * w[i] for i, e in enumerate(np.eye(8))]
    np.testing.assert_allclose(risk.shares(cov, w), np.array(moved) / np.sqrt(w @ cov @ w), atol=1e-4)
    assert risk.bets(np.eye(4), np.full(4, 0.25)) == {"money": 4.0, "risk": 4.0, "independent": pytest.approx(4.0)}
    y = 0.8 * x[:, 0] - 0.3 * x[:, 1] + np.random.default_rng(1).normal(0, 0.002, 900)
    rows, explained, rest = risk.drivers(y, {"a": x[:, 0], "b": x[:, 1]})
    fit = sm.OLS(y, sm.add_constant(x[:, :2])).fit()
    np.testing.assert_allclose([rest["left"], rows[0]["beta"], rows[1]["beta"]], fit.params, atol=1e-12)
    np.testing.assert_allclose([rest["error"], *((q["high"] - q["low"]) / 3.92 for q in rows)], fit.bse, rtol=1e-9)
    assert explained == pytest.approx(fit.rsquared) == pytest.approx(sum(q["share"] for q in rows))
    assert rest["left"] + sum(q["made"] for q in rows) == pytest.approx(y.mean())


# --- stress -----------------------------------------------------------------


def test_shocks(x):
    cov = covariance(x, "sample")
    beta = np.cov(x[:, 3], x[:, 0])[0, 1] / x[:, 0].var(ddof=1)
    assert stress.shock(cov, {0: -0.2})[3] == pytest.approx(-0.2 * beta, rel=1e-6)
    assert stress.shock(cov, {0: -0.2}, follow=False)[3] == 0
    w = np.full(8, 1 / 8)
    moves, sigmas = stress.likeliest(cov, w, 0.1, 21)
    assert moves @ w == pytest.approx(-0.1)
    assert sigmas == pytest.approx(np.sqrt(moves @ np.linalg.solve(cov * 21, moves)))
    for level in (0.9, 0.0):
        c = risk.correlation(stress.jump(cov, level))
        assert (c.sum() - 8) / 56 == pytest.approx(level, abs=1e-9)
        assert np.linalg.eigvalsh(c).min() > -1e-12


def test_a_crisis_is_buy_and_hold_and_says_what_is_estimated(x, dates):
    gap = np.zeros_like(x, bool)
    gap[:, 1] = True
    got = stress.crisis(x, gap, dates, np.array([0.5, 0.25, *[0.0] * 6]), np.zeros(900), str(dates[99].date()), str(dates[119].date()))
    grown = np.prod(1 + x[100:120], axis=0) - 1
    assert got["end"] == pytest.approx(0.5 * grown[0] + 0.25 * grown[1])
    assert got["estimated"] == pytest.approx(1 / 3)
    assert stress.crisis(x, gap, dates, np.full(8, 1 / 8), np.zeros(900), "2008-01-01", "2008-06-01") is None


# --- trades -----------------------------------------------------------------


def _prices(rows):
    return pd.DataFrame(rows, index=pd.bdate_range("2020-01-01", periods=len(next(iter(rows.values()))))).astype(float)


def test_trades_by_hand():
    """Ten at 100, up to 110, five sold at 110 with a fee of 2, up to 121. Money in 1000, out 548, 605 left."""
    p = _prices({"A": [100, 100, 110, 121]})
    got = ledger.replay([Trade(date=date(2020, 1, 2), kind="buy", ref="A", shares=10, price=100), Trade(date=date(2020, 1, 3), kind="sell", ref="A", shares=5, price=110, fee=2)], p)
    assert got.value[-1] == pytest.approx(605)
    np.testing.assert_allclose(got.flows, [0, 1000, -548, 0])
    assert got.profit.sum() - got.fees.sum() == pytest.approx(605 - 1000 + 548)
    np.testing.assert_allclose(got.returns, [0, 0, 0.098, 0.1])
    assert (got.closed_lots[0].price - got.closed_lots[0].cost) * 5 == pytest.approx(48)
    assert got.open_lots[0].shares == 5


def test_dividends_come_from_adjusted_prices():
    """Paid 105 when the adjusted price is 100: five were paid out since, and the total return is the adjusted one."""
    p = _prices({"A": [100.0, 102, 104, 106]})
    got = ledger.replay([Trade(date=date(2020, 1, 1), kind="buy", ref="A", shares=1, price=105)], p)
    assert got.value[-1] == pytest.approx(106)
    assert np.prod(1 + got.returns) == pytest.approx(1.06)
    assert 5 < got.dividends.sum() < 5.3  # 6% on 105 is 6.3, of which 1 is price
    assert got.value[-1] - got.flows.sum() == pytest.approx(got.profit.sum())


def test_recorded_cash_dividends_and_deposits():
    p = _prices({"A": [100, 100, 100, 100]})
    trades = [Trade(date=date(2020, 1, 1), kind="deposit", amount=1500), Trade(date=date(2020, 1, 1), kind="buy", ref="A", shares=10, price=100), Trade(date=date(2020, 1, 3), kind="dividend", ref="A", amount=20), Trade(date=date(2020, 1, 6), kind="withdraw", amount=100)]
    got = ledger.replay(trades, p)
    np.testing.assert_allclose(got.value, [1500, 1500, 1520, 1420])
    np.testing.assert_allclose(got.flows, [1500, 0, 0, -100])
    assert got.dividends.sum() == 20


def test_money_weighted_return_and_the_same_money_elsewhere():
    days = np.array([0, 365, 730])
    # 100 now and 100 in a year at 10% are 231 in two years
    assert ledger.money_weighted(np.array([100.0, 100.0, 0.0]), 231.0, days) == pytest.approx(0.1, abs=2e-4)
    np.testing.assert_allclose(ledger.same_flows(np.array([100.0, 100.0, 0.0]), np.array([0.0, 0.1, 0.1])), [100, 210, 231])


# --- plan and orders --------------------------------------------------------


def test_plan_equals_the_annuity_formula_without_risk():
    flat = np.full(50, 0.005)
    p = plan.Plan(start=100_000, years=20, take_out=0, inflation=0)
    most = plan.most_out(p, flat, flat, [0.05])[0]
    due = 100_000 / ((1 - 1.005**-240) / 0.005 * 1.005)
    assert most == pytest.approx(due, rel=1e-4)
    assert plan.run(plan.replace(p, take_out=due * 1.01), flat, flat, 50).fails == 1
    grow = plan.Plan(start=0, years=10, pay_years=10, inflation=0)
    want = 50_000 / ((1.005**120 - 1) / 0.005 * 1.005)
    assert plan.pay_for(grow, flat, flat, 50_000, [0.8])[0] == pytest.approx(want, rel=1e-4)
    rough = np.random.default_rng(1).normal(0.004, 0.04, 600)
    safe = np.full(600, 0.005)
    for risk_, most in zip((0.05, 0.3), plan.most_out(p, rough, safe, [0.05, 0.3])):  # the month by month run agrees
        assert plan.run(plan.replace(p, take_out=most), rough, safe).fails == pytest.approx(risk_, abs=0.002)
    assert np.expm1(np.log1p(plan.adjust(np.random.default_rng(0).normal(0, 0.05, 600), 0.06, 0.1)).mean() * 12) == pytest.approx(0.06, abs=1e-6)


def test_guardrails_run_out_less_often():
    m = np.random.default_rng(0).normal(0.004, 0.045, 600)
    p = plan.Plan(start=100_000, years=30, take_out=500, inflation=0)
    assert plan.run(plan.replace(p, guard=0.2), m, m).fails < plan.run(p, m, m).fails * 0.6


def test_orders_reach_the_target_in_whole_shares_without_overspending():
    price = np.array([103.0, 47.0, 311.0])
    got = orders.plan(np.array([50.0, 10, 5]), price, 1000, np.array([0.5, 0.3, 0.2]), cost=0.001)
    assert np.allclose(got.shares, np.round(got.shares))
    assert 0 <= got.cash < 311
    assert np.abs(got.after - [0.5, 0.3, 0.2]).max() < 0.025
    only = orders.plan(np.array([50.0, 10, 5]), price, 0, np.array([0.5, 0.3, 0.2]), money=2000, how="cash")
    assert (only.shares >= 0).all()
    assert only.shares[1] > 0
    assert only.shares[0] == 0
    calm = orders.plan(np.array([50.0, 50]), np.array([10.0, 10]), 0, np.array([0.52, 0.48]), how="band", band=0.05)
    assert not calm.shares.any()
    edge = orders.plan(np.array([70.0, 30]), np.array([10.0, 10]), 0, np.array([0.5, 0.5]), how="edge", band=0.05, whole=False, cost=0)
    np.testing.assert_allclose(edge.after, [0.55, 0.45])
    out = orders.plan(np.array([50.0, 50]), np.array([10.0, 10]), 0, np.array([0.6, 0.4]), money=-100, how="cash", whole=False, cost=0)
    np.testing.assert_allclose(out.shares, [0, -10])


def test_orders_never_overspend_or_oversell():
    """800 made-up portfolios: cash never below zero, no more sold than held, and each weight within one share of its target."""
    rng = np.random.default_rng(0)
    for _ in range(800):
        n = rng.integers(2, 8)
        price, shares, cash = np.round(rng.uniform(5, 900, n), 2), rng.integers(0, 40, n).astype(float), rng.uniform(0, 3000)
        target, money = rng.dirichlet(np.ones(n)) * rng.choice([1, 0.95]), rng.choice([0, 2000, -500])
        total = (shares * price).sum() + cash + money
        if total < 1000:
            continue
        got = orders.plan(shares, price, cash, target, money=money, how=str(rng.choice(list(orders.HOW))))
        assert got.cash > -1e-6
        assert (shares + got.shares > -1e-9).all()
        exact = orders.plan(shares, price, cash, target, money=money)
        assert np.abs(exact.after - target).max() < price.max() / total * 1.01


def test_lots_and_tax_by_hand():
    today = date(2024, 6, 1)
    lots = [orders.Sale("A", "", 10, 100, 40, date(2020, 1, 1)), orders.Sale("A", "", 10, 100, 95, date(2024, 3, 1)), orders.Sale("A", "", 10, 100, 120, date(2024, 5, 20))]
    first = orders.sell_lots(lots, {"A": 10}, today, "fifo", 0.3, 0.15)
    assert (first.long, first.due) == (600, 90)
    high = orders.sell_lots(lots, {"A": 15}, today, "highest", 0.3, 0.15)
    assert high.short == -200 + 25
    assert high.due == 0
    least = orders.sell_lots(lots, {"A": 30}, today, "least_tax", 0.3, 0.15)
    assert least.due == pytest.approx((600 - 150) * 0.15)
    found = orders.losses(lots, {"A": [date(2024, 5, 20), date(2024, 3, 1)]}, set(), today)
    assert len(found) == 1
    assert found[0]["recent"] is None
    assert orders.losses(lots, {"A": [date(2024, 5, 25)]}, {"A"}, today)[0]["planned"]


def test_the_best_size_is_the_edge_over_the_variance():
    rng = np.random.default_rng(4)
    r = rng.normal(0, 1, 5000)
    r = (r - r.mean()) / r.std() * 0.01 + 0.0002
    got = compare.bet_size(r, np.zeros(5000), 0.0, draws=60)
    assert got["best"] == pytest.approx(0.0002 / (0.01**2 + 0.0002**2), abs=0.06)
    assert got["best_low"] < got["best"] < got["best_high"]


def test_a_future_paid_for_its_risk_has_the_sharpe_ratio_asked_for():
    r, cash = np.random.default_rng(5).normal(0.002, 0.012, 2000), np.full(2000, 0.0001)
    new = plan.steady(r, cash, 0.4)
    assert (new.mean() - 0.0001) / new.std() * np.sqrt(252) == pytest.approx(0.4)
    assert np.allclose(np.diff(new), np.diff(r))


def test_a_hedge_is_judged_beside_plain_cash():
    rng = np.random.default_rng(6)
    r, zero = rng.normal(0.0004, 0.01, 4000), np.zeros(4000)
    got = {x["fund"]: x for x in stress.hedge(r, {"cash": zero, "against": -r, "same": r.copy()}, zero, 0.3)}
    assert got["cash"]["size"] == pytest.approx(0.3) and got["cash"]["cut_after"] == pytest.approx(0.3, abs=1e-9)  # 30% less of it is 30% less loss
    assert got["against"]["cut_after"] == pytest.approx(0.6, abs=1e-9)  # and 30% of its mirror takes away 60%
    assert got["same"]["size"] == pytest.approx(-0.3)  # only selling it short helps


def _member(held: np.ndarray, symbols: list[str], days: pd.DatetimeIndex, name: str = "A", **k) -> inside.Inside:
    flow = np.diff(held, axis=0, prepend=np.zeros((1, held.shape[1])))
    return inside.Inside(f"s:{name}", name, days, symbols, held, flow, **({"trades": 1, "size": 0.1, "volume": 1e6} | k))


def test_opposite_trades_cancel_and_the_same_ones_do_not():
    days = pd.bdate_range("2024-01-01", periods=4)
    buys, sells = np.array([[0.0], [1], [1], [1]]), np.array([[1.0], [0], [0], [0]])
    a, b = _member(buys, ["KO"], days), _member(sells, ["KO"], days, "B")
    flows = np.stack([a.flow, b.flow])
    assert inside.cancels(flows) == (3.0, 1.0)  # buys 1, buys 1 and sells 1; the last two meet on day 2
    assert inside.pair(a.flow, b.flow) == pytest.approx(2 / 3)
    assert inside.pair(a.flow, a.flow) == 0
    assert inside.alike(buys, buys) == 1 and inside.alike(buys, sells) == 0  # never held on the same day


def test_a_limit_on_names_acts_on_the_next_day_and_only_where_it_is_broken():
    held = np.array([[0.05, 0.1], [0.2, 0.1], [0.05, -0.1], [0.05, 0.1]])
    assert inside.held_back(held, one=0.1).tolist() == [1, 1, 0.5, 1]
    assert inside.held_back(held, gross=0.15).tolist() == pytest.approx([1, 1, 0.5, 1])
    assert inside.held_back(held).tolist() == [1, 1, 1, 1]


def test_orders_of_two_strategies_become_one():
    rows, saved = inside.netted([{"symbol": "KO", "through": "A", "shares": 100, "price": 50.0}, {"symbol": "KO", "through": "B", "shares": -60, "price": 50.0}, {"symbol": "PEP", "through": "B", "shares": 0.3, "price": 100.0}])
    assert [(r["symbol"], r["side"], r["shares"]) for r in rows] == [("KO", "Buy", 40)]
    assert saved == pytest.approx(6000 / 8030)


def test_methods_are_compared_at_the_same_risk():
    """The gap is above zero exactly when the Sharpe ratio is the higher one, and calmer methods with the same Sharpe ratio are not called better than chance allows."""
    rng, cash = np.random.default_rng(12), np.full(1500, 0.0001)
    sharpe = lambda x: (x - cash).mean() / x.std()
    called = 0
    for i in range(200):
        z = rng.standard_normal((1500, 9)) + 0.03
        r = cash[:, None] + z * np.r_[0.01, np.linspace(0.003, 0.02, 8)]
        gaps = np.column_stack([evidence.at_same_risk(r[:, j], r[:, 0], cash) for j in range(1, 9)])
        assert all((gaps[:, j].mean() > 0) == (sharpe(r[:, j + 1]) > sharpe(r[:, 0])) for j in range(8))
        called += evidence.best_by_luck(gaps, 200, 5, seed=i)[0] < 0.1
    assert called / 200 < 0.16  # one in ten is what was asked for


def test_a_loan_by_hand_and_the_day_the_lender_calls():  # PF-244
    value, share, called = moves.loan(np.array([0.1, -0.2, -0.2, 0.1]), np.zeros(4), 2.0, 0.0, 0.3, 2.0)
    # 2.0 of assets, 1.0 owed: 2.2 leaves 1.2; 1.76 leaves 0.76 (43%); 1.408 leaves 0.408 (29%), called and sold to 0.816; 0.8976 leaves 0.4896
    np.testing.assert_allclose(value, [1, 1.2, 0.76, 0.408, 0.4896])
    assert called.tolist() == [False, False, True, False] and share[2] == pytest.approx(0.5) and share[0] == pytest.approx(1 / 2.2)
    value, _, called = moves.loan(np.array([-0.6, 0.5]), np.zeros(2), 2.0, 0.0, 0.3, 2.0)
    assert value.tolist() == [1, 0, 0] and called[0]
    yearly = moves.loan(np.zeros(252), np.full(252, 0.0001), 2.0, 0.0252, 0.3, 2.0)[0][-1]
    assert yearly == pytest.approx(2 - 1.0002**252)
    np.testing.assert_allclose(moves.kept(np.array([0.01, -0.02]), np.array([0.0001, 0.0001]), 2, 0.0252), [0.02 - 0.0002, -0.04 - 0.0002])
    calls = [moves.loan_chance(np.array([0.01, -0.01] * 200) * 1.5, np.zeros(400), 3, k, 0.01, 0.25)[0] for k in (1.2, 2, 3)]
    assert calls[0] <= calls[1] <= calls[2] and calls[2] > 0.5


def test_cutting_equals_a_plain_loop_and_finds_nothing_in_shuffled_days(x):  # PF-260
    r, idle = x.mean(axis=1), np.full(900, 0.0001)
    falls, sizes, lag, cost = [0.02, 0.05], [0.5, 0.0], 1, 0.001
    got, held = moves.cut(r, idle, np.array(falls), np.array(sizes), 0.5, 0, lag, cost)
    v = top = plain = high = low = 1.0
    level, size, orders = None, 1.0, {}
    for t in range(900):
        new = orders.get(t, 1.0)
        day = new * r[t] + (1 - new) * idle[t] - abs(new - size) * cost
        size = new
        assert got[t] == pytest.approx(day) and held[t] == size
        v, plain = v * (1 + day), plain * (1 + r[t])
        top, high = max(top, v), max(high, plain)
        deepest = max((k for k, f in enumerate(falls) if 1 - v / top >= f), default=None)
        if deepest is not None and (level is None or deepest > level):
            level, low = deepest, plain
        elif level is not None:
            low = min(low, plain)
            if plain >= low + 0.5 * (high - low):
                level, top = None, v
        orders[t + lag + 1] = 1.0 if level is None else sizes[level]
    assert 0 < (held < 1).mean() < 1
    rng, gaps = np.random.default_rng(5), []
    for _ in range(60):  # days with no memory: cutting only takes away, or the rule would be seeing what comes next
        z = rng.standard_normal(2500) * 0.01 + 0.0004
        y, _ = moves.cut(z, np.zeros(2500), np.array([0.05, 0.075]), np.array([0.5, 0.0]), 0.5, 0, 1, 0.0)
        gaps.append(evidence.at_same_risk(y, z, np.zeros(2500)).mean() * 252)
    assert np.mean(gaps) < 0.005


def test_figures_of_many_mixes_are_those_of_each(x):
    cash = np.full(900, 0.00005)
    many = compare.summaries(x, cash)
    for j in range(8):
        one = compare.summary(x[:, j], cash)
        for k, v in many.items():
            assert v[j] == pytest.approx(one[k], rel=1e-9)


def test_futures_average_the_scenario_and_falls_are_found_by_hand():  # PF-266, PF-268
    v = stress.futures(-0.3, 0.01, 60, 2.0, 0.5, 40, paths=20_000)
    assert v[:, 60].mean() == pytest.approx(0.7, abs=0.004) and v[:, -1].mean() == pytest.approx(0.85, abs=0.006)
    assert np.std(v[:, 60]) == pytest.approx(0.7 * 0.02 * np.sqrt(60), rel=0.08) and (v > 0).all()
    days = pd.bdate_range("2024-01-01", periods=8)
    r = np.array([0.1, -0.1, -0.1, 0.05, 0.3, -0.05, 0.1, -0.2])
    got = stress.falls_of(r, days, 0.1)
    assert [(a, b) for a, b, _ in got] == [(str(days[0].date()), str(days[2].date())), (str(days[6].date()), str(days[7].date()))]
    assert [d for *_, d in got] == pytest.approx([-0.19, -0.2])
    assert len(stress.falls_of(r, days, 0.04)) == 3


def test_routes_to_a_target_by_hand():  # PF-270
    day, refs, cov = date(2025, 1, 10), ["A", "B"], np.eye(2) * 1e-4
    lots = [orders.Sale("A", "", 80, 100.0, 50.0, date(2020, 1, 1)), orders.Sale("B", "", 20, 100.0, 100.0, date(2020, 1, 1))]  # 8,000 and 2,000
    go = lambda name="x", **k: routes.follow(name, lots, np.array([8000.0, 2000.0]), 0.0, np.array([0.5, 0.5]), refs, cov, day, cost=0.0, rate_short=0.4, rate_long=0.2, **{"months": 24, **k})
    now = go()
    assert now.months == 0 and now.taxes[0] == pytest.approx(300) and 1500 < now.gains < 1600 and lots[0].shares == 80  # a little more is sold to pay the tax
    slow = go(over=20)
    assert 12 < slow.months <= 20 and slow.off[0] == pytest.approx(0.3 * 19 / 20) and slow.tax == pytest.approx(300, rel=0.08)
    new = go(sell=False, money=1000.0, months=12)
    assert new.tax == 0 and new.off[6] == pytest.approx(0, abs=1e-9) and new.off[3] == pytest.approx(8000 / 13000 - 0.5) and new.months == 6
    small = go(gains=600.0, months=30)
    assert small.off[0] == pytest.approx((8000 - 1200) / 10000 - 0.5) and max(small.taxes) == pytest.approx(120, rel=0.02) and small.off[11] == pytest.approx(small.off[0], abs=2e-3) and small.off[13] < small.off[11] - 0.05
    assert sum(small.off) > sum(now.off) and [x.shares for x in lots] == [80, 20]


def test_ways_to_spend_by_hand():  # PF-287, PF-288
    flat = np.zeros(120)
    paid, end = plan.spend("fixed", flat, 1200, 10, 10, 0, 0, paths=5)
    assert (paid == 10).all() and end == pytest.approx(np.zeros(5))
    paid, _ = plan.spend("fixed", flat, 600, 10, 10, 0, 0, paths=2)
    assert paid[0].sum() == 600 and (paid[0, 60:] == 0).all()
    paid, end = plan.spend("share", flat, 1200, 10, 3, 0, 0, paths=1)  # a tenth a year of what is left
    assert paid[0, ::12].tolist() == pytest.approx([10, 9, 8.1]) and end[0] == pytest.approx(1200 * 0.9**3)
    paid, _ = plan.spend("bounds", flat, 1200, 10, 3, 0, 0, paths=1, floor=0.05)
    assert paid[0, ::12].tolist() == pytest.approx([10, 9.5, 9.025])
    _, end = plan.spend("ends", np.random.default_rng(1).normal(0.004, 0.03, 300), 1e6, 3000, 20, 0, 0, paths=500)
    assert np.median(end) < 0.12e6
    r = np.random.default_rng(2).normal(0.005, 0.03, 150)
    real, last = plan.spend("fixed", r, 1e5, 300, 10, 0, 0, past=True)
    v = 1e5
    for m in range(120):
        v = (v - 300) * (1 + r[7 + m])
    assert len(real) == 31 and last[7] == pytest.approx(v)
    a, b = (plan.spend(k, r, 1e5, 800, 20, 0.02, 0, paths=2000)[0] for k in ("fixed", "rails"))
    assert (a[:, -1] == 0).mean() > (b[:, -1] == 0).mean() and (a[:, :12] == b[:, :12]).all()


def test_own_measures_and_the_search_for_the_best_mix():  # PF-201
    r = np.random.default_rng(4)
    x = r.normal(0.0004, [0.006, 0.01, 0.014, 0.02], (900, 4))
    market, cash = x.mean(axis=1), np.full(900, 0.0001)
    lines = figures.Lines(x, cash, x[:, 0], market)
    of = lambda text, **k: figures.evaluate(figures.read(text, tuple(k)), lines, k)
    v = np.vstack([np.ones(4), np.cumprod(1 + x, axis=0)])
    deep = (1 - v / np.maximum.accumulate(v, axis=0)).max(axis=0)
    assert of("fall") == pytest.approx(deep) and of("yearly / fall") == pytest.approx((v[-1] ** (252 / 900) - 1) / deep)
    assert of("sharpe") == pytest.approx((x - 1e-4).mean(axis=0) / x.std(axis=0, ddof=1) * np.sqrt(252))
    assert of("short") == pytest.approx([-np.sort(x[:, j])[:45].mean() for j in range(4)]) and of("beta") == pytest.approx([np.polyfit(market, x[:, j], 1)[0] for j in range(4)])
    assert of("tracking")[0] == 0 and of("lead")[0] == pytest.approx(0) and of("weight * 2", weight=np.arange(4.0)) == pytest.approx([0, 2, 4, 6])
    assert of("when(fall < 0.2, 1, -1)").tolist() == np.where(deep < 0.2, 1, -1).tolist() and np.isnan(of("yearly / 0")).all()
    with pytest.raises(ValueError, match="Did you mean yearly"):
        figures.read("yearl / fall")
    with pytest.raises(ValueError):
        figures.read("__import__('os')")
    L = Limits.free(4, 0.6)
    exact = construction.quad(np.cov(x.T), np.zeros(4), L)
    got = figures.search("volatility", False, x, [np.full(4, 0.25)], L)
    sd = lambda w: (x @ w).std(ddof=1)
    assert sd(got) == pytest.approx(sd(exact), rel=2e-3) and got.sum() == pytest.approx(1)
    calmar = lambda w: float(figures.evaluate(figures.read("yearly / fall"), figures.Lines(x @ w[:, None]))[0])
    best = figures.search("yearly / fall", True, x, [np.full(4, 0.25), exact], L)
    tries = r.dirichlet(np.ones(4), 4000)
    tries = tries[tries.max(axis=1) <= 0.6]
    assert calmar(best) >= max(calmar(w) for w in tries) * 0.97 and best.max() <= 0.6 + 1e-9


def test_a_record_with_something_taken_off_and_the_turns_of_a_market():  # PF-205, PF-281
    from app.services.portfolio_v2.pages.history import phases
    from app.services.portfolio_v2.pages.track import Track, deflated

    days = pd.bdate_range("2020-01-01", periods=4)
    r, d = np.array([0.0, 0.1, 0.0, 0.05]), np.full(4, 0.02)
    value = 100 * np.cumprod(1 + r)
    t = Track(days, value, r, np.array([100.0, 0, 0, 0]), value / (1 + r), (value - value / (1 + r))[:, None], value[:, None], ["A"], ["A"], [""], np.zeros(4), np.zeros(4))
    got = deflated(t, d)
    assert got.value[-1] == value[-1] and got.value[0] == pytest.approx(100 * 1.02**3) and got.flows[0] == pytest.approx(100 * 1.02**3)
    assert np.prod(1 + got.returns) == pytest.approx(value[-1] / 100 / 1.02**3) and got.profit.sum() == pytest.approx(got.value[-1] - got.flows.sum())
    line = np.array([1, 1.2, 1.1, 1.0, 0.9, 1.0, 1.3])
    assert phases(line, 0.2) == [(0, 1, True), (1, 4, False), (4, 6, True)]


def _blocks() -> tuple[np.ndarray, np.ndarray]:
    r = np.random.default_rng(3)
    x = (r.normal(0, 0.01, (1500, 3)) @ np.repeat(np.eye(3), 3, axis=0).T + r.normal(0, 0.006, (1500, 9))) * np.linspace(0.6, 1.6, 9)
    return x, np.cov(x.T)


def test_tree_methods_against_what_they_become():  # PF-234
    x, cov = _blocks()
    assert sorted(sorted(int(j) for j in g) for g in methods.clusters(cov)) == [[0, 1, 2], [3, 4, 5], [6, 7, 8]]
    calm = np.linalg.solve(cov, np.ones(9))
    assert methods.schur(cov, 1.0) == pytest.approx(calm / calm.sum(), abs=1e-12)  # told everything, it is the calmest mix
    mu, L, risk_ = np.zeros(9), Limits.free(9), lambda w: w @ cov @ w
    least = risk_(construction.weights("min_variance", x, cov, mu, L))
    for m in ("nested", "herc", "schur"):
        w = construction.weights(m, x, cov, mu, L)
        assert w.sum() == pytest.approx(1) and w.min() >= -1e-9 and least <= risk_(w) * (1 + 1e-9) and risk_(w) < risk_(np.full(9, 1 / 9))
    w = methods.equal_contribution(np.diag([1.0, 4.0, 1.0, 4.0]))
    assert w[0] / w[1] == pytest.approx(2, rel=0.01)  # with nothing in common, by inverse volatility


def test_limits_on_what_moves_the_mix():  # PF-226, PF-227, PF-235, PF-240
    x, cov = _blocks()
    mu, L, g = np.zeros(9), Limits.free(9), np.arange(9) < 3
    share = lambda w: (w * (cov @ w))[g].sum() / (w @ cov @ w)
    before, after = construction.weights("inverse_vol", x, cov, mu, L), construction.weights("inverse_vol", x, cov, mu, L, extra=methods.Extra(risk_most=((g, 0.15),)))
    assert share(before) > 0.3 and share(after) == pytest.approx(0.15, abs=1e-3)
    side = np.column_stack([x.mean(axis=1), x[:, 8]])
    beta = lambda w, s: np.cov(x @ w, s)[0, 1] / s.var(ddof=1)
    got = construction.weights("min_variance", x, cov, mu, L, extra=methods.Extra(beta=(1.1, 1.3), side=side[:, :1]))
    assert beta(got, side[:, 0]) == pytest.approx(1.1, abs=1e-5)
    assert abs(beta(construction.weights("equal", x, cov, mu, L), side[:, 1])) > 0.2 and abs(beta(construction.weights("inverse_vol", x, cov, mu, L, extra=methods.Extra(side=side, band=0.05)), side[:, 1])) <= 0.0501
    mix = construction.weights("mix", x, cov, mu, L, extra=methods.Extra(parts=(("equal", 0.25), ("min_variance", 0.75))))
    assert mix == pytest.approx(0.25 / 9 + 0.75 * construction.weights("min_variance", x, cov, mu, L))
    best = construction.weights("score", x, cov, mu, L, extra=methods.Extra(score="volatility", more=False, keep=1 / 3))
    assert sorted(np.flatnonzero(best > 0)) == sorted(np.argsort(x.std(axis=0))[:3]) and best.max() == pytest.approx(1 / 3)


def test_views_of_any_kind_hold_on_the_reweighted_days():  # PF-232
    x, _ = _blocks()
    V = methods.View
    p = methods.pooled([V(x[:, 0], 0.001), V(x[:, 1] - x[:, 2], 0.0, True), V(x[:, 3] ** 2, 1.3 * (x[:, 3] ** 2).mean())], len(x))
    assert p.sum() == pytest.approx(1) and p.min() >= 0 and p @ x[:, 0] == pytest.approx(0.001, abs=1e-7) and p @ (x[:, 1] - x[:, 2]) >= -1e-7
    assert p @ x[:, 3] ** 2 == pytest.approx(1.3 * (x[:, 3] ** 2).mean(), rel=1e-4) and 0.5 < methods.days_in_use(p) < 1
    assert methods.pooled([V(x[:, 0], x[:, 0].mean())], len(x)) == pytest.approx(np.full(len(x), 1 / len(x)), rel=1e-6)  # nothing new to say
    with pytest.raises(ValueError, match="No weighting"):
        methods.pooled([V(x[:, 0], 1.0)], len(x))


def test_orders_leave_marked_holdings_alone():  # PF-276
    held, price, t = np.array([600.0, 300.0, 100.0]), np.ones(3), np.array([0.2, 0.3, 0.5])
    go = lambda **k: orders.plan(held, price, 0.0, t, cost=0.0, **{q: np.array(v) for q, v in k.items()})
    assert go().after == pytest.approx(t)
    kept = go(may_sell=[False, True, True])
    assert kept.shares[0] == 0 and kept.after.sum() == pytest.approx(1) and kept.after[2] > 0.1  # the other two make up for it
    left = go(may_sell=[False, True, True], may_buy=[False, True, False])
    assert left.shares[0] == 0 and left.shares[2] <= 0
    assert go(may_buy=[True, True, False]).shares[2] <= 0


def test_going_part_of_the_way():  # PF-231
    w = compare.Walk(np.array([[1.0, 0.0], [0.0, 1.0], [0.0, 1.0]]), np.array([0, 1, 2]))
    assert compare.paced(w, 0.5).targets == pytest.approx(np.array([[1, 0], [0.5, 0.5], [0.25, 0.75]])) and compare.paced(w, 1.0).targets == pytest.approx(w.targets)
    assert compare.paced(w, 0.25).targets.sum(axis=1) == pytest.approx(1)
    r = np.random.default_rng(8).normal(0.0004, [0.01, 0.012, 0.008], (900, 3))
    d = pd.bdate_range("2018-01-01", periods=900)
    slow, fast = (compare.walk(r, d, ["max_sharpe"], Limits.free(3), compare.Recipe(window=250, pace=p), "month")["max_sharpe"] for p in (0.2, 1.0))
    moved = lambda q: np.abs(np.diff(q.targets, axis=0)).sum()
    assert moved(slow) < 0.5 * moved(fast) and slow.targets.sum(axis=1) == pytest.approx(1) and slow.targets[0] == pytest.approx(fast.targets[0])
