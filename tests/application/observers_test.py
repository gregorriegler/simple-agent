import asyncio

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import (
    AgentFinishedEvent,
    CheckpointReachedEvent,
    ConversationClearedEvent,
    ToolCalledEvent,
)
from simple_agent.application.inbox import Inbox
from simple_agent.application.observer import Observer
from simple_agent.application.observer_inbox import ObserverInbox
from simple_agent.application.observers import Observers
from simple_agent.application.tool_library import ToolCall
from tests.event_creation import create_event

AGENT = AgentId("Agent")
DIFF = "diff --git a/greeting.txt b/greeting.txt"
FENCED_DIFF = f"```diff\n{DIFF}\n```"


class ChangeReporterStub:
    def __init__(self, *diffs):
        self._diffs = list(diffs)

    async def diff(self) -> str:
        return self._diffs.pop(0) if self._diffs else ""


class RecordingObserver(Observer):
    def __init__(self, name, agent_id=None):
        super().__init__(agent_id or AgentId(f"Agent/{name}"), ObserverInbox())
        self.name = name
        self.observed = []
        self.closed = False

    def observe(self, packet: str) -> None:
        super().observe(packet)
        self.observed.append(packet)

    def close(self) -> None:
        super().close()
        self.closed = True


class ObserverSpawnerStub:
    def __init__(self):
        self.created = []

    def __call__(self, name: str) -> RecordingObserver:
        observer = RecordingObserver(name)
        self.created.append(observer)
        return observer

    def create_from_history(
        self, agent_id: AgentId, agent_type: AgentType
    ) -> RecordingObserver:
        observer = RecordingObserver(agent_type.raw, agent_id)
        self.created.append(observer)
        return observer


class IntentsStub:
    def __init__(self, intent=""):
        self._intent = intent

    def read(self, agent_id: AgentId) -> str:
        return self._intent

    def write(self, agent_id: AgentId, intent: str) -> None:
        self._intent = intent


async def settle():
    await asyncio.sleep(0)


def observers_of(
    event_bus, names, change_reporter, spawner, agent_input=None, intents=None
):
    return Observers(
        event_bus,
        AGENT,
        names,
        change_reporter,
        spawner,
        agent_input or Inbox(),
        intents or IntentsStub(),
    )


async def test_every_observer_of_the_agent_sees_the_diff():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming", "errors"], ChangeReporterStub(DIFF), spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert [observer.name for observer in spawner.created] == ["naming", "errors"]
    assert all(observer.observed == [FENCED_DIFF] for observer in spawner.created)


async def test_observers_stay_with_the_agent_and_are_fed_again():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    reporter = ChangeReporterStub(DIFF, "a later diff")
    observers_of(event_bus, ["naming"], reporter, spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert len(spawner.created) == 1
    assert spawner.created[0].observed == [FENCED_DIFF, "```diff\na later diff\n```"]


async def test_nothing_to_observe_without_changes():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming"], ChangeReporterStub(""), spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert spawner.created == []


async def test_another_agents_checkpoint_is_not_observed():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    event_bus.publish(CheckpointReachedEvent(AgentId("Other")))

    assert spawner.created == []


async def test_observers_are_closed_when_the_agent_finishes():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    event_bus.publish(create_event(AgentFinishedEvent, AGENT))

    assert spawner.created[0].closed


async def test_a_finished_agent_is_no_longer_observed():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF, DIFF), spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    event_bus.publish(create_event(AgentFinishedEvent, AGENT))
    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert len(spawner.created) == 1
    assert event_bus._subscriptions == []


async def test_observers_are_closed_when_the_session_is_cleared():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    event_bus.publish(ConversationClearedEvent(AGENT))

    assert spawner.created[0].closed


async def test_observers_are_recreated_after_the_session_is_cleared():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    reporter = ChangeReporterStub(DIFF, "a later diff")
    observers_of(event_bus, ["naming"], reporter, spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    event_bus.publish(ConversationClearedEvent(AGENT))
    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert len(spawner.created) == 2
    assert spawner.created[0].closed
    assert not spawner.created[1].closed


def suggest(text):
    return ToolCall("suggest", {"suggestion": text})


async def test_what_an_observer_found_reaches_the_agent():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    agent_input = Inbox()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner, agent_input)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    observer = spawner.created[0]
    event_bus.publish(
        ToolCalledEvent(
            observer.agent_id, "call-1", suggest("data1.txt should be greeting.txt")
        )
    )

    assert agent_input.drain() == [
        "💡 Suggestion from the naming observer:\ndata1.txt should be greeting.txt"
    ]


async def test_an_observation_without_a_suggestion_does_not_disturb_the_agent():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    agent_input = Inbox()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner, agent_input)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()
    observer = spawner.created[0]
    event_bus.publish(
        ToolCalledEvent(
            observer.agent_id,
            "call-1",
            ToolCall("complete-task", {"answer": "looks fine"}),
        )
    )

    assert agent_input.drain() == []


async def test_an_observer_learns_what_the_agent_is_trying_to_do():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(
        event_bus,
        ["naming"],
        ChangeReporterStub(DIFF),
        spawner,
        intents=IntentsStub("Store the greeting"),
    )

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert spawner.created[0].observed == [
        f"Intent: Store the greeting\n\n{FENCED_DIFF}"
    ]


async def test_an_observer_sees_the_diff_alone_when_no_intent_was_communicated():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert spawner.created[0].observed == [FENCED_DIFF]


async def test_a_resumed_observer_is_closed_when_the_session_is_cleared():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers = observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    observers.resume(AgentId("Agent/Naming"), AgentType("naming"))
    event_bus.publish(ConversationClearedEvent(AGENT))

    assert spawner.created[0].closed


async def test_what_a_resumed_observer_found_reaches_the_agent():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    agent_input = Inbox()
    observers = observers_of(
        event_bus, ["naming"], ChangeReporterStub(DIFF), spawner, agent_input
    )
    resumed_id = AgentId("Agent/Naming")

    observers.resume(resumed_id, AgentType("naming"))
    event_bus.publish(
        ToolCalledEvent(
            resumed_id, "call-1", suggest("data1.txt should be greeting.txt")
        )
    )

    assert agent_input.drain() == [
        "💡 Suggestion from the naming observer:\ndata1.txt should be greeting.txt"
    ]


async def test_a_resumed_observer_is_fed_the_next_diff_instead_of_a_second_one():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers = observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    observers.resume(AgentId("Agent/Naming"), AgentType("naming"))
    event_bus.publish(CheckpointReachedEvent(AGENT))
    await settle()

    assert len(spawner.created) == 1
    assert spawner.created[0].observed == [FENCED_DIFF]


async def test_an_agent_that_this_agent_does_not_observe_with_is_not_resumed():
    event_bus = SimpleEventBus()
    spawner = ObserverSpawnerStub()
    observers = observers_of(event_bus, ["naming"], ChangeReporterStub(DIFF), spawner)

    resumed = observers.resume(AgentId("Agent/Coding"), AgentType("coding"))

    assert not resumed
    assert spawner.created == []
