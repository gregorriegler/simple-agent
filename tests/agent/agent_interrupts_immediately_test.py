import asyncio
import time
from unittest.mock import Mock

import pytest

from simple_agent.application.inbox import Inbox
from simple_agent.application.tool_library import (
    Tool,
    ToolInvocation,
)
from simple_agent.application.tool_results import SingleToolResult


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
    async def __call__(self, **kwargs):
        await asyncio.sleep(10)
        return SingleToolResult("This should not be reached")


class ToolCallingLLM:
    def __init__(self):
        self._call_count = 0

    @property
    def model(self) -> str:
        return "tool-calling-model"

    async def call_async(self, messages):
        self._call_count += 1
        if self._call_count == 1:
            return _make_response("<tool>slow_tool</tool>")
        return _make_response("Done")


class ToolCallingToolLibrary:
    def __init__(self, slow_tool: SlowTool):
        self._slow_tool = slow_tool
        self.tools: list[Tool] = []

    async def execute_tool_call(self, tool_call: ToolInvocation):
        return await self._slow_tool()


@pytest.mark.asyncio
async def test_cancel_interrupts_during_tool_execution(create_agent, create_brain):
    """Cancelling the agent task should immediately interrupt a slow tool call."""
    agent = create_agent(
        brain=create_brain(
            llm=ToolCallingLLM(), tools=ToolCallingToolLibrary(SlowTool())
        ),
        inbox=_make_inbox_with_message("call the slow tool"),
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
        "task.cancel() should interrupt tool execution immediately."
    )
