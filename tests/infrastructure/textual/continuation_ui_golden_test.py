import pytest
from approvaltests import verify

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import (
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.history_replayer import HistoryReplayer
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult
from simple_agent.infrastructure.file_event_store import FileEventStore
from simple_agent.infrastructure.subscribe_events import PostToApp
from simple_agent.infrastructure.textual.textual_app import TextualApp
from simple_agent.infrastructure.textual.textual_messages import DomainEventMessage
from simple_agent.tools.all_tools import TOOL_DECLARATIONS
from tests.event_creation import create_event
from tests.infrastructure.textual.test_utils import (
    dump_ascii_screen,
    dump_ui_state,
)


@pytest.mark.asyncio
async def test_continuation_ui_shows_same_content_after_restore(tmp_path):
    """
    Test that UI looks the same after session continuation.

    This test:
    1. Creates an event store with saved events (simulating a previous session)
    2. Starts a new app and replays events to build UI state ("BEFORE")
    3. Creates another app and uses continuation to restore from event store ("AFTER")
    4. Verifies both UIs show the same content
    """

    event_store = FileEventStore(tmp_path)
    agent_id = AgentId("Agent").with_root(tmp_path)
    subagent_id = AgentId("Agent/Coding").with_root(tmp_path)

    # Persist events to the event store (simulating a previous session)
    events = [
        SessionStartedEvent(agent_id=agent_id, is_continuation=False),
        create_event(
            AgentStartedEvent,
            agent_id=agent_id,
            agent_name="Agent",
            model="stub-model",
            agent_type=AgentType("agent"),
        ),
        UserPromptedEvent(agent_id=agent_id, input_text="Start the process"),
        create_event(
            AssistantRespondedEvent,
            agent_id=agent_id,
            response="Thinking...",
            model="stub-model",
        ),
        ToolCalledEvent(
            agent_id=agent_id,
            call_id="call-1",
            call=ToolCall("read_file", {"path": "test.txt"}),
        ),
        ToolResultEvent(
            agent_id=agent_id,
            call_id="call-1",
            result=SingleToolResult(
                "Content of test.txt", display_title="Reading test.txt"
            ),
        ),
        create_event(
            AssistantRespondedEvent,
            agent_id=agent_id,
            response="Starting subagent",
            model="stub-model",
        ),
        create_event(
            AgentStartedEvent,
            agent_id=subagent_id,
            agent_name="Coding",
            model="stub-model",
            agent_type=AgentType("coding"),
        ),
        UserPromptedEvent(agent_id=subagent_id, input_text="Say hello"),
        create_event(
            AssistantRespondedEvent,
            agent_id=subagent_id,
            response="Hello from subagent!",
            model="stub-model",
        ),
    ]

    for event in events:
        event_store.persist(event)

    # --- Part 1: Build UI by replaying events directly ---
    app1 = TextualApp(
        user_input=None,
        root_agent_id=agent_id,
        agent_task_manager=AgentTaskManager(),
        declarations=TOOL_DECLARATIONS,
        available_models=["stub-model"],
    )

    async with app1.run_test(size=(80, 24)) as pilot:
        for event in events:
            app1.on_domain_event_message(DomainEventMessage(event))
        for _ in range(3):
            await pilot.pause()

        state_before = f"--- UI STATE FROM DIRECT EVENT REPLAY ---\n{dump_ascii_screen(app1)}\n{dump_ui_state(app1)}"

    # --- Part 2: Build UI using the real HistoryReplayer (continuation path) ---
    app2 = TextualApp(
        user_input=None,
        root_agent_id=agent_id,
        agent_task_manager=AgentTaskManager(),
        declarations=TOOL_DECLARATIONS,
        available_models=["stub-model"],
    )

    async with app2.run_test(size=(80, 24)) as pilot:
        replayer = HistoryReplayer(PostToApp(app2), event_store)
        await replayer.replay_all_agents_async(agent_id)
        for _ in range(3):
            await pilot.pause()

        state_after = f"--- UI STATE FROM EVENT STORE CONTINUATION ---\n{dump_ascii_screen(app2)}\n{dump_ui_state(app2)}"

    verify(state_before + "\n\n" + state_after)


@pytest.mark.asyncio
async def test_continuation_tool_result_is_last_event(tmp_path):
    """
    When the last persisted event is a ToolResultEvent, continuation should
    show the completed tool result, not a loading spinner.

    Reproduces the real-world scenario: user runs a tool, it completes,
    then they close and continue the session.
    """
    event_store = FileEventStore(tmp_path)
    agent_id = AgentId("Agent").with_root(tmp_path)

    # This matches the real event sequence from a session where a tool
    # was called and completed before the session was closed.
    events = [
        create_event(
            AgentStartedEvent,
            agent_id=agent_id,
            agent_name="Agent",
            model="claude-sonnet-4-5-20250929",
            agent_type=AgentType("agent"),
        ),
        UserPromptedEvent(agent_id=agent_id, input_text="run bash sleep 5"),
        create_event(
            AssistantRespondedEvent,
            agent_id=agent_id,
            response="",
            model="claude-sonnet-4-5-20250929",
            input_tokens=800,
        ),
        ToolCalledEvent(
            agent_id=agent_id,
            call_id="Agent::tool_call::1",
            call=ToolCall("bash", {"command": "sleep 5"}),
        ),
        ToolResultEvent(
            agent_id=agent_id,
            call_id="Agent::tool_call::1",
            result=SingleToolResult("Exit code 0 (5.017s elapsed)"),
        ),
        create_event(
            AssistantRespondedEvent,
            agent_id=agent_id,
            response="Done.",
            model="claude-sonnet-4-5-20250929",
            input_tokens=800,
        ),
        create_event(AgentFinishedEvent, agent_id=agent_id),
    ]

    for event in events:
        event_store.persist(event)

    # --- Part 1: Build UI by replaying events directly ---
    app1 = TextualApp(
        user_input=None,
        root_agent_id=agent_id,
        agent_task_manager=AgentTaskManager(),
        declarations=TOOL_DECLARATIONS,
        available_models=["stub-model"],
    )

    async with app1.run_test(size=(80, 24)) as pilot:
        for event in events:
            app1.on_domain_event_message(DomainEventMessage(event))
        for _ in range(3):
            await pilot.pause()

        state_before = f"--- UI STATE FROM DIRECT EVENT REPLAY ---\n{dump_ascii_screen(app1)}\n{dump_ui_state(app1)}"

    # --- Part 2: Build UI using the real HistoryReplayer ---
    app2 = TextualApp(
        user_input=None,
        root_agent_id=agent_id,
        agent_task_manager=AgentTaskManager(),
        declarations=TOOL_DECLARATIONS,
        available_models=["stub-model"],
    )

    async with app2.run_test(size=(80, 24)) as pilot:
        replayer = HistoryReplayer(PostToApp(app2), event_store)
        await replayer.replay_all_agents_async(agent_id)
        for _ in range(3):
            await pilot.pause()

        state_after = f"--- UI STATE FROM EVENT STORE CONTINUATION ---\n{dump_ascii_screen(app2)}\n{dump_ui_state(app2)}"

    verify(state_before + "\n\n" + state_after)


@pytest.mark.asyncio
async def test_continuation_does_not_restore_a_tab_for_a_finished_subagent(tmp_path):
    """A subagent that finished before the session ended must not come back as a tab."""

    event_store = FileEventStore(tmp_path)
    agent_id = AgentId("Agent").with_root(tmp_path)
    subagent_id = AgentId("Agent/Naming").with_root(tmp_path)

    for event in [
        create_event(
            AgentStartedEvent,
            agent_id=agent_id,
            agent_name="Agent",
            model="claude-sonnet-4-5-20250929",
            agent_type=AgentType("agent"),
        ),
        create_event(
            AgentStartedEvent,
            agent_id=subagent_id,
            agent_name="Naming",
            model="claude-sonnet-4-5-20250929",
            agent_type=AgentType("naming"),
        ),
        UserPromptedEvent(agent_id=subagent_id, input_text="Observe this"),
        create_event(AgentFinishedEvent, agent_id=subagent_id),
        create_event(AgentFinishedEvent, agent_id=agent_id),
    ]:
        event_store.persist(event)

    app = TextualApp(
        user_input=None,
        root_agent_id=agent_id,
        agent_task_manager=AgentTaskManager(),
        declarations=TOOL_DECLARATIONS,
        available_models=["stub-model"],
    )

    async with app.run_test(size=(80, 24)) as pilot:
        replayer = HistoryReplayer(PostToApp(app), event_store)
        await replayer.replay_all_agents_async(agent_id)
        for _ in range(3):
            await pilot.pause()

        assert not app.has_agent_tab(subagent_id)
        assert app.has_agent_tab(agent_id)
