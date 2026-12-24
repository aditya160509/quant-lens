"""Allocation trees: nested groups, weights, if/else branches and ranked filters that generate the strategy's Python (B-115).

The tree is the source of truth while `spec.tree` is set; `Strategy` regenerates `code` from it, so a tree runs, debugs and backtests like any
other Python strategy. A node returns {symbol: share of itself}, and its parent scales it.
"""

from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

MAX_DEPTH, MAX_NODES = 12, 300


class _Node(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Asset(_Node):
    type: Literal["asset"] = "asset"
    symbol: str = Field(min_length=1, max_length=12, pattern=r"^[A-Za-z0-9.\-^=]+$")

    @field_validator("symbol")
    @classmethod
    def _upper(cls, value: str) -> str:
        return value.upper()


class Group(_Node):
    """Children by weight: equal shares, fixed shares, or less to the more volatile."""

    type: Literal["group"] = "group"
    name: str = Field("", max_length=80)
    weight: Literal["equal", "fixed", "inverse_vol"] = "equal"
    shares: list[float] = Field(default_factory=list, max_length=100)  # for "fixed", one per child; under 1 in total leaves cash
    window: int = Field(20, ge=5, le=500)  # for "inverse_vol"
    children: list[Node] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def _shares_match(self):
        if self.weight == "fixed" and (len(self.shares) != len(self.children) or any(s < 0 for s in self.shares) or sum(self.shares) > 1 + 1e-9):
            raise ValueError(f"{self.name or 'This group'} needs one share per item, none negative, adding up to 100% or less")
        return self


class Branch(_Node):
    """If the rule holds for `symbol`, one group, else the other. An empty side is cash."""

    type: Literal["if"] = "if"
    rule: str = Field(min_length=1, max_length=2000)
    symbol: str = Field("SPY", min_length=1, max_length=12, pattern=r"^[A-Za-z0-9.\-^=]+$")
    then: list[Node] = Field(default_factory=list, max_length=100)
    otherwise: list[Node] = Field(default_factory=list, max_length=100)

    _upper = field_validator("symbol")(lambda value: value.upper())


class Filter(_Node):
    """The best or worst `count` of a list of symbols by a formula."""

    type: Literal["filter"] = "filter"
    by: str = Field("roc(close, 63)", min_length=1, max_length=2000)
    pick: Literal["top", "bottom"] = "top"
    count: int = Field(1, ge=1, le=100)
    weight: Literal["equal", "inverse_vol"] = "equal"
    window: int = Field(20, ge=5, le=500)
    symbols: list[str] = Field(default_factory=list, max_length=200)

    @field_validator("symbols")
    @classmethod
    def _clean(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(s.strip().upper() for s in value if s.strip()))


Node = Annotated[Asset | Group | Branch | Filter, Field(discriminator="type")]
Group.model_rebuild()
Branch.model_rebuild()


class Tree(_Node):
    root: Group = Field(default_factory=Group)
    schedule: Literal["daily", "week_start", "week_end", "month_start", "month_end", "quarter_start", "quarter_end", "year_start"] = "month_start"
    corridor: float = Field(0.0, ge=0, lt=1)  # leave a name alone while it is this close to its target
    invested: float = Field(0.98, gt=0, le=1)  # share of equity the tree gets; the rest pays costs and gaps

    @model_validator(mode="after")
    def _size(self):
        def walk(node, depth):
            if depth > MAX_DEPTH:
                raise ValueError(f"A tree nests at most {MAX_DEPTH} deep")
            return 1 + sum(walk(child, depth + 1) for child in _children(node))
        if walk(self.root, 1) > MAX_NODES:
            raise ValueError(f"A tree has at most {MAX_NODES} items")
        return self


def _children(node) -> list:
    return node.children if isinstance(node, Group) else [*node.then, *node.otherwise] if isinstance(node, Branch) else []


def symbols(tree: Tree) -> list[str]:
    found: list[str] = []

    def walk(node):
        found.extend([node.symbol] if isinstance(node, (Asset, Branch)) else node.symbols if isinstance(node, Filter) else [])
        for child in _children(node):
            walk(child)
    walk(tree.root)
    return list(dict.fromkeys(found))


_BLEND = '''

def blend(parts):
    """{symbol: share} from [(share, {symbol: share}), ...]."""
    total = {}
    for share, weights in parts:
        for symbol, weight in weights.items():
            total[symbol] = total.get(symbol, 0) + share * weight
    return total
'''
_CALM = '''

def by_calm(ctx, parts, window):
    """Blend parts in inverse proportion to their volatility; a part with no history yet stays out."""
    scored = []
    for weights in parts:
        moves = [(weight, ctx.history("close", window + 1, symbol).to_numpy()) for symbol, weight in weights.items()]
        if moves and all(len(close) == window + 1 for _, close in moves):
            spread = float(np.std(sum(weight * (close[1:] / close[:-1] - 1) for weight, close in moves)))
            if spread > 0:
                scored.append((1 / spread, weights))
    total = sum(score for score, _ in scored)
    return blend([(score / total, weights) for score, weights in scored])
'''


def to_python(tree: Tree) -> str:
    """Readable Python for the tree: one variable per node, in the order the tree reads."""
    names = symbols(tree)
    lines: list[str] = []
    counter = 0
    calm = False

    def group(children, depth, weight="equal", shares=(), window=20) -> str:
        nonlocal calm
        parts = [emit(child, depth) for child in children]
        if not parts:
            return "{}"
        if weight == "inverse_vol":
            calm = True
            return f"by_calm(ctx, [{', '.join(parts)}], {window})"
        if len(parts) == 1 and weight == "equal":
            return parts[0]
        sizes = [f"{s:g}" for s in shares] if weight == "fixed" else [f"1 / {len(parts)}"] * len(parts)
        return f"blend([{', '.join(f'({size}, {part})' for size, part in zip(sizes, parts, strict=True))}])"

    def emit(node, depth) -> str:
        nonlocal counter, calm
        pad = "    " * depth
        if isinstance(node, Asset):
            return f"{{{json.dumps(node.symbol)}: 1}}"
        counter += 1
        name = f"part{counter}"
        if isinstance(node, Group):
            if node.name:
                lines.append(f"{pad}# {' '.join(node.name.split())}")
            value = group(node.children, depth, node.weight, node.shares, node.window)
            lines.append(f"{pad}{name} = {value}")
        elif isinstance(node, Branch):
            lines.append(f"{pad}if ctx.rule({json.dumps(node.rule)}, {json.dumps(node.symbol)}):")
            lines.append(f"{pad}    {name} = {group(node.then, depth + 1)}")
            lines.append(f"{pad}else:")
            lines.append(f"{pad}    {name} = {group(node.otherwise, depth + 1)}")
        else:
            lines.append(f"{pad}scores = {{s: ctx.value({json.dumps(node.by)}, s) for s in {json.dumps(node.symbols)}}}")
            lines.append(f"{pad}best = sorted((s for s in scores if math.isfinite(scores[s])), key=scores.get, reverse={node.pick == 'top'})[:{node.count}]")
            if node.weight == "inverse_vol":
                calm = True
                lines.append(f"{pad}{name} = by_calm(ctx, [{{s: 1}} for s in best], {node.window})")
            else:
                lines.append(f"{pad}{name} = {{s: 1 / len(best) for s in best}}")
        return name

    result = group([tree.root], 2)
    body = "\n".join(lines)
    corridor = f", corridor={tree.corridor:g}" if tree.corridor else ""
    head = "import numpy as np\n" if calm else ""
    return f'''{head}{_BLEND}{_CALM if calm else ""}

class Strategy:
    universe = {json.dumps(names)}
    rebalance_schedule = "{tree.schedule}"

    def on_data(self, ctx):
        if not ctx.rebalancing:
            return
{body}
        target = {result}
        ctx.target_weights({{s: {tree.invested:g} * target.get(s, 0) for s in ctx.symbols}}{corridor})
'''.lstrip()


_WHEN = {"daily": "every session", "week_start": "each week's first session", "week_end": "each week's last session", "month_start": "each month's first session",
         "month_end": "each month's last session", "quarter_start": "each quarter's first session", "quarter_end": "each quarter's last session", "year_start": "each year's first session"}


def describe(tree: Tree) -> str:
    """The tree in plain words, one line per item, indented by depth."""
    lines: list[str] = []
    weights = {"equal": "equal weight", "fixed": "fixed weights", "inverse_vol": "more to the calmer"}

    def walk(node, depth, share=""):
        pad = "  " * depth + share
        if isinstance(node, Asset):
            lines.append(f"{pad}{node.symbol}")
        elif isinstance(node, Filter):
            lines.append(f"{pad}{'Best' if node.pick == 'top' else 'Worst'} {node.count} of {', '.join(node.symbols) or 'nothing'} by {node.by}, {weights[node.weight]}")
        elif isinstance(node, Branch):
            for title, side in ((f"If {node.symbol}: {node.rule}", node.then), ("Else", node.otherwise)):
                lines.append(f"{pad if title != 'Else' else '  ' * depth}{title}{'' if side else ': cash'}")
                for child in side:
                    walk(child, depth + 1)
        else:
            lines.append(f"{pad}{node.name or 'Group'}, {weights[node.weight]}{'' if node.children else ': cash'}")
            for i, child in enumerate(node.children):
                walk(child, depth + 1, f"{node.shares[i]:.0%} " if node.weight == "fixed" else "")
    for i, child in enumerate(tree.root.children):
        walk(child, 0, f"{tree.root.shares[i]:.0%} " if tree.root.weight == "fixed" else "")
    drift = f", leaving names within {tree.corridor:.0%} of target" if tree.corridor else ""
    return "\n".join([f"On {_WHEN[tree.schedule]}, invest {tree.invested:.0%} of equity{drift}:", *(lines or ["Cash"])])
