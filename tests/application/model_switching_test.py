import pytest

from simple_agent.application.agent_factory import AgentFactory
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.agent_type import AgentType
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.event_store import NoOpEventStore
from simple_agent.application.llm import (
    LLM,
    ChatMessages,
    LLMProvider,
    LLMResponse,
    TokenUsage,
    UserMessage,
)
from simple_agent.application.session import Session
from tests.event_spy import EventSpy
from tests.in_memory_agent_library import InMemoryAgentLibrary
from tests.inboxes_stub import ScriptedInboxes
from tests.test_helpers import DummyProjectTree, create_session_args
from tests.test_tool_library import ToolLibraryFactoryStub


class MockLLM(LLM):
    def __init__(self, model_name: str):
        self._model_name = model_name
        self.calls = []

    @property
    def model(self) -> str:
        return self._model_name

    async def call_async(self, messages: ChatMessages) -> LLMResponse:
        self.calls.append(messages)
        return LLMResponse(
            answer=f"Response from {self._model_name}",
            model=self._model_name,
            usage=TokenUsage(0, 0, 0),
        )


class MockLLMProvider(LLMProvider):
    def __init__(self):
        self.llms = {}

    def get(self, model_name: str | None = None, tools: list | None = None) -> LLM:
        name = model_name or "default"
        if name not in self.llms:
            self.llms[name] = MockLLM(name)
        return self.llms[name]

    def get_available_models(self) -> list[str]:
        return list(self.llms.keys())


@pytest.mark.asyncio
async def test_model_switching_uses_new_llm_instance():
    # Setup
    event_bus = SimpleEventBus()
    llm_provider = MockLLMProvider()

    # User inputs: initial message, command, subsequent message
    inboxes = ScriptedInboxes(
        event_bus, inputs=["Hello", "/model specialized-gpt", "Do verify"]
    )

    starting_agent_id = AgentId("Agent")
    event_store = NoOpEventStore()
    agent_task_manager = AgentTaskManager()
    agent_factory = AgentFactory(
        event_bus,
        ToolLibraryFactoryStub(
            llm_provider.get("default"),
            interrupts=[],
            event_bus=event_bus,
        ),
        InMemoryAgentLibrary(
            agent="""---
name: Agent
---"""
        ),
        inboxes,
        llm_provider,
        DummyProjectTree(),
        event_store=event_store,
        agent_task_manager=agent_task_manager,
        observation=None,
    )
    session = Session(
        starting_agent_id,
        AgentType("agent"),
        event_bus=event_bus,
        agent_factory=agent_factory,
        inboxes=inboxes,
        agent_task_manager=agent_task_manager,
        observation=None,
        event_store=event_store,
        history_display=EventSpy(),
    )

    # Run
    await session.run_async(create_session_args(False, start_message="Start"))

    # Verify
    default_llm = llm_provider.llms.get("default")
    specialized_llm = llm_provider.llms.get("specialized-gpt")

    assert default_llm is not None
    assert specialized_llm is not None

    # Default model should handle the start message and the first "Hello" (before switch)
    # Actually, let's trace:
    # 1. Start message -> Agent loop -> llm_responds (Default)
    # 2. User prompt "Hello" -> Agent loop -> llm_responds (Default)
    # 3. User prompt "/model specialized-gpt" -> Handled in user_prompts -> Switches model
    # 4. User prompt "Do verify" -> Agent loop -> llm_responds (Specialized)

    # Check default LLM calls
    # We expect at least one call (for "Start" or "Hello")
    assert len(default_llm.calls) >= 1

    # Check specialized LLM calls
    # We expect one call for "Do verify"
    assert len(specialized_llm.calls) == 1
    last_call_messages = specialized_llm.calls[0]
    # The last user message in that call should be "Do verify"
    assert last_call_messages[-1] == UserMessage("Do verify")
