"""What the owner sets. The constants are edited here; what differs between one place it runs and
another (what to read, the budget and the keys) comes from the environment: see `.env.example`."""

from __future__ import annotations

import os
import re
from decimal import Decimal, InvalidOperation

#: Each digest: when it is written (minute, hour, day of the month, month, day of the week, in
#: TIMEZONE) and the file its opening is written by. The name is also its task's and its agent's.
DIGESTS = {
    "digest": {"schedule": "0 8,17 * * *", "guidance": "guidance.md"},
}
TIMEZONE = "UTC"

#: Free days, which don't count as working days: Monday is 0, and other days are like "2026-12-25".
WEEKEND = (5, 6)
DAYS_OFF: tuple[str, ...] = ()
#: How many working days a reviewer has before a pull request counts as stuck. The made-up company's
#: number, not advice: ask your team for theirs.
REVIEW_DAYS = 1
#: The project each repository belongs to, shown beside its work. One that isn't here has none.
PROJECTS = {"example/web": "Web app", "example/api": "Web app", "example/infra": "Hosting"}

_REPOSITORY = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")


def _text(name: str) -> str | None:
    return os.environ.get(name, "").strip() or None


def repositories() -> tuple[str, ...]:
    """The repositories to read. Unset: the made-up company in `sample/`. Half set is an error, so that
    nobody takes made-up work for their own."""

    name = "DIGEST_REPOSITORIES"
    text = _text(name)
    found = [part for part in re.split(r"[\s,]+", text or "") if part]
    for repository in found:
        if not _REPOSITORY.fullmatch(repository):
            raise ValueError(f"{name} takes repositories as owner/name, not {repository!r}.")
    if text and not found:
        raise ValueError(f"{name} is set, but names no repository, such as example/web.")
    return tuple({repository.lower(): repository for repository in found}.values())


def monthly_budget() -> Decimal | None:
    """The most all digests together may spend on model calls in a calendar month. Unset: no limit."""

    text = _text("DIGEST_MONTHLY_BUDGET_USD")
    if text is None:
        return None
    try:
        amount = Decimal(text)
    except InvalidOperation:
        amount = Decimal(0)
    if not amount.is_finite() or amount <= 0:
        raise ValueError("DIGEST_MONTHLY_BUDGET_USD must be an amount in dollars, such as 10.")
    return amount
