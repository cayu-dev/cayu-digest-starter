"""The agent that writes the few sentences on top of a digest. `register_agents` makes one for each
digest in `configuration/digest.py`, with its name and its prompt."""

from cayu import AgentSpec

from configuration import configured_model, configured_provider_name

AGENT = AgentSpec(
    name="digest",
    model=configured_model(),
    provider_name=configured_provider_name(),
)
