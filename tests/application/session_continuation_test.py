import pytest
from approvaltests import verify

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    ModelChangedEvent,
    SessionInterruptedEvent,
    ToolCalledEvent,
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.events_to_messages import events_to_messages
from simple_agent.application.llm import AssistantMessage, SystemMessage
from simple_agent.application.llm_stub import StubLLM, says
from simple_agent.infrastructure.file_event_store import FileEventStore
from simple_agent.infrastructure.file_session_storage import FileSessionStorage
from tests.event_creation import create_event
from tests.session_test_bed import CapturingLLM, SessionTestBed
from tests.tool_calls import bash, cat, complete_task, subagent
from tests.transcript import render_messages


@pytest.mark.asyncio
async def test_continued_session_loads_previous_messages_into_llm(tmp_path):
    agent_id = AgentId("Agent")
    event_store = FileEventStore(tmp_path)
    event_store.persist(UserPromptedEvent(agent_id=agent_id, input_text="Hello"))
    event_store.persist(
        create_event(
            AssistantRespondedEvent,
            agent_id=agent_id,
            response="Hi there!",
            model="test-model",
            input_tokens=500,
        )
    )

    capturing_llm = CapturingLLM()

    await (
        SessionTestBed()
        .with_event_store(event_store)
        .with_llm(capturing_llm)
        .continuing_session()
        .with_user_inputs("Continue please")
        .run()
    )

    assert capturing_llm.first_call_contained("user", "Hello")
    assert capturing_llm.first_call_contained("assistant", "Hi there!")


@pytest.mark.asyncio
async def test_continued_session_restores_subagent_messages(tmp_path):
    parent_id = AgentId("Agent")
    subagent_id = AgentId("Agent/Coding")

    event_store = FileEventStore(tmp_path)
    event_store.persist(UserPromptedEvent(agent_id=parent_id, input_text="Parent task"))
    event_store.persist(
        create_event(
            AssistantRespondedEvent,
            agent_id=parent_id,
            response="Starting subagent",
        )
    )
    event_store.persist(
        create_event(
            AgentStartedEvent,
            agent_id=subagent_id,
            agent_name="Coding",
            model="test-model",
        )
    )
    event_store.persist(
        UserPromptedEvent(agent_id=subagent_id, input_text="Do something")
    )
    event_store.persist(
        create_event(
            AssistantRespondedEvent,
            agent_id=subagent_id,
            response="Subagent previous work",
        )
    )
    event_store.persist(create_event(AgentFinishedEvent, agent_id=subagent_id))

    capturing_llm = CapturingLLM()
    capturing_llm.set_responses(
        [
            subagent("coding", "Continue subagent work"),
            complete_task("Subagent done"),
            complete_task("Parent done"),
        ]
    )

    await (
        SessionTestBed()
        .with_event_store(event_store)
        .with_llm(capturing_llm)
        .continuing_session()
        .with_user_inputs("Continue")
        .run()
    )

    assert capturing_llm.call_contained(1, "user", "Do something")
    assert capturing_llm.call_contained(1, "assistant", "Subagent previous work")


@pytest.mark.asyncio
async def test_a_subagent_running_when_the_user_quits_is_resumed(tmp_path):
    event_store = FileEventStore(tmp_path)
    await (
        SessionTestBed()
        .with_event_store(event_store)
        .with_llm_responses([subagent("coding", "read hello"), cat("hello.txt")])
        .with_user_inputs("Create a subagent that reads hello")
        .quitting_when(ToolCalledEvent, on_tab="Agent/Coding")
        .run()
    )

    asking = []
    await (
        SessionTestBed()
        .with_event_store(event_store)
        .continuing_session()
        .on_event(UserPromptRequestedEvent, lambda e: asking.append(e.agent_id))
        .run()
    )

    assert AgentId("Agent/Coding") in asking


@pytest.mark.asyncio
async def test_a_subagent_started_again_after_it_finished_is_resumed(tmp_path):
    event_store = FileEventStore(tmp_path)
    event_store.persist(coding_subagent_started())
    event_store.persist(create_event(AgentFinishedEvent, agent_id=CODING))
    event_store.persist(coding_subagent_started())

    result = (
        await SessionTestBed().with_event_store(event_store).continuing_session().run()
    )

    verify(result.as_approval_string())


CODING = AgentId("Agent/Coding")


def coding_subagent_started():
    return create_event(
        AgentStartedEvent,
        agent_id=CODING,
        agent_name="Coding",
        model="test-model",
        agent_type=AgentType("coding"),
    )


@pytest.mark.asyncio
async def test_escape_interrupts_a_resumed_subagent(tmp_path):
    event_store = FileEventStore(tmp_path)
    await (
        SessionTestBed()
        .with_event_store(event_store)
        .with_llm_responses([subagent("coding", "read hello"), cat("hello.txt")])
        .with_user_inputs("Create a subagent that reads hello")
        .quitting_when(ToolCalledEvent, on_tab="Agent/Coding")
        .run()
    )

    interrupted = []
    await (
        SessionTestBed()
        .with_event_store(event_store)
        .continuing_session()
        .with_llm_responses(["Root is done", cat("hello.txt")])
        .typing_to("Agent/Coding", "Read it again", "")
        .cancelling_when(ToolCalledEvent, on_tab="Agent/Coding")
        .on_event(SessionInterruptedEvent, lambda e: interrupted.append(e.agent_id))
        .run()
    )

    assert interrupted == [AgentId("Agent/Coding")]


