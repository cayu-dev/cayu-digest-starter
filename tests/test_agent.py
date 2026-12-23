"""Writing digests on time, once, and from where the last one stopped. The work here is made up on
the spot, so these tests hold for any source."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from cayu.evals import ScriptedModelProvider
from cayu.providers import ModelStreamEvent
from cayu.sessions import InMemorySessionStore
from cayu.tasks import (
    InMemoryTaskStore,
    TaskCreate,
    TaskQuery,
    TaskRecurrence,
    TaskStatus,
    next_occurrence,
    run_task_worker_until_idle,
)
from cayu.tasks.series import SERIES_METADATA_KEY

from app import build_app
from configuration.digest import DIGESTS
from domain.digest import SourceRead, Stuck
from domain.saved import readable
from operations import digest as operation
from operations.digest import ensure_schedules, first_task, handle_digest, last_digest, run_worker, write_digest

NOW = datetime(2026, 1, 15, 9, 0, 0, 500, tzinfo=UTC)
NAME = next(iter(DIGESTS))
FIRST, FIRST_SAMPLE = first_task(NAME, sample=False), first_task(NAME, sample=True)


def _read(name, now):
    stuck = Stuck(ref="T-1", url="u", title="A question", why="no answer", who=("ana",), since=now - timedelta(days=3))
    return SourceRead(name=name, stuck=(stuck,))


class World:
    """What there is to read. ``sources`` is empty for the made-up company."""

    def __init__(self):
        self.sources = ()
        self.windows = []

    def names(self):
        return self.sources

    async def read(self, windows, now):
        self.windows.append(windows)
        return [_read(name, now) for name in windows]


@pytest.fixture(autouse=True)
def world(monkeypatch):
    world = World()
    monkeypatch.delenv("DIGEST_MONTHLY_BUDGET_USD", raising=False)
    monkeypatch.setattr(operation, "source_names", world.names)
    monkeypatch.setattr(operation, "read_sources", world.read)
    monkeypatch.setattr(operation, "sample_reads", lambda now: [_read("sample", now)])
    return world


def _app(*texts, store=None):
    replies = [[ModelStreamEvent.text_delta(t), ModelStreamEvent.completed({"finish_reason": "stop"})] for t in texts]
    provider = ScriptedModelProvider(replies)
    app = build_app(provider=provider, session_store=InMemorySessionStore(), task_store=store or InMemoryTaskStore())
    return app, provider


async def _work(app):
    await run_task_worker_until_idle(app, app.task_store, handle_digest, worker_id="w", query=TaskQuery(type=NAME))


def _due(name, at):
    """A task as the schedule queues it. One without this is what a person asked for."""

    occurrence = {SERIES_METADATA_KEY: {"series_id": NAME, "occurrence_at": at.isoformat()}}
    return TaskCreate(task_id=name, type=NAME, metadata=occurrence)


async def _run(app, *tasks):
    """Queue each task and run it, one after another; what each one left."""

    for task in tasks:
        await app.task_store.create_task(task)
        await _work(app)
    return [(await app.task_store.load_task(task.task_id)).result for task in tasks]


async def _kept(app, name, result):
    """Make ``result`` what a finished task left."""

    await app.task_store.create_task(TaskCreate(task_id=name, type=NAME))
    task = await app.task_store.claim_task("w", TaskQuery(type=NAME))
    await app.task_store.complete_task(task.id, result)


def _in(app, exercise):
    async def run():
        async with app:
            return await exercise()

    return asyncio.run(run())


def test_the_first_digest_is_written_at_once_with_an_opening():
    app, provider = _app("ana has T-1.")

    async def exercise():
        await ensure_schedules(app)
        await _work(app)
        return await last_digest(app, NAME)

    digest = _in(app, exercise)
    assert digest["sample"] and digest["changed"] and digest["stuck"]
    assert digest["brief"] == {"text": "ana has T-1.", "problem": None}
    assert len(provider.requests) == 1 and not provider.requests[0].tools


def test_the_first_digest_and_one_a_person_asks_for_are_previews_the_schedule_covers_again(world):
    world.sources = ("desk",)
    app, _ = _app("One.", "Two.", "Three.", "Four.")
    now = datetime.now(UTC)

    async def exercise():
        found = await _run(
            app, TaskCreate(task_id=FIRST, type=NAME), _due("a", now), TaskCreate(task_id="ask", type=NAME)
        )
        # Written later than the schedule's next one is due: it still doesn't stand in for that one.
        found += await _run(app, _due("b", datetime.now(UTC)))
        return found, await last_digest(app, NAME, previews=False)

    (first, a, asked, b), last = _in(app, exercise)
    assert [digest["preview"] for digest in (first, a, asked, b)] == [True, False, True, False]
    assert first["since"] < a["at"] and a["changed"], "The first one took nothing from the first scheduled one."
    assert asked["since"] == b["since"] == a["at"] and last == b


def test_the_first_digest_on_the_schedule_covers_what_a_preview_showed_however_late_it_is(world):
    world.sources = ("desk",)
    app, _ = _app()

    async def exercise():
        await ensure_schedules(app)
        started = (await app.task_store.load_task(FIRST)).created_at
        for number, late in enumerate((timedelta(), timedelta(hours=9), timedelta(days=6))):
            await write_digest(app, NAME, str(number), now=started + late)
        [first, *later] = [windows["desk"].since for windows in world.windows]
        assert first < started and later == [first] * 2
        # A source that is added later starts before the last scheduled digest, whenever it is read.
        [told] = await _run(app, _due("a", datetime.now(UTC)))
        world.sources, now = ("desk", "sales"), datetime.now(UTC)
        for late in (timedelta(hours=1), timedelta(days=6)):
            await write_digest(app, NAME, "more", now=now + late)
        [*_, one, two] = world.windows
        assert one["sales"].since == two["sales"].since < datetime.fromisoformat(told["at"]) == two["desk"].since

    _in(app, exercise)


def test_a_digest_of_another_shape_counts_as_none(world):
    """The first thing people do with a template is to change what a digest holds."""

    world.sources = ("desk",)
    app, _ = _app("One.", "Two.")

    async def exercise():
        await ensure_schedules(app)
        [digest] = await _run(app, _due("a", datetime.now(UTC)))
        assert readable(digest) and await last_digest(app, NAME) == digest
        old = digest | {"read": {"desk": {"merged": NOW.isoformat()}}, "gaps": [{"repository": "desk"}]}
        for number, result in enumerate((old, {**digest, "extra": 1}, {"brief": None})):
            await _kept(app, f"old-{number}", result)
            assert not readable(result) and await last_digest(app, NAME) is None
            again = await write_digest(app, NAME, "again", now=datetime.now(UTC))
            assert again["changed"] and readable(again)
        # It starts before the last one, not months ago when the agent first ran.
        late = datetime.now(UTC) + timedelta(days=90)
        told = (await app.task_store.load_task("old-2")).model_copy(update={"completed_at": late})
        start = late - operation._interval(NAME, late)
        assert await operation._first_since(app, NAME, told, late + timedelta(days=30)) == start

    _in(app, exercise)


@pytest.mark.parametrize("missed", [timedelta(minutes=1), timedelta(days=5)])
def test_what_was_due_on_made_up_work_never_counts_as_the_first_real_digest(monkeypatch, world, missed):
    monkeypatch.setattr(operation, "worker_until_idle_requested", lambda: True)
    down = -missed
    store = InMemoryTaskStore(clock=lambda: datetime.now(UTC) + down)
    app, _ = _app("One.", "Two.", "Three.", store=store)

    async def exercise():
        nonlocal down
        now = datetime.now(UTC)
        await ensure_schedules(app)
        made_up = (await store.load_task_series(NAME)).series
        await store.delete_task_series(NAME)
        due = TaskRecurrence(every_seconds=86400, start_at=now - missed)
        await store.save_task_series(made_up.model_copy(update={"recurrence": due}))
        down = timedelta()  # The worker is back, with the accounts connected.
        world.sources = ("desk",)
        await run_worker(app, None)
        assert (await last_digest(app, NAME))["preview"], "The owner sees one first."
        assert await last_digest(app, NAME, sample=False, previews=False) is None
        state = await store.load_task_series(NAME)
        assert (await store.load_task(state.next_task_id)).available_at > now
        await ensure_schedules(app)
        assert (await store.load_task_series(NAME)).revision == state.revision

    _in(app, exercise)


def test_nothing_new_calls_no_model(world):
    world.sources = ("desk",)
    app, provider = _app("One.", "Never asked for.")

    async def exercise():
        await _kept(app, "one", await write_digest(app, NAME, "one", now=NOW))
        return await write_digest(app, NAME, "two", now=NOW + timedelta(minutes=5))

    second = _in(app, exercise)
    assert not second["changed"] and second["brief"] == {"text": None, "problem": None} and second["stuck"]
    assert len(provider.requests) == 1


def test_without_a_model_the_digest_stands_and_the_opening_is_still_owed(monkeypatch, world):
    monkeypatch.delenv("CAYU_PROVIDER", raising=False)
    world.sources = ("desk",)
    bare = build_app(session_store=InMemorySessionStore(), task_store=InMemoryTaskStore())
    app, _ = _app("Now there is a model.")

    async def exercise():
        async with bare:
            first = await write_digest(bare, NAME, "one", now=NOW)
        await _kept(app, "one", first)
        return first, await write_digest(app, NAME, "two", now=NOW + timedelta(hours=1))

    first, second = _in(app, exercise)
    assert first["stuck"] and first["brief"] == {"text": None, "problem": operation.NO_MODEL}
    assert not second["changed"] and second["brief"]["text"] == "Now there is a model."


def test_the_made_up_company_is_shown_whole_each_time():
    """So that a change to the guidance or the code can be seen by running it again."""

    app, _ = _app("One.", "Two.")
    first, second = _in(app, lambda: _run(app, *(TaskCreate(task_id=name, type=NAME) for name in ("one", "two"))))
    assert first["changed"] and second["changed"] and second["brief"]["text"] == "Two."


def test_written_again_for_the_same_facts_the_model_is_not_asked_again():
    app, provider = _app("Once.", "Other facts.", "Another digest.")

    async def exercise():
        later = NOW + timedelta(seconds=30)
        first = [await write_digest(app, NAME, "task", now=now) for now in (NOW, later)]
        return first, await write_digest(app, NAME, "other", now=NOW)

    (first, again), other = _in(app, exercise)
    assert first["brief"] == again["brief"] and other["brief"]["text"] == "Other facts." and len(provider.requests) == 2


def test_an_opening_with_a_name_that_is_not_there_is_not_shown():
    app, _ = _app("See T-2.")
    brief = _in(app, lambda: write_digest(app, NAME, "one", now=NOW))["brief"]
    assert brief["text"] is None and "T-2" in brief["problem"]


def test_the_schedule_is_saved_once_and_follows_its_constant(monkeypatch, world):
    app, _ = _app()

    async def exercise():
        store = app.task_store
        await ensure_schedules(app)
        first = await store.load_task_series(NAME)
        await ensure_schedules(app)
        same = await store.load_task_series(NAME)
        monkeypatch.setitem(DIGESTS, NAME, {**DIGESTS[NAME], "schedule": "0 9 * * MON"})
        assert await store.load_task(FIRST_SAMPLE) and not await store.load_task(FIRST)
        world.sources = ("desk",)
        await ensure_schedules(app)
        assert await store.load_task(FIRST)
        return first, same, await store.load_task_series(NAME)

    first, same, moved = _in(app, exercise)
    assert first.revision == same.revision < moved.revision
    assert moved.series.recurrence.cron == "0 9 * * MON"


def test_missed_digests_become_one():
    app, _ = _app("Everything.", "Not asked for.")
    now = datetime.now(UTC)
    late = [_due("morning", now - timedelta(hours=9)), _due("evening", now - timedelta(minutes=5))]
    morning, evening = _in(app, lambda: _run(app, *late))
    assert morning["brief"]["text"] == "Everything." and evening == {"told_already": True}


def test_a_digest_whose_worker_died_is_written_again_and_the_schedule_goes_on(monkeypatch):
    late = timedelta()
    store = InMemoryTaskStore(ownership_clock=lambda: datetime.now(UTC) + late)
    app, _ = _app("Written after all.", store=store)
    monkeypatch.setattr(operation, "worker_until_idle_requested", lambda: True)

    async def exercise():
        nonlocal late
        await ensure_schedules(app)
        task = await store.claim_task("dead", TaskQuery(type=NAME))
        await store.mark_claimed_task_execution_started(task.id, "dead", task.lease_expires_at)
        late = timedelta(minutes=10)
        ended = await run_worker(app, None)
        return await store.load_task(task.id), await last_digest(app, NAME), ended

    task, digest, ended = _in(app, exercise)
    assert (task.status, task.restart_count) == (TaskStatus.COMPLETED, 1)
    assert digest["brief"]["text"] == "Written after all." and ended.next_available_at is not None


def test_a_digest_goes_on_from_the_last_real_one_whatever_was_written_in_between(monkeypatch, world):
    app, _ = _app(*(["Words."] * 9))
    monkeypatch.setattr(operation, "_interval", lambda name, now: timedelta(hours=12))

    async def exercise():
        last, now = None, NOW
        for number, kind in enumerate(("sample", "real", "sample", "sample", "real", "real")):
            now += timedelta(days=3)
            world.sources = ("desk",) if kind == "real" else ()
            for idle in range(12):
                await _kept(app, f"idle-{number}-{idle}", {"series_paused": True})
            digest = await write_digest(app, NAME, f"digest-{number}", now=now)
            await _kept(app, f"digest-{number}", digest)
            assert digest["sample"] is (kind == "sample") and await last_digest(app, NAME) == digest
            known = last if kind == "real" else None
            since = datetime.fromisoformat(known["at"]) if known else (now - timedelta(hours=12)).replace(microsecond=0)
            assert digest["since"] == since.isoformat()
            if kind == "real":
                assert world.windows[-1]["desk"].since == since
                last = digest

    _in(app, exercise)


def test_each_digest_has_its_own_guidance_schedule_and_place_to_go_on_from(monkeypatch, world, tmp_path):
    """One more entry in DIGESTS and its guidance file is all a second digest needs."""

    (tmp_path / "leads.md").write_text("Write for the leads.", encoding="utf-8")
    monkeypatch.setitem(DIGESTS, "leads", {"schedule": "0 16 * * FRI", "guidance": str(tmp_path / "leads.md")})
    monkeypatch.setattr(operation, "worker_until_idle_requested", lambda: True)
    world.sources = ("desk",)
    app, provider = _app("One.", "Two.", "Three.")

    async def exercise():
        await run_worker(app, None)
        found = [await last_digest(app, name) for name in (NAME, "leads")]
        await _kept(app, "one", found[0] | {"preview": False})
        assert await last_digest(app, "leads", previews=False) is None
        return found, (await app.task_store.load_task_series("leads")).series.recurrence.cron

    found, cron = _in(app, exercise)
    assert {digest["brief"]["text"] for digest in found} == {"One.", "Two."} and cron == "0 16 * * FRI"
    assert ["Write for the leads." in str(request) for request in provider.requests].count(True) == 1


@pytest.mark.parametrize("name", DIGESTS)
def test_each_schedule_comes_round(name):
    assert next_occurrence(operation._recurrence(name, NOW), NOW) is not None, "It names a day that never comes."


@pytest.mark.parametrize(
    ("schedule", "timezone", "match"), [("hourly", "UTC", "cron"), ("0 8 * * *", "Mars/Olympus", "timezone")]
)
def test_a_schedule_that_cannot_be_used_stops_the_worker(monkeypatch, schedule, timezone, match):
    monkeypatch.setitem(DIGESTS, NAME, {**DIGESTS[NAME], "schedule": schedule})
    monkeypatch.setattr(operation, "TIMEZONE", timezone)
    app, _ = _app()
    with pytest.raises(ValueError, match=match):
        _in(app, lambda: run_worker(app, None))


def test_an_opening_the_budget_stopped_says_so(monkeypatch):
    monkeypatch.setenv("DIGEST_MONTHLY_BUDGET_USD", "5")
    app, provider = _app("Never asked for.")
    # The scripted model has no price, so the budget can't be kept and it isn't called.
    problem = _in(app, lambda: write_digest(app, NAME, "one", now=NOW))["brief"]["problem"]
    assert "udget" in problem and "pricing" in problem and not provider.requests
