from typing import Protocol, TypeVar

from .events import AgentEvent

T = TypeVar("T", bound=AgentEvent)
E = TypeVar("E", bound=AgentEvent, contravariant=True)


class EventHandler(Protocol[E]):
    def handle(self, event: E) -> None: ...


class EventBus(Protocol):
    def subscribe(self, event_type: type[T], handler: EventHandler[T]) -> None: ...

    def unsubscribe(self, event_type: type[T], handler: EventHandler[T]) -> None: ...

    def publish(self, event: AgentEvent) -> None: ...


class SimpleEventBus(EventBus):
    def __init__(self):
        self._handlers: dict[type[AgentEvent], list[EventHandler]] = {}

    def subscribe(self, event_type: type[T], handler: EventHandler[T]) -> None:
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)

    def unsubscribe(self, event_type: type[T], handler: EventHandler[T]) -> None:
        self._handlers.get(event_type, []).remove(handler)

    def publish(self, event: AgentEvent) -> None:
        event_type = type(event)
        for handler in list(self._handlers.get(event_type, [])):
            handler.handle(event)
