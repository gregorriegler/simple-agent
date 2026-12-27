import asyncio

from simple_agent.application.agent_id import AgentId
from simple_agent.application.event_bus import EventHandler
from simple_agent.application.event_store import EventStore
from simple_agent.application.events import (
    AgentEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
)


class HistoryReplayer:
    def __init__(self, display: EventHandler[AgentEvent], event_store: EventStore):
        self._display = display
        self._event_store = event_store

    async def replay_all_agents_async(
        self, starting_agent_id: AgentId
    ) -> list[AgentStartedEvent]:
        events = self._event_store.load_all_events()
        if not events:
            return []

        # Wait for UI to mount
        await asyncio.sleep(0.1)

        finished_agents = set()
        start_events = {}

        for i, event in enumerate(events):
            if isinstance(event, AgentFinishedEvent):
                finished_agents.add(event.agent_id)
            elif isinstance(event, AgentStartedEvent):
                finished_agents.discard(event.agent_id)
                start_events[event.agent_id] = event

            self._display.handle(event)

            # Cooperative multitasking
            if i % 10 == 0:
                await asyncio.sleep(0.01)

        return [
            e
            for aid, e in start_events.items()
            if aid not in finished_agents and aid != starting_agent_id
        ]
