from .agent_id import AgentId
from .observer_inbox import ObserverInbox


class Observer:
    def __init__(self, agent_id: AgentId, inbox: ObserverInbox):
        self.agent_id = agent_id
        self._inbox = inbox

    def observe(self, packet: str) -> None:
        self._inbox.observe(packet)

    def close(self) -> None:
        self._inbox.close()
