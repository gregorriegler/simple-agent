from typing import Protocol

from simple_agent.application.agent_type import AgentType
from simple_agent.application.spawned_subagent import SpawnedSubagent


class SubagentSpawner(Protocol):
    def __call__(
        self, agent_type: AgentType, task_description: str, background: bool = False
    ) -> SpawnedSubagent: ...
