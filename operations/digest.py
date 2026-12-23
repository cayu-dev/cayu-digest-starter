"""Writing a digest: read the sources, work out the facts, add the words, show it.

`cayu worker digest` writes each one in `configuration/digest.py` on its schedule. The digest is its
task's result, which the web page and the next digest read, so there is no database of its own."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

from cayu import CayuApp, EventType, Message, RunRequest
from cayu.sessions import RunOnceSessionNotFinished, run_once
from cayu.tasks import (
    Task,
    TaskCreate,
    TaskMisfirePolicy,
    TaskQuery,
    TaskRecurrence,
    TaskSeries,
    TaskStatus,
    complete_managed_task,
    next_occurrence,
    run_task_worker,
    run_task_worker_until_idle,
    series_task_handler,
    task_occurrence,
    worker_until_idle_requested,
)
from cayu.tasks.cloud_worker_exits import cloud_worker_id

from configuration.digest import DIGESTS, TIMEZONE, monthly_budget
from domain.digest import Digest, brief_facts, brief_problem, build_digest, window_for
from domain.saved import readable
from operations.sources import read_sources, source_names
from sample.team import sample_reads

NO_MODEL = "No model is connected, so this digest has no opening. The README says how to connect one."


def first_task(name: str, *, sample: bool) -> str:
    """The digest written as soon as the agent first runs, so that nobody waits for the schedule to
    see one: once for the made-up company, and once for the real one."""

    return f"{name}-first-sample" if sample else f"{name}-first"


async def write_digest(app: CayuApp, name: str, key: str, *, now: datetime) -> Digest:
    """The digest ``name`` up to ``now``. ``key`` names this one, so that written again after a lost
    worker it finds the words it already has for the same facts."""

    sources = source_names()
    sample = () if sources else sample_reads(now)
    # The made-up company's never goes on from an earlier one, so that each run shows all of it.
    told = None if sample else await _last_task(app, name, sample=False, previews=False)
    previous = told.result if told and readable(told.result) else None

    first = now - _interval(name, now) if sample else await _first_since(app, name, told, now)
    windows = {
        source: window_for(source, previous, now=now, first=first)
        for source in sources or [read.name for read in sample]
    }
    reads = sample or await read_sources(windows, now)

    digest = build_digest(reads, windows, previous, now=now)
    digest["sample"] = bool(sample)
    # An opening that failed last time, for want of a model or of budget, is still owed.
    owed = previous is not None and previous["brief"]["problem"] is not None
    digest["brief"] = await _brief(app, name, digest, key) if digest["changed"] or owed else _no_brief()
    return digest


async def last_digest(app: CayuApp, name: str, *, sample: bool | None = None, previews: bool = True) -> Digest | None:
    """The newest digest ``name``: of the made-up company or the real one if ``sample`` says which,
    and without the previews if they don't count. None, too, if it was saved in another shape."""

    task = await _last_task(app, name, sample=sample, previews=previews)
    return task.result if task and readable(task.result) else None


async def _last_task(app: CayuApp, name: str, *, sample: bool | None, previews: bool) -> Task | None:
    # Newest first, and nearly always the first one, so few are read at a time.
    query = TaskQuery(type=name, status=TaskStatus.COMPLETED, limit=10)
    while found := await app.task_store.latest_tasks(query):
        for task in found:
            # A task whose schedule is paused, or that was told already, completes without a digest.
            digest = task.result if task.result and "brief" in task.result else None
            if digest and sample in (None, digest.get("sample")) and (previews or not digest.get("preview")):
                return task
        query = query.model_copy(update={"offset": query.offset + len(found)})
    return None


async def _brief(app: CayuApp, name: str, digest: Digest, key: str) -> dict[str, Any]:
    """The model's sentences. The lists stand without them, so no model, a spent budget or a
    failed call leaves the reason in their place."""

    facts = json.dumps(brief_facts(digest), ensure_ascii=False)
    request = RunRequest(
        agent_name=name,
        # The facts are part of the name: words written for other facts are never reused.
        session_id=f"brief-{hashlib.sha256(f'{name} {key} {facts}'.encode()).hexdigest()[:32]}",
        messages=[Message.text("user", f"Write the opening of this digest.\n\n{facts}")],
    )
    try:
        outcome = await run_once(app, request)
    except RunOnceSessionNotFinished:
        return _no_brief("Writing the opening was interrupted.")
    text = (outcome.final_text or "").strip()
    if outcome.error_detail and outcome.error_detail.error_type == "ProviderNotConfigured":
        return _no_brief(NO_MODEL)
    if not outcome.ok or not text:
        # A run stopped by the budget is only "interrupted"; the reason is in its own event.
        limits = [event for event in outcome.events if event.type == EventType.SESSION_LIMIT_REACHED]
        reason = limits[-1].payload.get("message") if limits else outcome.error
        return _no_brief(f"No opening: {reason or outcome.status.value}")
    problem = brief_problem(text, digest)
    return _no_brief(problem) if problem else {"text": text, "problem": None}


