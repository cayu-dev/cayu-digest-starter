"""Reading GitHub, against Cayu's fake GitHub, and the settings that say what to read."""

import asyncio
from datetime import UTC, datetime, timedelta
from functools import partial

import pytest
from cayu.connectors.github import GitHubError
from cayu.connectors.github.testing import FakeGitHub

from domain.digest import Window
from integrations import github
from integrations.github import read_repository
from operations.sources import read_sources, source_names

NOW = datetime(2026, 1, 15, 9, tzinfo=UTC)
WINDOW = Window(NOW - timedelta(hours=12), NOW)
REPOSITORY = "example/web"


@pytest.fixture(autouse=True)
def _no_wait(monkeypatch):
    monkeypatch.setattr(github, "list_pulls", partial(github.list_pulls, mergeable_wait_seconds=0))


def _node(number, **facts):
    """A pull request as GitHub's GraphQL API answers one."""

    checks = facts.pop("checks", [])
    reviews = facts.pop("reviews", [])
    asked = facts.pop("asked", [])
    base = {
        "number": number, "title": f"Change {number}", "url": f"https://github.com/{REPOSITORY}/pull/{number}",
        "state": "OPEN", "isDraft": False, "createdAt": "2026-01-10T00:00:00Z", "updatedAt": "2026-01-15T08:00:00Z",
        "mergedAt": None, "mergeable": "MERGEABLE", "mergeStateStatus": "BLOCKED", "baseRefName": "main",
        "headRefName": f"change-{number}", "headRefOid": f"{number:040x}", "headRepository": {"nameWithOwner": REPOSITORY},
        "author": {"__typename": "User", "login": "ana"}, "mergedBy": None, "labels": {"nodes": []},
        "assignees": {"nodes": []}, "reviewRequests": {"nodes": [{"requestedReviewer": who} for who in asked]},
        "reviews": {
            "pageInfo": {"hasPreviousPage": False},
            "nodes": [
                {"databaseId": i, "state": state, "submittedAt": f"2026-01-1{i}T00:00:00Z", "url": "", "author": {"__typename": "User", "login": who}, "commit": None}
                for i, (who, state) in enumerate(reviews)
            ],
        },
        "commits": {"nodes": [{"commit": {"oid": f"{number:040x}", "committedDate": "2026-01-10T00:00:00Z", "statusCheckRollup": {
            "contexts": {"totalCount": len(checks), "pageInfo": {"hasNextPage": False}, "nodes": checks},
        }}}]},
    }  # fmt: skip
    return {**base, **facts}


def _check(name, conclusion, status="COMPLETED"):
    return {"__typename": "CheckRun", "databaseId": 1, "name": name, "status": status, "conclusion": conclusion, "title": None,
            "detailsUrl": "", "startedAt": None, "completedAt": None, "checkSuite": {"app": {"slug": "ci"}, "workflowRun": None}}  # fmt: skip


def _github(*, opened=(), merged=(), page=1):
    """A fake whose listings answer ``page`` pull requests at a time."""

    fake = FakeGitHub(page_size=page)
    fake.add_repository(REPOSITORY)

    def pulls(variables, repository):
        del repository
        nodes = merged if variables["states"] == ["MERGED"] else opened
        start = int(variables["cursor"] or 0)
        more = start + page < len(nodes)
        listing = {
            "pageInfo": {"hasNextPage": more, "endCursor": str(start + page)},
            "nodes": nodes[start : start + page],
        }
        return {
            "data": {"repository": {"isPrivate": True, "defaultBranchRef": {"name": "main"}, "pullRequests": listing}}
        }

    fake.on_graphql("PullRequestFacts", pulls)
    return fake


def _read(fake):
    read = asyncio.run(read_repository(fake.client(read_only=True), REPOSITORY, WINDOW))
    assert not fake.unanswered and not fake.writes()
    return read


def test_every_page_is_read_and_merges_stop_at_the_last_digest():
    merged = [
        _node(9, state="MERGED", mergedAt="2026-01-15T07:00:00Z", updatedAt="2026-01-15T08:00:00Z"),
        _node(8, state="MERGED", mergedAt="2026-01-14T23:00:00Z", updatedAt="2026-01-15T07:00:00Z", baseRefName="next"),
        _node(7, state="MERGED", mergedAt="2026-01-14T10:00:00Z", updatedAt="2026-01-14T10:00:00Z"),
        _node(6, state="MERGED", mergedAt="2026-01-13T10:00:00Z", updatedAt="2026-01-13T10:00:00Z"),
    ]
    read = _read(_github(opened=[_node(n) for n in (1, 2, 3)], merged=merged))
    assert [pull.number for pull in read.open] == [1, 2, 3]
    # The one merged into another branch hasn't shipped.
    assert [pull.number for pull in read.merged] == [9]
    assert read.gaps == ()


