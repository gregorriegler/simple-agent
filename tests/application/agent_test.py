import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import AgentChangedEvent, ModelChangedEvent
from simple_agent.application.llm import Messages, SystemMessage, UserMessage
from tests.application.model_switching_test import MockLLMProvider
from tests.creation import EmptyToolLibrary
from tests.event_spy import EventSpy


@pytest.mark.asyncio
async def test_agent_runtime_switch_updates_brain_configuration(
    create_agent, create_brain
):
    provider = MockLLMProvider()
    new_tools = EmptyToolLibrary()
    context = Messages(system_prompt="old system prompt")
    context.user_says("Keep this history")
    agent = create_agent(
        brain=create_brain(llm=provider.get("default-model"), name="Old Agent"),
        context=context,
        llm_provider=provider,
    )

    new_brain = create_brain(
        llm=provider.get("new-model"),
        tools=new_tools,
        name="New Agent",
        system_prompt="new system prompt",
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
async def test_agent_runtime_switch_publishes_agent_changed_event(
    create_agent, create_brain
):
    provider = MockLLMProvider()
    new_tools = EmptyToolLibrary()
    event_bus = SimpleEventBus()
    event_spy = EventSpy()
    event_bus.subscribe(AgentChangedEvent, event_spy)
    agent_id = AgentId("Agent")
    agent = create_agent(
        brain=create_brain(llm=provider.get("default-model"), name="Old Agent"),
        event_bus=event_bus,
        llm_provider=provider,
    )

    new_brain = create_brain(
        llm=provider.get("new-model"),
        tools=new_tools,
        name="New Agent",
        system_prompt="new system prompt",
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
async def test_agent_runtime_switch_publishes_model_changed_before_agent_changed_event(
    create_agent, create_brain
):
    provider = MockLLMProvider()
    event_bus = SimpleEventBus()
    event_spy = EventSpy()
    event_bus.subscribe(ModelChangedEvent, event_spy)
    event_bus.subscribe(AgentChangedEvent, event_spy)
    agent_id = AgentId("Agent")
    agent = create_agent(
        brain=create_brain(llm=provider.get("default-model"), name="Old Agent"),
        event_bus=event_bus,
        llm_provider=provider,
    )

    new_brain = create_brain(
        llm=provider.get("new-model"),
        name="New Agent",
        system_prompt="new system prompt",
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