@pytest.mark.asyncio
async def test_a_resumed_background_subagent_reports_to_its_parent(tmp_path):
    event_store = FileEventStore(tmp_path)
    await (
        SessionTestBed()
        .with_event_store(event_store)
        .with_llm_responses(
            [
                subagent("coding", "read hello", background=True),
                "Parent carries on",
                cat("hello.txt"),
            ]
        )
        .quitting_when(ToolCalledEvent, on_tab="Agent/Coding")
        .run()
    )

    result = await (
        SessionTestBed()
        .with_event_store(event_store)
        .continuing_session()
        .with_llm_responses([bash("sleep 0.3"), complete_task("sub done")])
        .typing_to("Agent/Coding", "Carry on", "")
        .run()
    )

    result.assert_event_occured(
        UserPromptedEvent(AgentId("Agent"), "Subagent Agent/Coding completed: sub done")
    )


@pytest.mark.asyncio
async def test_a_call_that_never_started_stays_in_the_history(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    llm = CapturingLLM()
    llm.set_responses([says("on it", bash("sleep 5"), bash("echo later")), "Done"])

    result = await (
        SessionTestBed()
        .with_llm(llm)
        .cancelling_when(ToolCalledEvent)
        .with_user_inputs("run both", "and now?", "\n")
        .run()
    )

    live = [m for m in llm.captured_messages[1] if not isinstance(m, SystemMessage)]
    rebuilt = events_to_messages(result.events.get_all_events(), AgentId("Agent"))
    assert render_messages(rebuilt.to_list()) == render_messages(
        [*live, AssistantMessage("Done")]
    )


class LLMPerModel:
    def get(self, model_name: str | None = None, tools: list | None = None):
        return StubLLM(["Done"], model=model_name or "default-model")

    def get_available_models(self) -> list[str]:
        return ["default-model", "big-model"]


@pytest.mark.asyncio
async def test_a_switched_model_survives_continuing_the_session(tmp_path):
    result = await continue_after(tmp_path, "/model big-model")

    responses = result.events.get_events(AssistantRespondedEvent)
    assert responses[-1].model == "big-model"


@pytest.mark.asyncio
async def test_a_switched_agent_survives_continuing_the_session(tmp_path):
    result = await continue_after(tmp_path, "/agent coding")

    started = result.events.get_events(AgentStartedEvent)
    assert started[-1].agent_name == "Coding"


@pytest.mark.asyncio
async def test_a_model_chosen_after_the_agent_survives_continuing_twice(tmp_path):
    await continue_after(tmp_path, "/agent coding", "/model big-model")
    result = await continue_session(tmp_path)

    started = result.events.get_events(AgentStartedEvent)[-1]
    assert (started.agent_name, started.model) == ("Coding", "big-model")


@pytest.mark.asyncio
async def test_a_subagent_keeps_its_switched_model_when_resumed(tmp_path):
    event_store = FileEventStore(tmp_path)
    event_store.persist(coding_subagent_started())
    event_store.persist(ModelChangedEvent(CODING, "default-model", "big-model"))

    result = await continue_session(tmp_path)

    started = [
        e for e in result.events.get_events(AgentStartedEvent) if e.agent_id == CODING
    ]
    assert started[-1].model == "big-model"


@pytest.mark.asyncio
async def test_a_choice_that_is_gone_falls_back_to_the_original(tmp_path):
    agent = AgentId("Agent")
    event_store = FileEventStore(tmp_path)
    event_store.persist(UserPromptedEvent(agent, "Hello"))
    event_store.persist(AgentChangedEvent(agent, "Agent", "Gone", AgentType("gone")))
    event_store.persist(ModelChangedEvent(agent, "default-model", "gone-model"))

    result = await continue_session(tmp_path)

    started = result.events.get_events(AgentStartedEvent)[-1]
    assert (started.agent_name, started.model) == ("Agent", "default-model")


@pytest.mark.asyncio
async def test_a_switched_agent_and_model_survive_clearing_and_continuing(tmp_path):
    def session(continuing: bool) -> SessionTestBed:
        storage = FileSessionStorage.create(tmp_path, continuing, cwd=tmp_path)
        return SessionTestBed().with_llm_provider(LLMPerModel()).stored_in(storage)

    await (
        session(continuing=False)
        .with_user_inputs(
            "Old", "/agent coding", "/model big-model", "/clear", "New", "\n"
        )
        .run()
    )
    result = await (
        session(continuing=True)
        .continuing_session()
        .with_user_inputs("Continue", "\n")
        .run()
    )

    prompts = [e.input_text for e in result.events.get_events(UserPromptedEvent)]
    assert prompts == ["New", "Continue"]
    started = result.events.get_events(AgentStartedEvent)[-1]
    assert (started.agent_name, started.model) == ("Coding", "big-model")


async def continue_after(tmp_path, *commands):
    await (
        SessionTestBed()
        .with_llm_provider(LLMPerModel())
        .with_event_store(FileEventStore(tmp_path))
        .with_user_inputs("Hello", *commands, "\n")
        .run()
    )
    return await continue_session(tmp_path)


async def continue_session(tmp_path):
    return await (
        SessionTestBed()
        .with_llm_provider(LLMPerModel())
        .with_event_store(FileEventStore(tmp_path))
        .continuing_session()
        .with_user_inputs("Continue", "\n")
        .run()
    )
