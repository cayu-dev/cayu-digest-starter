# Post the digest to Slack

Use this when the team reads Slack and won't open a page. The post is complete without a model. Cayu has the Slack client: don't write one.

## Ask first

- Which channel? A small one at first. Everyone in it will see the names of the work in every source.
- Should a digest in which nothing changed be posted? This recipe posts it, in one line: silence can look like a broken digest.
- Where will people open the page? The message links to it.
- Who can add an app to the Slack workspace? It needs a bot token with `chat:write` and `channels:history` (`groups:history` for a
  private channel), and has to be invited to the channel.

## Steps

1. In `configuration/digest.py`, add the page's address and the channel. Naming the channel is the owner's approval to post there: say so in
   the README. Add the variable and `SLACK_BOT_TOKEN` to `.env.example`.

   ```python
   #: Where people open the digest's page, for a link to it. None: no link.
   PAGE_URL: str | None = None


   def slack_channel() -> str | None:
       """The ID of the channel each digest is posted to, such as C0123456789. Unset: none is."""

       return _text("DIGEST_SLACK_CHANNEL")
   ```

2. New file `domain/slack.py`, the text. Slack reads `&`, `<` and `>` as markup, so a title could otherwise mention the whole channel.

   ```python
   """The digest as one Slack message."""

   from __future__ import annotations

   from typing import Any

   from domain.digest import Digest


   def slack_text(digest: Digest, page: str | None, limit: int) -> str:
       """What nobody has first, then who has to act, what was finished, and the numbers."""

       work = {item["ref"]: item for item in digest["stuck"]}
       same = "Nothing changed in what could be read." if digest["gaps"] else "Nothing changed since the last digest."
       lines = [] if digest["changed"] else [same]
       if digest["brief"]["text"]:
           lines.append(_safe(digest["brief"]["text"]))
       lines += [f":warning: {_safe(gap['source'])}: {_safe(gap['what'])}." for gap in digest["gaps"]]
       for person in sorted(digest["people"], key=lambda person: person["name"] is not None):
           lines.append(f"*{_safe(person['name'] or 'Nobody has it')}*")
           for item in (work[ref] for ref in person["refs"]):
               lines.append(f"• {_named(item)}: {_safe(item['why'])}, waiting {item['waited']}")
       if not digest["people"]:
           lines.append("Nothing is stuck in what could be read." if digest["gaps"] else "Nothing is stuck.")
       if digest["done"]:
           lines += ["*Shipped*", *(f"• {_named(item)}" for item in digest["done"])]
       if digest["numbers"]:
           lines += ["*Numbers*", *(f"• {_number(number)}" for number in digest["numbers"])]
       end = [f"<{page}|Open the digest>"] if page else []
       most = room = limit - sum(len(line) + 1 for line in end) - len("_9999 more lines didn't fit._\n")
       shown: list[str] = []
       for line in lines:
           if len(line) + 1 > most:
               continue  # No message has room for it, so the others go on without it.
           if len(line) + 1 > room:
               break
           room -= len(line) + 1
           shown.append(line)
       if left := len(lines) - len(shown):
           shown.append(f"_{left} more line{'' if left == 1 else 's'} didn't fit._")
       return "\n".join([*shown, *end])


   def _named(item: dict[str, Any]) -> str:
       return f"<{item['url']}|{_safe(item['ref'])}> {_safe(item['title'] or item['group'] or '')}".rstrip()


   def _number(number: dict[str, Any]) -> str:
       usual = "" if number["usual"] is None else f" (usually {number['usual']:g})"
       return f"{_safe(number['name'])}: {number['count']}{usual}{', which is unusual' if number['unusual'] else ''}"


   def _safe(text: str) -> str:
       text = " ".join(text.split()).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
       # Slack makes a link of any address, so one in somebody's title is broken up.
       return text.replace("://", ":\u200b//").replace("www.", "www\u200b.")
   ```

