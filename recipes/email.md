# Send the digest by email

Use this for people who don't use your chat tool: a team that lives in its inbox, or a client, a board or founders who should see less.

## Ask first

- Who gets it? The list comes from the owner's settings only, never from the data.
- Are they outside the team? Then they get the outsiders' text below: counts, with no name, title or link in it.
- Which mail service do they have? One with an HTTPS API that takes an idempotency key is best. The example uses SMTP, which every
  service has. A host may block SMTP's ports.
- Is it Microsoft 365? It takes SMTP on port 587, and is turning sign-in with a password off by default: an administrator has to allow it for
  the mailbox, and Microsoft plans to remove it. Read its current documentation first. If it isn't allowed, use a service with an API.
- Should it come when nothing changed? This recipe sends it, so that silence means something is wrong.

## Steps

1. In `configuration/digest.py`. Naming the readers is the owner's approval to write to them: say so in the README. Add the variable to
   `.env.example`, with `MAIL_HOST`, `MAIL_USER`, `MAIL_PASSWORD` and `MAIL_FROM`. `MAIL_HOST` is like `mail.example.com`, for port 465, or
   `mail.example.com:587`. Port 587 begins with STARTTLS; 465 and every other port are encrypted from the start.

   ```python
   def mail_to() -> tuple[str, ...]:
       """Who each digest is sent to, separated by commas. Unset: nobody."""

       return tuple(part.strip() for part in (_text("DIGEST_MAIL_TO") or "").split(",") if part.strip())
   ```

2. New file `domain/mail.py`. Keep the text you need and delete the other. Both are complete without a model. It is plain text, so a title
   can't hide where a link goes.

   ```python
   """The digest as plain text for an email."""

   from __future__ import annotations

   from collections import Counter
   from typing import Any

   from domain.digest import Digest


   def team_text(digest: Digest) -> str:
       same = "Nothing changed in what could be read." if digest["gaps"] else "Nothing changed since the last digest."
       parts = [] if digest["changed"] else [same]
       parts += [digest["brief"]["text"]] if digest["brief"]["text"] else []
       parts += [f"Not read: {gap['source']}: {gap['what']}." for gap in digest["gaps"]]
       stuck = [f"{_who(i)}: {_named(i)}\n  {i['why']}, waiting {i['waited']}\n  {i['url']}" for i in digest["stuck"]]
       done = [f"{_named(item)}\n  {item['url']}" for item in digest["done"]]
       numbers = [_number(number) for number in digest["numbers"]]
       for title, lines in (("Stuck", stuck), ("Shipped", done), ("Numbers", numbers)):
           if lines:
               parts.append("\n".join([title, *(f"- {line}" for line in lines)]))
       return "\n\n".join(parts)


   def outside_text(digest: Digest) -> str:
       """For people outside the team. Names, titles, links and the model's words never get in here,
       since anyone can write a title and the opening names people. Groups and numbers do."""

       seen = "Nothing we could check" if digest["gaps"] else "Nothing"
       lines = [_count(digest["done"], "finished") or f"{seen} was finished."]
       lines.append(_count(digest["stuck"], "held up") or f"{seen} is held up.")
       if digest["stuck"]:
           lines.append(f"The longest wait is {digest['stuck'][0]['waited']}.")
       lines += [_number(number) for number in digest["numbers"] if number["unusual"]]
       if digest["gaps"]:
           lines.append("Not everything could be checked, so something may be missing here.")
       return "\n".join(lines)


   def _count(items: list[dict[str, Any]], what: str) -> str | None:
       groups = Counter(item["group"] or "other work" for item in items).most_common()
       return f"{len(items)} {what}: {', '.join(f'{count} in {name}' for name, count in groups)}." if items else None


   def _who(item: dict[str, Any]) -> str:
       return ", ".join(item["who"]) or "Nobody has it"


   def _named(item: dict[str, Any]) -> str:
       return " ".join(f"{item['ref']} {item['title'] or item['group'] or ''}".split())


   def _number(number: dict[str, Any]) -> str:
       return f"{number['name']}: {number['count']}" + ("" if number["usual"] is None else f" (usually {number['usual']:g})")
   ```

