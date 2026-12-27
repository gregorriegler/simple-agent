"""Creates events with sensible defaults, so a new field needs a default only here."""

from dataclasses import fields
from typing import Any, TypeVar

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantThoughtEvent,
    ErrorEvent,
    ModelChangedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult

Event = TypeVar("Event", bound=AgentEvent)

DEFAULTS: dict[type[AgentEvent], dict[str, Any]] = {
    AssistantThoughtEvent: {"thought": ""},
    ToolCalledEvent: {"call_id": "call-1", "call": ToolCall("ls")},
    ToolResultEvent: {"call_id": "call-1", "result": SingleToolResult("done")},
    ToolCancelledEvent: {"call_id": "call-1"},
    SessionStartedEvent: {"is_continuation": False},
    UserPromptedEvent: {"input_text": ""},
    AssistantRespondedEvent: {
        "response": "",
        "model": "",
        "input_tokens": 0,
        "tool_calls": {},
    },
    AgentFinishedEvent: {"result": None},
    AgentStartedEvent: {
        "agent_name": "",
        "model": "",
        "agent_type": AgentType("agent"),
        "on_complete": OnComplete.HUMAN_REVIEW,
    },
    ErrorEvent: {"message": ""},
    ModelChangedEvent: {"old_model": "", "new_model": ""},
    AgentChangedEvent: {
        "old_name": "",
        "new_name": "",
        "new_type": AgentType("agent"),
    },
}


def create_event(
    event_type: type[Event], agent_id: AgentId, *values: Any, **named: Any
) -> Event:
    missing = [field.name for field in fields(event_type)][1 + len(values) :]
    defaults = DEFAULTS.get(event_type, {})
    filled = {name: defaults[name] for name in missing if name in defaults}
    return event_type(agent_id, *values, **{**filled, **named})
