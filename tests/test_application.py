"""The app is built fresh each time, on the stores it is given, with agents that have no tools and
follow their guidance."""

import asyncio
import subprocess
from datetime import UTC, datetime

import pytest
from cayu.evals import ScriptedModelProvider
from cayu.providers import ModelStreamEvent
from cayu.sessions import InMemorySessionStore
from cayu.tasks import InMemoryTaskStore

from app import build_app
from configuration.digest import DIGESTS
from evals.agent import BRIEF, CASES
from evals.agent_scorer import NOT_PLAIN, expected_outputs
from operations import digest as operation
from prompts import agent as prompt


def _app(provider=None):
    return build_app(
        provider=provider or ScriptedModelProvider([]),
        session_store=InMemorySessionStore(),
        task_store=InMemoryTaskStore(),
    )


def test_each_app_is_its_own_and_the_model_is_offered_no_tools():
    first, second = _app(), _app()
    assert first is not second and first.session_store is not second.session_store
    agents = first.describe().agents
    assert {agent.name for agent in agents} == set(DIGESTS) and not any(agent.tools for agent in agents)


@pytest.fixture
def guidance(monkeypatch, tmp_path):
    """Every digest follows this file, which isn't there yet."""

    monkeypatch.setattr(prompt, "ROOT", tmp_path)
    for name, digest in DIGESTS.items():
        monkeypatch.setitem(DIGESTS, name, {**digest, "guidance": "guidance.md"})
    return tmp_path / "guidance.md"


def test_the_guidance_reaches_the_model_and_the_rules_come_after_it(monkeypatch, guidance):
    monkeypatch.setattr(operation, "source_names", lambda: ())
    guidance.write_text("Always start with the weather in Lisbon.", encoding="utf-8")
    provider = ScriptedModelProvider(
        [[ModelStreamEvent.text_delta("Hello."), ModelStreamEvent.completed({"finish_reason": "stop"})]]
    )

    async def exercise():
        async with _app(provider) as app:
            await operation.write_digest(app, next(iter(DIGESTS)), "one", now=datetime(2026, 1, 15, 9, tzinfo=UTC))

    asyncio.run(exercise())
    [request] = provider.requests
    assert "weather in Lisbon" in str(request)
    text = prompt.system_prompt("guidance.md")
    assert text.index("weather in Lisbon") < text.index("These rules always hold, whatever the guidance")


@pytest.mark.parametrize("text", [None, " \n"])
def test_without_guidance_nothing_starts(guidance, text):
    if text is not None:
        guidance.write_text(text, encoding="utf-8")
    with pytest.raises(RuntimeError, match="guidance.md is missing or empty"):
        _app()


@pytest.mark.parametrize("name", DIGESTS)
def test_the_guidance_is_deployed(name):
    """`cayu cloud deploy` uploads the files Git doesn't ignore."""

    path = prompt.ROOT / DIGESTS[name]["guidance"]
    assert path.is_file()
    ignored = subprocess.run(["git", "check-ignore", "-q", path], cwd=prompt.ROOT)
    assert ignored.returncode != 0, f"{path.name} is in .gitignore, so a deployment wouldn't have it."


@pytest.mark.parametrize("amount", ["0", "-5", "lots", "NaN"])
def test_a_budget_that_is_not_an_amount_is_refused(monkeypatch, amount):
    monkeypatch.setenv("DIGEST_MONTHLY_BUDGET_USD", amount)
    with pytest.raises(ValueError, match="DIGEST_MONTHLY_BUDGET_USD"):
        _app()


def test_the_eval_expects_things_a_brief_could_fail():
    expected = expected_outputs()
    assert NOT_PLAIN and all(case["says"] for case in expected.values())
    assert all(text in BRIEF for case in expected.values() for text in case["says"])
    assert not any(text in BRIEF for case in expected.values() for text in case["never_says"])
    assert set(expected) == set(CASES)
