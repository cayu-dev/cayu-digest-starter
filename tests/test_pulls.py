"""What an open pull request is waiting for, and on whom."""

from datetime import UTC, datetime, timedelta

import pytest

from domain import pulls
from domain.pulls import Merged, OpenPull, RepositoryRead, Waiting, source_read, waiting_for

NOW = datetime(2026, 1, 15, 9, tzinfo=UTC)  # A Thursday.
OPENED = NOW - timedelta(days=10)
REVIEWED = NOW - timedelta(days=2)


@pytest.fixture(autouse=True)
def _choices(monkeypatch):
    """What these tests count with, whatever the owner chose."""

    for name, value in {"REVIEW_DAYS": 1, "WEEKEND": (5, 6), "DAYS_OFF": (), "TIMEZONE": "UTC", "PROJECTS": {}}.items():
        monkeypatch.setattr(pulls, name, value)


def _pull(**facts):
    base = {"number": 1, "title": "A change", "url": "u", "author": "ana", "opened_at": OPENED, "reviewed_at": REVIEWED}
    return OpenPull(**{**base, **facts})


@pytest.mark.parametrize(
    ("facts", "expected"),
    [
        ({"draft": True, "conflict": True}, None),
        (
            {"conflict": True, "failed_checks": ("test",), "asked": ("ben",)},
            Waiting("conflicts with the branch it goes into; failing checks: test", ("ana",), OPENED),
        ),
        ({"failed_checks": ("lint", "test"), "approved_by": ("ben",)}, Waiting("failing checks: lint, test", ("ana",), OPENED)),
        ({"failed_checks": ("test",), "assignees": ("cleo",)}, Waiting("failing checks: test", ("cleo",), OPENED)),
        ({"cancelled_checks": ("test",), "approved_by": ("ben",)}, Waiting("cancelled checks: test", ("ana",), OPENED)),
        ({"failed_checks": ("lint",), "cancelled_checks": ("test",)}, Waiting("failing checks: lint; cancelled checks: test", ("ana",), OPENED)),
        # A bot can't act on its own pull request, so nobody has it until someone is assigned.
        ({"failed_checks": ("test",), "author": "updates[bot]"}, Waiting("failing checks: test", (), OPENED)),
        ({"failed_checks": ("test",), "author": "ghost"}, Waiting("failing checks: test", (), OPENED)),
        ({"changes_wanted_by": ("ben",), "approved_by": ("cleo",)}, Waiting("ben asked for changes", ("ana",), REVIEWED)),
        ({"held_checks": ("test",)}, Waiting("a maintainer has to allow its checks to run", (), OPENED)),
        ({"asked": ("ben", "core (team)")}, Waiting("waiting for a review", ("ben", "core (team)"), OPENED)),
        ({"asked": ("ben",), "asked_since": {"ben": REVIEWED}}, Waiting("waiting for a review", ("ben",), REVIEWED)),
        ({"asked": ("ben",), "asked_since": {"ben": NOW - timedelta(hours=2)}}, None),
        # Each has their own time: ben reviewed two hours ago, cleo never has.
        ({"asked": ("ben", "cleo"), "asked_since": {"ben": NOW - timedelta(hours=2)}}, Waiting("waiting for a review", ("cleo",), OPENED)),
        ({"asked": ("ben", "cleo"), "asked_since": {"ben": REVIEWED}}, Waiting("waiting for a review", ("ben", "cleo"), OPENED)),
        ({"asked": ("ben", "helper[bot]")}, Waiting("waiting for a review", ("ben",), OPENED)),
        # Still asked, but the repository's rules are met without that review.
        ({"asked": ("ben",), "approved_by": ("cleo",), "mergeable": True}, Waiting("approved, but not merged", ("ana",), REVIEWED)),
        ({"asked": ("ben",), "approved_by": ("cleo",)}, Waiting("waiting for a review", ("ben",), OPENED)),
        # GitHub doesn't know yet whether it takes that review: nobody is named by a guess.
        ({"asked": ("ben",), "approved_by": ("cleo",), "mergeable": None}, None),
        ({"approved_by": ("cleo",)}, Waiting("approved, but not merged", ("ana",), REVIEWED)),
        ({"approved_by": ("cleo",), "checks_running": True}, None),
        ({"commented_by": ("ben",)}, Waiting("ben left review comments", ("ana",), REVIEWED)),
        ({}, Waiting("nobody has been asked to review it", ("ana",), OPENED)),
        ({"asked": ("helper[bot]",)}, Waiting("nobody has been asked to review it", ("ana",), OPENED)),
    ],
)  # fmt: skip
def test_what_a_pull_request_waits_for(facts, expected):
    assert waiting_for(_pull(**facts), NOW) == expected


def test_a_reviewer_has_time_first_in_working_days(monkeypatch):
    monkeypatch.setattr(pulls, "REVIEW_DAYS", 2)
    friday = datetime(2026, 1, 9, 9, tzinfo=UTC)
    pull = _pull(asked=("ben",), opened_at=friday)
    assert waiting_for(pull, friday + timedelta(days=3)) is None, "Monday: one working day."
    assert waiting_for(pull, friday + timedelta(days=4)) is not None


def test_a_repository_becomes_neutral_work_with_its_project(monkeypatch):
    monkeypatch.setattr(pulls, "PROJECTS", {"Example/Web": "Shop"})
    merged = Merged(number=2, title="Done", url="u", author="ben", merged_at=NOW)
    # One GitHub hasn't worked out yet isn't counted as fine.
    unknown = _pull(asked=("ben",), approved_by=("cleo",), mergeable=None)
    read = source_read(
        RepositoryRead(name="example/web", merged=(merged,), open=(_pull(conflict=True), _pull(draft=True), unknown)), NOW
    )
    assert [(i.ref, i.group, i.who) for i in (*read.done, *read.stuck)] == [
        ("example/web#2", "Shop", ("ben",)),
        ("example/web#1", "Shop", ("ana",)),
    ]
    assert [number.count for number in read.numbers] == [1]
    lost = source_read(RepositoryRead(name="example/other", merged=None, open=None), NOW)
    assert lost.done is None and lost.stuck is None and lost.numbers == ()
