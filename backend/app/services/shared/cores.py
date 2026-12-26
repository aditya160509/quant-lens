"""Loops compiled by Numba that spread over every core."""

from collections.abc import Callable
from functools import wraps
from threading import RLock
from typing import Any

from numba import njit

# Numba's own thread pool, the one a Mac gets, stops the whole process when two of these run at once. Each fills every core, so waiting costs nothing.
_TURN = RLock()


def every_core(loop: Callable[..., Any]) -> Callable[..., Any]:
    fast = njit(cache=True, parallel=True)(loop)

    @wraps(loop)
    def run(*args: Any) -> Any:
        with _TURN:
            return fast(*args)

    return run
