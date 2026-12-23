"""Working days, on the team's own clock."""

from __future__ import annotations

from collections.abc import Collection
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo


def working_days(
    start: datetime, end: datetime, timezone: str, *, weekend: Collection[int] = (5, 6), off: Collection[str] = ()
) -> int:
    """How many whole working days passed: from Friday 15:00 to Monday 15:00 is one. ``weekend`` counts
    Monday as 0, and ``off`` holds other free days, such as "2026-12-25"."""

    def works(day: date) -> bool:
        return day.weekday() not in weekend and day.isoformat() not in off

    zone = ZoneInfo(timezone)
    begin, finish = start.astimezone(zone), end.astimezone(zone)
    day, clock = begin.date(), begin.time()
    # What starts on a free day starts with the next working day.
    while not works(day) and day < finish.date():
        day, clock = day + timedelta(days=1), time()
    days = 0
    while day < finish.date():
        day += timedelta(days=1)
        days += works(day) and (day < finish.date() or finish.time() >= clock)
    return days
