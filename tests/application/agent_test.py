import pytest

from simple_agent.application.agent import Agent
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.brain import Brain
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import AgentChangedEvent, ModelChangedEvent
from simple_agent.application.inbox import Inbox
from simple_agent.application.llm import Messages, SystemMessage, UserMessage
from tests.agent.agent_interrupts_immediately_test import EmptyToolLibrary
from tests.application.model_switching_test import MockLLMProvider
from tests.event_spy import EventSpy


def _brain(provider, name, system_prompt, tools, model):
    return Brain(
        name=name,
        system_prompt=system_prompt,
        llm=provider.get(model),
        tools=tools,
    )


@pytest.mark.asyncio
async def test_agent_runtime_switch_updates_brain_configuration():
    provider = MockLLMProvider()
    old_tools = EmptyToolLibrary()
    new_tools = EmptyToolLibrary()
    context = Messages(system_prompt="old system prompt")
    context.user_says("Keep this history")
    agent = Agent(
        agent_id=AgentId("Agent"),
        brain=_brain(
            provider, "Old Agent", "old system prompt", old_tools, "default-model"
        ),
        llm_provider=provider,
        inbox=Inbox(),
        event_bus=SimpleEventBus(),
        context=context,
    )

    new_brain = _brain(
        provider, "New Agent", "new system prompt", new_tools, "new-model"
    )

    agent.update_brain(new_brain, AgentType("new"))

    assert agent.brain.name == "New Agent"
    assert agent.brain.llm.model == "new-model"
    assert agent.brain.tools is new_tools
    actual = agent.context.to_list()
    expected = [
        SystemMessage("new system prompt"),
        UserMessage("Keep this history"),
    ]
    assert actual == expected


@pytest.mark.asyncio
async def test_agent_runtime_switch_publishes_agent_changed_event():
    provider = MockLLMProvider()
    old_tools = EmptyToolLibrary()
    new_tools = EmptyToolLibrary()
    event_bus = SimpleEventBus()
    event_spy = EventSpy()
    event_bus.subscribe(AgentChangedEvent, event_spy)
    agent_id = AgentId("Agent")
    agent = Agent(
        agent_id=agent_id,
        brain=_brain(
            provider, "Old Agent", "old system prompt", old_tools, "default-model"
        ),
        llm_provider=provider,
        inbox=Inbox(),
        event_bus=event_bus,
        context=Messages(system_prompt="old system prompt"),
    )

    new_brain = _brain(
        provider, "New Agent", "new system prompt", new_tools, "new-model"
    )

    agent.update_brain(new_brain, AgentType("new"))

    actual = event_spy.get_events(AgentChangedEvent)
    assert actual == [
        AgentChangedEvent(
            agent_id,
            old_name="Old Agent",
            new_name="New Agent",
            new_type=AgentType("new"),
        )
    ]


@pytest.mark.asyncio
async def test_agent_runtime_switch_publishes_model_changed_before_agent_changed_event():
    provider = MockLLMProvider()
    event_bus = SimpleEventBus()
    event_spy = EventSpy()
    event_bus.subscribe(ModelChangedEvent, event_spy)
    event_bus.subscribe(AgentChangedEvent, event_spy)
    agent_id = AgentId("Agent")
    agent = Agent(
        agent_id=agent_id,
        brain=_brain(
            provider,
            "Old Agent",
            "old system prompt",
            EmptyToolLibrary(),
            "default-model",
        ),
        llm_provider=provider,
        inbox=Inbox(),
        event_bus=event_bus,
        context=Messages(system_prompt="old system prompt"),
    )

    new_brain = _brain(
        provider, "New Agent", "new system prompt", EmptyToolLibrary(), "new-model"
    )

    agent.update_brain(new_brain, AgentType("new"))

    actual = event_spy.get_all_events()
    assert actual == [
        ModelChangedEvent(agent_id, old_model="default-model", new_model="new-model"),
        AgentChangedEvent(
            agent_id,
            old_name="Old Agent",
            new_name="New Agent",
            new_type=AgentType("new"),
        ),
    ]
