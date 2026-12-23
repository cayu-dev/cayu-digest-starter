"""Registers an agent for each digest. It has no tools: it is given facts and answers with a few sentences."""

import warnings

from cayu import AgentSpec, CayuApp
from cayu.connections import ModelSlot
from cayu.providers import ModelProvider

from agents.agent import AGENT
from configuration import resolve_configured_agent
from configuration.digest import DIGESTS
from prompts.agent import system_prompt


def _primary_model_slot(app: CayuApp, model: str) -> str | None:
    """Declare the "primary" model slot, with the agent's own model as its default.

    In Cayu Cloud the Organization binds the slot to one of its approved models, and new
    sessions use it. A model id a slot can't hold (such as one with "@") runs without it.
    """

    if not ModelSlot.is_model_id(model):
        warnings.warn(
            f"The model {model!r} can't be a model slot's default, so the agent runs "
            "without the 'primary' slot and Cayu Cloud can't bind its model.",
            stacklevel=2,
        )
        return None
    app.require_model("primary", default=model, label="Primary model")
    return "primary"


def register_agents(app: CayuApp, *, provider_override: ModelProvider | None = None) -> None:
    agent: AgentSpec = resolve_configured_agent(AGENT)
    slot = _primary_model_slot(app, agent.model)
    if provider_override is not None:
        agent = agent.model_copy(update={"provider_name": provider_override.name})
    for name, digest in DIGESTS.items():
        # The guidance is read here, not when a module is imported, so a missing file is a clear error.
        prompt = system_prompt(digest["guidance"])
        app.register_agent(agent.model_copy(update={"name": name, "system_prompt": prompt}), model_slot=slot, tools=[])
