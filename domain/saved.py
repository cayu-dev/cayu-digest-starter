"""The shape of a saved digest. The page has the same one, in `web/src/agent/digest.tsx`.

When you change what `build_digest` makes, change it here too. A digest saved before that no longer
fits, and `readable` says so: it then counts as none, for the worker and for the page."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, ValidationError


class _Saved(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class _Item(_Saved):
    ref: str
    url: str
    title: str | None
    group: str | None
    who: list[str]


class _Done(_Item):
    done_at: str


class _Stuck(_Item):
    why: str
    since: str
    waited: str


class _Person(_Saved):
    name: str | None
    refs: list[str]


class _Number(_Saved):
    name: str
    count: int
    usual: float | None
    unusual: bool


class _Gap(_Saved):
    source: str
    what: str
    reason: str
    unsure: list[str]


class _Brief(_Saved):
    text: str | None
    problem: str | None


class _Digest(_Saved):
    at: str
    since: str
    read: dict[str, str]
    done: list[_Done]
    stuck: list[_Stuck]
    people: list[_Person]
    numbers: list[_Number]
    gaps: list[_Gap]
    changed: bool
    sample: bool
    preview: bool = False
    brief: _Brief


def readable(result: object) -> bool:
    try:
        _Digest.model_validate(result)
    except ValidationError:
        return False
    return True
