from __future__ import annotations

from typing import TYPE_CHECKING

from .agent_id import AgentId, AgentIdSuffixer
from .agent_task_manager import AgentTaskManager
from .agent_type import AgentType
from .inboxes import Inboxes
from .llm import Messages
from .observer import Observer
from .observer_definition import ObserverDefinition
from .observer_inbox import ObserverInbox
from .observer_library import ObserverLibrary
from .on_complete import OnComplete

if TYPE_CHECKING:
    from .agent_factory import AgentFactory


class ObserverSpawner:
    def __init__(
        self,
        agent_factory: AgentFactory,
        observer_library: ObserverLibrary,
        agent_task_manager: AgentTaskManager,
        inboxes: Inboxes,
        observed_agent_id: AgentId,
    ):
        self._agent_factory = agent_factory
        self._observer_library = observer_library
        self._agent_task_manager = agent_task_manager
        self._inboxes = inboxes
        self._observed_agent_id = observed_agent_id
        self._suffixer = AgentIdSuffixer()

    def __call__(self, name: str) -> Observer:
        definition = self._observer_library.read_observer_definition(name)
        observer_id = self._observed_agent_id.create_subagent_id(
            definition.agent_name(), self._suffixer
        )
        return self._start(observer_id, definition, Messages())

    def create_from_history(self, agent_id: AgentId, agent_type: AgentType) -> Observer:
        definition = self._observer_library.read_observer_definition(agent_type.raw)
        self._suffixer.take(agent_id)
        context = self._agent_factory.history_of(agent_id)
        return self._start(agent_id, definition, context)

    def _start(
        self,
        observer_id: AgentId,
        definition: ObserverDefinition,
        context: Messages,
    ) -> Observer:
        inbox = self._inboxes.assign(observer_id, ObserverInbox())
        agent = self._agent_factory.create_agent(
            observer_id,
            definition,
            context,
            inbox=inbox,
            on_complete=OnComplete.STOP_AND_WAIT,
        )
        self._agent_task_manager.start_task(observer_id, agent.start())
        return Observer(observer_id, inbox)
