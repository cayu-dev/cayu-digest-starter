"""Composition root: builds the app from its stores, its provider, its agents and its budget."""

from collections.abc import Iterable

from cayu import CayuApp
from cayu.providers import ModelProvider
from cayu.runtime import SupportsAsyncAclose, SupportsAsyncClose, close_on_failure
from cayu.sessions import SessionStore
from cayu.tasks import TaskStore, TaskTypeSpec

from agents.registration import register_agents
from configuration.digest import DIGESTS
from configuration.providers import (
    configured_provider,
    validate_run_configuration as validate_run_configuration,
)
from configuration.runtime import build_runtime_options
from configuration.storage import build_stores
from integrations.github import declare_connection
from policies.budgets import build_budget_policy


def build_app(
    *,
    provider: ModelProvider | None = None,
    session_store: SessionStore | None = None,
    task_store: TaskStore | None = None,
    owned_resources: Iterable[SupportsAsyncClose | SupportsAsyncAclose] = (),
) -> CayuApp:
    """Construct a fresh application graph.

    Injected stores and providers are for tests and stay with their caller. Stores this
    function opens, and whatever a caller hands over in ``owned_resources``, are closed with
    the app. Importing this module never constructs the application or connects to anything.
    """

    stores = build_stores(session_store=session_store, task_store=task_store)
    # If a step below raises, the stores opened above close before the error
    # propagates, since no app exists yet to close them.
    with close_on_failure(stores.configured):
        runtime = build_runtime_options()
        app = CayuApp(
            session_store=stores.session_store,
            task_store=stores.task_store,
            enable_logging=runtime.enable_logging,
            event_sinks=runtime.event_sinks,
            budget_policy=build_budget_policy(),
            owned_resources=(
                *owned_resources,
                *(() if stores.configured is None else (stores.configured,)),
                *runtime.event_sinks,
            ),
        )
        app.register_provider(provider if provider is not None else configured_provider(), default=True)
        declare_connection(app)
        # Lets a person ask for a preview: `cayu task create digest --operation-id NAME`.
        for name in DIGESTS:
            app.register_task_type(
                TaskTypeSpec(
                    name=name,
                    description="Write a preview of this digest now.",
                    input_schema={"type": "object", "additionalProperties": False},
                )
            )
        register_agents(app, provider_override=provider)
        return app
