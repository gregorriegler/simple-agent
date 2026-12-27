from simple_agent.application.agent_id import AgentId
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import (
    AgentEvent,
    AssistantRespondedEvent,
    SessionEndedEvent,
    ToolResultEvent,
)
from simple_agent.application.tool_results import SingleToolResult
from tests.event_creation import create_event
from tests.event_handlers import Call


class TestSimpleEventBus:
    def test_publish_calls_all_subscribed_handlers(self):
        event_bus = SimpleEventBus()
        handler1 = RecordingHandler()
        handler2 = RecordingHandler()
        event_bus.subscribe(AssistantRespondedEvent, handler1)
        event_bus.subscribe(AssistantRespondedEvent, handler2)

        event = create_event(AssistantRespondedEvent, AgentId("agent"), "test_data")
        event_bus.publish(event)

        assert handler1.handled == [event]
        assert handler2.handled == [event]

    def test_a_handler_is_not_called_for_other_event_types(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()
        event_bus.subscribe(AssistantRespondedEvent, handler)

        event_bus.publish(
            ToolResultEvent(AgentId("agent"), "call-1", SingleToolResult("data"))
        )

        assert handler.handled == []

    def test_subscribing_to_agent_event_receives_every_event(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()
        responded = create_event(AssistantRespondedEvent, AgentId("agent"), "message")
        ended = SessionEndedEvent(AgentId("agent"))
        event_bus.subscribe(AgentEvent, handler)

        event_bus.publish(responded)
        event_bus.publish(ended)

        assert handler.handled == [responded, ended]

    def test_handlers_are_called_in_the_order_they_subscribed(self):
        event_bus = SimpleEventBus()
        called = []
        event_bus.subscribe(AgentEvent, Call(lambda event: called.append("every")))
        event_bus.subscribe(
            AssistantRespondedEvent, Call(lambda event: called.append("responded"))
        )

        event_bus.publish(
            create_event(AssistantRespondedEvent, AgentId("agent"), "message")
        )

        assert called == ["every", "responded"]

    def test_an_unsubscribed_handler_is_no_longer_called(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()
        event_bus.subscribe(AssistantRespondedEvent, handler)

        event_bus.unsubscribe(AssistantRespondedEvent, handler)
        event_bus.publish(
            create_event(AssistantRespondedEvent, AgentId("agent"), "message")
        )

        assert handler.handled == []

    def test_a_handler_may_unsubscribe_itself_while_being_called(self):
        event_bus = SimpleEventBus()
        once = UnsubscribingHandler(event_bus)
        after = RecordingHandler()
        event_bus.subscribe(AssistantRespondedEvent, once)
        event_bus.subscribe(AssistantRespondedEvent, after)

        event_bus.publish(
            create_event(AssistantRespondedEvent, AgentId("agent"), "message")
        )

        assert len(once.handled) == 1
        assert len(after.handled) == 1

    def test_publish_calls_handle_on_a_subscribed_handler_object(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()
        event = create_event(AssistantRespondedEvent, AgentId("agent"), "message")

        event_bus.subscribe(AssistantRespondedEvent, handler)
        event_bus.publish(event)

        assert handler.handled == [event]


class RecordingHandler:
    def __init__(self):
        self.handled = []

    def handle(self, event: AgentEvent) -> None:
        self.handled.append(event)


class UnsubscribingHandler(RecordingHandler):
    def __init__(self, event_bus: SimpleEventBus):
        super().__init__()
        self._event_bus = event_bus

    def handle(self, event: AgentEvent) -> None:
        super().handle(event)
        self._event_bus.unsubscribe(AssistantRespondedEvent, self)
