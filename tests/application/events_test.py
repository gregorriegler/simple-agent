import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.events import (
    AgentFinishedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult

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
    ],
)
def test_an_incomplete_event_cannot_be_created(event_type, values, missing):
    with pytest.raises(ValueError, match=f"{event_type.__name__} needs a {missing}$"):
        event_type(*values)


def test_an_agent_may_finish_without_a_result():
    assert AgentFinishedEvent(AGENT, None).result is None
