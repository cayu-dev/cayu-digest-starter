"""GitHub, through Cayu's connector: what a digest reads. It writes nothing."""

from __future__ import annotations

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from typing import Any

from cayu import CayuApp
from cayu.connectors.github import (
    GitHubClient,
    GitHubError,
    PullRequestFacts,
    PullState,
    connections_from_environment,
    list_pulls,
)

from domain.digest import Gap, Window
from domain.pulls import Merged, OpenPull, RepositoryRead, people

NOTHING_READ = "nothing in it could be read"
NOT_CONNECTED = "GitHub isn't connected. The README says how to connect it."
#: What an installed GitHub App has to be allowed. No file is read: GitHub asks for `contents` before
#: it says which branch is the default. `actions` tells whether a cancelled check's workflow has run again.
READ = {
    "actions": "read",
    "checks": "read",
    "contents": "read",
    "metadata": "read",
    "pull_requests": "read",
    "statuses": "read",
}
#: Every page is read: GitHub's own rate limit is the only one.
ALL_PAGES = sys.maxsize
#: GitHub's words for "a merge would be accepted" (`unstable`: a check that isn't required
#: hasn't passed, which `failed_checks` and `checks_running` say themselves).
_MERGEABLE = {"clean", "has_hooks", "unstable"}


def declare_connection(app: CayuApp) -> None:
    """Name the connection, so that Cayu Cloud can offer to bind it with what it needs."""

    app.require_connection(
        "github",
        connectors=["github-app"],
        scopes=[f"{permission}:{level}" for permission, level in READ.items()],
        description="Read the team's repositories.",
    )


def connect() -> GitHubClient | None:
    """None when GitHub isn't connected. The client refuses every write."""

    connections = connections_from_environment(permissions=READ)
    return None if connections is None else GitHubClient(connections, read_only=True)


async def read_repository(gh: GitHubClient | None, name: str, window: Window) -> RepositoryRead:
    """Merges in the window, and every open pull request, whose checks and conflicts change without
    GitHub marking it as updated. A list that can't be read leaves a gap, and the other stands."""

    if gh is None:
        gap = Gap(what=NOTHING_READ, reason=NOT_CONNECTED)
        return RepositoryRead(name=name, merged=None, open=None, gaps=(gap,))
    gaps: list[Gap] = []

    async def read(what: str, reading: Any) -> Any:
        try:
            return await reading
        except GitHubError as error:
            gaps.append(Gap(what=what, reason=error.message))
            return None

    merged, opened = await asyncio.gather(
        read("its merged pull requests couldn't be read", _merged(gh, name, window)),
        read("its open pull requests couldn't be read", _open(gh, name, gaps)),
    )
    if merged is None and opened is None:
        # Most likely one cause, such as a name that is wrong: said once.
        gaps = [Gap(what=NOTHING_READ, reason=gaps[0].reason)]
    ordered = tuple(sorted(gaps, key=lambda gap: gap.what))
    return RepositoryRead(name=name, merged=merged, open=opened, gaps=ordered)


async def _merged(gh: GitHubClient, name: str, window: Window) -> tuple[Merged, ...]:
    # A pull request is updated when it is merged, so none merged since is left out. The listing
    # keeps those updated *after* the time it is given.
    since = window.since - timedelta(seconds=1)
    found = await list_pulls(
        gh, name, states=[PullState.MERGED], updated_since=since, checks=False, max_pages=ALL_PAGES
    )
    return tuple(
        Merged(
            number=pull.number,
            title=pull.title,
            url=pull.url,
            author=pull.author,
            merged_at=pull.merged_at,
        )
        for pull in found.pulls
        # One merged into another branch hasn't shipped yet.
        if pull.merged_at is not None and pull.base == pull.default_branch
    )


async def _open(gh: GitHubClient, name: str, gaps: list[Gap]) -> tuple[OpenPull, ...]:
    found = await list_pulls(gh, name, max_pages=ALL_PAGES)
    partly: dict[str, list[int]] = {}
    reasons: dict[str, str] = {}
    for pull in found.pulls:
        if pull.draft:
            continue
        for gap in pull.gaps:
            # Without the workflow run a cancelled check only stays listed longer than it has to.
            if gap.fact != "workflow_runs":
                partly.setdefault(gap.fact, []).append(pull.number)
                reasons.setdefault(gap.fact, gap.reason)
        if pull.mergeable is None and not any(gap.fact == "mergeable" for gap in pull.gaps):
            partly.setdefault("mergeable", []).append(pull.number)
            reasons.setdefault("mergeable", "GitHub hasn't worked it out yet.")
    for fact, pulls in partly.items():
        numbers = ", ".join(f"{name}#{number}" for number in sorted(pulls))
        what = "whether these have conflicts isn't known" if fact == "mergeable" else f"not all {fact} were read"
        # GitHub works out conflicts late, mostly after a merge: until then nothing has changed.
        unsure = tuple(f"{name}#{number}" for number in pulls) if fact == "mergeable" else ()
        gaps.append(Gap(what=f"{what}: {numbers}", reason=reasons[fact], unsure=unsure))
    return tuple(open_pull(pull) for pull in found.pulls)


def open_pull(pull: PullRequestFacts) -> OpenPull:
    held = {check.name for check in pull.checks.failed if check.conclusion == "action_required"}
    failed = {check.name for check in pull.checks.failed if check.conclusion not in ("action_required", "cancelled")}
    # GitHub keeps a cancelled check beside those of a later run. Cayu leaves it out of `failed` when that run
    # was of the same workflow and started in the same way, and never when it can't tell.
    cancelled = {check.name for check in pull.checks.failed if check.conclusion == "cancelled"} - failed
    asked = set(pull.requested_reviewers)
    others = [review for review in pull.reviews if review.author != pull.author]
    standing = [review for review in pull.latest_reviews if review.author != pull.author]
    approved = [review for review in standing if review.state == "APPROVED"]
    # Someone asked again after wanting changes has been answered: it's their turn.
    wanted = [review for review in standing if review.state == "CHANGES_REQUESTED" and review.author not in asked]
    # A bot's comments aren't a person's review.
    commented = [review for review in others if review.state == "COMMENTED" and people(review.author)]
    # The ones `waiting_for` goes by, in its order: another review doesn't make the wait any shorter.
    behind = wanted or approved or commented
    # The list is oldest first, so each one's last review stays.
    again = {review.author: review.submitted_at for review in pull.reviews if review.author in asked and review.submitted_at}
    return OpenPull(
        number=pull.number,
        title=pull.title,
        url=pull.url,
        author=pull.author,
        opened_at=pull.created_at or datetime.now(UTC),
        draft=pull.draft,
        assignees=pull.assignees,
        conflict=pull.mergeable is False,
        failed_checks=tuple(sorted(failed)),
        cancelled_checks=tuple(sorted(cancelled)),
        held_checks=tuple(sorted(held)),
        checks_running=bool(pull.checks.running),
        asked=(*pull.requested_reviewers, *(f"{team} (team)" for team in pull.requested_teams)),
        asked_since=again,
        approved_by=tuple(review.author for review in approved),
        changes_wanted_by=tuple(review.author for review in wanted),
        commented_by=people(*(review.author for review in commented)),
        reviewed_at=max((review.submitted_at for review in behind if review.submitted_at), default=None),
        mergeable=None if pull.mergeable is None else pull.mergeable and pull.mergeable_state in _MERGEABLE,
    )
