# Add an action a person approves

Use this when the digest should do something about what it found: remind a reviewer, assign work nobody has,
close what is long dead. Your code prepares the exact action, a person approves or denies it in the
Inbox, and only then does it run. No model decides anything here.

The example comments on a pull request that has waited for a review for a week.

## Ask first

- Which one action would save the most time? Start with one.
- Who approves it? Everyone who can open the agent's page can decide in its Inbox, unless a role limits them.
- When is it worth asking? A rule that asks too often gets approved without being read.
- May the agent's key write there? This one needs `issues: write` on those repositories, or
  `pull_requests: write`.

## Steps

1. In `configuration/digest.py`, the rule's number, which the owner chooses:

   ```python
   #: Ask whether to remind the reviewers after a pull request has waited for this many days.
   REMIND_AFTER_DAYS = 7
   ```

2. New file `tools/remind.py`, the action. `comment_once` looks for its comment first, so running it again is safe.

   ```python
   """Reminds the reviewers of one pull request, once a person has approved it."""

   from __future__ import annotations

   from typing import Any

   from cayu import Tool, ToolContext, ToolEffect, ToolResult, ToolSpec
   from cayu.connectors.github import GitHubError, Marker, comment_once
   from cayu.runtime import ExecutionProfileBehaviorIdentity

   from integrations.github import connect


   class Remind(Tool):
       spec = ToolSpec(
           name="remind",
           description="Comment on one pull request that it waits for a review.",
           effect=ToolEffect.IDEMPOTENT,
           input_schema={
               "type": "object",
               "properties": {
                   "repository": {"type": "string", "maxLength": 200},
                   "number": {"type": "integer"},
                   "text": {"type": "string", "maxLength": 1000},
               },
               "required": ["repository", "number", "text"],
               "additionalProperties": False,
           },
           execution_profile_identity=ExecutionProfileBehaviorIdentity(
               name="remind", behavior_version="1", implementation_version="1"
           ),
           max_terminal_payload_bytes=16 * 1024,
       )

       async def run(self, ctx: ToolContext, args: dict[str, Any]) -> ToolResult:
           gh = connect(write=True)
           if gh is None:
               return ToolResult(content="GitHub isn't connected.", is_error=True)
           try:
               await comment_once(
                   gh, args["repository"], args["number"], args["text"], Marker("digest:remind"), login=await gh.login()
               )
           except (GitHubError, ValueError) as error:
               return ToolResult(content=str(error), is_error=True)
           return ToolResult(content=f"Commented on {args['repository']}#{args['number']}.")
   ```

3. In `policies/tools.py`, in place of its "Unused" line:

   ```python
   """What a person has to approve."""

   from cayu.tools import AlwaysRequireApprovalToolPolicy

   def approval() -> AlwaysRequireApprovalToolPolicy:
       # A reminder nobody answered in three days is out of date, so approving it then does nothing.
       return AlwaysRequireApprovalToolPolicy(tools=["remind"], expires_in_seconds=3 * 24 * 3600)
   ```

   Build it in a function: `cayu check` refuses a policy that is made when the module is imported.

