"""GitHub only: what an open pull request is waiting for, and on whom.

`waiting_for` decides which pull requests are stuck and who has to act. A team that means something
else by "stuck" changes it there, with a case in `tests/test_pulls.py`."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from configuration.digest import DAYS_OFF, PROJECTS, REVIEW_DAYS, TIMEZONE, WEEKEND
from domain.digest import Done, Gap, Number, SourceRead, Stuck
from domain.working_days import working_days


@dataclass(frozen=True, kw_only=True)
class Merged:
    number: int
    title: str
    url: str
    author: str
    merged_at: datetime


@dataclass(frozen=True, kw_only=True)
class OpenPull:
    number: int
    title: str
    url: str
    author: str
    opened_at: datetime
    draft: bool = False
    assignees: tuple[str, ...] = ()
    conflict: bool = False
    failed_checks: tuple[str, ...] = ()
    #: Checks that were cancelled. One may have passed in a later run since: GitHub's list doesn't tell.
    cancelled_checks: tuple[str, ...] = ()
    #: Checks GitHub won't start until a maintainer allows them, as for a first contribution.
    held_checks: tuple[str, ...] = ()
    checks_running: bool = False
    #: The people and teams asked for a review who haven't given one since.
    asked: tuple[str, ...] = ()
    #: The last review of each of them who gave one before. The wait for that person starts there, and for
    #: anyone else at the opening: GitHub's list doesn't say when they were asked.
    asked_since: Mapping[str, datetime] = field(default_factory=dict)
    approved_by: tuple[str, ...] = ()
    changes_wanted_by: tuple[str, ...] = ()
    commented_by: tuple[str, ...] = ()
    #: When the reviews it waits because of were given.
    reviewed_at: datetime | None = None
    #: GitHub would accept the merge now, by the repository's own rules. None: it doesn't know yet.
    mergeable: bool | None = False


@dataclass(frozen=True, kw_only=True)
class RepositoryRead:
    """One repository as it was read; None is a list that couldn't be, with its gap."""

    name: str
    merged: tuple[Merged, ...] | None = ()
    open: tuple[OpenPull, ...] | None = ()
    gaps: tuple[Gap, ...] = ()


@dataclass(frozen=True)
class Waiting:
    why: str
    #: The people or teams it waits for. Empty: nobody has it.
    who: tuple[str, ...]
    #: Since that review if it waits because of one, or for another from the same person, else since it was
    #: opened: GitHub's list doesn't say when a conflict came up or a review was asked for.
    since: datetime


def people(*logins: str) -> tuple[str, ...]:
    """The logins that are people: a bot, or a deleted account, can't be asked for anything."""

    return tuple(dict.fromkeys(name for name in logins if name != "ghost" and not name.endswith("[bot]")))


def waiting_for(pull: OpenPull, now: datetime) -> Waiting | None:
    """What a pull request waits for, the author's own problems first. None: it isn't stuck, as it's a
    draft, its checks are running, or its reviewers still have time."""

    if pull.draft:
        return None
    owner = people(*pull.assignees) or people(pull.author)
    asked = people(*pull.asked)
    reviewed = pull.reviewed_at or pull.opened_at
    problems = []
    if pull.conflict:
        problems.append("conflicts with the branch it goes into")
    if pull.failed_checks:
        problems.append(f"failing checks: {', '.join(pull.failed_checks)}")
    if pull.cancelled_checks:
        problems.append(f"cancelled checks: {', '.join(pull.cancelled_checks)}")
    if problems:
        return Waiting("; ".join(problems), owner, pull.opened_at)
    if pull.changes_wanted_by:
        return Waiting(f"{', '.join(pull.changes_wanted_by)} asked for changes", owner, reviewed)
    if pull.held_checks:
        return Waiting("a maintainer has to allow its checks to run", (), pull.opened_at)
    if pull.approved_by and asked and pull.mergeable is None:
        return None  # Whose turn it is depends on what GitHub doesn't know yet.
    if pull.approved_by and (pull.mergeable or not asked):
        return None if pull.checks_running else Waiting("approved, but not merged", owner, reviewed)
    if asked:
        starts = {name: pull.asked_since.get(name, pull.opened_at) for name in asked}
        # Only those whose own time is up: the others aren't late.
        late = {
            name: since
            for name, since in starts.items()
            if working_days(since, now, TIMEZONE, weekend=WEEKEND, off=DAYS_OFF) >= REVIEW_DAYS
        }
        return Waiting("waiting for a review", tuple(late), min(late.values())) if late else None
    if pull.commented_by:
        return Waiting(f"{', '.join(pull.commented_by)} left review comments", owner, reviewed)
    return Waiting("nobody has been asked to review it", owner, pull.opened_at)


def source_read(repository: RepositoryRead, now: datetime) -> SourceRead:
    """The repository as `domain/digest.py` takes any source."""

    projects = {name.lower(): project for name, project in PROJECTS.items()}

    def item(pull: Merged | OpenPull) -> dict[str, str | None]:
        ref = f"{repository.name}#{pull.number}"
        return {"ref": ref, "url": pull.url, "title": pull.title, "group": projects.get(repository.name.lower())}

    waiting = [(pull, waiting_for(pull, now)) for pull in repository.open or ()]
    stuck = tuple(Stuck(**item(pull), why=w.why, who=w.who, since=w.since) for pull, w in waiting if w)
    done = tuple(Done(**item(pull), who=(pull.author,), done_at=pull.merged_at) for pull in repository.merged or ())
    # One GitHub hasn't worked out yet is in a gap, and not counted as fine.
    moving = Number(
        name=f"Open in {repository.name} and not stuck",
        count=sum(w is None and pull.mergeable is not None for pull, w in waiting),
    )
    return SourceRead(
        name=repository.name,
        done=None if repository.merged is None else done,
        stuck=None if repository.open is None else stuck,
        numbers=(moving,) if moving.count else (),
        gaps=repository.gaps,
    )
