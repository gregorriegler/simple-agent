import pytest
from textual.widgets import Collapsible, Markdown, TextArea

from simple_agent.application.agent_id import AgentId, AgentIdSuffixer
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    ConversationClearedEvent,
    ModelChangedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolResultEvent,
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult
from simple_agent.infrastructure.textual.textual_app import TextualApp
from simple_agent.infrastructure.textual.textual_messages import DomainEventMessage
from simple_agent.infrastructure.textual.widgets.tool_log import (
    CollapsedToolEntry,
    ToolLog,
)
from tests.event_creation import create_event
from tests.infrastructure.textual.conftest import StubTool
from tests.infrastructure.textual.test_utils import eventually


def _last_markdown_text(app: TextualApp, agent_id: AgentId) -> str:
    markdowns = list(_tool_log(app, agent_id).query_children(Markdown))
    return markdowns[-1]._markdown


def _tool_log(app: TextualApp, agent_id: AgentId) -> ToolLog:
    _, _, tool_results_id = app.panel_ids_for(agent_id)
    return app.query_one(f"#{tool_results_id}", ToolLog)


def _latest_tool_collapsible(app: TextualApp, agent_id: AgentId) -> Collapsible:
    return _tool_log(app, agent_id)._collapsibles[-1]


def _latest_tool_text_area(app: TextualApp, agent_id: AgentId) -> TextArea:
    return _latest_tool_collapsible(app, agent_id).query_one(TextArea)


@pytest.mark.asyncio
async def test_tool_call_loading_indicator_has_border_and_transparent_background(
    textual_harness,
):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")
    call_id = "test-call-id"

    async with app.run_test() as pilot:
        await pilot.pause()
        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(ToolCalledEvent(agent_id, call_id, StubTool()))

        await eventually(
            pilot,
            lambda: _latest_tool_text_area(app, agent_id)._cover_widget is not None,
            "the loading indicator to cover the tool call",
        )

        cover = _latest_tool_text_area(app, agent_id)._cover_widget
        assert cover.styles.border.top[0] == "round"
        assert cover.styles.background.is_transparent


