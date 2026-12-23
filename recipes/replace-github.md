# Read something else than GitHub

Use this when the work isn't in GitHub at all. The example puts a help desk in its place, with an API that is made up: for yours, change the rule, the
paths and the names of the fields. For a tracker or a chat channel, read [another-source.md](another-source.md) as well.

## Ask first

- What is one piece of work called (`#48213`, `T-481`, a deal's name), and which states mean that it waits on you? Since when does it count?
- Ask for three real examples of "stuck", and turn each into a test. Who has to act on each?
- What was finished: a list of it, or a number for each topic? What is more than usual?
- What may not leave the service? Do [leaving-things-out.md](leaving-things-out.md) from the start.
- Can they make a key that only reads? If it can't be limited, tell them so.

Read the service's own current API documentation before you write a request. If Cayu has a connector for it, use that:
`uv run --no-sync python -c "import cayu.connectors, os; print(os.listdir(cayu.connectors.__path__[0]))"`.

## Steps

1. In `configuration/digest.py`, delete `repositories`, `_REPOSITORY`, `PROJECTS`, `REVIEW_DAYS` and `import re`, and `WEEKEND` and `DAYS_OFF` if no rule needs them.
   Add what to read, and the owner's numbers:

   ```python
   #: A ticket is stuck once it has waited on us for more than this many hours, weekends included.
   HOURS, VIP_HOURS = 24, 4


   def help_desk() -> str | None:
       """The help desk's address. Unset: the made-up company in `sample/`."""

       url = _text("DIGEST_HELP_DESK_URL")
       if url and not url.startswith("https://"):
           raise ValueError("DIGEST_HELP_DESK_URL must start with https://.")
       return url
   ```

2. New file `domain/tickets.py`, the rule, without I/O:

   ```python
   """Which tickets are stuck, and which topics have more new ones than usual."""

   from __future__ import annotations

   from collections import Counter
   from dataclasses import dataclass
   from datetime import datetime, timedelta

   from configuration.digest import HOURS, VIP_HOURS
   from domain.digest import Number, Stuck


   @dataclass(frozen=True, kw_only=True)
   class Ticket:
       number: int
       url: str
       topic: str
       vip: bool
       owner: str | None
       waiting_since: datetime


   def stuck(ticket: Ticket, now: datetime) -> Stuck | None:
       hours = VIP_HOURS if ticket.vip else HOURS
       if now - ticket.waiting_since <= timedelta(hours=hours):
           return None
       return Stuck(
           ref=f"#{ticket.number}",
           url=ticket.url,
           group=ticket.topic,
           who=(ticket.owner,) if ticket.owner else (),
           why=f"{'a vip customer' if ticket.vip else 'the customer'} waits for us",
           since=ticket.waiting_since,
       )


   def new_by_topic(new: list[str], earlier: list[list[str]]) -> tuple[Number, ...]:
       """``earlier`` holds the same days in earlier weeks. Unusual: at least 5, and twice as many as then."""

       before = Counter(topic for week in earlier for topic in week)
       return tuple(
           Number(
               name=f"New: {topic}",
               count=count,
               usual=(usual := round(before[topic] / len(earlier), 1)),
               unusual=count >= 5 and count >= 2 * usual,
           )
           for topic, count in Counter(new).most_common()
       )
   ```

3. New file `integrations/help_desk.py`. It only reads, follows every page, and turns a failure into a gap. No customer and no subject gets past `_ticket`.

   ```python
   """The help desk: what a digest reads of it. It sends GET requests only."""

   from __future__ import annotations

   import json
   import os
   from datetime import datetime, timedelta
   from typing import Any

   from cayu.connections import ConnectionCallError, ConnectionClient, LocalConnections, LocalSlot

   from domain.digest import Gap, Number, SourceRead, Window
   from domain.tickets import Ticket, new_by_topic, stuck

   NAME = "Help desk"
   WEEKS = 4


   class HelpDeskError(Exception):
       pass


   #: The last three: an answer that isn't JSON, such as a page about maintenance, or lacks a field.
   UNREADABLE = (ConnectionCallError, HelpDeskError, ValueError, KeyError, TypeError)


   def _reason(error: Exception) -> str:
       # Only our own words: the others could repeat a ticket.
       known = isinstance(error, (ConnectionCallError, HelpDeskError))
       return str(error) if known else "The help desk's answer wasn't in the form we know."


   def connect(url: str) -> ConnectionClient:
       key = os.environ.get("HELP_DESK_TOKEN", "").strip()
       return LocalConnections({"desk": LocalSlot(url, {"authorization": f"Bearer {key}"} if key else {})})


   async def read_help_desk(desk: ConnectionClient, window: Window, now: datetime) -> SourceRead:
       gaps: list[Gap] = []
       waiting, numbers = None, None
       try:
           tickets = [_ticket(found) for found in await _tickets(desk, status="open")]
           waiting = tuple(found for ticket in tickets if (found := stuck(ticket, now)))
       except UNREADABLE as error:
           gaps.append(Gap(what="open tickets couldn't be read", reason=_reason(error)))
       try:
           solved = await _tickets(desk, solved_from=window.since, solved_to=window.until)
           # The same days in earlier weeks, so that a Monday is compared with Mondays.
           weeks = [timedelta(weeks=n) for n in range(WEEKS + 1)]
           new, *earlier = [await _topics(desk, window.since - ago, window.until - ago) for ago in weeks]
           numbers = (Number(name="Solved", count=len(solved)), *new_by_topic(new, earlier))
       except UNREADABLE as error:
           gaps.append(Gap(what="solved and new tickets couldn't be counted", reason=_reason(error)))
       # What was solved is only counted here, so a count that failed is caught up by the next digest.
       read_to = window.since if numbers is None else None
       return SourceRead(name=NAME, stuck=waiting, numbers=numbers, gaps=tuple(gaps), read_to=read_to)


   async def _topics(desk: ConnectionClient, since: datetime, until: datetime) -> list[str]:
       return [found["topic"] or "No topic" for found in await _tickets(desk, created_from=since, created_to=until)]


   async def _tickets(desk: ConnectionClient, **asked: Any) -> list[dict[str, Any]]:
       found: list[dict[str, Any]] = []
       query = {key: value.isoformat() if isinstance(value, datetime) else value for key, value in asked.items()}
       page: int | None = 1
       while page is not None:
           answer = await desk.request("desk", "GET", "/tickets", query=query | {"page": str(page)})
           if answer.status != 200:
               # Never its body: that could repeat a ticket.
               raise HelpDeskError(f"The help desk answered {answer.status}.")
           data = json.loads(answer.body)
           found += data["tickets"]
           page = data["next_page"]
       return found


   def _ticket(found: dict[str, Any]) -> Ticket:
       return Ticket(
           number=found["id"],
           url=found["url"],
           topic=found["topic"] or "No topic",
           vip=found["vip"],
           owner=found["assignee"],
           waiting_since=datetime.fromisoformat(found["waiting_since"]),
       )
   ```

4. Replace `operations/sources.py`. This is where the rest of the program meets your source:

   ```python operations/sources.py
   """What the digests read. Everything else takes what `read_sources` returns, wherever it came from."""

   from __future__ import annotations

   from collections.abc import Mapping
   from datetime import datetime

   from configuration.digest import help_desk
   from domain.digest import SourceRead, Window
   from integrations.help_desk import NAME, connect, read_help_desk


   def source_names() -> tuple[str, ...]:
       """The name of each source to read. None: the made-up company in `sample/` stands in."""

       return (NAME,) if help_desk() else ()


   async def read_sources(windows: Mapping[str, Window], now: datetime) -> list[SourceRead]:
       return [await read_help_desk(connect(help_desk() or ""), windows[NAME], now)]
   ```

5. Replace `sample/team.py`, with a ticket in each state the owner described, and one thing that couldn't be read:

   ```python sample/team.py
   """A made-up day at the help desk. Every name and number is invented."""

   from __future__ import annotations

   from datetime import datetime, timedelta

   from domain.digest import Gap, Number, SourceRead
   from domain.tickets import Ticket, new_by_topic, stuck


   def sample_reads(now: datetime) -> list[SourceRead]:
       def ticket(number: int, topic: str, owner: str | None, hours: int, vip: bool = False) -> Ticket:
           url, since = f"https://example.com/tickets/{number}", now - timedelta(hours=hours)
           return Ticket(number=number, url=url, topic=topic, vip=vip, owner=owner, waiting_since=since)

       tickets = [
           ticket(481, "Battery", "Tiago", 6, vip=True),
           ticket(466, "Delivery", "Rita", 51),
           ticket(472, "Battery", None, 26),
           ticket(485, "Delivery", "Rita", 11),  # Not stuck yet.
       ]
       new = new_by_topic(["Battery"] * 11 + ["Delivery"] * 9, [["Battery"] * 3 + ["Delivery"] * 9] * 4)
       return [
           SourceRead(
               name="Help desk",
               stuck=tuple(found for one in tickets if (found := stuck(one, now))),
               numbers=(Number(name="Solved", count=33), *new),
               gaps=(Gap(what="tickets sent by phone couldn't be read", reason="It answered 502."),),
           )
       ]
   ```

6. Delete `integrations/github.py`, `domain/pulls.py`, `tests/test_github.py`, `tests/test_pulls.py`, and in `app.py` the import and the call of
   `declare_connection`. Keep `tests/test_agent.py`, `test_digest.py`, `test_working_days.py`, `test_application.py` and `test_web_app.py` as they are: they
   hold for any source. (Without a rule in working days, `domain/working_days.py` and its test can go.)
7. In `prompts/agent.py`, say in `TASK` what the facts are: what "done", "stuck", "group" and each number mean here, and leave out what your
   source never hands over. In `RULES`, change the example of a "ref". Rewrite `guidance.md` with its headings kept.
8. In `evals/agent.py`, rewrite `CASES` and `BRIEF`, and `evals/private/expected-output.json` with them: who has to act, what nobody has, the unusual
   number, what wasn't read. `sealed` in `evals/private/held-out.toml` names one of the cases. A case with a title of its own needs a source that hands
   over titles in `done`; without any, take that part out of `CASES` and `_request`.
9. On the page, change the words at the top of `web/src/agent/digest.tsx`, `description` in `web/src/agent/index.tsx` and, in `web/e2e/smoke.spec.ts`, the two lines that
   look for a pull request. The page hides nothing that is empty: take out the section for `done` if your source has none. Build it.
10. In `.env.example`, `README.md`, `SECURITY.md` and `pyproject.toml`, say what is read now and which key it needs. Then look for what is left:

    ```bash
    git grep -niE "github|pull request|repositor" -- ':!web/src/kit' ':!web/static' ':!*lock*' ':!.github' ':!LICENSE' ':!recipes'
    ```

## Test it without an account

Give `LocalConnections` an `httpx.MockTransport`. New file `tests/test_help_desk.py`:

```python
"""Which tickets are stuck, and reading them, against made-up answers."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cayu.connections import LocalConnections, LocalSlot

from domain import tickets
from domain.digest import Window
from integrations.help_desk import read_help_desk
from operations.sources import source_names

NOW = datetime(2026, 1, 15, 9, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _choices(monkeypatch):
    monkeypatch.setattr(tickets, "HOURS", 24)
    monkeypatch.setattr(tickets, "VIP_HOURS", 4)


def _ticket(number, hours=30, **facts):
    since = (NOW - timedelta(hours=hours)).isoformat()
    base = {"id": number, "url": "https://example.com/1", "topic": "Battery", "vip": False, "assignee": "Rita"}
    return base | {"waiting_since": since, "subject": "Rosa Marlowe's bike", "customer": "Rosa Marlowe"} | facts


def _read(answer):
    def handler(request):
        assert request.method == "GET"
        return answer(dict(request.url.params))

    slot = LocalSlot("https://desk.test", {"authorization": "test"})
    desk = LocalConnections({"desk": slot}, transport=httpx.MockTransport(handler))
    return asyncio.run(read_help_desk(desk, Window(NOW - timedelta(days=1), NOW), NOW))


def _page(*tickets, more=None):
    return httpx.Response(200, content=json.dumps({"tickets": tickets, "next_page": more}))


def test_every_page_is_read_each_rule_applies_and_no_customer_gets_through():
    def answer(asked):
        if "status" in asked:
            first = [_ticket(1), _ticket(2, hours=20), _ticket(3, hours=5, vip=True)]
            return _page(*first, more=2) if asked["page"] == "1" else _page(_ticket(4, assignee=None))
        this_week = asked.get("created_from", "").startswith("2026-01-14")
        return _page(*[_ticket(n) for n in range(6 if this_week else 2)])

    read = _read(answer)
    assert [(item.ref, item.who) for item in read.stuck] == [("#1", ("Rita",)), ("#3", ("Rita",)), ("#4", ())]
    assert [(n.name, n.count, n.usual, n.unusual) for n in read.numbers] == [
        ("Solved", 2, None, False),
        ("New: Battery", 6, 2.0, True),
    ]
    assert "Rosa" not in repr(read)


def test_what_cannot_be_read_is_a_gap_and_the_rest_stands():
    read = _read(lambda asked: _page(_ticket(1)) if "status" in asked else httpx.Response(503, text="Rosa Marlowe"))
    assert len(read.stuck) == 1 and read.numbers is None and read.read_to == NOW - timedelta(days=1)
    assert "503" in read.gaps[0].reason and "Rosa" not in repr(read)


@pytest.mark.parametrize("body", ["<html>Rosa Marlowe</html>", "null", '{"tickets": [{"waiting_since": "Rosa"}], "next_page": null}'])
def test_an_answer_in_another_form_is_a_gap_too(body):
    read = _read(lambda asked: httpx.Response(200, text=body))
    assert read.stuck is None and "wasn't in the form" in read.gaps[0].reason and "Rosa" not in repr(read)


def test_half_a_setting_is_an_error(monkeypatch):
    monkeypatch.setenv("DIGEST_HELP_DESK_URL", "desk.example.com")
    with pytest.raises(ValueError, match="DIGEST_HELP_DESK_URL"):
        source_names()
```

## Check with the real one

With the owner's yes and their key in `.env`: run it once. The first digest is a preview, so nothing is sent. Compare the counts with what the service itself shows for
the same filter, and check one piece of work of each kind with the owner. Try a wrong key, and see the gap on the page. On Cayu Cloud, have them save the key in a
file, and set it with `uv run cayu cloud env set HELP_DESK_TOKEN --secret --value-file KEY_FILE --application YOUR_APPLICATION`. Deploy, and check there that the service can
be reached.
