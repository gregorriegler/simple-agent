import asyncio

from simple_agent.application.inbox import Inbox
from simple_agent.application.tool_results import ToolResult


class SpawnedSubagent:
    def __init__(self, task: "asyncio.Task[ToolResult]", inbox: Inbox):
        self._task = task
        self._inbox = inbox

    async def result(self) -> ToolResult:
        """Whoever stops waiting does not stop the subagent."""
        return await asyncio.shield(self._task)

    async def end(self) -> None:
        """The subagent stops and is not asked for more."""
        self._inbox.close()
        self._task.cancel()
        await asyncio.gather(self._task, return_exceptions=True)
