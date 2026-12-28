import pytest

from simple_agent.application.agent_definition import AgentDefinition
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import AgentFinishedEvent
from simple_agent.application.inbox import Inbox
from simple_agent.application.inboxes import AgentInboxes
from simple_agent.application.observer_spawner import ObserverSpawner
from tests.event_creation import create_event
from tests.observer_stubs import ObserverLibraryStub
from tests.system_prompt_generator_test import GroundRulesStub
from tests.test_helpers import EmbeddedContentStub

AGENT = AgentId("Agent")


def observed_by(observers: list[str]) -> AgentDefinition:
    return AgentDefinition(
        AgentType("agent"),
        f"---\nname: Agent\nobservers: {observers}\n---",
        GroundRulesStub("Test system prompt"),
        EmbeddedContentStub(),
    )


async def test_a_finished_agents_observers_cannot_be_resumed(
    create_observation, create_agent_factory
):
    event_bus = SimpleEventBus()
    inboxes = AgentInboxes()
    observation = create_observation(event_bus, inboxes=inboxes)
    observation.watch(AGENT, observed_by(["naming"]), Inbox(), create_agent_factory())

    event_bus.publish(create_event(AgentFinishedEvent, AGENT))
    resumed = observation.resume(AgentId("Agent/Naming"), AgentType("naming"))
    inboxes.for_agent(AgentId("Agent/Naming")).close()

    assert not resumed


@pytest.mark.parametrize("resumed", ["Agent/Naming", "Agent/Naming-2"])
async def test_a_new_observer_never_gets_the_id_of_a_resumed_one(
    resumed, create_agent_factory
):
    spawn = ObserverSpawner(
        create_agent_factory(),
        ObserverLibraryStub(),
        AgentTaskManager(),
        AgentInboxes(),
        AGENT,
    )

    observers = [
        spawn.create_from_history(AgentId(resumed), AgentType("naming")),
        spawn("naming"),
        spawn("naming"),
    ]
    for observer in observers:
        observer.close()

    ids = {observer.agent_id for observer in observers}
    assert len(ids) == 3, f"an id was given twice: {ids}"
