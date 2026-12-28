"""Builds the objects under test with sensible defaults.

A new constructor parameter needs a default here and nowhere else. Tests reach
these functions through the fixtures in conftest.py.
"""

from collections.abc import Sequence

from simple_agent.application.agent import Agent
from simple_agent.application.agent_factory import AgentFactory
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_library import AgentLibrary
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.agent_types import AgentTypes
from simple_agent.application.brain import Brain
from simple_agent.application.brain_factory import BrainFactory
from simple_agent.application.event_bus import EventBus, SimpleEventBus
from simple_agent.application.event_store import EventStore, NoOpEventStore
from simple_agent.application.inbox import Inbox
from simple_agent.application.inboxes import AgentInboxes, Inboxes
from simple_agent.application.llm import LLM, LLMProvider, Messages
from simple_agent.application.llm_stub import StubLLMProvider, create_llm_stub
from simple_agent.application.observation import Observation
from simple_agent.application.session import Session
from simple_agent.application.tool_library import Tool, ToolInvocation, ToolLibrary
from simple_agent.application.tool_library_factory import (
    ToolContext,
    ToolLibraryFactory,
)
from simple_agent.application.tool_results import SingleToolResult
from simple_agent.infrastructure.agent_library import BuiltinAgentLibrary
from simple_agent.infrastructure.file_intents import FileIntents
from simple_agent.infrastructure.file_todos import FileTodos
from simple_agent.tools.all_tools import AllTools, AllToolsFactory
from tests.event_spy import EventSpy
from tests.in_memory_agent_library import InMemoryAgentLibrary
from tests.observer_stubs import ChangeReporterStub, ObserverLibraryStub
from tests.test_helpers import DummyProjectTree
from tests.test_tool_library import FixedLLMProvider


class EmptyToolLibrary:
    def __init__(self):
        self.tools: list[Tool] = []

    def resolve_tool_calls(self, tool_calls):
        return []

    async def execute_tool_call(self, tool_call: ToolInvocation):
        return SingleToolResult()


def create_brain(
    llm: LLM | None = None,
    tools: ToolLibrary | None = None,
    name: str = "Agent",
    system_prompt: str = "system prompt",
) -> Brain:
    return Brain(
        name=name,
        system_prompt=system_prompt,
        llm=llm or create_llm_stub([]),
        tools=tools or EmptyToolLibrary(),
    )


def create_brain_factory(
    agent_library: AgentLibrary | None = None,
    llm_provider: LLMProvider | None = None,
) -> BrainFactory:
    agent_library = agent_library or InMemoryAgentLibrary(agent="---\nname: Agent\n---")
    llm_provider = llm_provider or StubLLMProvider.dummy()
    return BrainFactory(
        AllToolsFactory(FileIntents(), FileTodos()),
        agent_library,
        llm_provider,
        DummyProjectTree(),
        create_agent_factory(
            agent_library=agent_library, llm_provider=llm_provider
        ).create_spawner,
    )


def create_agent(
    brain: Brain | None = None,
    event_bus: EventBus | None = None,
    inbox: Inbox | None = None,
    context: Messages | None = None,
    llm_provider: LLMProvider | None = None,
    brain_factory: BrainFactory | None = None,
) -> Agent:
    brain = brain or create_brain()
    return Agent(
        agent_id=AgentId("Agent"),
        brain=brain,
        llm_provider=llm_provider or FixedLLMProvider(brain.llm),
        inbox=inbox or Inbox(),
        event_bus=event_bus or SimpleEventBus(),
        context=Messages() if context is None else context,
        agent_type=AgentType("agent"),
        available_agents=["agent"],
        brain_factory=brain_factory or create_brain_factory(),
    )


def create_observation(
    event_bus: EventBus | None = None,
    agent_task_manager: AgentTaskManager | None = None,
    inboxes: Inboxes | None = None,
    diffs: Sequence[str] = ("",),
) -> Observation:
    return Observation(
        event_bus or SimpleEventBus(),
        ObserverLibraryStub(),
        ChangeReporterStub(diffs),
        agent_task_manager or AgentTaskManager(),
        FileIntents(),
        inboxes or AgentInboxes(),
    )


def create_agent_factory(
    event_bus: EventBus | None = None,
    tool_library_factory: ToolLibraryFactory | None = None,
    agent_library: AgentLibrary | None = None,
    inboxes: Inboxes | None = None,
    llm_provider: LLMProvider | None = None,
    event_store: EventStore | None = None,
    agent_task_manager: AgentTaskManager | None = None,
    observation: Observation | None = None,
) -> AgentFactory:
    event_bus = event_bus or SimpleEventBus()
    inboxes = inboxes or AgentInboxes()
    agent_task_manager = agent_task_manager or AgentTaskManager()
    return AgentFactory(
        event_bus=event_bus,
        tool_library_factory=tool_library_factory
        or AllToolsFactory(FileIntents(), FileTodos()),
        agent_library=agent_library
        or InMemoryAgentLibrary(agent="---\nname: Agent\n---"),
        inboxes=inboxes,
        llm_provider=llm_provider or StubLLMProvider.dummy(),
        project_tree=DummyProjectTree(),
        event_store=event_store or NoOpEventStore(),
        agent_task_manager=agent_task_manager,
        observation=observation
        or create_observation(event_bus, agent_task_manager, inboxes),
    )


def create_session(
    event_bus: EventBus | None = None,
    tool_library_factory: ToolLibraryFactory | None = None,
    agent_library: AgentLibrary | None = None,
    inboxes: Inboxes | None = None,
    llm_provider: LLMProvider | None = None,
    event_store: EventStore | None = None,
    agent_task_manager: AgentTaskManager | None = None,
    observation: Observation | None = None,
    history_display=None,
) -> Session:
    event_bus = event_bus or SimpleEventBus()
    inboxes = inboxes or AgentInboxes()
    event_store = event_store or NoOpEventStore()
    agent_task_manager = agent_task_manager or AgentTaskManager()
    observation = observation or create_observation(
        event_bus, agent_task_manager, inboxes
    )
    return Session(
        AgentId("Agent"),
        AgentType("agent"),
        event_bus=event_bus,
        agent_factory=create_agent_factory(
            event_bus=event_bus,
            tool_library_factory=tool_library_factory,
            agent_library=agent_library,
            inboxes=inboxes,
            llm_provider=llm_provider,
            event_store=event_store,
            agent_task_manager=agent_task_manager,
            observation=observation,
        ),
        inboxes=inboxes,
        event_store=event_store,
        history_display=history_display or EventSpy(),
        observation=observation,
    )


def create_all_tools_for_test(tool_keys: list[str] | None = None) -> AllTools:
    agent_library = BuiltinAgentLibrary()
    agent_id = AgentId("Agent")
    return AllTools(
        tool_context=ToolContext(tool_keys or [], agent_id),
        spawner=create_agent_factory(agent_library=agent_library).create_spawner(
            agent_id
        ),
        agent_types=AgentTypes(agent_library.list_agent_types()),
        intents=FileIntents(),
        todos=FileTodos(),
    )
