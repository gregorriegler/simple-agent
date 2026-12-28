from collections.abc import Callable

from simple_agent.application.agent_choice import AgentChoice
from simple_agent.application.agent_definition import AgentDefinition
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_library import AgentLibrary
from simple_agent.application.agent_type import AgentType
from simple_agent.application.agent_types import AgentTypes
from simple_agent.application.brain import Brain
from simple_agent.application.inbox import Inbox
from simple_agent.application.llm import LLMProvider
from simple_agent.application.project_tree import ProjectTree
from simple_agent.application.subagent_spawner import SubagentSpawner
from simple_agent.application.tool_library_factory import (
    ToolContext,
    ToolLibraryFactory,
)


class BrainFactory:
    def __init__(
        self,
        tool_library_factory: ToolLibraryFactory,
        agent_library: AgentLibrary,
        llm_provider: LLMProvider,
        project_tree: ProjectTree,
        create_spawner: Callable[[AgentId], SubagentSpawner],
    ):
        self._tool_library_factory = tool_library_factory
        self._agent_library = agent_library
        self._llm_provider = llm_provider
        self._project_tree = project_tree
        self._create_spawner = create_spawner

    def build_brain(
        self, agent_id: AgentId, agent_type: AgentType, inbox: Inbox
    ) -> Brain:
        definition = self._agent_library.read_agent_definition(agent_type)
        return self._build_brain(agent_id, definition, inbox)

    def build_chosen_brain(
        self,
        agent_id: AgentId,
        definition: AgentDefinition,
        inbox: Inbox,
        choice: AgentChoice,
    ) -> Brain:
        """An agent or model that is gone by now falls back to the original one."""
        agent_type = choice.agent_type
        if agent_type and agent_type.raw in self._agent_library.list_agent_types():
            definition = self._agent_library.read_agent_definition(agent_type)
        model = choice.model
        if model not in self._llm_provider.get_available_models():
            model = None
        return self._build_brain(agent_id, definition, inbox, model)

    def _build_brain(
        self,
        agent_id: AgentId,
        definition: AgentDefinition,
        inbox: Inbox,
        model: str | None = None,
    ) -> Brain:
        tool_context = ToolContext(definition.tool_keys(), agent_id, inbox)
        spawner = self._create_spawner(agent_id)
        subagents = definition.subagents(self._agent_library.list_agent_types())
        tools = self._tool_library_factory.create(
            tool_context, spawner, AgentTypes(subagents)
        )
        system_prompt = definition.prompt().render(self._project_tree)
        return Brain(
            name=definition.agent_name(),
            system_prompt=system_prompt,
            llm=self._llm_provider.get(model or definition.model(), tools=tools.tools),
            tools=tools,
        )
