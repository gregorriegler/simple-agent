from .agent_id import AgentId
from .event_bus import EventBus
from .events import AgentFinishedEvent, AgentStartedEvent
from .inboxes import Inboxes
from .on_complete import OnComplete


class ReportToParent:
    """Nobody waits for a background subagent, so its parent is told once it is done."""

    def __init__(self, event_bus: EventBus, inboxes: Inboxes):
        self._inboxes = inboxes
        self._in_background: set[AgentId] = set()
        event_bus.subscribe(AgentStartedEvent, self)
        event_bus.subscribe(AgentFinishedEvent, self)

    def handle(self, event: AgentStartedEvent | AgentFinishedEvent) -> None:
        match event:
            case AgentStartedEvent():
                self._remember(event)
            case AgentFinishedEvent():
                self._report(event)

    def _remember(self, event: AgentStartedEvent) -> None:
        if event.agent_id and event.on_complete is OnComplete.CLOSE:
            self._in_background.add(event.agent_id)

    def _report(self, event: AgentFinishedEvent) -> None:
        if event.agent_id is None or event.agent_id not in self._in_background:
            return
        self._in_background.discard(event.agent_id)
        parent = event.agent_id.parent()
        if parent is None or event.result is None:
            return
        outcome = "completed" if event.result.success else "failed"
        self._inboxes.for_agent(parent).put(
            f"Subagent {event.agent_id} {outcome}: {event.result}"
        )
