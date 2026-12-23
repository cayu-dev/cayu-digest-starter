"""A made-up company's work, as `integrations/github.py` would have read it, with a pull request in
each state, and a number from a help desk to show what else a source can hand over. Every name,
title and number is invented."""

from __future__ import annotations

from datetime import datetime, timedelta

from domain.digest import Gap, Number, SourceRead
from domain.pulls import Merged, OpenPull, RepositoryRead, source_read


def sample_reads(now: datetime) -> list[SourceRead]:
    help_desk = SourceRead(
        name="Help desk", numbers=(Number(name="New questions about invoices", count=14, usual=6, unusual=True),)
    )
    return [*(source_read(repository, now) for repository in _repositories(now)), help_desk]


def _repositories(now: datetime) -> tuple[RepositoryRead, ...]:
    def ago(**time: float) -> datetime:
        return now - timedelta(**time)

    def url(repository: str, number: int) -> str:
        return f"https://github.com/{repository}/pull/{number}"

    web, api, infra = "example/web", "example/api", "example/infra"
    return (
        RepositoryRead(
            name=web,
            merged=(
                Merged(number=412, title="Let people pay by invoice", url=url(web, 412), author="maya-r", merged_at=ago(hours=3)),
                Merged(number=415, title="Show the invoice number on receipts", url=url(web, 415), author="maya-r", merged_at=ago(hours=2)),
            ),
            open=(
                OpenPull(
                    number=398, title="Move the settings page to the new layout", url=url(web, 398), author="tomas-k",
                    opened_at=ago(days=16), conflict=True, failed_checks=("e2e",),
                ),
                OpenPull(
                    number=409, title="Remember the last used workspace", url=url(web, 409), author="ines-v",
                    opened_at=ago(days=6), asked=("maya-r",),
                ),
                # Not stuck: a draft, and one whose reviewer still has time.
                OpenPull(
                    number=417, title="Try a shorter sign-up form", url=url(web, 417), author="ines-v",
                    opened_at=ago(hours=6), draft=True,
                ),
                OpenPull(
                    number=418, title="Explain the tax fields", url=url(web, 418), author="ines-v",
                    opened_at=ago(hours=2), asked=("tomas-k",),
                ),
            ),
        ),
        RepositoryRead(
            name=api,
            merged=(
                Merged(number=230, title="Retry failed webhook deliveries", url=url(api, 230), author="jon-b", merged_at=ago(hours=5)),
            ),
            open=(
                OpenPull(
                    number=221, title="Limit sign-in attempts", url=url(api, 221), author="jon-b",
                    opened_at=ago(days=9), changes_wanted_by=("maya-r",), reviewed_at=ago(days=5),
                ),
                OpenPull(
                    number=228, title="Update the database driver", url=url(api, 228), author="updates[bot]",
                    opened_at=ago(days=4), failed_checks=("integration", "unit"),
                ),
                OpenPull(
                    number=231, title="Return the total with every list", url=url(api, 231), author="tomas-k",
                    opened_at=ago(days=2), approved_by=("jon-b",), reviewed_at=ago(hours=20), mergeable=True,
                ),
            ),
        ),
        RepositoryRead(
            name=infra,
            merged=None,
            open=(
                OpenPull(
                    number=88, title="Keep backups for a month", url=url(infra, 88), author="jon-b",
                    opened_at=ago(days=5), asked=("platform (team)",),
                ),
            ),
            gaps=(Gap(what="its merged pull requests couldn't be read", reason="GitHub answered 502."),),
        ),
    )  # fmt: skip
