from dataclasses import FrozenInstanceError

import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult
from tests.event_creation import create_event

AGENT = AgentId("Agent")


@pytest.mark.parametrize(
    "event_type, values, missing",
    [
        (UserPromptedEvent, (None, "Hello"), "agent_id"),
        (UserPromptedEvent, (AGENT, None), "input_text"),
        (ToolCalledEvent, (AGENT, None, ToolCall("ls")), "call_id"),
        (ToolCalledEvent, (AGENT, "call-1", None), "call"),
        (ToolResultEvent, (AGENT, None, SingleToolResult("done")), "call_id"),
        (ToolResultEvent, (AGENT, "call-1", None), "result"),
        (ToolCancelledEvent, (AGENT, None), "call_id"),
        (AgentChangedEvent, (AGENT, "Agent", "Coding", None), "new_type"),
        (
            AgentStartedEvent,
            (AGENT, "Agent", "model", None, OnComplete.CLOSE),
            "agent_type",
        ),
    ],
)
def test_an_incomplete_event_cannot_be_created(event_type, values, missing):
    with pytest.raises(ValueError, match=f"{event_type.__name__} needs a {missing}$"):
        event_type(*values)


@pytest.mark.parametrize("event_type", AgentEvent.__subclasses__())
def test_no_field_can_be_forgotten(event_type):
    complete = vars(create_event(event_type, AGENT))

    for forgotten in complete:
        given = {name: complete[name] for name in complete if name != forgotten}
        with pytest.raises(TypeError, match=forgotten):
            event_type(**given)


@pytest.mark.parametrize("event_type", AgentEvent.__subclasses__())
def test_an_event_cannot_be_changed(event_type):
    event = create_event(event_type, AGENT)

    for name in vars(event):
        with pytest.raises(FrozenInstanceError):
            setattr(event, name, None)


def test_an_agent_may_finish_without_a_result():
    assert AgentFinishedEvent(AGENT, None).result is None
