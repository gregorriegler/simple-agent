import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.event_serializer import EventSerializer
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantThoughtEvent,
    ConversationClearedEvent,
    ModelChangedEvent,
    ToolCalledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult, ToolResultStatus
from tests.event_creation import create_event


class TestEventSerializer:
    def test_serialize_user_prompted_event(self):
        event = UserPromptedEvent(
            agent_id=AgentId("Agent"),
            input_text="Hello world",
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "UserPromptedEvent",
            "agent_id": "Agent",
            "input_text": "Hello world",
        }

    def test_deserialize_user_prompted_event(self):
        data = {
            "type": "UserPromptedEvent",
            "agent_id": "Agent",
            "input_text": "Hello world",
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, UserPromptedEvent)
        assert result.agent_id == AgentId("Agent")
        assert result.input_text == "Hello world"

    def test_serialize_assistant_responded_event(self):
        event = AssistantRespondedEvent(
            agent_id=AgentId("Agent"),
            response="Hi there!",
            model="claude-sonnet-4-20250514",
            input_tokens=200,
            tool_calls={"call-1": ToolCall("bash", {"command": "ls"}, {"id": "x"})},
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "AssistantRespondedEvent",
            "agent_id": "Agent",
            "response": "Hi there!",
            "model": "claude-sonnet-4-20250514",
            "input_tokens": 200,
            "tool_calls": [
                {
                    "call_id": "call-1",
                    "tool_name": "bash",
                    "named_arguments": {"command": "ls"},
                    "provider_state": {"id": "x"},
                }
            ],
        }

    def test_deserialize_assistant_responded_event(self):
        data = {
            "type": "AssistantRespondedEvent",
            "agent_id": "Agent",
            "response": "Hi there!",
            "model": "claude-sonnet-4-20250514",
            "input_tokens": 200,
            "tool_calls": [
                {
                    "call_id": "call-1",
                    "tool_name": "bash",
                    "named_arguments": {"command": "ls"},
                    "provider_state": {"id": "x"},
                }
            ],
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, AssistantRespondedEvent)
        assert result.agent_id == AgentId("Agent")
        assert result.response == "Hi there!"
        assert result.model == "claude-sonnet-4-20250514"
        assert result.input_tokens == 200
        assert result.tool_calls == {
            "call-1": ToolCall("bash", {"command": "ls"}, {"id": "x"})
        }

    def test_serialize_agent_started_event(self):
        event = AgentStartedEvent(
            agent_id=AgentId("Agent/Coding"),
            agent_name="Coding",
            model="claude-sonnet-4-20250514",
            agent_type=AgentType("coding"),
            on_complete=OnComplete.CLOSE,
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "AgentStartedEvent",
            "agent_id": "Agent/Coding",
            "agent_name": "Coding",
            "model": "claude-sonnet-4-20250514",
            "agent_type": "coding",
            "on_complete": "close",
        }

    def test_deserialize_agent_started_event(self):
        data = {
            "type": "AgentStartedEvent",
            "agent_id": "Agent/Coding",
            "agent_name": "Coding",
            "model": "claude-sonnet-4-20250514",
            "agent_type": "coding",
            "on_complete": "close",
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, AgentStartedEvent)
        assert result.agent_id == AgentId("Agent/Coding")
        assert result.agent_name == "Coding"
        assert result.model == "claude-sonnet-4-20250514"
        assert result.on_complete is OnComplete.CLOSE

    def test_an_event_with_a_missing_field_cannot_be_read(self):
        data = {
            "type": "AgentStartedEvent",
            "agent_id": "Agent/Coding",
            "agent_name": "Coding",
            "model": "claude-sonnet-4-20250514",
            "agent_type": "coding",
        }

        with pytest.raises(TypeError, match="on_complete"):
            EventSerializer.from_dict(data)

    def test_serialize_agent_finished_event(self):
        event = create_event(AgentFinishedEvent, agent_id=AgentId("Agent/Coding"))

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "AgentFinishedEvent",
            "agent_id": "Agent/Coding",
        }

    def test_deserialize_agent_finished_event(self):
        data = {
            "type": "AgentFinishedEvent",
            "agent_id": "Agent/Coding",
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, AgentFinishedEvent)
        assert result.agent_id == AgentId("Agent/Coding")

    def test_serialize_tool_result_event(self):
        event = ToolResultEvent(
            agent_id=AgentId("Agent"),
            call_id="call-123",
            result=SingleToolResult(
                message="Tool output here",
                display_title="Tool Title",
                display_body="Tool Body",
                display_language="python",
            ),
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "ToolResultEvent",
            "agent_id": "Agent",
            "call_id": "call-123",
            "result_message": "Tool output here",
            "display_title": "Tool Title",
            "display_body": "Tool Body",
            "display_language": "python",
            "status": "success",
        }

    def test_deserialize_tool_result_event(self):
        data = {
            "type": "ToolResultEvent",
            "agent_id": "Agent",
            "call_id": "call-123",
            "result_message": "Tool output here",
            "display_title": "Tool Title",
            "display_body": "Tool Body",
            "display_language": "python",
            "status": "success",
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, ToolResultEvent)
        assert result.agent_id == AgentId("Agent")
        assert result.call_id == "call-123"
        assert result.result is not None
        assert result.result.message == "Tool output here"
        assert result.result.display_title == "Tool Title"
        assert result.result.display_body == "Tool Body"
        assert result.result.display_language == "python"
        assert result.result.success is True

    def test_serialize_conversation_cleared_event(self):
        event = ConversationClearedEvent(agent_id=AgentId("Agent"))

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "ConversationClearedEvent",
            "agent_id": "Agent",
        }

    def test_deserialize_conversation_cleared_event(self):
        data = {
            "type": "ConversationClearedEvent",
            "agent_id": "Agent",
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, ConversationClearedEvent)
        assert result.agent_id == AgentId("Agent")

    def test_serialize_model_changed_event(self):
        event = ModelChangedEvent(
            agent_id=AgentId("Agent"),
            old_model="claude-3-opus",
            new_model="claude-sonnet-4-20250514",
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "ModelChangedEvent",
            "agent_id": "Agent",
            "old_model": "claude-3-opus",
            "new_model": "claude-sonnet-4-20250514",
        }

    def test_deserialize_model_changed_event(self):
        data = {
            "type": "ModelChangedEvent",
            "agent_id": "Agent",
            "old_model": "claude-3-opus",
            "new_model": "claude-sonnet-4-20250514",
        }

        result = EventSerializer.from_dict(data)

        assert isinstance(result, ModelChangedEvent)
        assert result.agent_id == AgentId("Agent")
        assert result.old_model == "claude-3-opus"
        assert result.new_model == "claude-sonnet-4-20250514"

    def test_round_trip_preserves_data(self):
        events = [
            UserPromptedEvent(agent_id=AgentId("Agent"), input_text="Test"),
            create_event(
                AssistantRespondedEvent,
                agent_id=AgentId("Agent"),
                response="Response",
                model="model",
                input_tokens=500,
            ),
            create_event(
                AgentStartedEvent,
                agent_id=AgentId("Agent/Sub"),
                agent_name="Sub",
                model="model",
                agent_type=AgentType("coding"),
            ),
            create_event(AgentFinishedEvent, agent_id=AgentId("Agent/Sub")),
            ToolResultEvent(
                agent_id=AgentId("Agent"),
                call_id="call-1",
                result=SingleToolResult(message="result"),
            ),
            ConversationClearedEvent(agent_id=AgentId("Agent")),
            ModelChangedEvent(
                agent_id=AgentId("Agent"), old_model="old", new_model="new"
            ),
        ]

        for event in events:
            serialized = EventSerializer.to_dict(event)
            deserialized = EventSerializer.from_dict(serialized)
            re_serialized = EventSerializer.to_dict(deserialized)
            assert serialized == re_serialized

    def test_a_cancelled_tool_result_stays_cancelled(self):
        event = ToolResultEvent(
            agent_id=AgentId("Agent"),
            call_id="call-1",
            result=SingleToolResult(status=ToolResultStatus.CANCELLED),
        )

        result = EventSerializer.from_dict(EventSerializer.to_dict(event))

        assert isinstance(result, ToolResultEvent)
        assert result.result is not None
        assert result.result.cancelled

    def test_an_event_without_an_agent_cannot_be_read(self):
        data = {
            "type": "UserPromptedEvent",
            "agent_id": None,
            "input_text": "Hello",
        }

        with pytest.raises(ValueError, match="Agent ID cannot be empty"):
            EventSerializer.from_dict(data)

    def test_a_tool_result_without_a_result_cannot_be_read(self):
        data = {"type": "ToolResultEvent", "agent_id": "Agent", "call_id": "call-1"}

        with pytest.raises(ValueError, match="A tool result needs a status"):
            EventSerializer.from_dict(data)

    def test_deserialize_unknown_event_type_raises(self):
        data = {
            "type": "UnknownEvent",
            "agent_id": "Agent",
        }

        with pytest.raises(ValueError, match="Unknown event type"):
            EventSerializer.from_dict(data)

    def test_serialize_tool_called_event(self):
        event = ToolCalledEvent(
            agent_id=AgentId("Agent"),
            call_id="Agent::tool_call::1",
            call=ToolCall("bash", {"command": "ls -la"}),
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "ToolCalledEvent",
            "agent_id": "Agent",
            "call_id": "Agent::tool_call::1",
            "tool_name": "bash",
            "named_arguments": {"command": "ls -la"},
            "provider_state": {},
        }

    def test_deserialize_tool_called_event(self):
        data = {
            "type": "ToolCalledEvent",
            "agent_id": "Agent",
            "call_id": "Agent::tool_call::1",
            "tool_name": "bash",
            "named_arguments": {"command": "ls -la"},
        }

        result = EventSerializer.from_dict(data)

        assert result.call_id == "Agent::tool_call::1"
        assert result.call == ToolCall("bash", {"command": "ls -la"})

    def test_round_trips_named_arguments_and_provider_state(self):
        call = ToolCall(
            "cat",
            {"filename": "my notes.md", "with_line_numbers": "true"},
            provider_state={"thought_signature": "SIG", "native_id": "fc_1"},
        )
        event = ToolCalledEvent(
            agent_id=AgentId("Agent"), call_id="Agent::tool_call::1", call=call
        )

        result = EventSerializer.from_dict(EventSerializer.to_dict(event))

        assert result.call == call

    def test_a_tool_called_event_written_as_text_loads_with_its_name_only(self):
        data = {
            "type": "ToolCalledEvent",
            "agent_id": "Agent",
            "call_id": "Agent::tool_call::1",
            "tool_name": "bash",
            "tool_arguments": "ls -la",
            "tool_body": "",
        }

        result = EventSerializer.from_dict(data)

        assert result.call == ToolCall("bash")


class TestAssistantThoughtEventSerialization:
    def test_serialize(self):
        event = AssistantThoughtEvent(
            agent_id=AgentId("Agent"),
            thought="I should read the file first.",
        )

        result = EventSerializer.to_dict(event)

        assert result == {
            "type": "AssistantThoughtEvent",
            "agent_id": "Agent",
            "thought": "I should read the file first.",
        }

    def test_deserialize(self):
        data = {
            "type": "AssistantThoughtEvent",
            "agent_id": "Agent",
            "thought": "I should read the file first.",
        }

        event = EventSerializer.from_dict(data)

        assert event == AssistantThoughtEvent(
            agent_id=AgentId("Agent"),
            thought="I should read the file first.",
        )

    def test_roundtrip_agent_changed_event(self):
        event = AgentChangedEvent(
            AgentId("Agent"), "Agent", "Coding", AgentType("coding")
        )

        assert EventSerializer.from_dict(EventSerializer.to_dict(event)) == event
