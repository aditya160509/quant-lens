"""NYSE sessions ahead of the data: when the next rebalances fall (EX-26). Past sessions always come from the data itself."""

from __future__ import annotations

import ast

import pandas as pd
from pandas.tseries.holiday import (
    AbstractHolidayCalendar,
    GoodFriday,
    Holiday,
    USLaborDay,
    USMartinLutherKingJr,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
    sunday_to_monday,
)


class _NYSE(AbstractHolidayCalendar):
    rules = [  # noqa: RUF012 pandas reads `rules` from the class
        Holiday("New Year", month=1, day=1, observance=sunday_to_monday), USMartinLutherKingJr, USPresidentsDay, GoodFriday, USMemorialDay,
        Holiday("Juneteenth", month=6, day=19, start_date="2022-01-01", observance=nearest_workday), Holiday("Independence", month=7, day=4, observance=nearest_workday),
        USLaborDay, USThanksgivingDay, Holiday("Christmas", month=12, day=25, observance=nearest_workday)]


_STEP = pd.offsets.CustomBusinessDay(calendar=_NYSE())
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday")
_PERIOD = {"week": "W-SUN", "month": "M", "quarter": "Q", "year": "Y"}


def schedule_of(code: str) -> str | int | None:
    """`rebalance_schedule` written on class Strategy, when it is a literal."""
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError):
        return None
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "Strategy":
            for item in node.body:
                if isinstance(item, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "rebalance_schedule" for t in item.targets) and isinstance(item.value, ast.Constant):
                    return item.value.value
    return None


def upcoming(schedule: str | int | None, after: pd.Timestamp, count: int = 10) -> list[str]:
    """The next `count` dates a calendar schedule falls on. Bar-count schedules depend on where the run starts, so they have none."""
    if not isinstance(schedule, str) or schedule == "daily":
        return []
    days = pd.date_range(after.normalize() - 6 * _STEP, periods=270 if "year" not in schedule and "quarter" not in schedule else 252 * (count + 1), freq=_STEP)
    if schedule in WEEKDAYS:
        weeks, want = days.to_period("W-SUN"), WEEKDAYS.index(schedule)
        # The named day, the session before it when it is a holiday, or the week's first session when none came before.
        picked = [week[week.day_of_week <= want][-1] if (week.day_of_week <= want).any() else week[0] for _, week in pd.Series(days, index=days).groupby(weeks).groups.items()]
        chosen = pd.DatetimeIndex(picked)
    else:
        name, _, edge = schedule.partition("_")
        if name not in _PERIOD or edge not in ("start", "end"):
            return []
        periods = days.to_period(_PERIOD[name])
        change = periods[1:] != periods[:-1]
        chosen = days[1:][change] if edge == "start" else days[:-1][change]
    return [str(d.date()) for d in chosen if d > after][:count]
