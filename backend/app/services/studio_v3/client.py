"""Run a whole Studio sweep from Python and get it back as data frames. One file, needing only requests and pandas:

    from atlas_studio import Studio
    sweep = Studio().sweep("My strategy", method="grid", max_cells=200)
    sweep.settings.sort_values("score").tail()
    sweep.equity.plot()
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

import pandas as pd
import requests


class StudioError(RuntimeError):
    """The server refused the request, or the sweep failed; the message is the server's own."""


class Sweep:
    """A sweep that has started. The tables wait for it to end."""

    def __init__(self, studio: Studio, job_id: str):
        self.studio, self.job_id, self._result = studio, job_id, None

    def status(self) -> dict[str, Any]:
        """{"status", "progress": {"percent", "message"}, "error"} right now."""
        return {k: v for k, v in self.studio.call("GET", f"/jobs/{self.job_id}").items() if k != "result"}

    def cancel(self) -> None:
        self.studio.call("POST", f"/jobs/{self.job_id}/cancel")

    def wait(self, progress: Callable[[float, str], None] | None = None, every: float = 0.5, timeout: float | None = None) -> Sweep:
        """Returns when the sweep has finished. `progress` is called with (percent, message) each time either changes."""
        started, said = time.monotonic(), None
        while self._result is None:
            job = self.studio.call("GET", f"/jobs/{self.job_id}")
            now = (job["progress"]["percent"], job["progress"]["message"]) if job.get("progress") else None
            if progress and now and now != said:
                progress(*now)
                said = now
            if job["status"] == "completed":
                self._result = job["result"]
            elif job["status"] in ("failed", "cancelled"):
                raise StudioError(job.get("error") or f"The sweep was {job['status']}")
            elif timeout is not None and time.monotonic() - started > timeout:
                raise TimeoutError(f"The sweep is still running after {timeout:g} s")
            else:
                time.sleep(every)
        return self

    @property
    def result(self) -> dict[str, Any]:
        self.wait()
        return self._result  # type: ignore[return-value]

    @property
    def meta(self) -> dict[str, Any]:
        return self.result["meta"]

    @property
    def settings(self) -> pd.DataFrame:
        """One row per setting: its parameters and every statistic, best first."""
        return pd.DataFrame(self.result["tables"]["cells"]).set_index("trial")

    @property
    def equity(self) -> pd.DataFrame:
        """Growth of 1 for the best settings, one column per trial."""
        dates = pd.to_datetime(self.meta.get("curve_dates") or [])
        return pd.DataFrame({c["trial"]: c["v"] for c in self.result["charts"].get("curves") or []}, index=dates)

    @property
    def chosen(self) -> dict[str, float] | None:
        """The setting the page would use: the middle of the plateau, or the best one when there is none."""
        p = self.meta["plateau"]
        return p.get("centre") if p.get("status") == "plateau" else p.get("best")


class Studio:
    def __init__(self, url: str = "http://127.0.0.1:8000", actor: str = "human", session: Any = None):
        self.url, self.session = url.rstrip("/") + "/api/studio-v3", session or requests.Session()
        self.headers = {"x-studio-actor": actor}

    def call(self, method: str, path: str, body: dict | None = None) -> Any:
        r = self.session.request(method, self.url + path, json=body, headers=self.headers)
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = r.text[:300]
            raise StudioError(detail if isinstance(detail, str) else str((detail or {}).get("reason") or detail))
        return r.json()

    def strategies(self) -> pd.DataFrame:
        return pd.DataFrame(self.call("GET", "/strategies")["strategies"], columns=["id", "name", "version", "status"])

    def sweep(self, strategy: str, **setup: Any) -> Sweep:
        """Starts a sweep of a saved strategy, by id or by name. `setup` takes the page's own settings: method, objective, max_cells, unseen, space, limits, symbols, start ..."""
        known = self.strategies()
        hit = known[(known["id"] == strategy) | (known["name"] == strategy)]
        if hit.empty:
            raise StudioError(f"No saved strategy called {strategy}")
        if len(hit) > 1:
            raise StudioError(f"{len(hit)} strategies are called {strategy}; use the id")
        return self.open(self.call("POST", "/feature/st02/jobs", {"payload": {**setup, "strategy_id": hit.iloc[0]["id"]}})["job_id"])

    def open(self, job_id: str) -> Sweep:
        """A sweep that was run before."""
        return Sweep(self, job_id)

    def validate(self, strategy: str, every: float = 0.5, **setup: Any) -> Validation:
        """Validates a saved strategy (id or name) and waits. `setup` as in the form: profile="full", symbols=[...], start="2012-01-01"."""
        table = self.strategies()
        found = table[(table["id"] == strategy) | (table["name"] == strategy)]
        if found.empty:
            raise ValueError(f"No saved strategy called {strategy}")
        job = self.call("POST", "/feature/st03/jobs", {"payload": {"strategy_id": found.iloc[0]["id"], **setup}})["job_id"]
        while (state := self.call("GET", f"/jobs/{job}"))["status"] in ("queued", "running"):
            time.sleep(every)
        if state["status"] != "completed":
            raise RuntimeError(state.get("error") or state["status"])
        return Validation(state["result"], self)


