from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from tests.in_memory_agent_library import InMemoryAgentLibrary


def test_an_agent_knows_the_project_structure(create_agent_factory):
    agents = InMemoryAgentLibrary(agent="{{PROJECT_STRUCTURE}}")
    factory = create_agent_factory(agent_library=agents)

    agent = factory.create_new_agent(AgentId("Agent"), AgentType("agent"))

    assert "|-- simple_agent/" in agent.brain.system_prompt
