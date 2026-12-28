from __future__ import annotations

from typing import TYPE_CHECKING

from simple_agent.application.agent_id import AgentId, AgentIdSuffixer
from simple_agent.application.agent_library import AgentLibrary
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.inboxes import Inboxes
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.subagent import Subagent

if TYPE_CHECKING:
    from simple_agent.application.agent_factory import AgentFactory


class SubagentSpawner:
    def __init__(
        self,
        agent_factory: AgentFactory,
        agent_library: AgentLibrary,
        agent_task_manager: AgentTaskManager,
        inboxes: Inboxes,
        parent_agent_id: AgentId,
        suffixer: AgentIdSuffixer,
    ):
        self._agent_factory = agent_factory
        self._agent_library = agent_library
        self._agent_task_manager = agent_task_manager
        self._inboxes = inboxes
        self._parent_agent_id = parent_agent_id
        self._suffixer = suffixer

    def __call__(
        self, agent_type: AgentType, task_description: str, background: bool = False
    ) -> Subagent:
        definition = self._agent_library.read_agent_definition(agent_type)
        agent_id = self._parent_agent_id.create_subagent_id(
            definition.agent_name(), self._suffixer
        )
        inbox = self._inboxes.for_agent(agent_id)
        if task_description:
            inbox.put(task_description)
        agent = self._agent_factory.create_agent(
            agent_id,
            definition,
            self._agent_factory.history_of(agent_id),
            inbox=inbox,
            on_complete=OnComplete.CLOSE if background else OnComplete.HUMAN_REVIEW,
        )
        task = self._agent_task_manager.start_task(agent_id, agent.start())
        return Subagent(task, inbox)

    def spawn_from_history(
        self, agent_id: AgentId, agent_type: AgentType, on_complete: OnComplete
    ) -> None:
        self._suffixer.take(agent_id)
        agent = self._agent_factory.create_agent_from_history(
            agent_id, agent_type, on_complete
        )
        self._agent_task_manager.start_task(agent_id, agent.start())
