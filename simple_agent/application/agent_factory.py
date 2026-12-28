from simple_agent.application.agent import Agent
from simple_agent.application.agent_choice import (
    ORIGINAL_CHOICE,
    AgentChoice,
    last_choice,
)
from simple_agent.application.agent_definition import AgentDefinition
from simple_agent.application.agent_id import AgentId, AgentIdSuffixer
from simple_agent.application.agent_library import AgentLibrary
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.brain_factory import BrainFactory
from simple_agent.application.event_bus import EventBus
from simple_agent.application.event_store import EventStore
from simple_agent.application.events_to_messages import (
    events_to_messages,
)
from simple_agent.application.inbox import Inbox
from simple_agent.application.inboxes import Inboxes
from simple_agent.application.llm import LLMProvider, Messages
from simple_agent.application.observation import Observation
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.project_tree import ProjectTree
from simple_agent.application.subagent_spawner import SubagentSpawner
from simple_agent.application.tool_library_factory import (
    ToolLibraryFactory,
)


class AgentFactory:
    def __init__(
        self,
        event_bus: EventBus,
        tool_library_factory: ToolLibraryFactory,
        agent_library: AgentLibrary,
        inboxes: Inboxes,
        llm_provider: LLMProvider,
        project_tree: ProjectTree,
        event_store: EventStore,
        agent_task_manager: AgentTaskManager,
        observation: Observation,
    ):
        self._event_bus = event_bus
        self._agent_library = agent_library
        self._inboxes = inboxes
        self._agent_suffixer = AgentIdSuffixer()
        self._llm_provider = llm_provider
        self._event_store = event_store
        self._agent_task_manager = agent_task_manager
        self._observation = observation
        self._brain_factory = BrainFactory(
            tool_library_factory,
            agent_library,
            llm_provider,
            project_tree,
            self.create_spawner,
        )

    def create_inbox(
        self, agent_id: AgentId, initial_message: str | None = None
    ) -> Inbox:
        inbox = self._inboxes.for_agent(agent_id)
        if initial_message:
            inbox.put(initial_message)
        return inbox

    def create_spawner(self, parent_agent_id: AgentId) -> SubagentSpawner:
        return SubagentSpawner(
            self,
            self._agent_library,
            self._agent_task_manager,
            parent_agent_id,
            self._agent_suffixer,
        )

    def history_of(self, agent_id: AgentId) -> Messages:
        events = self._event_store.load_events(agent_id)
        return events_to_messages(events, agent_id)

    def choice_of(self, agent_id: AgentId) -> AgentChoice:
        return last_choice(self._event_store.load_events(agent_id), agent_id)

    def create_new_agent(self, agent_id: AgentId, agent_type: AgentType) -> Agent:
        definition = self._agent_library.read_agent_definition(agent_type)
        return self.create_agent(agent_id, definition, Messages())

    def create_agent_from_history(
        self, agent_id: AgentId, agent_type: AgentType, on_complete: OnComplete
    ) -> Agent:
        definition = self._agent_library.read_agent_definition(agent_type)
        context = self.history_of(agent_id)

        return self.create_agent(
            agent_id,
            definition,
            context,
            on_complete=on_complete,
            choice=self.choice_of(agent_id),
        )

    def create_agent(
        self,
        agent_id: AgentId,
        definition: AgentDefinition,
        messages: Messages,
        inbox: Inbox | None = None,
        on_complete: OnComplete = OnComplete.HUMAN_REVIEW,
        choice: AgentChoice = ORIGINAL_CHOICE,
    ) -> Agent:
        inbox = inbox or self.create_inbox(agent_id)
        brain = self._brain_factory.build_chosen_brain(
            agent_id, definition, inbox, choice
        )
        messages.seed_system_prompt(brain.system_prompt)
        self._observation.watch(agent_id, definition, inbox, self)

        return Agent(
            agent_id=agent_id,
            brain=brain,
            llm_provider=self._llm_provider,
            inbox=inbox,
            event_bus=self._event_bus,
            context=messages,
            agent_type=definition.agent_type,
            available_agents=self._agent_library.list_agent_types(),
            brain_factory=self._brain_factory,
            on_complete=on_complete,
        )
