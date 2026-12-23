"""One digest from what was read: what was done, what is stuck, who needs to act, and any numbers.

Nothing here knows where the facts come from: every source hands over a ``SourceRead``. A digest is
a plain JSON object of the shape in `domain/saved.py`, kept as its task's result, and the next one goes
on from it."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

Digest = dict[str, Any]


@dataclass(frozen=True, kw_only=True)
class Item:
    #: How people name it, such as example/web#12 or T-481. No two pieces of work share one.
    ref: str
    url: str
    #: None when a title may hold something the readers shouldn't see.
    title: str | None = None
    #: The project, topic or area it belongs to.
    group: str | None = None
    #: Who did it or, when it is stuck, who it waits for. Empty: nobody has it.
    who: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class Done(Item):
    done_at: datetime


@dataclass(frozen=True, kw_only=True)
class Stuck(Item):
    why: str
    #: Since when it waits, which is often later than when it was opened.
    since: datetime


@dataclass(frozen=True, kw_only=True)
class Number:
    name: str
    count: int
    #: What it is on other days, if the source knows.
    usual: float | None = None
    #: Far enough from usual to be news. The source decides, by a rule its owner chose.
    unusual: bool = False


@dataclass(frozen=True, kw_only=True)
class Gap:
    """Something that couldn't be read, or not in full: never shown as "nothing found"."""

    what: str
    reason: str
    #: The refs of work it leaves in doubt only for now. What the last digest said of that work stands,
    #: and the gap is no news.
    unsure: tuple[str, ...] = ()


@dataclass(frozen=True, kw_only=True)
class SourceRead:
    """One source as it was read. None is a list that couldn't be, with its gap."""

    name: str
    done: tuple[Done, ...] | None = ()
    stuck: tuple[Stuck, ...] | None = ()
    numbers: tuple[Number, ...] | None = ()
    gaps: tuple[Gap, ...] = ()
    #: Where the next digest goes on from, when that isn't the end of the window.
    read_to: datetime | None = None


@dataclass(frozen=True)
class Window:
    """What one digest covers of a source: from ``since`` up to, and without, ``until``."""

    since: datetime
    until: datetime


def window_for(source: str, previous: Digest | None, *, now: datetime, first: datetime) -> Window:
    """From where the previous digest left this source, or from ``first`` for a new one."""

    # Whole seconds, as most services' times are: what ends in this second is the next digest's.
    until = now.replace(microsecond=0)
    read = (previous or {}).get("read", {}).get(source.lower())
    return Window(datetime.fromisoformat(read) if read else first.replace(microsecond=0), until)


def build_digest(
    reads: Iterable[SourceRead], windows: Mapping[str, Window], previous: Digest | None, *, now: datetime
) -> Digest:
    done, stuck, numbers, gaps = [], [], [], []
    before = {item["ref"]: item for item in (previous or {}).get("stuck", ())}
    # Where a source was left is kept while it is off the list.
    read: dict[str, str] = dict((previous or {}).get("read", {}))
    for source in reads:
        window = windows[source.name]
        # Only finished work is caught up later: a number is about its own digest's time.
        read_to = window.since if source.done is None else source.read_to or window.until
        read[source.name.lower()] = read_to.isoformat()
        for item in source.done or ():
            if window.since <= item.done_at < read_to:
                done.append(_item(item) | {"done_at": item.done_at.isoformat()})
        unsure = {ref for gap in source.gaps for ref in gap.unsure} & before.keys()
        for ref in sorted(unsure):
            stuck.append(before[ref] | {"waited": waited(datetime.fromisoformat(before[ref]["since"]), now)})
        for item in source.stuck or ():
            if item.ref in unsure:
                continue
            stuck.append(
                _item(item) | {"why": item.why, "since": item.since.isoformat(), "waited": waited(item.since, now)}
            )
        numbers += [
            {"name": number.name, "count": number.count, "usual": number.usual, "unusual": number.unusual}
            for number in source.numbers or ()
        ]
        gaps += [
            {"source": source.name, "what": gap.what, "reason": gap.reason, "unsure": list(gap.unsure)}
            for gap in source.gaps
        ]
    # As times, not as text: two sources can write them in different time zones.
    done.sort(key=lambda item: datetime.fromisoformat(item["done_at"]))
    stuck.sort(key=lambda item: datetime.fromisoformat(item["since"]))
    digest: Digest = {
        "at": now.replace(microsecond=0).isoformat(),
        "since": previous["at"] if previous else min(window.since for window in windows.values()).isoformat(),
        "read": read,
        "done": done,
        "stuck": stuck,
        "people": _people(stuck),
        "numbers": numbers,
        "gaps": gaps,
    }
    unusual = any(number["unusual"] for number in numbers)
    digest["changed"] = bool(done) or unusual or _standing(digest) != _standing(previous or {})
    return digest


