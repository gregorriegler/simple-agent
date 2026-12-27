from unittest.mock import Mock

import pytest

from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import AssistantRespondedEvent
from simple_agent.application.slash_command_registry import (
    CommandParseError,
    SlashCommandRegistry,
)
from simple_agent.application.slash_commands import AgentCommand
from tests.application.model_switching_test import MockLLMProvider
from tests.creation import EmptyToolLibrary
from tests.event_spy import EventSpy
from tests.in_memory_agent_library import InMemoryAgentLibrary
from tests.inboxes_stub import ScriptedInboxes
from tests.test_helpers import create_session_args

pytestmark = pytest.mark.asyncio


async def test_slash_agent_command_parses_agent_name():
    registry = SlashCommandRegistry(available_agents=["developer", "review"])

    actual = registry.parse("/agent developer")

    assert isinstance(actual, AgentCommand)
    assert actual.agent_name == "developer"


async def test_slash_agent_command_rejects_unknown_agent_name():
    registry = SlashCommandRegistry(available_agents=["developer", "review"])

    with pytest.raises(CommandParseError, match="Unknown agent: unknown"):
        registry.parse("/agent unknown")


async def test_agent_command_switches_to_requested_agent_brain(
    create_agent, create_brain
):
    llm_provider = MockLLMProvider()
    switched_tools = EmptyToolLibrary()
    brain_factory = Mock()
    brain_factory.build_brain.return_value = create_brain(
        llm=llm_provider.get("new-model"), tools=switched_tools, name="Developer"
    )
    agent = create_agent(llm_provider=llm_provider, brain_factory=brain_factory)

    await agent.visit_agent_command(AgentCommand("developer"))

    assert agent.brain.name == "Developer"
    assert agent.brain.llm.model == "new-model"
    assert agent.brain.tools is switched_tools


async def test_agent_command_switches_model_for_follow_up_prompt(create_session):
    event_bus = SimpleEventBus()
    event_spy = EventSpy()
    event_bus.subscribe(AssistantRespondedEvent, event_spy)
    llm_provider = MockLLMProvider()
    inboxes = ScriptedInboxes(
        event_bus, inputs=["Hello", "/agent developer", "Do verify"]
    )
    agent_library = InMemoryAgentLibrary(
        agent="""---
name: Agent
---""",
        developer="""---
name: Developer
model: new-model
---""",
    )

    session = create_session(
        event_bus=event_bus,
        agent_library=agent_library,
        inboxes=inboxes,
        llm_provider=llm_provider,
    )

    await session.run_async(create_session_args(False, start_message="Start"))

    responses = [
        event.response for event in event_spy.get_events(AssistantRespondedEvent)
    ]
    assert "Response from new-model" in responses
