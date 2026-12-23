"""What the digests read. Everything else takes what `read_sources` returns, wherever it came from,
so a digest that reads something else needs other lines here and in no other file of `operations/`."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from datetime import datetime

from configuration.digest import repositories
from domain.digest import SourceRead, Window
from domain.pulls import source_read
from integrations.github import connect, read_repository


def source_names() -> tuple[str, ...]:
    """The name of each source to read. None: nothing is set, and the made-up company in `sample/`
    stands in. Settings that can't be used raise an error."""

    if names := repositories():
        connect()
    return names


async def read_sources(windows: Mapping[str, Window], now: datetime) -> list[SourceRead]:
    github = connect()
    found = await asyncio.gather(*(read_repository(github, name, window) for name, window in windows.items()))
    return [source_read(repository, now) for repository in found]
