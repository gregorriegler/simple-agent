from collections.abc import Sequence

from simple_agent.application.agent_id import AgentId
from simple_agent.application.events import (
    AgentEvent,
    AssistantRespondedEvent,
    ConversationClearedEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.llm import Messages
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tools_executor import INTERRUPTED_RESULT


def events_to_messages(events: Sequence[AgentEvent], agent_id: AgentId) -> Messages:
    messages = Messages()
    unanswered: dict[str, ToolCall] = {}

    for event in events:
        if event.agent_id != agent_id:
            continue

        if isinstance(event, UserPromptedEvent):
            _interrupt(messages, unanswered)
            messages.user_says(event.input_text)
        elif isinstance(event, AssistantRespondedEvent):
            _interrupt(messages, unanswered)
            messages.assistant_says(event.response, list(event.tool_calls.values()))
            unanswered = dict(event.tool_calls)
        elif isinstance(event, ToolResultEvent):
            call = unanswered.pop(event.call_id, None)
            if call is not None and event.result is not None:
                messages.tool_result(call, event.result.message)
        elif isinstance(event, ConversationClearedEvent):
            unanswered.clear()
            messages.clear()

    _interrupt(messages, unanswered)
    return messages


def _interrupt(messages: Messages, unanswered: dict[str, ToolCall]) -> None:
    for call in unanswered.values():
        messages.tool_result(call, INTERRUPTED_RESULT)
    unanswered.clear()
