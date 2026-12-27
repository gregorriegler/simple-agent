from textwrap import dedent

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.llm_stub import create_llm_stub
from tests.creation import create_agent_factory
from tests.in_memory_agent_library import InMemoryAgentLibrary


def test_an_agent_with_an_empty_subagents_list_is_offered_no_subagents():
    agents = InMemoryAgentLibrary(
        router=dedent("""\
            ---
            tools: subagent
            subagents: []
            ---
        """),
        coding="",
    )

    assert what_agent_sees("router", agents) == dedent("""\
        tools: subagent
        agenttype: Type of agent to create.
    """)


def test_an_agent_is_offered_only_the_subagents_listed_in_its_header():
    agents = InMemoryAgentLibrary(
        router=dedent("""\
            ---
            tools: subagent
            subagents: [coding, review]
            ---
        """),
        coding="",
        review="",
        research="",
    )

    assert what_agent_sees("router", agents) == dedent("""\
        tools: subagent
        agenttype: Type of agent to create. Available types: 'coding', 'review'
    """)


def test_an_agent_without_a_subagents_list_is_offered_every_agent():
    agents = InMemoryAgentLibrary(
        router=dedent("""\
            ---
            tools: subagent
            ---
        """),
        coding="",
        review="",
    )

    assert what_agent_sees("router", agents) == dedent("""\
        tools: subagent
        agenttype: Type of agent to create. Available types: 'router', 'coding', 'review'
    """)


class RecordingLLMProvider:
    def __init__(self):
        self._llm = create_llm_stub([])
        self.tools: list = []

    def get(self, model_name: str | None = None, tools: list | None = None):
        self.tools = tools or []
        return self._llm

    def get_available_models(self) -> list[str]:
        return [self._llm.model]


def what_agent_sees(agent_type: str, agents: InMemoryAgentLibrary) -> str:
    llm_provider = RecordingLLMProvider()
    factory = create_agent_factory(agent_library=agents, llm_provider=llm_provider)
    agent_id = AgentId(agent_type)
    factory.build_brain(agent_id, AgentType(agent_type), factory.create_inbox(agent_id))
    return print_view(llm_provider.tools)


def print_view(tools: list) -> str:
    tool_names = ", ".join(tool.name for tool in tools)
    agenttype = [
        argument.description
        for tool in tools
        for argument in tool.arguments.header
        if argument.name == "agenttype"
    ]
    return f"tools: {tool_names}\nagenttype: {''.join(agenttype)}\n"
