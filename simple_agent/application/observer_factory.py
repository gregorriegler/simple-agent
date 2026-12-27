from typing import Protocol

from .agent import Agent
from .agent_definition import AgentDefinition
from .agent_id import AgentId, AgentIdSuffixer
from .agent_task_manager import AgentTaskManager
from .agent_type import AgentType
from .inbox import Inbox
from .inboxes import Inboxes
from .llm import Messages
from .observer import Observer
from .observer_definition import ObserverDefinition
from .observer_inbox import ObserverInbox
from .observer_library import ObserverLibrary
from .on_complete import OnComplete


class ObserverAgentFactory(Protocol):
    def create_agent(
        self,
        agent_id: AgentId,
        definition: AgentDefinition,
        messages: Messages,
        agent_type: AgentType | None = None,
        inbox: Inbox | None = None,
        on_complete: OnComplete = OnComplete.HUMAN_REVIEW,
    ) -> Agent: ...

    def history_of(self, agent_id: AgentId) -> Messages: ...


class ObserverFactory:
    def __init__(
        self,
        agent_factory: ObserverAgentFactory,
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
        observer_id = self._claim_observer_id(definition.agent_name())
        return self._start(observer_id, definition, Messages(), AgentType(name))

    def create_from_history(self, agent_id: AgentId, agent_type: AgentType) -> Observer:
        definition = self._observer_library.read_observer_definition(agent_type.raw)
        self._claim_observer_id(definition.agent_name())
        context = self._agent_factory.history_of(agent_id)
        return self._start(agent_id, definition, context, agent_type)

    def _claim_observer_id(self, agent_name: str) -> AgentId:
        return self._observed_agent_id.create_subagent_id(agent_name, self._suffixer)

    def _start(
        self,
        observer_id: AgentId,
        definition: ObserverDefinition,
        context: Messages,
        agent_type: AgentType,
    ) -> Observer:
        inbox = self._inboxes.assign(observer_id, ObserverInbox())
        observer = self._agent_factory.create_agent(
            observer_id,
            definition,
            context,
            agent_type,
            inbox=inbox,
            on_complete=OnComplete.STOP_AND_WAIT,
        )
        self._agent_task_manager.start_task(observer_id, observer.start())
        return Observer(observer_id, inbox)
