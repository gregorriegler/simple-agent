from unittest.mock import AsyncMock, Mock

import pytest

from simple_agent.application.agent import Agent
from simple_agent.application.agent_factory import AgentFactory
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.brain import Brain
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.event_store import NoOpEventStore
from simple_agent.application.events import AssistantRespondedEvent
from simple_agent.application.inbox import Inbox
from simple_agent.application.llm import Messages
from simple_agent.application.session import Session
from simple_agent.application.slash_command_registry import (
    CommandParseError,
    SlashCommandRegistry,
)
from simple_agent.application.slash_commands import AgentCommand
from simple_agent.application.tool_results import SingleToolResult
from tests.application.model_switching_test import MockLLMProvider
from tests.event_spy import EventSpy
from tests.in_memory_agent_library import InMemoryAgentLibrary
from tests.inboxes_stub import ScriptedInboxes
from tests.test_helpers import DummyProjectTree, create_session_args
from tests.test_tool_library import ToolLibraryFactoryStub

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


async def test_agent_command_switches_to_requested_agent_brain():
    llm_provider = MockLLMProvider()
    initial_tools = Mock()
    initial_tools.execute_tool_call = AsyncMock(return_value=SingleToolResult())
    switched_tools = Mock()
    switched_tools.execute_tool_call = AsyncMock(return_value=SingleToolResult())
    brain_factory = Mock()
    next_brain = Brain(
        name="Developer",
        system_prompt="New prompt",
        llm=llm_provider.get("new-model"),
        tools=switched_tools,
    )
    brain_factory.build_brain.return_value = next_brain

    agent = Agent(
        agent_id=AgentId("Agent"),
        brain=Brain(
            name="Agent",
            system_prompt="",
            llm=llm_provider.get("default-model"),
            tools=initial_tools,
        ),
        llm_provider=llm_provider,
        inbox=Inbox(),
        event_bus=SimpleEventBus(),
        context=Messages(),
        brain_factory=brain_factory,
    )

    await agent.visit_agent_command(AgentCommand("developer"))

    assert agent.brain.name == "Developer"
    assert agent.brain.llm.model == "new-model"
    assert agent.brain.tools is switched_tools


async def test_agent_command_switches_model_for_follow_up_prompt():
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

    event_store = NoOpEventStore()
    agent_task_manager = AgentTaskManager()
    agent_factory = AgentFactory(
        event_bus,
        ToolLibraryFactoryStub(
            llm_provider.get("default-model"),
            interrupts=[],
            event_bus=event_bus,
            agent_library=agent_library,
        ),
        agent_library,
        inboxes,
        llm_provider,
        DummyProjectTree(),
        event_store=event_store,
        agent_task_manager=agent_task_manager,
        observation=None,
    )
    session = Session(
        AgentId("Agent"),
        AgentType("agent"),
        event_bus=event_bus,
        agent_factory=agent_factory,
        inboxes=inboxes,
        event_store=event_store,
        history_display=EventSpy(),
        agent_task_manager=agent_task_manager,
        observation=None,
    )

    await session.run_async(create_session_args(False, start_message="Start"))

    responses = [
        event.response for event in event_spy.get_events(AssistantRespondedEvent)
    ]
    assert "Response from new-model" in responses
