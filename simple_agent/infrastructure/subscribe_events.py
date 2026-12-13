from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.event_store import EventStore
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantSaidEvent,
    AssistantThoughtEvent,
    ErrorEvent,
    ModelChangedEvent,
    SessionClearedEvent,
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
    SessionClearedEvent,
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
    SessionClearedEvent,
    ModelChangedEvent,
    AgentChangedEvent,
    SessionInterruptedEvent,
    ErrorEvent,
)


def subscribe_events(
    event_bus: SimpleEventBus,
    event_logger: EventLogger,
    agent_state_cleanup: FileSystemAgentStateCleanup,
    app: TextualApp | None = None,
):
    for event_type in LOGGED_EVENTS:
        event_bus.subscribe(event_type, event_logger.log_event)

    event_bus.subscribe(
        AgentFinishedEvent,
        lambda event: agent_state_cleanup.cleanup_for_agent(event.agent_id)
        if event.agent_id and event.agent_id.has_parent()
        else None,
    )
    event_bus.subscribe(
        SessionClearedEvent,
        lambda event: agent_state_cleanup.cleanup_for_agent(event.agent_id)
        if event.agent_id
        else None,
    )

    if app:

        def _post_domain_event(event):
            app.post_message(DomainEventMessage(event))

        for event_type in DISPLAYED_EVENTS:
            event_bus.subscribe(event_type, _post_domain_event)


def subscribe_persistence(
    event_bus: SimpleEventBus,
    event_store: EventStore,
    session: SessionStorage | None = None,
):
    """Subscribe event persistence. Call this AFTER replay to avoid re-persisting replayed events."""
    for event_type in PERSISTED_EVENTS:
        event_bus.subscribe(event_type, event_store.persist)

    if session is not None:
        # A cleared conversation continues as a fresh session, so nothing before
        # the clear is replayed or resumed.
        event_bus.subscribe(SessionClearedEvent, lambda _: session.rotate())
