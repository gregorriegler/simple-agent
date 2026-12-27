from simple_agent.application.agent_types import AgentTypes
from simple_agent.application.subagent_spawner import SubagentSpawner
from simple_agent.application.tool_library_factory import (
    ToolContext,
    ToolLibraryFactory,
)
from simple_agent.infrastructure.file_intents import FileIntents
from simple_agent.infrastructure.file_todos import FileTodos
from simple_agent.tools import AllTools


class FixedLLMProvider:
    """Hands one LLM out, whatever model is asked for."""

    def __init__(self, llm):
        self._llm = llm

    def get(self, model_name: str | None = None, tools: list | None = None):
        return self._llm

    def get_available_models(self) -> list[str]:
        return [self._llm.model]


class ToolLibraryStub(AllTools):
    def __init__(self, tool_context, spawner, agent_types, interrupts=None):
        super().__init__(
            tool_context=tool_context,
            spawner=spawner,
            agent_types=agent_types,
            intents=FileIntents(),
            todos=FileTodos(),
        )
        self.interrupts = interrupts or []
        self.counter = 0

    async def execute_tool_call(self, tool_call):
        if (
            self.interrupts
            and self.counter < len(self.interrupts)
            and self.interrupts[self.counter]
        ):
            self.counter += 1
            raise KeyboardInterrupt()
        result = await tool_call.execute()
        self.counter += 1
        return result


class ToolLibraryFactoryStub(ToolLibraryFactory):
    def __init__(self, interrupts=None):
        self._interrupts = interrupts

    def create(
        self,
        tool_context: ToolContext,
        spawner: SubagentSpawner,
        agent_types: AgentTypes,
    ) -> AllTools:
        return ToolLibraryStub(
            tool_context, spawner, agent_types, interrupts=self._interrupts
        )
