import asyncio
import time
from unittest.mock import Mock

import pytest

from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import (
    AgentEvent,
    SessionInterruptedEvent,
    ToolCancelledEvent,
    ToolResultEvent,
)
from simple_agent.application.inbox import Inbox
from simple_agent.application.llm_stub import create_llm_stub
from simple_agent.application.tool_library import (
    Tool,
    ToolCall,
    ToolInvocation,
)
from simple_agent.application.tool_results import SingleToolResult
from tests.event_spy import EventSpy


class SlowLLM:
    @property
    def model(self) -> str:
        return "slow-model"

    async def call_async(self, messages):
        await asyncio.sleep(10)
        return _make_response("This should not be reached")


def _make_response(content: str):
    return Mock(content=content, model="test-model", usage=Mock(total_tokens=10))


def _make_inbox_with_message(message: str) -> Inbox:
    inbox = Inbox()
    inbox.put(message)
    inbox.close()
    return inbox


@pytest.mark.asyncio
async def test_cancel_interrupts_during_llm_call(create_agent, create_brain):
    """Cancelling the agent task should immediately interrupt a slow LLM call."""
    agent = create_agent(
        brain=create_brain(llm=SlowLLM()), inbox=_make_inbox_with_message("Hello")
    )

    start = time.monotonic()

    # Start agent as a task
    task = asyncio.create_task(agent.start())

    # Wait a bit then cancel
    await asyncio.sleep(0.1)
    task.cancel()

    # Wait for cancellation to complete
    try:
        await task
    except asyncio.CancelledError:
        pass

    elapsed = time.monotonic() - start

    assert elapsed < 1.0, (
        f"Cancellation took {elapsed:.1f}s - expected < 1s. "
        "task.cancel() should interrupt the LLM call immediately."
    )


class SlowTool:
    def __init__(self):
        self.started = asyncio.Event()
        self.was_cancelled = False

    async def execute(self, call: ToolCall):
        self.started.set()
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            self.was_cancelled = True
            raise
        return SingleToolResult("This should not be reached")


class SlowToolLibrary:
    def __init__(self, slow_tool: SlowTool):
        self._slow_tool = slow_tool
        self.tools: list[Tool] = []

    def resolve_tool_calls(self, tool_calls: list[ToolCall]) -> list[ToolInvocation]:
        return [ToolInvocation(call, self._slow_tool) for call in tool_calls]

    async def execute_tool_call(self, invocation: ToolInvocation):
        return await invocation.execute()


@pytest.mark.asyncio
async def test_cancel_interrupts_during_tool_execution(create_agent, create_brain):
    """Cancelling the agent task should immediately interrupt a slow tool call."""
    slow_tool = SlowTool()
    event_bus = SimpleEventBus()
    event_spy = EventSpy()
    event_bus.subscribe(AgentEvent, event_spy)
    agent = create_agent(
        brain=create_brain(
            llm=create_llm_stub([ToolCall("slow_tool")]),
            tools=SlowToolLibrary(slow_tool),
        ),
        event_bus=event_bus,
        inbox=_make_inbox_with_message("call the slow tool"),
    )

    task = asyncio.create_task(agent.start())
    await asyncio.wait_for(slow_tool.started.wait(), timeout=1)
    task.cancel()
    await asyncio.wait({task}, timeout=1)

    assert task.done(), "the agent is still waiting for its tool"
    assert slow_tool.was_cancelled
    event_spy.assert_occured(ToolCancelledEvent)
    event_spy.assert_occured(SessionInterruptedEvent)
    event_spy.assert_never_occured(ToolResultEvent)
