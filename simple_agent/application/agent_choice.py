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
    for event in events:
        if event.agent_id != agent_id:
            continue
        if isinstance(event, ModelChangedEvent):
            choice = replace(choice, model=event.new_model)
        elif isinstance(event, AgentChangedEvent):
            choice = AgentChoice(agent_type=event.new_type)
    return choice