class Validation:
    """A finished validation: `grade`, `reason`, every test as a data frame, and any table by name."""

    def __init__(self, result: dict[str, Any], studio: Studio | None = None):
        self.result, self.meta, self._studio = result, result["meta"], studio
        self.grade, self.reason = self.meta["grade"]["grade"], self.meta["grade"]["reason"]

    @property
    def tests(self) -> pd.DataFrame:
        return pd.DataFrame(self.meta["tiles"])[["name", "question", "status", "value", "threshold", "finding"]]

    def table(self, name: str) -> pd.DataFrame:
        return pd.DataFrame(self.result["tables"].get(name) or self.result["charts"].get(name) or [])

    def ask(self, kind: str, **options: Any) -> dict[str, Any]:
        """A question about this run: "shock", "markets", "money", "challenge" or "versus", e.g. ask("money", fall=0.2, chance=0.05, years=3)."""
        return self._call(f"/validation/ask/{kind}", options)

    def check(self, key: str, **options: Any) -> dict[str, Any]:
        """One test again with other settings, e.g. check("altered", size=0.5, runs=200). Studio.call("GET", "/validation/policy")["settings"] lists what each lets you set."""
        return self._call(f"/validation/check/{key}", options)

    def outputs(self) -> pd.DataFrame:
        """Every output of this run, with its columns."""
        return pd.DataFrame(self._need().call("GET", f"/jobs/{self.meta['run']['id']}/outputs"))

    def python(self, code: str) -> pd.DataFrame:
        """A script on the run's tables, run by the server: python('tables["edge"].tail(5)')."""
        got = self._need().call("POST", f"/jobs/{self.meta['run']['id']}/outputs/python", {"code": code})
        if got["error"]:
            raise ValueError(got["error"])
        return pd.DataFrame(got["rows"])

    def chart(self, board: str, title: str = "", span: int = 6, **config: Any) -> dict[str, Any]:
        """Puts a chart on a board: chart("Review", "Skill", kind="line", source="edge", x="date", ys=["skill"])."""
        return self._need().call("POST", f"/cards/boards/{board}", {"job_id": self.meta["run"]["id"], "title": title, "span": span, "config": config})

    def _need(self) -> Studio:
        if self._studio is None:
            raise RuntimeError("This validation was not made by a Studio connection")
        return self._studio

    def _call(self, path: str, options: dict[str, Any]) -> dict[str, Any]:
        studio = self._need()
        who = self.meta.get("strategy") or {}
        saved = {"strategy_id": who["id"], "version": who["version"]} if who.get("id") else {"spec": self.meta["spec"]}
        costs = dict(self.meta["settings"]["costs"])
        setup = {k: v for k, v in self.meta["settings"].items() if k != "costs"} | {"cost_profile": costs.pop("profile", "Custom"), **costs}
        return studio.call("POST", path, {"payload": {**setup, **saved, "profile": self.meta["profile"]}, "options": options})
