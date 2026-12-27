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
        self._subscriptions: list[tuple[type[AgentEvent], EventHandler]] = []

    def subscribe(self, event_type: type[T], handler: EventHandler[T]) -> None:
        self._subscriptions.append((event_type, handler))

    def unsubscribe(self, event_type: type[T], handler: EventHandler[T]) -> None:
        self._subscriptions.remove((event_type, handler))

    def publish(self, event: AgentEvent) -> None:
        for event_type, handler in list(self._subscriptions):
            if isinstance(event, event_type):
                handler.handle(event)
