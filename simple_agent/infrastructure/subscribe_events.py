from simple_agent.application.agent_choice import standing_switches
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.event_store import EventStore
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantSaidEvent,
    AssistantThoughtEvent,
    ConversationClearedEvent,
    ErrorEvent,
    ModelChangedEvent,
    SessionEndedEvent,
    SessionInterruptedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.session_storage import SessionStorage
from simple_agent.infrastructure.event_logger import EventLogger
from simple_agent.infrastructure.file_system_agent_state_cleanup import (
    FileSystemAgentStateCleanup,
)
from simple_agent.infrastructure.textual.textual_app import TextualApp
from simple_agent.infrastructure.textual.textual_messages import DomainEventMessage

LOGGED_EVENTS = (
    SessionStartedEvent,
    UserPromptRequestedEvent,
    UserPromptedEvent,
    AssistantSaidEvent,
    AssistantThoughtEvent,
    ToolCalledEvent,
    ToolResultEvent,
    SessionInterruptedEvent,
    ErrorEvent,
    SessionEndedEvent,
    AgentStartedEvent,
    AgentChangedEvent,
)

DISPLAYED_EVENTS = (
    AgentStartedEvent,
    SessionStartedEvent,
    UserPromptRequestedEvent,
    ConversationClearedEvent,
    UserPromptedEvent,
    AssistantSaidEvent,
    AssistantRespondedEvent,
    AssistantThoughtEvent,
    ModelChangedEvent,
    AgentChangedEvent,
    ToolCalledEvent,
    ToolResultEvent,
    ToolCancelledEvent,
    SessionInterruptedEvent,
    ErrorEvent,
    SessionEndedEvent,
    AgentFinishedEvent,
)

PERSISTED_EVENTS = (
    UserPromptedEvent,
    AssistantRespondedEvent,
    AssistantSaidEvent,
    AssistantThoughtEvent,
    ToolCalledEvent,
    ToolResultEvent,
    ToolCancelledEvent,
    AgentStartedEvent,
    AgentFinishedEvent,
    ConversationClearedEvent,
    ModelChangedEvent,
    AgentChangedEvent,
    SessionInterruptedEvent,
    ErrorEvent,
)


class CleanupFinishedSubagent:
    def __init__(self, agent_state_cleanup: FileSystemAgentStateCleanup):
        self._agent_state_cleanup = agent_state_cleanup

    def handle(self, event: AgentFinishedEvent) -> None:
        if event.agent_id and event.agent_id.has_parent():
            self._agent_state_cleanup.cleanup_for_agent(event.agent_id)


class CleanupClearedAgent:
    def __init__(self, agent_state_cleanup: FileSystemAgentStateCleanup):
        self._agent_state_cleanup = agent_state_cleanup

    def handle(self, event: ConversationClearedEvent) -> None:
        if event.agent_id:
            self._agent_state_cleanup.cleanup_for_agent(event.agent_id)


class PostToApp:
    def __init__(self, app: TextualApp):
        self._app = app

    def handle(self, event: AgentEvent) -> None:
        self._app.post_message(DomainEventMessage(event))


class PersistEvents:
    def __init__(self, event_store: EventStore):
        self._event_store = event_store

    def handle(self, event: AgentEvent) -> None:
        self._event_store.persist(event)


class RotateSession:
    def __init__(self, session: SessionStorage, event_store: EventStore):
        self._session = session
        self._event_store = event_store

    def handle(self, event: ConversationClearedEvent) -> None:
        if event.agent_id is None or event.agent_id.has_parent():
            return
        events = self._event_store.load_events(event.agent_id)
        self._session.rotate()
        for switch in standing_switches(events, event.agent_id):
            self._event_store.persist(switch)


def subscribe_events(
    event_bus: SimpleEventBus,
    event_logger: EventLogger,
    agent_state_cleanup: FileSystemAgentStateCleanup,
    app: TextualApp | None = None,
):
    for event_type in LOGGED_EVENTS:
        event_bus.subscribe(event_type, event_logger)

    event_bus.subscribe(
        AgentFinishedEvent, CleanupFinishedSubagent(agent_state_cleanup)
    )
    event_bus.subscribe(
        ConversationClearedEvent, CleanupClearedAgent(agent_state_cleanup)
    )

    if app:
        post_to_app = PostToApp(app)
        for event_type in DISPLAYED_EVENTS:
            event_bus.subscribe(event_type, post_to_app)


def subscribe_persistence(
    event_bus: SimpleEventBus,
    event_store: EventStore,
    session: SessionStorage | None = None,
):
    persist_events = PersistEvents(event_store)
    for event_type in PERSISTED_EVENTS:
        event_bus.subscribe(event_type, persist_events)

    if session is not None:
        # Once the main agent is cleared it continues as a fresh session, so
        # nothing before the clear is replayed or resumed. Only the agent and
        # model it was switched to carry over.
        event_bus.subscribe(
            ConversationClearedEvent, RotateSession(session, event_store)
        )
