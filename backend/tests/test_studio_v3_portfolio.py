"""How Validate weights a set of strategies. The solver itself is tested with Portfolio."""

import numpy as np
import pytest

from app.services.studio_v3.core import portfolio as P


def _r(n=600, k=4, seed=0):
    return np.random.default_rng(seed).standard_normal((n, k)) * [0.005, 0.01, 0.02, 0.01][:k] + 0.0003


@pytest.mark.parametrize("method", P.METHODS)
def test_every_method_is_long_only_sums_to_one_and_keeps_the_cap(method):
    w = P.weights(_r(), method)
    assert (w >= -1e-12).all() and w.sum() == pytest.approx(1)
    capped = P.weights(_r(), method, 0.3)
    assert capped.max() <= 0.3 + 1e-6 and capped.sum() == pytest.approx(1)


def test_the_least_risk_has_no_long_only_mix_below_it():
    """Cutting the unconstrained answer at zero is not the least-risk long-only mix (PF-180)."""
    rng = np.random.default_rng(1)
    m = rng.standard_normal(2000)
    r = np.column_stack([m * 0.01, m * 0.02 + rng.standard_normal(2000) * 0.004, m * 0.015 + rng.standard_normal(2000) * 0.006])
    cov, w = np.cov(r, rowvar=False), P.weights(r, "min_variance")
    free = np.linalg.solve(cov, np.ones(3))
    cut = np.clip(free, 0, None) / np.clip(free, 0, None).sum()
    others = np.vstack([rng.dirichlet(np.ones(3), 5000), cut])
    assert w @ cov @ w <= np.einsum("ij,jk,ik->i", others, cov, others).min() + 1e-12


def test_own_weights_are_kept_until_the_cap_binds():
    own = np.array([0.7, 0.2, 0.1])
    assert P.capped(own, 1.0) is own
    w = P.capped(own, 0.4)
    assert w.max() <= 0.4 + 1e-6 and w.sum() == pytest.approx(1) and w[1] > w[2]


def test_weights_chosen_again_use_only_the_days_before():
    r = _r()
    out = P.rolling(r, "inverse_vol")
    assert np.allclose(out[:253], r[:253].mean(axis=1))  # equal weights until a year has passed
    later = r.copy()
    later[400:] *= -3
    assert np.allclose(P.rolling(later, "inverse_vol")[:400], out[:400])
