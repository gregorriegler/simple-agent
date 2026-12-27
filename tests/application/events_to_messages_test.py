from simple_agent.application.agent_id import AgentId
from simple_agent.application.events import (
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantThoughtEvent,
    ConversationClearedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.events_to_messages import events_to_messages
from simple_agent.application.llm import (
    AssistantMessage,
    ToolResultMessage,
    UserMessage,
)
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult
from simple_agent.application.tools_executor import INTERRUPTED_RESULT
from tests.event_creation import create_event


class TestEventsToMessages:
    def test_converts_user_prompted_to_user_message(self):
        agent_id = AgentId("Agent")
        events = [UserPromptedEvent(agent_id=agent_id, input_text="Hello")]

        messages = events_to_messages(events, agent_id)

        message_list = messages.to_list()
        assert message_list == [UserMessage("Hello")]

    def test_converts_assistant_responded_to_assistant_message(self):
        agent_id = AgentId("Agent")
        events = [
            create_event(
                AssistantRespondedEvent,
                agent_id=agent_id,
                response="Hi there!",
                model="test-model",
                input_tokens=500,
            )
        ]

        messages = events_to_messages(events, agent_id)

        message_list = messages.to_list()
        assert message_list == [AssistantMessage("Hi there!")]

    def test_ignores_a_result_nobody_asked_for(self):
        agent_id = AgentId("Agent")
        events = [
            ToolResultEvent(
                agent_id=agent_id,
                call_id="call-1",
                result=SingleToolResult(message="Tool output here"),
            )
        ]

        messages = events_to_messages(events, agent_id)

        assert messages.to_list() == []

    def test_conversation_cleared_resets_messages(self):
        agent_id = AgentId("Agent")
        events = [
            UserPromptedEvent(agent_id=agent_id, input_text="First"),
            create_event(
                AssistantRespondedEvent, agent_id=agent_id, response="Response"
            ),
            ConversationClearedEvent(agent_id=agent_id),
            UserPromptedEvent(agent_id=agent_id, input_text="After clear"),
        ]

        messages = events_to_messages(events, agent_id)

        message_list = messages.to_list()
        assert message_list == [UserMessage("After clear")]

    def test_filters_by_agent_id(self):
        agent_id = AgentId("Agent")
        other_id = AgentId("Other")
        events = [
            UserPromptedEvent(agent_id=agent_id, input_text="For Agent"),
            UserPromptedEvent(agent_id=other_id, input_text="For Other"),
            create_event(
                AssistantRespondedEvent, agent_id=agent_id, response="Agent response"
            ),
        ]

        messages = events_to_messages(events, agent_id)

        message_list = messages.to_list()
        assert len(message_list) == 2
        assert message_list == [
            UserMessage("For Agent"),
            AssistantMessage("Agent response"),
        ]

    def test_ignores_agent_started_and_finished_events(self):
        agent_id = AgentId("Agent")
        events = [
            create_event(
                AgentStartedEvent, agent_id=agent_id, agent_name="Agent", model="model"
            ),
            UserPromptedEvent(agent_id=agent_id, input_text="Hello"),
            create_event(AgentFinishedEvent, agent_id=agent_id),
        ]

        messages = events_to_messages(events, agent_id)

        message_list = messages.to_list()
        assert message_list == [UserMessage("Hello")]

    def test_full_conversation_flow(self):
        agent_id = AgentId("Agent")
        call = ToolCall("bash", {"command": "ls /"})
        events = [
            UserPromptedEvent(agent_id=agent_id, input_text="Do something"),
            create_event(
                AssistantRespondedEvent,
                agent_id=agent_id,
                response="I'll use a tool",
                tool_calls={"call-1": call},
            ),
            ToolResultEvent(
                agent_id=agent_id,
                call_id="call-1",
                result=SingleToolResult(message="file1.txt\nfile2.txt"),
            ),
            create_event(
                AssistantRespondedEvent, agent_id=agent_id, response="Found 2 files"
            ),
        ]

        messages = events_to_messages(events, agent_id)

        message_list = messages.to_list()
        assert len(message_list) == 4
        assert message_list[0] == UserMessage("Do something")
        assert message_list[1] == AssistantMessage("I'll use a tool", [call])
        assert message_list[2] == ToolResultMessage(call, "file1.txt\nfile2.txt")
        assert message_list[3] == AssistantMessage("Found 2 files")

    def test_empty_events_returns_empty_messages(self):
        agent_id = AgentId("Agent")

        messages = events_to_messages([], agent_id)

        assert len(messages.to_list()) == 0

    def test_rebuilds_a_tool_turn_from_called_and_result_events(self):
        agent_id = AgentId("Agent")
        call = ToolCall(
            "cat",
            named_arguments={"filename": "my notes.md"},
            provider_state={"thought_signature": "SIG"},
        )
        events = [
            UserPromptedEvent(agent_id=agent_id, input_text="show my notes"),
            create_event(
                AssistantRespondedEvent,
                agent_id=agent_id,
                response="",
                tool_calls={"call-1": call},
            ),
            ToolCalledEvent(agent_id=agent_id, call_id="call-1", call=call),
            ToolResultEvent(
                agent_id=agent_id,
                call_id="call-1",
                result=SingleToolResult(message="Hello world"),
            ),
            create_event(AssistantRespondedEvent, agent_id=agent_id, response="done"),
        ]

        messages = events_to_messages(events, agent_id)

        assert messages.to_list() == [
            UserMessage("show my notes"),
            AssistantMessage("", [call]),
            ToolResultMessage(call, "Hello world"),
            AssistantMessage("done"),
        ]

    def test_an_answer_and_its_call_stay_one_turn_despite_thought_events(self):
        agent_id = AgentId("Agent")
        call = ToolCall("complete-task", {"answer": "done"})
        events = [
            AssistantThoughtEvent(agent_id=agent_id, thought="wrapping up"),
            create_event(
                AssistantRespondedEvent,
                agent_id=agent_id,
                response="All green.",
                tool_calls={"call-1": call},
            ),
            ToolCalledEvent(agent_id=agent_id, call_id="call-1", call=call),
            ToolResultEvent(
                agent_id=agent_id, call_id="call-1", result=SingleToolResult("done")
            ),
        ]

        messages = events_to_messages(events, agent_id)

        assert messages.to_list() == [
            AssistantMessage("All green.", [call]),
            ToolResultMessage(call, "done"),
        ]

    def test_groups_parallel_calls_into_one_assistant_turn(self):
        agent_id = AgentId("Agent")
        first = ToolCall("bash", {"command": "ls"})
        second = ToolCall("bash", {"command": "pwd"})
        events = [
            create_event(
                AssistantRespondedEvent,
                agent_id=agent_id,
                response="on it",
                tool_calls={"call-1": first, "call-2": second},
            ),
            ToolCalledEvent(agent_id=agent_id, call_id="call-1", call=first),
            ToolCalledEvent(agent_id=agent_id, call_id="call-2", call=second),
            ToolResultEvent(
                agent_id=agent_id, call_id="call-1", result=SingleToolResult("a")
            ),
            ToolResultEvent(
                agent_id=agent_id, call_id="call-2", result=SingleToolResult("/tmp")
            ),
        ]

        messages = events_to_messages(events, agent_id)

        assert messages.to_list() == [
            AssistantMessage("on it", [first, second]),
            ToolResultMessage(first, "a"),
            ToolResultMessage(second, "/tmp"),
        ]

    def test_an_interrupted_call_gets_an_interrupted_result(self):
        agent_id = AgentId("Agent")
        call = ToolCall("bash", {"command": "sleep 5"})
        events = [
            create_event(
                AssistantRespondedEvent,
                agent_id=agent_id,
                response="",
                tool_calls={"call-1": call},
            ),
            ToolCalledEvent(agent_id=agent_id, call_id="call-1", call=call),
            ToolCancelledEvent(agent_id=agent_id, call_id="call-1"),
            UserPromptedEvent(agent_id=agent_id, input_text="and now?"),
        ]

        messages = events_to_messages(events, agent_id)

        assert messages.to_list() == [
            AssistantMessage("", [call]),
            ToolResultMessage(call, INTERRUPTED_RESULT),
            UserMessage("and now?"),
        ]
