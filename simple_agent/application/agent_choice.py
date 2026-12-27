from collections.abc import Sequence
from dataclasses import dataclass, replace

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentEvent,
    ModelChangedEvent,
)


@dataclass(frozen=True)
class AgentChoice:
    """What the user switched an agent to; None is what it started with."""

    agent_type: AgentType | None = None
    model: str | None = None


ORIGINAL_CHOICE = AgentChoice()


def last_choice(events: Sequence[AgentEvent], agent_id: AgentId) -> AgentChoice:
    choice = ORIGINAL_CHOICE
    for event in standing_switches(events, agent_id):
        if isinstance(event, ModelChangedEvent):
            choice = replace(choice, model=event.new_model)
        else:
            choice = replace(choice, agent_type=event.new_type)
    return choice


def standing_switches(
    events: Sequence[AgentEvent], agent_id: AgentId
) -> list[AgentChangedEvent | ModelChangedEvent]:
    """The switches still in effect: a new agent brings its own model."""
    agent_switch: list[AgentChangedEvent | ModelChangedEvent] = []
    model_switch: list[AgentChangedEvent | ModelChangedEvent] = []
    for event in events:
        if event.agent_id != agent_id:
            continue
        if isinstance(event, ModelChangedEvent):
            model_switch = [event]
        elif isinstance(event, AgentChangedEvent):
            agent_switch = [event]
            model_switch = []
    return agent_switch + model_switch