def _no_brief(problem: str | None = None) -> dict[str, Any]:
    return {"text": None, "problem": problem}


def _recurrence(name: str, start_at: datetime) -> TaskRecurrence:
    return TaskRecurrence(cron=DIGESTS[name]["schedule"], timezone=TIMEZONE, start_at=start_at)


def _interval(name: str, now: datetime) -> timedelta:
    """The time between two digests."""

    recurrence = _recurrence(name, now)
    one = next_occurrence(recurrence, now)
    return next_occurrence(recurrence, one) - one


async def _first_since(app: CayuApp, name: str, told: Task | None, now: datetime) -> datetime:
    """From when a source is read that no digest has covered: one interval before the last scheduled
    digest, or before the accounts were connected. It doesn't move with ``now``, so a late digest
    still covers what a preview showed."""

    start = told or await app.task_store.load_task(first_task(name, sample=False))
    at = (start.completed_at if told else start.created_at) if start else now
    return at - _interval(name, at)


async def handle_digest(app: CayuApp, task: Task, worker_id: str) -> None:
    if task_occurrence(task) and task.metadata.get("sample") is bool(source_names()):
        # Queued before accounts were connected, or taken away: the schedule has asked for its own since.
        await complete_managed_task(app.task_store, task, worker_id, {"other_data": True})
        return
    if await _told_already(app, task):
        await complete_managed_task(app.task_store, task, worker_id, {"told_already": True})
        return
    # Up to the time it runs, not the time it was due: what is open can only be read as it is
    # now, and the next digest starts where this one stops, so a late one loses nothing.
    digest = await write_digest(app, task.type, task.id, now=datetime.now(UTC))
    # Only the schedule's own digests count. One a person asked for, or the first, is to look at:
    # the next on the schedule covers it too.
    digest["preview"] = task_occurrence(task) is None
    await complete_managed_task(app.task_store, task, worker_id, digest)


async def _told_already(app: CayuApp, task: Task) -> bool:
    """Whether a digest written since this one was due covers it. After several were missed, the
    first one run tells everything, and the next would only replace it with "nothing changed"."""

    sample = not source_names()
    if task.id in (first_task(task.type, sample=True), first_task(task.type, sample=False)):
        # There is one to see already, which is all the first digest is for.
        return await last_digest(app, task.type, sample=sample) is not None
    previous = await last_digest(app, task.type, sample=sample, previews=False)
    occurrence = task_occurrence(task)
    return bool(previous and occurrence) and datetime.fromisoformat(previous["at"]) >= occurrence[1]


async def ensure_schedules(app: CayuApp) -> None:
    """Ask for each first digest now, and save each schedule, or move it when it changed."""

    store, sample = app.task_store, not source_names()
    for name in DIGESTS:
        first = first_task(name, sample=sample)
        if await store.load_task(first) is None:
            await store.create_task(TaskCreate(task_id=first, type=name, restartable=True))
        state = await store.load_task_series(name)
        task = TaskCreate(type=name, restartable=True, metadata={"sample": sample})
        # Connecting the accounts starts the schedule afresh: nothing it owed before is sent now.
        same = state is not None and state.series.task.metadata == task.metadata
        series = TaskSeries(
            series_id=name,
            recurrence=_recurrence(name, state.series.recurrence.start_at if same else datetime.now(UTC)),
            task=task,
            # Digests missed while nothing ran are written as one, late.
            misfire_policy=TaskMisfirePolicy.FIRE_ONCE,
        )
        if state is None or state.series != series:
            await store.save_task_series(series, requeue=True)


async def run_worker(app: CayuApp, stop: Any) -> Any:
    """`cayu worker digest`. On Cayu Cloud it returns when idle and is woken for the next one."""

    # A setting that can't be used stops the worker here rather than failing every digest.
    source_names(), monthly_budget()
    for name in DIGESTS:
        _interval(name, datetime.now(UTC))
    await ensure_schedules(app)
    handler = series_task_handler(app.task_store, handle_digest)
    options = {
        # On Cayu Cloud it names the worker's run, by which Cloud tells that a run was lost.
        "worker_id": await cloud_worker_id(f"digest-{uuid4().hex[:12]}"),
        "query": TaskQuery(types=tuple(DIGESTS)),
        # A digest whose worker died is written again, or the schedule would wait for it for good.
        # As soon as its lease is over: one worker runs, and writing a digest twice does no harm.
        "reconcile_abandoned_after_s": 0,
        "restart_abandoned": True,
    }
    if worker_until_idle_requested():
        return await run_task_worker_until_idle(app, app.task_store, handler, **options)
    return await run_task_worker(app, app.task_store, handler, stop=stop, **options)
