from simple_agent.application.agent_id import AgentId
from simple_agent.application.inbox import Inbox


class NonInteractiveInboxes:
    """Nobody types: every agent works off what it was given and then ends."""

    def __init__(self):
        self._inboxes: dict[AgentId, Inbox] = {}

    def for_agent(self, agent_id: AgentId) -> Inbox:
        inbox = self._inboxes.get(agent_id)
        if inbox is None:
            inbox = self.assign(agent_id, Inbox())
        return inbox

    def assign(self, agent_id: AgentId, inbox: Inbox) -> Inbox:
        inbox.close()
        self._inboxes[agent_id] = inbox
        return inbox

    def close(self) -> None:
        pass