@pytest.mark.asyncio
async def test_tool_call_collapsible_content_starts_at_left_edge(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")
    call_id = "test-call-id"

    async with app.run_test() as pilot:
        await pilot.pause()
        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(ToolCalledEvent(agent_id, call_id, StubTool()))

        await eventually(
            pilot,
            lambda: len(
                _latest_tool_collapsible(app, agent_id).query(Collapsible.Contents)
            )
            == 1,
            "the tool call collapsible to mount its contents",
        )

        collapsible = _latest_tool_collapsible(app, agent_id)
        contents = collapsible.query_one(Collapsible.Contents)

        assert collapsible.styles.padding.left == 0
        assert contents.styles.padding.left == 0
        assert collapsible.styles.border.top[0] in ("", "none")


@pytest.mark.asyncio
async def test_tool_call_collapsible_title_takes_full_width_for_word_wrap(
    textual_harness,
):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")
    call_id = "test-call-id"

    def LongTitleTool() -> ToolCall:
        return ToolCall("bash", {"command": ("long_argument " * 20).strip()})

    async with app.run_test() as pilot:
        await pilot.pause()
        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(ToolCalledEvent(agent_id, call_id, LongTitleTool()))

        await eventually(
            pilot,
            lambda: _latest_tool_collapsible(app, agent_id)._title.size.height > 1,
            "the long tool call title to wrap onto more than one line",
        )

        title_widget = _latest_tool_collapsible(app, agent_id)._title
        assert title_widget.styles.width.value == 100.0


@pytest.mark.asyncio
async def test_domain_event_message_wraps_event():
    event = SessionStartedEvent(AgentId("Agent"), False)

    message = DomainEventMessage(event)

    assert message.event is event


@pytest.mark.asyncio
async def test_session_start_message_is_logged(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(SessionStartedEvent(agent_id, False))
        await pilot.pause()

        assert _last_markdown_text(app, agent_id) == "Starting new session"


@pytest.mark.asyncio
async def test_user_prompt_requested_message_is_logged(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(UserPromptRequestedEvent(agent_id))
        await pilot.pause()

        assert (
            _last_markdown_text(app, agent_id)
            == "\nWaiting for user input... (empty message to quit)"
        )


@pytest.mark.asyncio
async def test_user_prompted_file_context_is_compacted(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")
    input_text = (
        'Please check <file_context path="notes.md">\nNote contents\n</file_context>'
    )

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(UserPromptedEvent(agent_id, input_text))
        await pilot.pause()

        assert (
            _last_markdown_text(app, agent_id) == "**User:** Please check\n[📦notes.md]"
        )


@pytest.mark.asyncio
async def test_assistant_message_is_logged(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(
            create_event(AssistantRespondedEvent, agent_id, "Hello", "dummy-model")
        )
        await pilot.pause()

        assert _last_markdown_text(app, agent_id) == "**Agent:** Hello"


@pytest.mark.asyncio
async def test_tool_call_and_result_are_tracked(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")
    call_id = "call-1"

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(ToolCalledEvent(agent_id, call_id, StubTool()))

        await eventually(
            pilot,
            lambda: call_id in _tool_log(app, agent_id)._pending_tool_calls,
            "the tool call to be tracked as pending",
        )

        event_bus.publish(
            ToolResultEvent(agent_id, call_id, SingleToolResult(message="Done"))
        )

        await eventually(
            pilot,
            lambda: call_id not in _tool_log(app, agent_id)._pending_tool_calls,
            "the tool result to settle the pending call",
        )

        assert _latest_tool_text_area(app, agent_id).text == "Done"


@pytest.mark.asyncio
async def test_submit_input_sends_user_input(textual_harness):
    _, _, user_input, app = textual_harness

    async with app.run_test() as pilot:
        await pilot.pause()
        # Find the active smart input
        from simple_agent.infrastructure.textual.widgets.agent_tabs import AgentTabs

        workspace = app.query_one(AgentTabs).active_workspace
        text_area = workspace.smart_input

        text_area.text = "Hello"

        app.action_submit_input()

        await eventually(
            pilot,
            lambda: user_input.submissions == [(AgentId("Agent"), "Hello")],
            "the submitted input to reach the user input port",
        )

        assert text_area.text == ""


@pytest.mark.asyncio
async def test_input_typed_in_a_subagent_tab_is_addressed_to_that_subagent(
    textual_harness,
):
    event_bus, _, user_input, app = textual_harness
    root_id = AgentId("Agent")
    sub_id = root_id.create_subagent_id("Helper", AgentIdSuffixer())

    async with app.run_test() as pilot:
        await pilot.pause()
        event_bus.publish(
            create_event(AgentStartedEvent, root_id, "Agent", "dummy-model")
        )
        event_bus.publish(
            create_event(AgentStartedEvent, sub_id, "Helper", "dummy-model")
        )
        await pilot.pause()
        from simple_agent.infrastructure.textual.widgets.agent_tabs import AgentTabs

        tabs = app.query_one(AgentTabs)
        await eventually(
            pilot,
            lambda: tabs.active_workspace.agent_id == sub_id,
            "the subagent tab to be active",
        )

        tabs.active_workspace.smart_input.text = "for the helper"
        app.action_submit_input()

        await eventually(
            pilot,
            lambda: user_input.submissions == [(sub_id, "for the helper")],
            "the input to be addressed to the subagent",
        )


@pytest.mark.asyncio
async def test_agent_started_creates_tab_with_model_in_title(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "MyAgent", "test-model")
        )
        await pilot.pause()

        assert _title(app, agent_id) == "MyAgent [test-model]"


@pytest.mark.asyncio
async def test_agent_changed_event_updates_tab_title(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()

        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "MyAgent", "test-model")
        )
        await pilot.pause()
        event_bus.publish(
            create_event(
                AgentChangedEvent,
                agent_id=agent_id,
                old_name="MyAgent",
                new_name="Developer",
            )
        )
        await pilot.pause()

        assert _title(app, agent_id) == "Developer [test-model]"


@pytest.mark.asyncio
async def test_title_follows_model_and_token_usage(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")
    titles = []

    async with app.run_test() as pilot:
        await pilot.pause()
        for event in [
            create_event(
                AgentStartedEvent, agent_id, "MyAgent", "claude-sonnet-4-5-20250929"
            ),
            create_event(
                AssistantRespondedEvent,
                agent_id,
                model="claude-sonnet-4-5-20250929",
                input_tokens=6_000,
            ),
            ModelChangedEvent(agent_id, "claude-sonnet-4-5-20250929", "large"),
            ConversationClearedEvent(agent_id),
        ]:
            event_bus.publish(event)
            await pilot.pause()
            titles.append(_title(app, agent_id))

    assert titles == [
        "MyAgent [claude-sonnet-4-5-20250929]",
        "MyAgent [claude-sonnet-4-5-20250929: 3.0%]",
        "MyAgent [large: 3.0%]",
        "MyAgent [large]",
    ]


@pytest.mark.asyncio
async def test_a_subagent_starts_with_no_tokens_used(textual_harness):
    event_bus, _, _, app = textual_harness
    sub_id = AgentId("Agent/Coding")

    async with app.run_test() as pilot:
        await pilot.pause()
        event_bus.publish(create_event(AgentStartedEvent, sub_id, "Coding", "small"))
        await pilot.pause()

        assert _title(app, sub_id) == "Coding [small: 0.0%]"


def _title(app, agent_id: AgentId) -> str:
    tab_id, _, _ = app.panel_ids_for(agent_id)
    return str(app.query_one(f"#{tab_id}").header.render())


@pytest.mark.asyncio
async def test_replayed_history_renders_as_cheap_entries(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()
        app.begin_replay()
        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(ToolCalledEvent(agent_id, "call-1", StubTool()))
        event_bus.publish(
            ToolResultEvent(agent_id, "call-1", SingleToolResult("replayed output"))
        )
        await pilot.pause()
        app.end_replay()

        await eventually(
            pilot,
            lambda: len(_tool_log(app, agent_id).query(CollapsedToolEntry)) == 1,
            "the replayed call to render as a cheap entry",
        )
        assert not _tool_log(app, agent_id).query(TextArea)


@pytest.mark.asyncio
async def test_a_subagent_tab_opened_during_replay_also_replays_cheaply(
    textual_harness,
):
    event_bus, _, _, app = textual_harness
    root_id = AgentId("Agent")
    sub_id = root_id.create_subagent_id("Helper", AgentIdSuffixer())

    async with app.run_test() as pilot:
        await pilot.pause()
        app.begin_replay()
        event_bus.publish(
            create_event(AgentStartedEvent, root_id, "Agent", "dummy-model")
        )
        event_bus.publish(
            create_event(AgentStartedEvent, sub_id, "Helper", "dummy-model")
        )
        await pilot.pause()
        event_bus.publish(ToolCalledEvent(sub_id, "call-1", StubTool()))
        event_bus.publish(
            ToolResultEvent(sub_id, "call-1", SingleToolResult("sub output"))
        )
        await pilot.pause()
        app.end_replay()

        await eventually(
            pilot,
            lambda: len(_tool_log(app, sub_id).query(CollapsedToolEntry)) == 1,
            "the subagent's replayed call to render as a cheap entry",
        )


@pytest.mark.asyncio
async def test_live_tool_calls_after_replay_build_collapsibles(textual_harness):
    event_bus, _, _, app = textual_harness
    agent_id = AgentId("Agent")

    async with app.run_test() as pilot:
        await pilot.pause()
        app.begin_replay()
        event_bus.publish(
            create_event(AgentStartedEvent, agent_id, "Agent", "dummy-model")
        )
        await pilot.pause()
        app.end_replay()

        event_bus.publish(ToolCalledEvent(agent_id, "call-live", StubTool()))
        event_bus.publish(
            ToolResultEvent(agent_id, "call-live", SingleToolResult("live output"))
        )

        await eventually(
            pilot,
            lambda: _latest_tool_text_area(app, agent_id).text == "live output",
            "the live call to build a collapsible",
        )
        assert not _tool_log(app, agent_id).query(CollapsedToolEntry)


ROOT_ID = AgentId("Agent")


async def _root_agent_spawns(pilot, event_bus, app, subagent_name, on_complete):
    from simple_agent.infrastructure.textual.widgets.agent_tabs import AgentTabs

    sub_id = ROOT_ID.create_subagent_id(subagent_name, AgentIdSuffixer())
    event_bus.publish(create_event(AgentStartedEvent, ROOT_ID, "Agent", "dummy-model"))
    event_bus.publish(
        create_event(
            AgentStartedEvent,
            sub_id,
            subagent_name,
            "dummy-model",
            on_complete=on_complete,
        )
    )
    tabs = app.query_one(AgentTabs)
    await eventually(
        pilot, lambda: tabs.has_agent_tab(sub_id), f"the {subagent_name} tab to exist"
    )
    return tabs, sub_id


@pytest.mark.asyncio
async def test_a_sync_subagent_tab_becomes_active_when_it_starts(textual_harness):
    event_bus, _, _, app = textual_harness

    async with app.run_test() as pilot:
        await pilot.pause()
        tabs, sub_id = await _root_agent_spawns(
            pilot, event_bus, app, "Helper", OnComplete.HUMAN_REVIEW
        )

        await eventually(
            pilot,
            lambda: tabs.active_workspace.agent_id == sub_id,
            "the sync subagent tab to be active",
        )
        await eventually(
            pilot,
            lambda: tabs.active_workspace.smart_input.has_focus,
            "the sync subagent input to be focused",
        )


@pytest.mark.asyncio
async def test_a_background_subagent_tab_does_not_steal_the_active_tab(
    textual_harness,
):
    event_bus, _, _, app = textual_harness

    async with app.run_test() as pilot:
        await pilot.pause()
        tabs, _ = await _root_agent_spawns(
            pilot, event_bus, app, "Helper", OnComplete.CLOSE
        )

        assert tabs.active_workspace.agent_id == ROOT_ID


@pytest.mark.asyncio
async def test_an_observer_tab_does_not_steal_the_active_tab(textual_harness):
    event_bus, _, _, app = textual_harness

    async with app.run_test() as pilot:
        await pilot.pause()
        tabs, _ = await _root_agent_spawns(
            pilot, event_bus, app, "Naming", OnComplete.STOP_AND_WAIT
        )

        assert tabs.active_workspace.agent_id == ROOT_ID
