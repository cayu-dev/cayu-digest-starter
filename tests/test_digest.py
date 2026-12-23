"""What is new, who acts and what an opening may say, for work from any source."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from domain.digest import (
    Done,
    Gap,
    Number,
    SourceRead,
    Stuck,
    brief_facts,
    brief_problem,
    build_digest,
    waited,
    window_for,
)

NOW = datetime(2026, 1, 15, 9, 0, 0, 500, tzinfo=UTC)
HALF_DAY = timedelta(hours=12)


def _stuck(ref="T-1", why="no answer", who=("ana",), **more):
    return Stuck(ref=ref, url="u", title=f"About {ref}", why=why, who=who, since=NOW - timedelta(days=3), **more)


def _done(ref="T-9", at=NOW - timedelta(hours=1)):
    return Done(ref=ref, url="u", who=("ana",), done_at=at)


def _digest(*reads, previous=None, now=NOW):
    windows = {read.name: window_for(read.name, previous, now=now, first=now - HALF_DAY) for read in reads}
    return build_digest(reads, windows, previous, now=now)


def _refs(digest, key="done"):
    return [item["ref"] for item in digest[key]]


def test_what_is_done_is_told_once_and_never_lost():
    read = SourceRead(name="desk", done=(_done(at=NOW.replace(microsecond=0)),))
    first = _digest(read)
    assert _refs(first) == [], "What ends in the second being read is the next digest's."
    then = _digest(read, previous=first, now=NOW + HALF_DAY)
    assert _refs(then) == ["T-9"]
    assert _refs(_digest(read, previous=then, now=NOW + 2 * HALF_DAY)) == []


def test_finished_work_that_could_not_be_read_is_caught_up_later():
    first = _digest(SourceRead(name="desk"))
    gap = Gap(what="nothing", reason="502")
    second = _digest(SourceRead(name="desk", gaps=(gap,), done=None), previous=first, now=NOW + HALF_DAY)
    assert second["changed"] and second["gaps"] and second["read"] == first["read"]
    late = _done(at=NOW + timedelta(hours=1))
    assert _refs(_digest(SourceRead(name="desk", done=(late,)), previous=second, now=NOW + 2 * HALF_DAY)) == ["T-9"]


def test_finished_work_is_told_once_when_only_the_numbers_could_not_be_read():
    gap, work = Gap(what="no numbers", reason="502"), (_done(),)
    first = _digest(SourceRead(name="desk", done=work, numbers=None, gaps=(gap,)))
    then = _digest(SourceRead(name="desk", done=work), previous=first, now=NOW + HALF_DAY)
    assert (_refs(first), _refs(then)) == (["T-9"], [])


def test_the_oldest_comes_first_in_any_time_zone():
    def at(text):
        return datetime.fromisoformat(f"2026-01-15T{text}")

    done = (_done("late", at("08:00:00+00:00")), _done("early", at("09:00:00+02:00")))
    stuck = tuple(replace(_stuck(item.ref), since=item.done_at) for item in done)
    digest = _digest(SourceRead(name="desk", done=done, stuck=stuck))
    assert _refs(digest) == _refs(digest, "stuck") == ["early", "late"]


def test_what_is_in_doubt_for_now_stays_as_it_was_and_is_no_news():
    first = _digest(SourceRead(name="desk", stuck=(_stuck(),)))
    gap = Gap(what="not known yet: T-1, T-2", reason="wait", unsure=("T-1", "T-2"))
    for guess in ((), (_stuck(why="blocked", who=("ben",)),)):
        doubt = _digest(SourceRead(name="desk", stuck=guess, gaps=(gap,)), previous=first, now=NOW + HALF_DAY)
        assert [(i["why"], i["who"], i["waited"]) for i in doubt["stuck"]] == [("no answer", ["ana"], "3 days")]
        assert not doubt["changed"] and doubt["gaps"]
        after = _digest(SourceRead(name="desk", stuck=(_stuck(),)), previous=doubt, now=NOW + 2 * HALF_DAY)
        assert not after["changed"]
    # What the last digest didn't have is shown as far as it is known.
    assert _refs(_digest(SourceRead(name="desk", stuck=(_stuck("T-2"),), gaps=(gap,))), "stuck") == ["T-2"]


def test_a_source_that_is_behind_says_where_to_go_on_from():
    behind = NOW - timedelta(minutes=10)
    late = _done(at=NOW - timedelta(minutes=5))
    first = _digest(SourceRead(name="desk", done=(late,), read_to=behind))
    assert _refs(first) == []
    assert _refs(_digest(SourceRead(name="desk", done=(late,)), previous=first, now=NOW + HALF_DAY)) == ["T-9"]


def test_a_source_taken_off_the_list_and_put_back_goes_on_from_where_it_was_left():
    both = _digest(SourceRead(name="desk"), SourceRead(name="sales"))
    one = _digest(SourceRead(name="desk"), previous=both, now=NOW + timedelta(days=1))
    at = NOW + timedelta(hours=1)
    reads = [
        SourceRead(name=name, done=(_done(ref, at),))
        for name, ref in (("Sales", "S-1"), ("desk", "T-1"), ("new", "N-1"))
    ]
    # Told for the one that was away, and not for the one read meanwhile or the new one.
    assert _refs(_digest(*reads, previous=one, now=NOW + timedelta(days=5))) == ["S-1"]


def test_only_a_change_is_news():
    first = _digest(SourceRead(name="desk", stuck=(_stuck(),), numbers=(Number(name="new", count=3, usual=2),)))
    assert first["changed"]

    def after(**read):
        return _digest(SourceRead(name="desk", **read), previous=first, now=NOW + HALF_DAY)["changed"]

    assert not after(stuck=(_stuck(),), numbers=(Number(name="new", count=9, usual=2),))
    assert after(stuck=(_stuck(),), numbers=(Number(name="new", count=9, usual=2, unusual=True),))
    assert after(stuck=(_stuck(),), done=(_done(at=NOW),))
    assert after(stuck=(_stuck(),), gaps=(Gap(what="nothing", reason="502"),))
    for other in ((), (_stuck(why="blocked"),), (_stuck(who=()),), (_stuck(), _stuck("T-2"))):
        assert after(stuck=other), other


def test_who_has_the_most_comes_first_and_what_nobody_has_is_never_left_out():
    work = (
        _stuck("T-1", who=()),
        _stuck("T-2", who=("ben",)),
        _stuck("T-3", who=("ana", "ben")),
        _stuck("T-4", who=()),
    )
    people = _digest(SourceRead(name="desk", stuck=work))["people"]
    assert people == [
        {"name": "ben", "refs": ["T-2", "T-3"]},
        {"name": "ana", "refs": ["T-3"]},
        {"name": None, "refs": ["T-1", "T-4"]},
    ]


def test_the_facts_for_the_model_have_no_links_and_no_empty_titles():
    number = Number(name="new", count=9, usual=2, unusual=True)
    stuck = Stuck(ref="T-1", url="https://example.com/1", why="no answer", since=NOW - timedelta(hours=30))
    facts = brief_facts(_digest(SourceRead(name="desk", stuck=(stuck,), numbers=(number,))))
    assert facts["stuck"] == [{"ref": "T-1", "who": [], "why": "no answer", "waited": "30 hours"}]
    assert facts["numbers"] == [{"name": "new", "count": 9, "usual": 2, "unusual": True}]


@pytest.mark.parametrize(
    ("hours", "words"), [(0.5, "under an hour"), (1, "1 hour"), (47, "47 hours"), (48, "2 days"), (75, "3 days")]
)
def test_how_long_something_waited(hours, words):
    assert waited(NOW - timedelta(hours=hours), NOW) == words


def test_an_opening_that_names_what_is_not_there_is_left_out():
    gap = Gap(what="not all checks were read: example/web#7", reason="403")
    digest = _digest(
        SourceRead(name="web", stuck=(_stuck("example/web#99", why="fixes #42"), _stuck("T-481")), gaps=(gap,))
    )
    for text in (
        "See example/web#99.",
        "See (web#99) and #99.",
        "EXAMPLE/Web#99, then example/web#7.",
        "t-481 in UTF-8.",
    ):
        assert brief_problem(text, digest) is None, text
    # Other numbers, another place, a number only somebody's words have, and links.
    wrong = (
        "example/web#9999",
        "example/web#9",
        "example/api#99",
        "api#99",
        "#42",
        "T-48",
        "T-4810",
        "https://a.b",
        "WWW.x.y",
    )
    for text in wrong:
        assert brief_problem(f"See {text}.", digest), text
    # The same number in two places has to say which.
    both = digest | {"stuck": [*digest["stuck"], digest["stuck"][0] | {"ref": "example/api#99"}]}
    assert brief_problem("See #99.", both) and brief_problem("See example/api#99.", both) is None


def test_plain_numbers_as_names_do_not_make_every_number_a_name():
    digest = _digest(SourceRead(name="desk", stuck=(_stuck("48213"),)))
    assert brief_problem("48213 has waited for 30 hours.", digest) is None
