"""Rule strategies on every core (O-140). Rules hold Python's lock, so threads cannot help; a few processes each load the prices once and are then sent settings."""

from __future__ import annotations

import multiprocessing
import os
from concurrent.futures import ProcessPoolExecutor

WORTH_IT = 1_500  # settings below which starting processes costs more than it saves
_here: dict = {}


def _start(spec: dict, settings: dict, frame: dict, costs: float) -> None:
    from . import goals, optimise
    from .spec import Settings, Strategy

    s, prep = Strategy(**spec), None
    prep = optimise._prepared(Settings(**settings))
    _here.update(spec=s, prep=prep, settings=Settings(**settings), frame=goals.Frame(prep.panel.dates, **frame), ends=optimise._month_ends(prep.panel.dates), costs=costs)


def _work(params: list[dict]) -> list[dict]:
    from . import optimise

    return [optimise._score(_here["spec"], _here["prep"], _here["settings"], p, _here["frame"], _here["ends"], _here["costs"]) for p in params]


class Crew:
    def __init__(self, spec, settings, frame, costs: float, most: int = 0):
        self.size = max(1, min(os.cpu_count() or 1, most or 16))
        self._pool = ProcessPoolExecutor(self.size, mp_context=multiprocessing.get_context("spawn"), initializer=_start, initargs=(
            spec.model_dump(), settings.model_dump(), {"start": frame.start, "cut": frame.cut, "benchmark": frame.benchmark, "half_life": frame.half_life, "rules": frame.rules, "book": frame.book}, costs))

    def score(self, params: list[dict]) -> list[dict]:
        part = max(1, len(params) // (self.size * 4))
        return [r for rows in self._pool.map(_work, [params[i:i + part] for i in range(0, len(params), part)]) for r in rows]

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
