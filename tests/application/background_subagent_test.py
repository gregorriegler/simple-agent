import asyncio

import pytest

from simple_agent.application.agent_factory import AgentFactory
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import (
    AgentFinishedEvent,
    AgentStartedEvent,
    ToolResultEvent,
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.inboxes import AgentInboxes
from simple_agent.application.llm_stub import create_llm_stub
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.report_to_parent import ReportToParent
from tests.creation import create_agent_factory
from tests.event_creation import create_event
from tests.event_handlers import Call
from tests.in_memory_agent_library import InMemoryAgentLibrary
from tests.session_test_bed import SessionTestBed
from tests.test_tool_library import FixedLLMProvider
from tests.tool_calls import bash, complete_task, subagent, wait

pytestmark = pytest.mark.asyncio


async def test_background_subagent_finishes_on_complete_task_without_asking_for_input():
    subagent_id = AgentId("Agent/Coding")
    llm = create_llm_stub(
        [
            subagent("coding", "do the sub task", background=True),
            "parent carries on",
            complete_task("sub done"),
        ]
    )

    result = await SessionTestBed().with_llm(llm).run()

    result.assert_event_occured(create_event(AgentFinishedEvent, subagent_id))
    asked = [
        e
        for e in result.events.get_all_events()
        if isinstance(e, UserPromptRequestedEvent) and e.agent_id == subagent_id
    ]
    assert asked == []


async def test_background_subagent_reports_its_summary_to_the_parent_inbox():
    inboxes = AgentInboxes()
    factory = _factory(
        FixedLLMProvider(create_llm_stub([complete_task("sub done")])), inboxes
    )
    parent_inbox = inboxes.for_agent(AgentId("Agent"))
    spawn = factory.create_spawner(AgentId("Agent"))

    spawn(AgentType("coding"), "do the sub task", True)
    await asyncio.gather(*_other_tasks())

    assert parent_inbox.drain() == ["Subagent Agent/Coding completed: sub done"]


async def test_background_subagent_that_fails_reports_the_failure():
    inboxes = AgentInboxes()
    factory = _factory(FixedLLMProvider(FailingLLM("boom")), inboxes)
    parent_inbox = inboxes.for_agent(AgentId("Agent"))
    spawn = factory.create_spawner(AgentId("Agent"))

    spawn(AgentType("coding"), "do the sub task", True)
    await asyncio.gather(*_other_tasks())

    assert parent_inbox.drain() == ["Subagent Agent/Coding failed: boom"]


class FailingLLM:
    def __init__(self, error: str):
        self._error = error

    @property
    def model(self) -> str:
        return "failing-model"

    async def call_async(self, messages):
        raise RuntimeError(self._error)


async def test_parent_receives_the_background_subagent_summary_as_a_prompt():
    llm = create_llm_stub(
        [
            subagent("coding", "do the sub task", background=True),
            bash("sleep 0.3"),
            complete_task("sub done"),
            "parent carries on",
        ]
    )

    result = await SessionTestBed().with_llm(llm).run()

    result.assert_event_occured(
        UserPromptedEvent(AgentId("Agent"), "Subagent Agent/Coding completed: sub done")
    )


async def test_parent_receives_a_background_command_output_as_a_prompt():
    llm = create_llm_stub(
        [
            bash("sleep 0.1; echo done", background=True),
            bash("sleep 0.5"),
            "parent carries on",
        ]
    )

    result = await SessionTestBed().with_llm(llm).run()

    prompts = [
        e.input_text
        for e in result.events.get_all_events()
        if isinstance(e, UserPromptedEvent) and e.agent_id == AgentId("Agent")
    ]
    assert len(prompts) == 2
    assert prompts[1].startswith(
        "Background command `sleep 0.1; echo done` finished:\n✅ Exit code 0 ("
    )
    assert prompts[1].endswith("\n\ndone")


async def test_parent_waits_for_a_background_command():
    llm = create_llm_stub(
        [
            bash("sleep 0.2; echo done", background=True),
            wait(timeout=5),
            "parent carries on",
        ]
    )

    result = await SessionTestBed().with_llm(llm).run()

    tool_results = [
        e.result.message
        for e in result.events.get_all_events()
        if isinstance(e, ToolResultEvent)
    ]
    assert tool_results[1] == "A message arrived."
    prompts = [
        e.input_text
        for e in result.events.get_all_events()
        if isinstance(e, UserPromptedEvent) and e.agent_id == AgentId("Agent")
    ]
    assert prompts[1].startswith("Background command `sleep 0.2; echo done` finished:")


async def test_background_subagent_that_ends_with_text_does_not_take_the_parents_message():
    inboxes = AgentInboxes()
    event_bus = SimpleEventBus()
    factory = _factory(
        FixedLLMProvider(create_llm_stub(["done, I think"])), inboxes, event_bus
    )
    parent_inbox = inboxes.for_agent(AgentId("Agent"))
    spawn = factory.create_spawner(AgentId("Agent"))
    subagent_waits = asyncio.Event()
    event_bus.subscribe(UserPromptRequestedEvent, Call(lambda _: subagent_waits.set()))

    spawn(AgentType("coding"), "do the sub task", True)
    await asyncio.wait_for(subagent_waits.wait(), timeout=2)
    inboxes.submit_input(AgentId("Agent"), "for the parent")

    assert await asyncio.wait_for(parent_inbox.read_async(), timeout=2) == (
        "for the parent"
    )
    inboxes.close()
    await asyncio.gather(*_other_tasks(), return_exceptions=True)


async def test_a_new_spawner_for_the_same_parent_keeps_counting_the_subagents():
    """Switching the agent builds a new spawner while the old subagents may still run."""
    event_bus = SimpleEventBus()
    started = []
    event_bus.subscribe(AgentStartedEvent, Call(lambda e: started.append(e.agent_id)))
    llm = create_llm_stub([complete_task("done")])
    factory = _factory(FixedLLMProvider(llm), event_bus=event_bus)

    for _ in range(2):
        spawn = factory.create_spawner(AgentId("Agent"))
        await spawn(AgentType("coding"), "do the sub task", True).result()

    assert started == [AgentId("Agent/Coding"), AgentId("Agent/Coding-2")]


@pytest.mark.parametrize("resumed", ["Agent/Coding", "Agent/Coding-2"])
async def test_a_new_subagent_never_gets_the_id_of_a_resumed_one(resumed):
    event_bus = SimpleEventBus()
    started = []
    event_bus.subscribe(AgentStartedEvent, Call(lambda e: started.append(e.agent_id)))
    inboxes = AgentInboxes()
    llm = create_llm_stub([complete_task("done")])
    spawn = _factory(FixedLLMProvider(llm), inboxes, event_bus).create_spawner(
        AgentId("Agent")
    )

    spawn.spawn_from_history(AgentId(resumed), AgentType("coding"), OnComplete.CLOSE)
    for _ in range(2):
        spawn(AgentType("coding"), "do the sub task", True)
    await asyncio.sleep(0)
    inboxes.close()
    await asyncio.gather(*_other_tasks(), return_exceptions=True)

    assert len(started) == 3
    assert len(set(started)) == 3, f"an id was given twice: {started}"


def _factory(llm_provider, inboxes=None, event_bus=None) -> AgentFactory:
    event_bus = event_bus or SimpleEventBus()
    inboxes = inboxes or AgentInboxes()
    ReportToParent(event_bus, inboxes)
    return create_agent_factory(
        event_bus=event_bus,
        agent_library=InMemoryAgentLibrary(
            agent="""---
name: Agent
---""",
            coding="""---
name: Coding
---""",
        ),
        inboxes=inboxes,
        llm_provider=llm_provider,
    )


def _other_tasks():
    return [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
