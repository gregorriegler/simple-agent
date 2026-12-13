from simple_agent.application.agent_id import AgentId
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import AssistantSaidEvent, ToolResultEvent
from simple_agent.application.tool_results import SingleToolResult


class TestSimpleEventBus:
    def test_subscribe_adds_handler_for_event_type(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()

        event_bus.subscribe(AssistantSaidEvent, handler)

        assert AssistantSaidEvent in event_bus._handlers
        assert handler in event_bus._handlers[AssistantSaidEvent]

    def test_subscribe_multiple_handlers_for_same_event_type(self):
        event_bus = SimpleEventBus()
        handler1 = RecordingHandler()
        handler2 = RecordingHandler()

        event_bus.subscribe(AssistantSaidEvent, handler1)
        event_bus.subscribe(AssistantSaidEvent, handler2)

        assert len(event_bus._handlers[AssistantSaidEvent]) == 2
        assert handler1 in event_bus._handlers[AssistantSaidEvent]
        assert handler2 in event_bus._handlers[AssistantSaidEvent]

    def test_publish_calls_all_subscribed_handlers(self):
        event_bus = SimpleEventBus()
        handler1 = RecordingHandler()
        handler2 = RecordingHandler()
        event_bus.subscribe(AssistantSaidEvent, handler1)
        event_bus.subscribe(AssistantSaidEvent, handler2)

        event = AssistantSaidEvent(AgentId("agent"), "test_data")
        event_bus.publish(event)

        assert handler1.handled == [event]
        assert handler2.handled == [event]

    def test_publish_nonexistent_event_type_does_nothing(self):
        event_bus = SimpleEventBus()

        event_bus.publish(
            ToolResultEvent(AgentId("agent"), "call-1", SingleToolResult("data"))
        )

        assert len(event_bus._handlers) == 0

    def test_an_unsubscribed_handler_is_no_longer_called(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()
        event_bus.subscribe(AssistantSaidEvent, handler)

        event_bus.unsubscribe(AssistantSaidEvent, handler)
        event_bus.publish(AssistantSaidEvent(AgentId("agent"), "message"))

        assert handler.handled == []

    def test_a_handler_may_unsubscribe_itself_while_being_called(self):
        event_bus = SimpleEventBus()
        once = UnsubscribingHandler(event_bus)
        after = RecordingHandler()
        event_bus.subscribe(AssistantSaidEvent, once)
        event_bus.subscribe(AssistantSaidEvent, after)

        event_bus.publish(AssistantSaidEvent(AgentId("agent"), "message"))

        assert len(once.handled) == 1
        assert len(after.handled) == 1

    def test_publish_calls_handle_on_a_subscribed_handler_object(self):
        event_bus = SimpleEventBus()
        handler = RecordingHandler()
        event = AssistantSaidEvent(AgentId("agent"), "message")

        event_bus.subscribe(AssistantSaidEvent, handler)
        event_bus.publish(event)

        assert handler.handled == [event]


class RecordingHandler:
    def __init__(self):
        self.handled = []

    def handle(self, event: AssistantSaidEvent) -> None:
        self.handled.append(event)


class UnsubscribingHandler(RecordingHandler):
    def __init__(self, event_bus: SimpleEventBus):
        super().__init__()
        self._event_bus = event_bus

    def handle(self, event: AssistantSaidEvent) -> None:
        super().handle(event)
        self._event_bus.unsubscribe(AssistantSaidEvent, self)
