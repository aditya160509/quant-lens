"""Money paid in or taken out for years ahead. Months are drawn from the mix's own past in blocks; every figure is in today's money at the reader's inflation."""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
from numba import njit


@dataclass(frozen=True)
class Plan:
    start: float = 500_000
    years: int = 30
    pay_in: float = 0.0  # a month, today's money
    pay_years: int = 0  # paid in for the first years
    take_out: float = 0.0  # a month, today's money, from then on
    inflation: float = 0.025
    fee: float = 0.0
    safe_end: float = 0.0  # share moved to the safe part by the end, evenly
    guard: float = 0.0  # change what is taken out when its rate drifts this far; 0 is off
    step: float = 0.1  # by this much


@njit(cache=True, nogil=True)
def _paths(mix, safe, paths, months, block, seed, start, pay_in, pay_months, take_out, inflation, fee, safe_end, guard, step):
    np.random.seed(seed)
    n = len(mix)
    value = np.empty((paths, months + 1))
    income = np.zeros((paths, months))
    unmet = np.zeros(paths)
    out_at = np.full(paths, -1)
    for p in range(paths):
        v, want, rate = start, take_out, -1.0
        value[p, 0] = v
        at = np.random.randint(n)
        for m in range(months):
            if m < pay_months:
                v += pay_in
            elif take_out > 0:
                if guard > 0 and v > 0:
                    if rate < 0:
                        rate = want * 12 / v
                    elif m % 12 == 0:
                        now = want * 12 / v
                        if now > rate * (1 + guard):
                            want *= 1 - step
                        elif now < rate * (1 - guard):
                            want *= 1 + step
                got = min(want, v)
                income[p, m] = got
                unmet[p] += take_out - got if got < want else 0.0
                v -= got
                if got < want and out_at[p] < 0:
                    out_at[p] = m
            s = safe_end * (m + 1) / months
            v *= (1 + (1 - s) * mix[at] + s * safe[at]) / (1 + inflation / 12) * (1 - fee / 12)
            value[p, m + 1] = v
            at = np.random.randint(n) if np.random.random() < 1 / block else (at + 1) % n
    return value, income, unmet, out_at


def months_of(r: np.ndarray) -> np.ndarray:
    """Every stretch of 21 days as a month, in order, one day apart then thinned to whole months from each start."""
    total = np.exp(np.convolve(np.log1p(r), np.ones(21), "valid")) - 1
    return np.concatenate([total[k::21] for k in range(0, 21, 7)])


def adjust(months: np.ndarray, yearly: float | None, vol: float | None) -> np.ndarray:
    """The same months with the reader's own yearly return and volatility."""
    x = months
    if vol is not None and x.std() > 0:
        x = x.mean() + (x - x.mean()) * (vol / np.sqrt(12)) / x.std()
    if yearly is not None:
        for _ in range(20):  # move the mean until the typical path grows at this rate
            x = x + (np.log1p(yearly) / 12 - np.log1p(np.maximum(x, -0.99)).mean())
    return np.maximum(x, -0.99)


SHARPE = 0.4  # what broad mixes of shares and bonds have paid for their risk over a century


def steady(r: np.ndarray, cash: np.ndarray, sharpe: float = SHARPE) -> np.ndarray:
    """The same daily moves around the return that `sharpe` pays for their risk above today's cash rate, in place of what they happened to earn."""
    return r - r.mean() + cash[-63:].mean() + sharpe / np.sqrt(252) * r.std()


@dataclass
class Outcome:
    value: np.ndarray
    income: np.ndarray
    unmet: np.ndarray
    out_at: np.ndarray

    @property
    def fails(self) -> float:
        return float((self.out_at >= 0).mean())


def _paired(mix: np.ndarray, safe: np.ndarray) -> None:
    if len(mix) != len(safe):
        raise ValueError("The mix and the safe part need the same months")


def run(plan: Plan, mix: np.ndarray, safe: np.ndarray, paths: int = 4000, block: float = 12, seed: int = 7) -> Outcome:
    months = plan.years * 12
    _paired(mix, safe)
    return Outcome(*_paths(mix, safe, paths, months, block, seed, plan.start, plan.pay_in, min(plan.pay_years, plan.years) * 12, plan.take_out, plan.inflation, plan.fee, plan.safe_end, plan.guard, plan.step))


@njit(cache=True, nogil=True)
def _totals(mix, safe, paths, months, block, seed, pay_months, inflation, fee, safe_end):
    """For each path: what 1 at the start, 1 paid in every month, and 1 taken out every month are worth at the end."""
    np.random.seed(seed)
    n = len(mix)
    out = np.zeros((paths, 3))
    for p in range(paths):
        a, b, c = 1.0, 0.0, 0.0
        at = np.random.randint(n)
        for m in range(months):
            if m < pay_months:
                b += 1
            else:
                c += 1
            s = safe_end * (m + 1) / months
            g = (1 + (1 - s) * mix[at] + s * safe[at]) / (1 + inflation / 12) * (1 - fee / 12)
            a, b, c = a * g, b * g, c * g
            at = np.random.randint(n) if np.random.random() < 1 / block else (at + 1) % n
        out[p] = a, b, c
    return out


