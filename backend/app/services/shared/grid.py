"""Every daily bar as one table a field, names down and days across, kept beside the price file and opened as memory. A slice costs what it holds, not what the file holds."""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path
from threading import Lock

import numpy as np
import pandas as pd
import polars as pl

from .prices import BACKEND_DATA

FIELDS = ("Open", "High", "Low", "Close", "Volume")
HOME = BACKEND_DATA / "price_grid"
_LOCK = Lock()


@dataclass(frozen=True)
class Grid:
    dates: np.ndarray
    names: tuple[str, ...]
    fields: dict[str, np.ndarray]  # name by day

    @cached_property
    def at(self) -> dict[str, int]:
        return {n: i for i, n in enumerate(self.names)}

    @cached_property
    def spans(self) -> np.ndarray:
        """For each name the first and the last day it was quoted, and on how many."""
        return np.load(self.fields["Close"].filename.parent / "spans.npy")

    def quotes(self, stop: int | None = None) -> np.ndarray:
        """On how many days before `stop` each name was quoted."""
        if stop is None or stop >= len(self.dates):
            return self.spans[2]
        close = self.fields["Close"]
        return np.concatenate([(~np.isnan(close[i : i + 500, :stop])).sum(1) for i in range(0, len(self.names), 500)])

    def rows(self, names: Sequence[str]) -> tuple[list[str], np.ndarray]:
        """Those of `names` the file holds, in order, and where they are."""
        kept = [n for n in names if n in self.at]
        return kept, np.array([self.at[n] for n in kept], dtype=np.intp)

    def until(self, at: np.ndarray, end: object = None) -> int:
        """One past the last day on which any of these names has a bar, up to and including `end`."""
        stop = len(self.dates) if end is None else int(np.searchsorted(self.dates, np.datetime64(pd.Timestamp(end)), side="right"))
        first, last, _ = self.spans
        ends = last[at]
        if not len(at) or (first[at] >= stop).all():
            return 0
        if (ends < stop).all():
            return int(ends.max()) + 1
        close = self.fields["Close"]
        for day in range(stop - 1, -1, -1):  # almost always the first look
            if not np.isnan(close[at, day]).all():
                return day + 1
        return 0

    def last(self, at: np.ndarray, stop: int) -> np.ndarray:
        """The last day before `stop` on which each name has a bar, -1 for none."""
        first, last, _ = self.spans
        out = np.where(first[at] < stop, last[at], -1)
        late = np.flatnonzero(out >= stop)
        for reach in (30, stop):  # a month back finds nearly all
            if len(late):
                there = ~np.isnan(self.fields["Close"][at[late], max(stop - reach, 0) : stop])[:, ::-1]
                seen = there.any(1)
                out[late[seen]] = stop - 1 - there[seen].argmax(1)
                late = late[~seen]
        return out

    def since(self, stop: int, days: int | None) -> int:
        """The first day no more than `days` calendar days before the last one looked at."""
        return 0 if not days or not stop else int(np.searchsorted(self.dates, self.dates[stop - 1] - np.timedelta64(int(days), "D")))

    def take(self, at: np.ndarray, begin: int, stop: int, fields: Sequence[str] = FIELDS) -> list[np.ndarray]:
        """Day-by-name tables of these fields, each name's days side by side in memory."""
        runs = len(at) and int(at[-1]) - int(at[0]) + 1 == len(at) and bool((np.diff(at) == 1).all())
        cut = slice(int(at[0]), int(at[-1]) + 1) if runs else at
        return [np.array(self.fields[f][cut, begin:stop], dtype=np.float64).T for f in fields]


def _write(home: Path, names: list[str], dates: np.ndarray, read: Callable[[list[str]], pl.DataFrame]) -> None:
    """`read` gives the clean rows of some names. A few hundred at a time, so the whole file is never in memory."""
    draft = home.with_name(f"{home.name}.{os.getpid()}")
    draft.mkdir(parents=True, exist_ok=True)
    out = {f: np.lib.format.open_memmap(draft / f"{f}.npy", mode="w+", dtype=np.float64, shape=(len(names), len(dates))) for f in FIELDS}
    spans = np.zeros((3, len(names)), dtype=np.int64)
    for i in range(0, len(names), 250):
        part = names[i : i + 250]
        raw = read(part)
        runs = raw["Ticker"].cast(pl.String).rle().struct.unnest()
        place = {n: k for k, n in enumerate(part)}
        across = np.searchsorted(dates, raw["Date"].to_numpy())
        down = np.repeat([place[n] for n in runs["value"]], runs["len"].to_numpy()).astype(np.intp)
        for f in FIELDS:
            block = np.full((len(part), len(dates)), np.nan)
            block[down, across] = raw[f].cast(pl.Float64).to_numpy()
            out[f][i : i + len(part)] = block
            if f == "Close":
                there = ~np.isnan(block)
                spans[0, i : i + len(part)] = np.where(there.any(1), there.argmax(1), len(dates))
                spans[1, i : i + len(part)] = np.where(there.any(1), len(dates) - 1 - there[:, ::-1].argmax(1), -1)
                spans[2, i : i + len(part)] = there.sum(1)
    for table in out.values():
        table.flush()
    np.save(draft / "spans.npy", spans)
    np.save(draft / "dates.npy", dates)
    (draft / "names.json").write_text(json.dumps(names))
    if home.exists():  # another server wrote it meanwhile
        shutil.rmtree(draft)
        return
    draft.rename(home)
    for old in home.parent.iterdir():
        if old != home:
            shutil.rmtree(old, ignore_errors=True)


def kept(folder: Path, make: Callable[[], dict[str, np.ndarray]]) -> dict[str, np.ndarray]:
    """Arrays worked out once and opened as memory from then on: read only, and the system can take the room back. The folder is named what-version, and an older version of the same goes away."""
    if not folder.exists():
        made, draft = make(), folder.with_name(f"{folder.name}.{os.getpid()}")
        try:
            draft.mkdir(parents=True, exist_ok=True)
            for name, x in made.items():
                np.save(draft / f"{name}.npy", x)
            draft.rename(folder)
        except OSError:  # no room, or another server was first
            shutil.rmtree(draft, ignore_errors=True)
            if not folder.exists():
                return made
        for old in folder.parent.glob(f"{folder.name.rpartition('-')[0]}-*"):
            if old != folder:
                shutil.rmtree(old, ignore_errors=True)
    return {f.stem: np.asarray(np.load(f, mmap_mode="r")) for f in folder.glob("*.npy")}


@lru_cache(maxsize=2)
def _open(home: Path) -> Grid:
    return Grid(np.load(home / "dates.npy"), tuple(json.loads((home / "names.json").read_text())), {f: np.load(home / f"{f}.npy", mmap_mode="r") for f in FIELDS})


def grid(version: int, names: Callable[[], list[str]], dates: Callable[[], np.ndarray], read: Callable[[list[str]], pl.DataFrame]) -> Grid:
    home = HOME / f"2-{version:x}"
    with _LOCK:
        if not home.exists():
            _write(home, names(), dates(), read)
        return _open(home)
