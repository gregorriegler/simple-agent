from collections.abc import Callable
from dataclasses import dataclass

from simple_agent.application.agent_choice import ORIGINAL_CHOICE, last_choice
from simple_agent.application.agent_factory import AgentFactory
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_library import AgentLibrary
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.checkpoint_detector import CheckpointDetector
from simple_agent.application.display_type import DisplayType
from simple_agent.application.event_bus import EventBus, EventHandler
from simple_agent.application.event_store import EventStore
from simple_agent.application.events import AgentEvent, SessionStartedEvent
from simple_agent.application.events_to_messages import (
    events_to_messages,
)
from simple_agent.application.history_replayer import HistoryReplayer
from simple_agent.application.inboxes import Inboxes
from simple_agent.application.llm import LLMProvider, Messages
from simple_agent.application.observation import Observation
from simple_agent.application.project_tree import ProjectTree
from simple_agent.application.report_to_parent import ReportToParent
from simple_agent.application.tool_library_factory import ToolLibraryFactory


@dataclass
class SessionArgs:
    continue_session: bool = False
    start_message: str | None = None
    show_system_prompt: bool = False
    display_type: DisplayType = DisplayType.TEXTUAL
    stub_llm: bool = False
    non_interactive: bool = False
    agent: str | None = None


class Session:
    def __init__(
        self,
        starting_agent_id: AgentId,
        event_bus: EventBus,
        tool_library_factory: ToolLibraryFactory,
        agent_library: AgentLibrary,
        inboxes: Inboxes,
        llm_provider: LLMProvider,
        project_tree: ProjectTree,
        event_store: EventStore,
        history_display: EventHandler[AgentEvent],
        agent_task_manager: AgentTaskManager,
        on_replay_complete: Callable[[], None] | None = None,
        observation: Observation | None = None,
    ):
        self._starting_agent_id = starting_agent_id
        self._event_bus = event_bus
        self._tool_library_factory = tool_library_factory
        self._agent_library = agent_library
        self._inboxes = inboxes
        self._llm_provider = llm_provider
        self._project_tree = project_tree
        self._event_store = event_store
        self._history_display = history_display
        self._agent_task_manager = agent_task_manager
        self._on_replay_complete = on_replay_complete
        self._observation = observation
        self._checkpoint_detector = CheckpointDetector(event_bus)
        self._report_to_parent = ReportToParent(event_bus, inboxes)

    def _resumed_as_observer(self, agent_id: AgentId, agent_type: AgentType) -> bool:
        if not self._observation:
            return False
        return self._observation.resume(agent_id, agent_type)

    async def run_async(
        self,
        args: SessionArgs,
    ):
        agent_factory = AgentFactory(
            self._event_bus,
            self._tool_library_factory,
            self._agent_library,
            self._inboxes,
            self._llm_provider,
            self._project_tree,
            event_store=self._event_store,
            agent_task_manager=self._agent_task_manager,
            observation=self._observation,
        )

        self._event_bus.publish(
            SessionStartedEvent(self._starting_agent_id, args.continue_session)
        )

        unfinished_subagents = []
        if args.continue_session:
            history_replayer = HistoryReplayer(self._history_display, self._event_store)
            unfinished_subagents = await history_replayer.replay_all_agents_async(
                self._starting_agent_id
            )
            events = self._event_store.load_events(self._starting_agent_id)
            context = events_to_messages(events, self._starting_agent_id)
            choice = last_choice(events, self._starting_agent_id)
        else:
            context = Messages()
            choice = ORIGINAL_CHOICE

        if self._on_replay_complete:
            self._on_replay_complete()

        agent_definition = self._agent_library._starting_agent_definition()
        agent_inbox = agent_factory.create_inbox(
            self._starting_agent_id, args.start_message
        )
        agent = agent_factory.create_agent(
            self._starting_agent_id,
            agent_definition,
            context,
            agent_definition.agent_type,
            inbox=agent_inbox,
            choice=choice,
        )

        for event in unfinished_subagents:
            if event.agent_id is None or event.agent_type is None:
                continue
            if self._resumed_as_observer(event.agent_id, event.agent_type):
                continue
            subagent = agent_factory.create_agent_from_history(
                event.agent_id, event.agent_type, event.on_complete
            )
            self._agent_task_manager.start_task(event.agent_id, subagent.start())

        await agent.start()
