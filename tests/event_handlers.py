from collections.abc import Callable
from typing import Generic, TypeVar

from simple_agent.application.events import AgentEvent

E = TypeVar("E", bound=AgentEvent)


class Call(Generic[E]):
    def __init__(self, function: Callable[[E], object]):
        self._function = function

    def handle(self, event: E) -> None:
        self._function(event)