4. New file `policies/review.py`. Without it the Inbox names the tool, but not what it will write and where.

   ```python
   """What a person sees before they approve: the exact comment, not only the tool's name."""

   import os
   import secrets

   from cayu.approvals import HumanReviewPolicy, ToolArgumentReview

   from configuration.settings import configured_public_authority_alias_codec
   from configuration.storage import LOCAL_DATABASE_PATH

   SHOWN = {"remind": ("repository", "number", "text")}


   def build_review_policy() -> HumanReviewPolicy:
       """The key ties an approval to what was shown. Cayu Cloud gives one. Elsewhere it is a file in
       `data/`, which the page and the worker share."""

       if configured_public_authority_alias_codec() is not None:
           return ToolArgumentReview(SHOWN)
       return ToolArgumentReview(SHOWN, binding_key=_local_key())


   def _local_key() -> bytes:
       path = LOCAL_DATABASE_PATH.with_name("review.key")
       path.parent.mkdir(parents=True, exist_ok=True)
       if not path.exists():
           # Written whole under another name first: the page and the worker may start together.
           mine = path.with_name(f"review.key.{os.getpid()}")
           mine.write_bytes(secrets.token_bytes(32))
           mine.chmod(0o600)
           try:
               os.link(mine, path)
           except FileExistsError:
               pass
           mine.unlink()
       return path.read_bytes()
   ```

   In `app.py`, pass `human_review_policy=build_review_policy()` to `CayuApp`.

   In `policies/budgets.py`, give the asking a price of zero. Without one, Cayu can't check it against a monthly budget, and nobody is asked:

   ```python
       asking = ModelPrice.fixed(
           provider_name="cayu-tool-dispatch", model="tool-proposal", input_per_million=0, output_per_million=0, match="exact"
       )
       prices = default_price_book().with_prices(asking)
       return BudgetPolicy(limits=(BudgetLimit.usd(amount, scope="app", window=month, pricing=prices),))
   ```

5. In `agents/registration.py`, register it as a proposal tool. The model is never offered one: only your code can
   raise it. `cayu check` lists it with the agent's tools all the same, so in `tests/test_application.py` expect
   exactly `remind` there. The test that no request to the model carries a tool stays as it is.

   ```python
           app.register_agent(
               agent.model_copy(update={"name": name, "system_prompt": prompt}),
               model_slot=slot,
               tools=[],
               proposal_tools=[Remind()],
               tool_policy=approval(),
           )
   ```

6. In `operations/digest.py`, ask, with `count` from `itertools` and `ToolCallProposalStatus` from `cayu.approvals`. Call it from `handle_digest` after the line that sets `digest["preview"]`:

   ```python
   async def ask_to_remind(app: CayuApp, task_type: str, digest: Digest) -> None:
       """Ask once for each pull request, however many digests it is in."""

       oldest = datetime.fromisoformat(digest["at"]) - timedelta(days=REMIND_AFTER_DAYS)
       for item in digest["stuck"]:
           if digest["sample"] or digest["preview"] or item["why"] != "waiting for a review":
               continue
           if datetime.fromisoformat(item["since"]) > oldest:
               continue
           for attempt in count():
               session_id = f"remind-{hashlib.sha256(item['ref'].encode()).hexdigest()[:32]}-{attempt}"
               asked = await app.read_tool_call_proposal(session_id)
               # Once the budget is spent Cayu stops before it asks anybody. Only then is it asked again.
               if asked is None or asked.approval_id or asked.status is not ToolCallProposalStatus.UNSETTLED:
                   break
           if asked is not None:
               continue  # Asked already. A person's no stands.
           repository, number = item["ref"].rsplit("#", 1)
           arguments = {
               "repository": repository,
               "number": int(number),
               # No date: the reviewer may have been asked later than `since`, which GitHub's list doesn't say.
               "text": "This still waits for a review.",
           }
           await app.propose_tool_call(task_type, "remind", arguments, session_id=session_id)
   ```

7. In `integrations/github.py`, the client refuses every write. Give it a second one that may:

   ```python
   WRITE = {**READ, "issues": "write"}


   def connect(*, write: bool = False) -> GitHubClient | None:
       """None when GitHub isn't connected. The client that reads refuses every write."""

       connections = connections_from_environment(permissions=WRITE if write else READ)
       return None if connections is None else GitHubClient(connections, read_only=not write)
   ```

   In `declare_connection`, use `WRITE`. Say in the README and `SECURITY.md` what the agent may do now.

8. In `README.md`, `AGENTS.md` and the first lines of `.env.example`, start the page with this in place of `cayu serve --dev`, which signs
   nobody in, so that nobody can approve (the Inbox answers 403). It signs you in, on this machine only:

   ```bash
   uv run --env-file .env cayu serve --identity-proxy --as you --role admin
   ```

   Say there too that the page and the worker need the same `.env`: with another monthly budget in one of
   them, an approval is refused (409, `profile_changed`).