3. New file `integrations/slack.py`. `post_once` looks for the message before it posts, so a task that runs again doesn't
   post twice. With `update` it then brings the message up to date: the digest that is written again, and saved, can hold more than the first.

   ```python
   """Slack, through Cayu's connector: the one message a digest posts."""

   from __future__ import annotations

   from datetime import datetime
   from typing import Any

   from cayu import CayuApp
   from cayu.connections import ConnectionCallError
   from cayu.connectors.slack import (
       MAX_SINGLE_MESSAGE_CHARACTERS,
       SlackClient,
       SlackError,
       SlackLookupIncomplete,
       connections_from_environment,
       post_once,
   )

   from configuration.digest import PAGE_URL, slack_channel
   from domain.digest import Digest
   from domain.slack import slack_text


   def declare_slack(app: CayuApp) -> None:
       """Name the connection, so that Cayu Cloud can offer to bind it."""

       if slack_channel():
           app.require_connection(
               "slack",
               connectors=["slack"],
               scopes=["chat:write", "channels:history"],
               description="Post the digest to its channel.",
           )


   def connect_slack() -> SlackClient | None:
       connections = connections_from_environment()
       return None if connections is None else SlackClient(connections)


   async def post_digest(channel: str, digest: Digest, *, key: str, since: datetime) -> dict[str, Any]:
       """Post the digest once for ``key``. A failure is said on the page, and told again next time."""

       slack = connect_slack()
       if slack is None:
           return {"problem": "Slack isn't connected. The README says how to connect it."}
       text = slack_text(digest, PAGE_URL, MAX_SINGLE_MESSAGE_CHARACTERS)
       try:
           await post_once(slack, channel, text, key=key, since=since, update=True, mrkdwn=True, unfurl_links=False)
       except (SlackError, SlackLookupIncomplete, ConnectionCallError, LookupError, ValueError) as error:
           return {"problem": str(error)}
       return {"problem": None}
   ```

4. In `operations/digest.py`, import `slack_channel` and `post_digest`. In `handle_digest`, post after the line that sets `digest["preview"]`:

   ```python
       digest["sent"] = None
       if (channel := slack_channel()) and not (digest["sample"] or digest["preview"]):
           # The message can't be older than its task, so no more of the channel is read than that.
           key = f"YOUR-APPLICATION/{task.id}"
           digest["sent"] = await post_digest(channel, digest, key=key, since=task.created_at)
   ```

   Put your application's name in the key: every application on one Slack connection posts as the same bot. To stay silent when nothing
   changed, add `and digest["changed"]` to the condition.

5. A post that failed is lost for people who read only Slack, so the next digest has to go on from the last one that arrived. In `_last_task`:

   ```python
               counts = not digest.get("preview") and not (digest.get("sent") or {}).get("problem") if digest else False
               if digest and sample in (None, digest.get("sample")) and (previews or counts):
                   return task
   ```

   In `domain/saved.py`, a digest may now hold `sent`. Without this every digest would count as saved in another shape:

   ```python
   class _Sent(_Saved):
       problem: str | None
   ```

   and in `_Digest`: `sent: _Sent | None = None`.

6. In `app.py`, call `declare_slack(app)` after `declare_connection(app)`.
7. On the page (`web/src/agent/digest.tsx`), add `sent: z.object({ problem: z.string().nullable() }).nullish()` to the `digest` schema, take `sent`
   in `DigestContent`, and under the line that shows `brief.problem` add the same for `sent?.problem`, with "Not sent: " before it. Build the page.

## Test it without an account

`FakeSlack` answers as Slack does. New file `tests/test_slack.py`:

```python
"""Posting to Slack, against Cayu's fake Slack."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from cayu.connectors.slack.testing import FakeSlack

from domain.digest import Done, Gap, Number, SourceRead, Stuck, build_digest, window_for
from domain.slack import slack_text
from integrations import slack as integration

NOW = datetime(2026, 1, 15, 9, tzinfo=UTC)


def _digest(count=1):
    since = NOW - timedelta(days=3)
    stuck = [
        Stuck(ref=f"T-{n}", url="https://example.com/1", title="<!channel> see https://example.com & more", why="no answer", since=since)
        for n in range(count)
    ]
    done = Done(ref="T-9999", url="https://example.com/9", title="Solved", done_at=NOW - timedelta(hours=1))
    number = Number(name="New questions", count=14, usual=6, unusual=True)
    read = SourceRead(name="desk", stuck=tuple(stuck), done=(done,), numbers=(number,))
    window = window_for("desk", None, now=NOW, first=NOW - timedelta(hours=12))
    return build_digest([read], {"desk": window}, None, now=NOW) | {"brief": {"text": None, "problem": "No model."}}


@pytest.fixture
def fake(monkeypatch):
    slack = FakeSlack()
    slack.add_channel("team", "C1")
    monkeypatch.setattr(integration, "connect_slack", slack.client)
    return slack


def test_without_a_model_the_post_says_what_nobody_has_what_was_finished_and_the_numbers():
    text = slack_text(_digest(), None, 4000)
    for part in ("*Nobody has it*", "<https://example.com/1|T-0>", "|T-9999> Solved", "14 (usually 6), which is unusual"):
        assert part in text
    assert "<!channel>" not in text and "see https://" not in text


def test_a_long_digest_fits_and_says_what_is_missing():
    text = slack_text(_digest(300), "https://example.com", 4000)
    assert len(text) <= 4000 and "more lines didn't fit" in text and text.endswith("|Open the digest>")


def test_a_line_too_long_for_any_message_leaves_the_others():
    gap = Gap(what="not all checks were read: " + ", ".join(f"T-{n}" for n in range(1000)), reason="r")
    stuck = Stuck(ref="T-1", url="https://example.com/1", why="no answer", who=("ana",), since=NOW)
    windows = {"desk": window_for("desk", None, now=NOW, first=NOW)}
    digest = build_digest([SourceRead(name="desk", stuck=(stuck,), gaps=(gap,))], windows, None, now=NOW)
    text = slack_text(digest | {"brief": {"text": None, "problem": None}}, None, 4000)
    assert "*ana*" in text and "|T-1>" in text and text.endswith("_1 more line didn't fit._")


def test_when_its_task_runs_again_the_one_message_says_what_is_saved(fake):
    for count in (1, 2):
        sent = asyncio.run(integration.post_digest("C1", _digest(count), key="test/one", since=fake.now() - timedelta(hours=1)))
        assert sent == {"problem": None}
    [post] = fake.posts
    assert "|T-1>" in fake.channel("C1").message(post.ts)["text"] and not fake.unanswered


def test_a_refusal_is_a_problem_and_not_an_error(fake):
    fake.fail("chat.postMessage", error="not_in_channel")
    assert "not_in_channel" in asyncio.run(integration.post_digest("C1", _digest(), key="k", since=NOW))["problem"]
```

Add to `tests/test_agent.py`, which has the helpers:

```python
def test_only_the_schedule_sends_and_what_did_not_arrive_is_told_again(monkeypatch, world):
    answers = iter([{"problem": None}, {"problem": "not_in_channel"}, {"problem": None}])
    posted = []

    async def post(channel, digest, **once):
        posted.append(digest)
        return next(answers)

    monkeypatch.setenv("DIGEST_SLACK_CHANNEL", "C1")
    monkeypatch.setattr(operation, "post_digest", post)
    app, _ = _app(*["Words."] * 9)

    async def exercise():
        await _run(app, TaskCreate(task_id=FIRST_SAMPLE, type=NAME), _due("sample", datetime.now(UTC)))
        world.sources = ("desk",)
        await _run(app, TaskCreate(task_id=FIRST, type=NAME), TaskCreate(task_id="ask", type=NAME))
        assert not posted
        for name, arrives in (("a", True), ("b", False), ("c", True)):
            [digest] = await _run(app, _due(name, datetime.now(UTC)))
            # The next one goes on from here: not from one that didn't arrive.
            assert (await last_digest(app, NAME, previews=False) == digest) is arrives

    _in(app, exercise)
    assert len(posted) == 3
```

## Check with the real one

Get the owner's yes for the channel first. Before that, leave `DIGEST_SLACK_CHANNEL` out and look at the page: nothing is posted. Once it is set, the first
post comes at the next time on the schedule, not when the worker starts. Look at it on a phone. On Cayu Cloud:

```bash
uv run cayu cloud connections add slack --name team-slack --scope chat:write --scope channels:history
uv run cayu cloud connections bind slack team-slack --application YOUR_APPLICATION \
  --scope chat:write --scope channels:history
uv run cayu cloud env set DIGEST_SLACK_CHANNEL=C0123456789 --application YOUR_APPLICATION
```
