from rich.markup import escape
from textual.widgets import Static

from simple_agent.application.model_info import ModelInfo


def share_of_context(model: str, input_tokens: int) -> str:
    context_window = ModelInfo.get_context_window(model)
    if context_window == 0:
        return "0.0%"
    return f"{input_tokens / context_window * 100:.1f}%"


class AgentHeader(Static):
    """Shows who the agent is, its model and how many tokens it has used."""

    def __init__(self, agent_name: str):
        self.agent_name = agent_name
        self.model = ""
        self.token_usage = ""
        super().__init__(escape(self._text()), classes="agent-header")

    def show(
        self,
        *,
        agent_name: str | None = None,
        model: str | None = None,
        token_usage: str | None = None,
    ) -> None:
        if agent_name is not None:
            self.agent_name = agent_name
        if model is not None:
            self.model = model
        if token_usage is not None:
            self.token_usage = token_usage
        self.update(escape(self._text()))

    def _text(self) -> str:
        if not self.model:
            return self.agent_name
        if not self.token_usage:
            return f"{self.agent_name} [{self.model}]"
        return f"{self.agent_name} [{self.model}: {self.token_usage}]"