Whoever changes what `Remind` does raises its `behavior_version`: what was asked before is then refused, not carried out in the new way.

## Test it without an account

This is the whole path. New file `tests/test_remind.py`:

```python
"""A reminder is asked for once, and sent only when a person approves."""

from datetime import UTC, datetime, timedelta
from html import unescape

import pytest
from cayu.connectors.github.testing import FakeGitHub
from cayu.evals import ScriptedModelProvider
from cayu.server import AuthenticatedAccess, ServerConfig, create_server
from cayu.server.auth import AuthContext
from cayu.sessions import InMemorySessionStore
from cayu.tasks import InMemoryTaskStore
from fastapi import Request
from fastapi.testclient import TestClient

from app import build_app
from configuration.digest import DIGESTS
from operations import digest as operation
from operations.digest import ask_to_remind
from tools import remind

NOW = datetime(2026, 1, 15, 9, tzinfo=UTC)


async def _signed_in(request: Request) -> AuthContext:
    return AuthContext(subject="ana", claims={"role": "admin"})


@pytest.mark.parametrize(("decision", "comments"), [("approve", 1), ("deny", 0)])
def test_a_reminder_is_asked_for_once_and_sent_only_when_approved(monkeypatch, decision, comments):
    monkeypatch.setenv("DIGEST_MONTHLY_BUDGET_USD", "5")
    monkeypatch.setattr(operation, "REMIND_AFTER_DAYS", 7)
    fake = FakeGitHub()
    fake.add_repository("example/web")
    fake.add_pull("example/web", 1)
    monkeypatch.setattr(remind, "connect", lambda write: fake.client())
    since = (NOW - timedelta(days=8)).isoformat()
    waiting = {"ref": "example/web#1", "why": "waiting for a review", "since": since}
    digest = {"at": NOW.isoformat(), "sample": False, "preview": False, "stuck": [waiting]}
    name, provider = next(iter(DIGESTS)), ScriptedModelProvider([])
    app = build_app(provider=provider, session_store=InMemorySessionStore(), task_store=InMemoryTaskStore())
    # As the Inbox does it: read what is asked, then decide on what was read.
    server = create_server(app, config=ServerConfig(access=AuthenticatedAccess(dependency=_signed_in)))
    with TestClient(server) as inbox:
        for _ in range(2):
            inbox.portal.call(ask_to_remind, app, name, digest)
        [item] = inbox.get("/api/inbox").json()["items"]
        review = inbox.get(f"/api/sessions/{item['session_id']}/human-review", params={"purpose": app.human_review_purpose})
        assert "example/web" in unescape(review.text) and not fake.writes()
        asked = inbox.portal.call(app.read_tool_call_proposal, item["session_id"])
        answer = {key: getattr(asked, key) for key in ("session_id", "approval_id", "tool_round_id", "tool_call_id")}
        answer |= {"decision": decision, "review_reference": review.json()["reference"]}
        assert inbox.post("/api/tool-approvals/resolve", json=answer).status_code == 200
        inbox.portal.call(ask_to_remind, app, name, digest)
        assert not inbox.get("/api/inbox").json()["items"], "Asked once, whatever the answer was."
    assert len(fake.writes()) == comments and not provider.requests
```

## Check with the real one

Use a pull request of your own in a repository where a stray comment bothers nobody. Look at it in the Inbox
before you approve: is it clear what will happen, and where? The server runs the approved action, so it needs the same keys as
the worker. A request made before you changed the code or `guidance.md` can be refused when it is approved:
`uv run --no-sync cayu guide long-running` ("Approval without a model turn") shows how to ask again.

## Let some through without asking

Only when people have approved the same kind many times and never said no. Give `register_agent` a `ToolPolicy` of your own that allows exactly those
calls by their arguments, such as one repository, and hands every other call to `approval()`. Tell the owner the risks: nobody sees the action before it
happens, and a mistake in the rule repeats at every digest. Never let a model or a title decide which calls qualify.