def test_each_fact_about_an_open_pull_request():
    team, ben = {"__typename": "Team", "slug": "core"}, {"__typename": "User", "login": "ben"}
    read = _read(
        _github(
            opened=[
                _node(1, mergeable="CONFLICTING", mergeStateStatus="DIRTY"),
                _node(
                    2, checks=[_check("test", "FAILURE"), _check("fork", "ACTION_REQUIRED"), _check("lint", "SUCCESS")]
                ),
                _node(
                    3,
                    checks=[_check("test", None, "IN_PROGRESS")],
                    reviews=[("ben", "APPROVED")],
                    mergeStateStatus="CLEAN",
                ),
                _node(4, reviews=[("ben", "CHANGES_REQUESTED"), ("ana", "COMMENTED")]),
                _node(5, reviews=[("ben", "CHANGES_REQUESTED")], asked=[ben, team]),
                _node(6, reviews=[("cleo", "COMMENTED")]),
                _node(7, reviews=[("ben", "CHANGES_REQUESTED"), ("cleo", "APPROVED"), ("dan", "COMMENTED")]),
            ],
            page=2,
        )
    )
    conflict, checks, approved, changes, again, comments, before = read.open
    assert conflict.conflict and not conflict.mergeable
    assert (checks.failed_checks, checks.held_checks) == (("test",), ("fork",))
    assert approved.checks_running and approved.approved_by == ("ben",) and approved.mergeable
    assert changes.changes_wanted_by == ("ben",) and changes.commented_by == ()
    assert changes.reviewed_at == datetime(2026, 1, 10, tzinfo=UTC), "The author's own review isn't one."
    assert before.changes_wanted_by == ("ben",) and before.reviewed_at == datetime(2026, 1, 10, tzinfo=UTC), (
        "A later approval or comment by somebody else doesn't make the wait shorter."
    )
    assert again.changes_wanted_by == () and again.asked == ("ben", "core (team)")
    assert comments.commented_by == ("cleo",)


def test_a_cancelled_check_is_named_as_that_even_beside_one_that_passed():
    def read(*checks):
        [pull] = _read(_github(opened=[_node(1, checks=list(checks))])).open
        return pull.failed_checks, pull.cancelled_checks

    cancelled = _check("test", "CANCELLED")
    # The one that passed may be another workflow's, so the cancelled one stays.
    assert read(cancelled, _check("test", "SUCCESS")) == ((), ("test",))
    assert read(cancelled, _check("lint", "FAILURE")) == (("lint",), ("test",))
    assert read(cancelled, _check("test", "FAILURE")) == (("test",), ())


def test_a_cancelled_check_goes_once_the_same_workflow_has_run_again():
    def ran(name, conclusion, run, *, event="pull_request", workflow=7):
        check = _check(name, conclusion)
        check["databaseId"] = run
        check["checkSuite"]["workflowRun"] = {"databaseId": run, "event": event, "workflow": {"databaseId": workflow}}
        return check

    def cancelled(*checks):
        return _read(_github(opened=[_node(1, checks=list(checks))])).open[0].cancelled_checks

    first = ran("test", "CANCELLED", 1)
    assert cancelled(first, ran("test", "SUCCESS", 2)) == ()
    assert cancelled(first, ran("test", "SUCCESS", 2, workflow=8)) == ("test",)
    assert cancelled(first, ran("test", "SUCCESS", 2, event="workflow_dispatch")) == ("test",)


def test_each_reviewer_asked_again_waits_from_their_own_last_review():
    ben, cleo = ({"__typename": "User", "login": name} for name in ("ben", "cleo"))
    reviews = [("ben", "COMMENTED"), ("ben", "CHANGES_REQUESTED"), ("dan", "COMMENTED")]
    [pull] = _read(_github(opened=[_node(1, reviews=reviews, asked=[ben, cleo])])).open
    assert pull.asked == ("ben", "cleo") and pull.asked_since == {"ben": datetime(2026, 1, 11, tzinfo=UTC)}


def test_what_was_read_in_part_is_a_gap():
    partly = _node(1)
    partly["commits"]["nodes"][0]["commit"]["statusCheckRollup"]["contexts"]["totalCount"] = 150
    read = _read(_github(opened=[partly, _node(2, mergeable="UNKNOWN", mergeStateStatus="UNKNOWN")]))
    checks, conflicts = read.gaps
    assert checks.what == "not all checks were read: example/web#1"
    assert conflicts.what == "whether these have conflicts isn't known: example/web#2"
    assert read.open[1].mergeable is None and not read.open[1].conflict
    # The checks stay unread until somebody acts. Conflicts are only not worked out yet.
    assert (checks.unsure, conflicts.unsure) == ((), ("example/web#2",))


def test_a_list_that_cannot_be_read_leaves_the_other_standing(monkeypatch):
    async def refused(gh, name, window):
        raise GitHubError("Resource not accessible", method="POST", path="/graphql")

    monkeypatch.setattr(github, "_merged", refused)
    read = _read(_github(opened=[_node(1)]))
    [gap] = read.gaps
    assert read.merged is None and len(read.open) == 1
    assert gap.what == "its merged pull requests couldn't be read" and "not accessible" in gap.reason


def test_a_repository_that_is_not_there_is_one_gap():
    fake = _github()
    fake.fail(times=99, status=404, body={"message": "Not Found"})
    read = _read(fake)
    assert (read.merged, read.open) == (None, None) and len(read.gaps) == 1


def test_without_a_connection_everything_is_a_gap(monkeypatch):
    for name in ("GITHUB_TOKEN", "GITHUB_APP_ID", "GITHUB_APP_PRIVATE_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DIGEST_REPOSITORIES", "example/web, Example/Web")
    assert source_names() == ("Example/Web",)
    [read] = asyncio.run(read_sources({"Example/Web": WINDOW}, NOW))
    assert (read.done, read.stuck) == (None, None) and "isn't connected" in read.gaps[0].reason


@pytest.mark.parametrize("value", ["example", ",", "example/web?x"])
def test_half_a_setting_is_an_error_and_never_the_made_up_company(monkeypatch, value):
    monkeypatch.setenv("DIGEST_REPOSITORIES", value)
    with pytest.raises(ValueError, match="DIGEST_REPOSITORIES"):
        source_names()


def test_the_client_refuses_every_write(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "made-up")
    for name in ("GITHUB_APP_ID", "GITHUB_APP_PRIVATE_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert github.connect().read_only and all(level == "read" for level in github.READ.values())
    # Without it GitHub refuses to name the default branch, and nothing of the repository is read.
    assert github.READ["contents"] == "read"
    # Without it no cancelled check is ever known to have been replaced.
    assert github.READ["actions"] == "read"
