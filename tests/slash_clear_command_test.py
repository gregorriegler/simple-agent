import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import (
    AgentFinishedEvent,
    AgentStartedEvent,
    ConversationClearedEvent,
    SessionEndedEvent,
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.llm import Messages, SystemMessage
from tests.event_creation import create_event
from tests.session_test_bed import SessionTestBed
from tests.tool_calls import complete_task, create_file

pytestmark = pytest.mark.asyncio


async def test_slash_clear_command_in_full_session():
    session = (
        SessionTestBed()
        .with_llm_responses(["Response", "Response after clear"])
        .with_user_inputs("Initial message", "/clear", "After clear")
    )

    result = await session.run()

    result.events.assert_occured(UserPromptRequestedEvent, times=3)
    messages = result.current_messages(AgentId("Agent"))
    assert "user: After clear" in messages
    assert "assistant: Response after clear" in messages
    assert "Initial message" not in messages, "Messages before /clear should be cleared"
    result.events.assert_occured(ConversationClearedEvent, times=1)


async def test_consecutive_clear_commands():
    session = (
        SessionTestBed()
        .with_llm_responses(["Response after clears"])
        .with_user_inputs("Initial message", "/clear", "/clear", "After clears")
    )

    result = await session.run()

    result.events.assert_occured(UserPromptRequestedEvent, times=4)
    result.events.assert_occured(ConversationClearedEvent, times=2)
    messages = result.current_messages(AgentId("Agent"))
    assert "/clear" not in messages, "/clear should not be sent to LLM"
    assert "After clears" in messages


async def test_agent_handles_slash_clear_command():
    messages = Messages(system_prompt="You are a helpful assistant.")

    messages.user_says("Hello agent")
    messages.assistant_says("Hello! How can I help?")

    messages.clear()

    assert messages.to_list() == [SystemMessage("You are a helpful assistant.")]


async def test_slash_clear_command_closes_open_observers(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    session = (
        SessionTestBed()
        .observed_by(["naming"], "diff --git a/greeting.txt b/greeting.txt\n+Hello")
        .with_user_inputs("Store greeting", "/clear", "After clear")
        .with_llm_responses(
            [
                create_file("greeting.txt", "Hello"),
                "Response after clear",
            ]
        )
        .with_observer_responses([complete_task("looks good")])
    )

    result = await session.run()

    observer_id = AgentId("Agent/Naming")
    result.assert_events_occured(
        ConversationClearedEvent(AgentId("Agent")),
        SessionEndedEvent(observer_id),
        create_event(AgentFinishedEvent, observer_id),
    )


async def test_slash_clear_command_closes_resumed_observers():
    parent_id = AgentId("Agent")
    observer_id = AgentId("Agent/Naming")

    session = (
        SessionTestBed()
        .observed_by(["naming"])
        .with_events(
            create_event(
                AgentStartedEvent,
                agent_id=parent_id,
                agent_name="Agent",
                model="test-model",
            ),
            create_event(
                AgentStartedEvent,
                agent_id=observer_id,
                agent_name="Naming",
                model="test-model",
                agent_type=AgentType("naming"),
            ),
            UserPromptedEvent(agent_id=observer_id, input_text="Observer prompt"),
        )
        .continuing_session()
        .with_user_inputs("/clear", "After clear")
        .with_llm_responses(["Response after clear"])
    )

    result = await session.run()

    result.assert_events_occured(
        ConversationClearedEvent(parent_id),
        SessionEndedEvent(observer_id),
        create_event(AgentFinishedEvent, observer_id),
    )
