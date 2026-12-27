from simple_agent.application.agent_type import AgentType
from simple_agent.application.observer_definition import ObserverDefinition
from tests.system_prompt_generator_test import GroundRulesStub
from tests.test_helpers import EmbeddedContentStub

OBSERVER_MODEL = "observer-model"


class ChangeReporterStub:
    def __init__(self, diffs: list[str]):
        self._diffs = list(diffs)

    async def diff(self) -> str:
        if len(self._diffs) > 1:
            return self._diffs.pop(0)
        return self._diffs[0]


class ObserverLibraryStub:
    def read_observer_definition(self, name: str) -> ObserverDefinition:
        return ObserverDefinition(
            AgentType(name),
            f"---\n"
            f"name: {name.capitalize()}\n"
            f"tools: [cat]\n"
            f"model: {OBSERVER_MODEL}\n"
            f"---\n"
            f"Watch the {name}.",
            GroundRulesStub("Test system prompt"),
            EmbeddedContentStub(),
        )
