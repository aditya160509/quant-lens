"""From what is held to what should be held: orders in whole shares, the lots they sell and an estimate of the tax."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

import numpy as np

HOW = {"target": "Back to target", "band": "Only what is outside its band", "edge": "Only to the edge of the band", "cash": "New money only, no sales"}


@dataclass
class Orders:
    shares: np.ndarray  # bought (+) or sold (-)
    cash: float  # left over
    cost: float
    now: np.ndarray  # weights
    after: np.ndarray


def plan(shares: np.ndarray, price: np.ndarray, cash: float, target: np.ndarray, *, money: float = 0.0, how: str = "target", band: float = 0.05, relative: bool = False,
         whole: np.ndarray | bool = True, smallest: float = 0.0, cost: float = 0.0005, may_sell: np.ndarray | None = None, may_buy: np.ndarray | None = None) -> Orders:
    """Orders that move the holdings to `target` (shares of the total after `money` comes in, or goes out when negative). What may not be sold or bought stays, and the others make up for it."""
    if how not in HOW:
        raise ValueError(f"Orders are planned {', '.join(HOW)}")
    held = shares * price
    before = held.sum() + cash
    total = before + money
    if total <= 0:
        raise ValueError("That takes out more than there is")
    now = held / before
    want = target * total
    width = band * np.abs(target) if relative else np.full(len(target), band)
    share = held / total
    if how in ("band", "edge"):
        out = np.abs(share - target) > width + 1e-12
        aim = want if how == "target" or how == "band" else np.clip(share, target - width, target + width) * total
        want = np.where(out, aim, held)
        spare = total - want.sum() - (1 - target.sum()) * total  # money that must still find a place, or be found
        if abs(spare) > 1e-9:  # it goes to, or comes from, the holdings furthest from their target on the other side
            room = np.maximum(target * total - want, 0) if spare > 0 else np.maximum(want - target * total, 0)
            if how == "edge" and room.sum() < abs(spare):
                room = np.maximum(room, width * total)
            if room.sum() > 0:
                want = want + np.sign(spare) * room * min(abs(spare) / room.sum(), 1)
    elif how == "cash":
        need = want - held
        move = total - held.sum() - (1 - target.sum()) * total
        side = np.maximum(need, 0) if move > 0 else np.minimum(need, 0)
        want = held + (_level(held, target * total, move) if abs(move) > 1e-9 and side.any() else 0)
    if may_sell is not None or may_buy is not None:
        want = _kept(held, want, np.where(may_sell if may_sell is not None else True, 0.0, held), np.where(may_buy if may_buy is not None else True, np.inf, held), target)
    trade = (want - held) / price
    full = np.broadcast_to(np.asarray(whole, bool), trade.shape)
    trade = np.where(full, np.floor(trade + 1e-9), trade)  # a share too few of everything, so there is money left
    trade = np.where(np.abs(trade * price) < smallest, 0.0, trade)
    keep = (1 - target.sum()) * total
    each = price * (1 + cost)

    def left() -> float:
        return float(cash + money - (trade * price).sum() - np.abs(trade * price).sum() * cost)

    moving = full & (np.abs(want - held) > 1e-9)
    for _ in range(1000):  # spend what is left, a share at a time, where it brings the mix closest to what is wanted
        gap = want - held - trade * price
        worth = np.where(moving & (each <= left() - keep + 1e-9) & (np.abs((trade + 1) * price) >= np.where(trade + 1 == 0, 0, smallest)), price * (2 * gap - price), -np.inf)
        if worth.max(initial=-np.inf) <= 0:
            break
        trade[int(np.argmax(worth))] += 1
    while left() < min(keep, 0) - 1e-6 and (trade > 0).any():  # never spend money that is not there
        j = int(np.argmin(np.where(trade > 0, want - held - trade * price, np.inf)))
        trade[j] -= 1.0 if full[j] and trade[j] >= 1 else min(trade[j], (min(keep, 0) - left()) / each[j])
    after = (held + trade * price) / max(total - np.abs(trade * price).sum() * cost, 1e-9)
    return Orders(trade, left(), float(np.abs(trade * price).sum() * cost), now, after)


def _kept(held: np.ndarray, want: np.ndarray, low: np.ndarray, high: np.ndarray, target: np.ndarray) -> np.ndarray:
    """What is wanted within what each holding may become, with the same money invested where that can be done."""
    total, got = want.sum(), np.clip(want, low, high)
    for _ in range(50):
        gap = total - got.sum()
        free = got < high - 1e-9 if gap > 0 else got > low + 1e-9
        size = np.where(free, np.maximum(target, 1e-12) if gap > 0 else got, 0.0)
        if abs(gap) < 1e-9 or not size.sum() > 0:
            break
        got = np.clip(got + gap * size / size.sum(), low, high)
    return got


def _level(held: np.ndarray, want: np.ndarray, move: float) -> np.ndarray:
    """Put `move` where holdings are furthest from what is wanted, in proportion to it, without ever trading the other way."""
    sign = 1.0 if move > 0 else -1.0
    base = np.maximum(want, 1e-9)
    lo, hi = 0.0, 1e6
    for _ in range(200):  # bring every holding on the short side to the same share of its target
        mid = (lo + hi) / 2
        got = (np.maximum(base * mid - held, 0) if sign > 0 else np.maximum(held - base * mid, 0)).sum()
        if (got > abs(move)) == (sign > 0):
            hi = mid
        else:
            lo = mid
    level = (lo + hi) / 2
    return np.maximum(base * level - held, 0) if sign > 0 else -np.maximum(held - base * level, 0)


@dataclass
class Sale:
    ref: str
    account: str
    shares: float
    price: float
    cost: float | None
    bought: date | None
    index: int = -1

    @property
    def gain(self) -> float | None:
        return None if self.cost is None else self.shares * (self.price - self.cost)

    def held(self, today: date) -> int | None:
        return None if self.bought is None else (today - self.bought).days


@dataclass
class Tax:
    short: float = 0.0
    long: float = 0.0
    unknown: float = 0.0  # sold without a cost on record
    due: float = 0.0
    sales: list[Sale] = field(default_factory=list)


def sell_lots(lots: list[Sale], sells: dict[str, float], today: date, method: str = "least_tax", rate_short: float = 0.3, rate_long: float = 0.15) -> Tax:
    """Which lots each sale takes, and the tax it makes at the reader's own rates. `lots` are what is held now."""
    out = Tax()

    def rate(x: Sale) -> float:
        days = x.held(today)
        return rate_long if days is not None and days > 365 else rate_short

    order = {
        "fifo": lambda x: (x.bought or date.min).toordinal(),
        "highest": lambda x: -(x.cost if x.cost is not None else 0),
        "least_tax": lambda x: (x.price - (x.cost if x.cost is not None else 0)) * rate(x),
    }[method]
    for ref, amount in sells.items():
        left = amount
        for x in sorted((x for x in lots if x.ref == ref), key=order):
            if left <= 1e-9:
                break
            take = min(left, x.shares)
            left -= take
            sale = Sale(ref, x.account, take, x.price, x.cost, x.bought, x.index)
            out.sales.append(sale)
            days, gain = x.held(today), sale.gain
            if gain is None:
                out.unknown += take * x.price
            elif days is not None and days > 365:
                out.long += gain
            else:
                out.short += gain
    a, b = out.short, out.long
    if a < 0 < b or b < 0 < a:
        a, b = (0.0, a + b) if (a + b > 0) == (b > 0) else (a + b, 0.0)
    out.due = max(a, 0) * rate_short + max(b, 0) * rate_long
    return out


def losses(lots: list[Sale], bought: dict[str, list[date]], buys: set[str], today: date, smallest: float = 0.0) -> list[dict]:
    """Lots held at a loss, and whether the same name was bought in the last 30 days or is about to be (the wash-sale rule)."""
    out = []
    for x in lots:
        gain = x.gain
        if gain is None or gain >= -max(smallest, 1e-9):
            continue
        recent = [d for d in bought.get(x.ref, []) if 0 <= (today - d).days <= 30 and d != x.bought]
        out.append({"lot": x, "loss": -gain, "recent": max(recent) if recent else None, "planned": x.ref in buys, "free_from": (max(recent) + timedelta(days=31)) if recent else None})
    return sorted(out, key=lambda o: -o["loss"])