def _item(item: Item) -> dict[str, Any]:
    return {"ref": item.ref, "url": item.url, "title": item.title, "group": item.group, "who": list(item.who)}


def _people(stuck: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Who has to act on what, the one with the most first. Last, with no name, what nobody has."""

    waiting: dict[str | None, list[str]] = {}
    for item in stuck:
        for name in item["who"] or [None]:
            waiting.setdefault(name, []).append(item["ref"])
    ordered = sorted(waiting.items(), key=lambda entry: (entry[0] is None, -len(entry[1]), (entry[0] or "").lower()))
    return [{"name": name, "refs": refs} for name, refs in ordered]


def _standing(digest: Mapping[str, Any]) -> tuple[dict[str, Any], set[Any]]:
    """What stands from digest to digest: if none of it moved, there is nothing to tell."""

    return (
        {item["ref"]: (item["why"], item["who"]) for item in digest.get("stuck", ())},
        {(gap["source"], gap["what"]) for gap in digest.get("gaps", ()) if not gap["unsure"]},
    )


def waited(since: datetime, now: datetime) -> str:
    """How long something has waited, in words: hours at first, then days."""

    hours = (now - since) // timedelta(hours=1)
    count, unit = (hours // 24, "day") if hours >= 48 else (hours, "hour")
    return "under an hour" if hours < 1 else f"{count} {unit}{'' if count == 1 else 's'}"


def brief_facts(digest: Digest) -> dict[str, Any]:
    """What the model is given: the digest without links and times it has no use for."""

    def told(item: dict[str, Any]) -> dict[str, Any]:
        return {key: item[key] for key in ("ref", "title", "group") if item[key]} | {"who": item["who"]}

    return {
        "done": [told(item) for item in digest["done"]],
        "stuck": [told(item) | {"why": item["why"], "waited": item["waited"]} for item in digest["stuck"]],
        "numbers": digest["numbers"],
        "could_not_read": [{key: gap[key] for key in ("source", "what", "reason")} for gap in digest["gaps"]],
    }


def brief_problem(text: str, digest: Digest) -> str | None:
    """Why an opening can't be shown: it names work the digest doesn't have, or carries a link,
    which only text in someone's title could have put there."""

    refs = {item["ref"].lower() for key in ("done", "stuck") for item in digest[key]}
    refs |= {named.lower() for gap in digest["gaps"] for named in re.findall(r"[\w./-]+#\d+", gap["what"])}
    # Work is named like example/web#12, or as this digest's own names go: with T-481 in it, T-9 is one too.
    kinds = {re.escape(kind) for ref in refs if "#" not in ref and (kind := ref.rstrip("0123456789")) not in ("", ref)}
    pattern = "|".join([r"[\w./-]*#\d+", *(rf"(?<!\w){kind}\d+" for kind in sorted(kinds))])

    def known(named: str) -> bool:
        if named in refs or "/" in named or "#" not in named:
            return named in refs
        # "#12" or "web#12" is clear only when one piece of work ends that way.
        ending = named if named.startswith("#") else f"/{named}"
        return sum(ref.endswith(ending) for ref in refs) == 1

    unknown = [named for named in re.findall(pattern, text, re.I) if not known(named.lower())]
    if unknown:
        return f"The opening named {', '.join(dict.fromkeys(unknown))}, which isn't in this digest, so it was left out."
    if "://" in text or "www." in text.lower():
        return "The opening contained a link, so it was left out."
    return None