3. New file `integrations/mail.py`:

   ```python
   """One plain email, over SMTP."""

   from __future__ import annotations

   import asyncio
   import hashlib
   import json
   import os
   import smtplib
   import ssl
   from email.message import EmailMessage
   from email.utils import formatdate, make_msgid, parseaddr
   from typing import Any

   from cayu.tasks import TaskSteps, TaskStepUnresolved

   from domain.digest import Digest


   def send(to: tuple[str, ...], text: str) -> None:
       message = EmailMessage()
       sender = os.environ["MAIL_FROM"]
       # To the sender itself: the readers are named only to the mail server, so none sees the others' addresses.
       message["Subject"], message["From"], message["To"] = "Team digest", sender, sender
       message["Date"] = formatdate()
       message["Message-ID"] = make_msgid(domain=parseaddr(sender)[1].rpartition("@")[2])
       message.set_content(text)
       # Without a context of its own, smtplib would hand the password to any server that answers.
       trusted = ssl.create_default_context()
       # Apart, because the certificate is for the name without the port.
       host, _, port = os.environ["MAIL_HOST"].partition(":")
       with _connect(host, int(port or 465), trusted) as server:
           server.login(os.environ["MAIL_USER"], os.environ["MAIL_PASSWORD"])
           # It raises only when everybody was refused. One who was refused is a failure too.
           if refused := server.send_message(message, to_addrs=to):
               raise smtplib.SMTPRecipientsRefused(refused)


   def _connect(host: str, port: int, trusted: ssl.SSLContext) -> smtplib.SMTP:
       if port != 587:
           return smtplib.SMTP_SSL(host, port, timeout=60, context=trusted)
       server = smtplib.SMTP(host, port, timeout=60)
       try:
           # It raises when the server has no STARTTLS, so the password never goes out unencrypted.
           server.starttls(context=trusted)
       except BaseException:
           server.close()
           raise
       return server


   async def mail_digest(steps: TaskSteps, to: tuple[str, ...], digest: Digest, text: str) -> dict[str, Any]:
       """Send it at most once. Mail can't be looked up or taken back, so when a worker was lost while
       sending, it isn't sent again. Its content comes with the next digest."""

       told = _fingerprint(digest)

       async def act(claim: Any) -> dict[str, Any]:
           await asyncio.to_thread(send, to, text)
           # Not the digest itself: what a step keeps has to be small, and a digest can be long.
           return {"sent": told}

       try:
           step = await steps.act_once("mail", act)
       except TaskStepUnresolved:
           return {"problem": "The email may not have been sent: the worker stopped while sending it."}
       except (OSError, smtplib.SMTPException, KeyError, ValueError) as error:
           return {"problem": f"The email didn't reach everyone: {type(error).__name__}."}
       if step["sent"] != told:
           return {"problem": "An earlier version of it went out before the worker stopped. What is new comes with the next one."}
       return {"problem": None}


   def _fingerprint(digest: Digest) -> str:
       """The same for the same facts, however much later they are read again."""

       stuck = [{key: value for key, value in item.items() if key != "waited"} for item in digest["stuck"]]
       facts = [digest["done"], stuck, digest["numbers"], digest["gaps"]]
       return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()
   ```

   If the service has an API with an idempotency key, call that in `send`, with the task's id as the key.

4. In `operations/digest.py`, import `task_steps` from `cayu.tasks`, `mail_to`, `mail_digest` and your text. In `handle_digest`, after the line
   that sets `digest["preview"]`:

   ```python
       digest["sent"] = None
       if (to := mail_to()) and not (digest["sample"] or digest["preview"]):
           steps = task_steps(app.task_step_store, task)
           digest["sent"] = await mail_digest(steps, to, digest, team_text(digest))
   ```

5. Do steps 5 and 7 of [slack.md](slack.md): the next digest goes on from the last one that arrived, and the page says what went wrong.
   When one address was refused, everybody gets that content again with the next digest, until the address is put right or taken out.
   If you post to Slack too, keep one `sent` with the first problem of the two. Then both channels hear again what one of them missed.

## Test it without an account

New file `tests/test_mail.py`:

```python
"""The email's two texts, that it is sent once and encrypted, and that nobody is left out unseen."""

import asyncio
import json
import ssl
from datetime import UTC, datetime, timedelta

import pytest
from cayu.tasks import TASK_STEP_RESULT_MAX_BYTES, InMemoryTaskStepStore, InMemoryTaskStore, TaskCreate, TaskQuery, task_steps

from domain.digest import Done, SourceRead, Stuck, build_digest, window_for
from domain.mail import outside_text, team_text
from integrations import mail

NOW = datetime(2026, 1, 15, 9, tzinfo=UTC)


def _digest(now=NOW, finished=1):
    since = NOW - timedelta(days=3)
    stuck = Stuck(ref="T-1", url="https://example.com/1", title="Ask Rosa", group="Shop", who=("ana",), why="ana is away", since=since)
    done = [
        Done(ref=f"T-{n}", url=f"https://example.com/{n}", group="Shop", who=("ben",), done_at=NOW - timedelta(hours=1))
        for n in range(2, 2 + finished)
    ]
    window = window_for("desk", None, now=now, first=NOW - timedelta(hours=12))
    digest = build_digest([SourceRead(name="desk", stuck=(stuck,), done=tuple(done))], {"desk": window}, None, now=now)
    return digest | {"brief": {"text": "ana has T-1.", "problem": None}}


def test_the_team_sees_the_work_and_outsiders_only_counts():
    assert all(part in team_text(_digest()) for part in ("ana has T-1.", "ana: T-1 Ask Rosa", "https://example.com/2"))
    outside = outside_text(_digest())
    assert outside == "1 finished: 1 in Shop.\n1 held up: 1 in Shop.\nThe longest wait is 3 days."


def _send_each(monkeypatch, send, *digests):
    """The same task with each digest in turn, as when its worker was lost before it was saved."""

    async def exercise():
        monkeypatch.setattr(mail, "send", send)
        store = InMemoryTaskStore()
        await store.create_task(TaskCreate(task_id="one", type="digest"))
        steps = task_steps(InMemoryTaskStepStore(), await store.claim_task("w", TaskQuery(type="digest")))
        return [(await mail.mail_digest(steps, ("a@example.com",), digest, "Hello"))["problem"] for digest in digests]

    return asyncio.run(exercise())


def test_it_is_sent_once_and_what_was_new_by_the_second_try_is_told_again(monkeypatch):
    sent = []

    def send(to, text):
        sent.append(text)

    # Read again later, with nothing new in it.
    assert _send_each(monkeypatch, send, _digest(), _digest(NOW + timedelta(hours=5))) == [None, None]
    assert len(sent) == 1
    first, second = _send_each(monkeypatch, send, _digest(), _digest(finished=2))
    assert first is None and "earlier version" in second and len(sent) == 2


def test_a_very_long_digest_is_sent_once_and_is_no_problem(monkeypatch):
    sent, long = [], _digest(finished=3000)
    assert len(json.dumps(long)) > TASK_STEP_RESULT_MAX_BYTES
    assert _send_each(monkeypatch, lambda to, text: sent.append(text), long, long) == [None, None] and len(sent) == 1


def test_a_doubtful_try_is_a_problem_and_not_repeated(monkeypatch):
    sent = []

    def breaks(to, text):
        sent.append(text)
        raise OSError

    assert all(_send_each(monkeypatch, breaks, _digest(), _digest())) and len(sent) == 1


@pytest.mark.parametrize("refused", [{}, {"b@example.com": (550, b"No such mailbox")}])
@pytest.mark.parametrize(("host", "port"), [("mail.example.com", 465), ("mail.example.com:2465", 2465), ("mail.example.com:587", 587)])
def test_it_is_encrypted_shows_no_reader_and_one_refused_is_a_problem(monkeypatch, host, port, refused):
    done = []

    def trust(context):
        assert context.check_hostname and context.verify_mode is ssl.CERT_REQUIRED
        done.append("encrypted")

    class Server:
        def __init__(self, host, at, timeout, context=None):
            assert (host, at) == ("mail.example.com", port)
            if context:
                trust(context)

        def starttls(self, context):
            trust(context)

        def __enter__(self):
            return self

        def __exit__(self, *error):
            pass

        def login(self, user, password):
            done.append("signed in")

        def send_message(self, message, to_addrs):
            assert to_addrs == ("a@example.com", "b@example.com") and message["To"] == "digest@example.com"
            assert not any(reader in message.as_string() for reader in to_addrs)
            assert message["Date"] and message["Message-ID"].endswith("@example.com>")
            return refused

    monkeypatch.setenv("MAIL_HOST", host)
    monkeypatch.setenv("MAIL_FROM", "digest@example.com")
    for name in ("MAIL_USER", "MAIL_PASSWORD"):
        monkeypatch.setenv(name, "made-up")
    monkeypatch.setattr(mail.smtplib, "SMTP" if port == 587 else "SMTP_SSL", Server)

    async def exercise():
        store = InMemoryTaskStore()
        await store.create_task(TaskCreate(task_id="one", type="digest"))
        steps = task_steps(InMemoryTaskStepStore(), await store.claim_task("w", TaskQuery(type="digest")))
        return await mail.mail_digest(steps, ("a@example.com", "b@example.com"), _digest(), "Hello")

    assert bool(asyncio.run(exercise())["problem"]) is bool(refused)
    assert done == ["encrypted", "signed in"]
```

Add the test that [slack.md](slack.md) adds to `tests/test_agent.py`, with `mail_digest` in place of `post_digest`, `DIGEST_MAIL_TO` for the
channel, `async def post(steps, to, digest, text)` that returns `next(answers)`, and
`monkeypatch.setattr(operation, "task_steps", lambda store, task: None)`, since the app in these tests keeps no steps.

## Check with the real one

Send the first one to the owner only: it comes at the next time on the schedule. Look at it on a phone and in the spam folder. This recipe was tested against a
made-up server only, not with a real mail service. Add the others after their
yes. On Cayu Cloud, set the password with `cayu cloud env set MAIL_PASSWORD --secret --value-file FILE --application NAME`, and check
that the mail host can be reached from there.