def _ends(plan: Plan, mix, safe, paths, block, seed) -> np.ndarray:
    _paired(mix, safe)
    return _totals(mix, safe, paths, plan.years * 12, block, seed, min(plan.pay_years, plan.years) * 12, plan.inflation, plan.fee, plan.safe_end)


def most_out(plan: Plan, mix: np.ndarray, safe: np.ndarray, risks: list[float], paths: int = 4000, block: float = 12, seed: int = 7) -> list[float]:
    """The most a month that can be taken out with a chance of running out no higher than each of `risks`.

    A fixed amount is linear in the path, so every path has its own largest amount and one draw answers every risk. With guardrails the amount changes on the way and is searched for."""
    a, b, c = _ends(plan, mix, safe, paths, block, seed).T
    each = (plan.start * a + plan.pay_in * b) / np.maximum(c, 1e-12)
    fixed = [float(np.quantile(each, r)) for r in risks]
    if not plan.guard:
        return fixed
    out = []
    for r, start in zip(risks, fixed):
        lo, hi = start * 0.5, start * 4
        for _ in range(12):
            mid = (lo + hi) / 2
            if run(replace(plan, take_out=mid), mix, safe, 1500, block, seed).fails > r:
                hi = mid
            else:
                lo = mid
        out.append(lo)
    return out


def pay_for(plan: Plan, mix: np.ndarray, safe: np.ndarray, goal: float, chances: list[float], paths: int = 4000, block: float = 12, seed: int = 7) -> list[float]:
    """What to pay in each month so that the plan ends at `goal` or more with each of `chances`."""
    a, b, _ = _ends(replace(plan, pay_years=plan.pay_years or plan.years), mix, safe, paths, block, seed).T
    each = (goal - plan.start * a) / b
    return [max(float(np.quantile(each, q)), 0.0) for q in chances]


SPEND = {"fixed": "The same every month", "share": "A share of what is there", "rails": "Changed at the rails", "bounds": "A share, within a floor and a ceiling", "ends": "Enough to use it all"}


@njit(cache=True, nogil=True)
def _spend(mix, safe, start_at, paths, months, block, seed, start, take, inflation, fee, rule, floor, ceiling, guard, step):
    """Income of each month under one way of spending. `start_at` of -1 draws the months in blocks; otherwise path i is the real past from month start_at + i."""
    np.random.seed(seed)
    n = len(mix)
    income, end = np.zeros((paths, months)), np.empty(paths)
    for p in range(paths):
        v, want, rate = start, take, take * 12 / start
        at = np.random.randint(n) if start_at < 0 else start_at + p
        for m in range(months):
            if m % 12 == 0 and m > 0:
                if rule == 1:
                    want = v * rate / 12
                elif rule == 2 and v > 0:
                    now = want * 12 / v
                    if now > rate * (1 + guard):
                        want *= 1 - step
                    elif now < rate * (1 - guard):
                        want *= 1 + step
                elif rule == 3:
                    want = min(max(v * rate / 12, want * (1 - floor)), want * (1 + ceiling))
            if rule == 4 and m % 12 == 0:
                left = months - m
                want = v / left * (1 + rate * left / 24)  # pays out over the months left, earning about the first rate meanwhile
            got = min(want, v)
            income[p, m] = got
            v = (v - got) * (1 + mix[at]) / (1 + inflation / 12) * (1 - fee / 12)
            if start_at < 0:
                at = np.random.randint(n) if np.random.random() < 1 / block else (at + 1) % n
            else:
                at += 1
        end[p] = v
    return income, end


def spend(rule: str, mix: np.ndarray, start: float, take: float, years: int, inflation: float, fee: float, *, paths: int = 4000, block: float = 12, seed: int = 7, floor: float = 0.025, ceiling: float = 0.05, guard: float = 0.2, step: float = 0.1, past: bool = False) -> tuple[np.ndarray, np.ndarray]:
    """(income by month, money left) under a way of spending, in today's money. The same seed gives every rule the same futures. With `past`, one path for each real month the record allows a start in."""
    x, months = np.ascontiguousarray(mix, dtype=float), years * 12
    if past:
        paths = len(x) - months + 1
        if paths < 1:
            raise ValueError("The past here is shorter than the plan")
    return _spend(x, x, 0 if past else -1, paths, months, block, seed, float(start), float(take), inflation, fee, list(SPEND).index(rule), floor, ceiling, guard, step)
