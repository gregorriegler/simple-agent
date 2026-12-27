import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import (
    AgentEvent,
    CheckpointReachedEvent,
    SessionEndedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.session_storage import FixedSessionStorage
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult
from simple_agent.infrastructure.event_logger import EventLogger
from simple_agent.infrastructure.file_event_store import FileEventStore
from simple_agent.infrastructure.file_system_agent_state_cleanup import (
    FileSystemAgentStateCleanup,
)
from simple_agent.infrastructure.subscribe_events import (
    subscribe_events,
    subscribe_persistence,
)

ALL_EVENTS = AgentEvent.__subclasses__()
NOT_PERSISTED = {
    CheckpointReachedEvent,
    SessionEndedEvent,
    SessionStartedEvent,
    UserPromptRequestedEvent,
}
REQUIRED_FIELDS = {
    ToolCalledEvent: {"call_id": "call-1", "call": ToolCall("ls")},
    ToolResultEvent: {"call_id": "call-1", "result": SingleToolResult("done")},
    ToolCancelledEvent: {"call_id": "call-1"},
}


def create_event(event_type, agent_id) -> AgentEvent:
    return event_type(agent_id, **REQUIRED_FIELDS.get(event_type, {}))


@pytest.fixture
def agent_id(tmp_path):
    return AgentId("Agent").with_root(FixedSessionStorage(tmp_path))


def test_persists_every_event_but_the_momentary_ones(tmp_path, agent_id):
    event_bus = SimpleEventBus()
    event_store = FileEventStore(tmp_path)
    subscribe_persistence(event_bus, event_store)

    for event_type in ALL_EVENTS:
        event_bus.publish(create_event(event_type, agent_id))

    persisted = [type(event) for event in event_store.load_all_events()]
    assert persisted == [e for e in ALL_EVENTS if e not in NOT_PERSISTED]


def test_logs_every_event(tmp_path, agent_id, caplog):
    event_bus = SimpleEventBus()
    subscribe_events(event_bus, EventLogger(), FileSystemAgentStateCleanup(tmp_path))

    with caplog.at_level("INFO", logger="simple_agent.events"):
        for event_type in ALL_EVENTS:
            event_bus.publish(create_event(event_type, agent_id))

    logged = [message.split(":")[0] for message in caplog.messages]
    assert logged == [e.__name__ for e in ALL_EVENTS]
