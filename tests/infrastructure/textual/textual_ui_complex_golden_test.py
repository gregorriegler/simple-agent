from typing import cast

import pytest
from approvaltests import verify
from textual.timer import Timer
from textual.widgets import Collapsible, TextArea

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.events import (
    AgentStartedEvent,
    AssistantRespondedEvent,
    ErrorEvent,
    SessionEndedEvent,
    SessionInterruptedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
)
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult, ToolResultStatus
from simple_agent.infrastructure.textual.textual_app import TextualApp
from simple_agent.infrastructure.textual.textual_messages import DomainEventMessage
from simple_agent.infrastructure.textual.widgets.tool_log import ToolLog
from simple_agent.tools.all_tools import TOOL_DECLARATIONS
from tests.event_creation import create_event
from tests.infrastructure.textual.test_utils import (
    MockUserInput,
    dump_ascii_screen,
    dump_ui_state,
    eventually,
)


@pytest.mark.asyncio
async def test_golden_complex_scenarios(tmp_path, monkeypatch):
    """
    Test complex UI scenarios:
    1. Subagents (tabs)
    2. Session Lifecycle (Interrupted, Error)
    3. Tool Call Variants (Cancelled, Diff, Suppressed)
    4. File Context Submission
    """

    class DummyTimer:
        def stop(self) -> None:
            return None

    def noop_set_interval(*args: object, **kwargs: object) -> Timer:
        return cast(Timer, DummyTimer())

    # Disable timers on ToolLog to prevent non-deterministic loading animations
    monkeypatch.setattr(ToolLog, "set_interval", noop_set_interval)

    agent_id = AgentId("Agent", root=tmp_path)
    mock_user_input = MockUserInput()
    app = TextualApp(
        user_input=mock_user_input,
        root_agent_id=agent_id,
        agent_task_manager=AgentTaskManager(),
        declarations=TOOL_DECLARATIONS,
    )

    # Disable loading timer
    app.set_interval = noop_set_interval

    timeline = []

    def capture_step(step_name: str):
        timeline.append(f"--- Step: {step_name} (Widget Tree) ---")
        timeline.append(dump_ui_state(app))
        timeline.append("")
        timeline.append(f"--- Step: {step_name} (ASCII UI) ---")
        timeline.append(dump_ascii_screen(app))
        timeline.append("")

    # Create a dummy file for file context test
    dummy_file = tmp_path / "test_context.txt"
    dummy_file.write_text("This is file content.", encoding="utf-8")

    async with app.run_test(size=(80, 24)) as pilot:
        await pilot.pause()
        capture_step("Initial State")

        # --- Scenario: Subagents ---
        sub_agent_id = AgentId("SubAgent", root=tmp_path)
        app.on_domain_event_message(
            DomainEventMessage(
                create_event(AgentStartedEvent, sub_agent_id, "SubAgent", "gpt-4")
            )
        )
        await pilot.pause()
        capture_step("SubAgent Started")

        app.on_domain_event_message(
            DomainEventMessage(
                create_event(
                    AssistantRespondedEvent,
                    sub_agent_id,
                    "Hello from SubAgent",
                    "gpt-4",
                )
            )
        )
        await pilot.pause()
        capture_step("SubAgent Spoke")

        app.on_domain_event_message(DomainEventMessage(SessionEndedEvent(sub_agent_id)))
        await eventually(
            pilot,
            lambda: not app.query("#tab-SubAgent"),
            "the closed tab to be gone",
        )
        await pilot.pause()
        capture_step("SubAgent Ended")

        # --- Scenario: Lifecycle & Errors ---
        app.on_domain_event_message(
            DomainEventMessage(ErrorEvent(agent_id, "Something went wrong"))
        )
        await pilot.pause()
        capture_step("Error Event")

        app.on_domain_event_message(
            DomainEventMessage(SessionInterruptedEvent(agent_id))
        )
        await pilot.pause()
        capture_step("Session Interrupted")

        # --- Scenario: Tool Call Variants ---

        # 1. Suppressed Tool Call (write-todos)
        call_id_todo = "call-todo"
        app.on_domain_event_message(
            DomainEventMessage(
                ToolCalledEvent(
                    agent_id,
                    call_id_todo,
                    ToolCall("write_todos()"),
                )
            )
        )
        await pilot.pause()
        capture_step("Tool Call (Suppressed)")

        # 2. Diff Result
        call_id_diff = "call-diff"
        app.on_domain_event_message(
            DomainEventMessage(
                ToolCalledEvent(
                    agent_id,
                    call_id_diff,
                    ToolCall("apply_diff()"),
                )
            )
        )
        await pilot.pause()

        diff_content = """<<<<<<< SEARCH
old line
=======
new line
>>>>>>> REPLACE"""
        result_diff = SingleToolResult(
            message=diff_content,
            display_language="diff",
            status=ToolResultStatus.SUCCESS,
        )
        app.on_domain_event_message(
            DomainEventMessage(ToolResultEvent(agent_id, call_id_diff, result_diff))
        )
        await pilot.pause()
        capture_step("Tool Result (Diff)")

        # 3. Cancelled Tool
        call_id_cancel = "call-cancel"
        app.on_domain_event_message(
            DomainEventMessage(
                ToolCalledEvent(
                    agent_id,
                    call_id_cancel,
                    ToolCall("long_running()"),
                )
            )
        )
        await pilot.pause()

        # Wait for the tool call to be rendered
        await pilot.pause()

        app.on_domain_event_message(
            DomainEventMessage(ToolCancelledEvent(agent_id, call_id_cancel))
        )
        await pilot.pause()

        # Verification: Wait for UI update
        # We need to ensure the Collapsible title has updated to include "(Cancelled)"
        # This might take a cycle.
        async def wait_for_cancel():
            for _ in range(10):
                await pilot.pause(0.1)
                # Check directly in the app widget tree
                try:
                    # Find the collapsible for the cancelled tool
                    # We iterate over collapsibles to find the one with the title
                    for widget in app.query(Collapsible):
                        if "long_running()" in str(
                            widget.title
                        ) and "(Cancelled)" in str(widget.title):
                            return
                except Exception:
                    pass

        await wait_for_cancel()
        capture_step("Tool Cancelled")

        # --- Scenario: File Context Submission ---
        # We simulate typing a file reference.
        text_area = app.query_one("#user-input", TextArea)

        file_path_str = str(dummy_file.absolute())
        marker = f"[📦{file_path_str}]"
        text_area.text = f"Look at this file: {marker}"

        await pilot.press("enter")
        await pilot.pause()
        capture_step("File Context Submitted")

        # Verify Mock Input
        assert len(mock_user_input.submitted_content) == 1
        submitted = mock_user_input.submitted_content[0]
        assert "Look at this file: " in submitted
        assert f'<file_context path="{file_path_str}">' in submitted
        assert "This is file content." in submitted

        # Verify timeline
        verify("\n".join(timeline))
