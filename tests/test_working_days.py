"""Working days, on the team's own clock. 16 January 2026 is a Friday."""

from datetime import datetime

import pytest

from domain.working_days import working_days


@pytest.mark.parametrize(
    ("start", "end", "days"),
    [
        ("2026-01-16T15:00", "2026-01-16T23:00", 0),
        ("2026-01-16T15:00", "2026-01-18T20:00", 0),
        ("2026-01-16T15:00", "2026-01-19T14:59", 0),
        ("2026-01-16T15:00", "2026-01-19T15:00", 1),
        ("2026-01-16T15:00", "2026-01-24T09:00", 5),
        # From a free day it counts from the start of the next working day.
        ("2026-01-17T15:00", "2026-01-19T10:00", 0),
        ("2026-01-17T15:00", "2026-01-20T10:00", 1),
        ("2026-01-17T15:00", "2026-01-18T10:00", 0),
        ("2026-01-16T15:00", "2026-01-15T15:00", 0),
    ],
)
def test_whole_working_days(start, end, days):
    begin, finish = (datetime.fromisoformat(f"{moment}+00:00") for moment in (start, end))
    assert working_days(begin, finish, "UTC") == days


def test_free_days_the_weekend_and_the_clock_are_the_teams_own():
    begin, finish = datetime.fromisoformat("2026-01-16T15:00+00:00"), datetime.fromisoformat("2026-01-20T15:00+00:00")
    assert working_days(begin, finish, "UTC") == 2
    assert working_days(begin, finish, "UTC", off=("2026-01-19",)) == 1
    assert working_days(begin, finish, "UTC", weekend=()) == 4
    # In UTC this ends on a Saturday. In Los Angeles it is still Friday, a day after it began.
    begin, finish = datetime.fromisoformat("2026-01-16T03:00+00:00"), datetime.fromisoformat("2026-01-17T03:30+00:00")
    assert (working_days(begin, finish, "UTC"), working_days(begin, finish, "America/Los_Angeles")) == (0, 1)
