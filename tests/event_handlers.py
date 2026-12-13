from collections.abc import Callable

from simple_agent.application.events import AgentEvent


class Call:
    def __init__(self, function: Callable[[AgentEvent], object]):
        self._function = function

    def handle(self, event: AgentEvent) -> None:
        self._function(event)
