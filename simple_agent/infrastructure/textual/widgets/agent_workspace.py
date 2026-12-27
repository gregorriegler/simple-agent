from textual.containers import Vertical

from simple_agent.application.agent_id import AgentId
from simple_agent.application.tool_results import ToolResult
from simple_agent.infrastructure.file_intents import FileIntents
from simple_agent.infrastructure.file_todos import FileTodos
from simple_agent.infrastructure.textual.resizable_container import (
    ResizableHorizontal,
    ResizableVertical,
)
from simple_agent.infrastructure.textual.smart_input import SmartInput
from simple_agent.infrastructure.textual.widgets.agent_header import AgentHeader
from simple_agent.infrastructure.textual.widgets.agent_tree import AgentTree, Lifecycle
from simple_agent.infrastructure.textual.widgets.todo_view import TodoView
from simple_agent.infrastructure.textual.widgets.tool_log import ToolLog


class AgentWorkspace(Vertical):
    """
    A compound widget that displays the 3-pane layout for an agent:
    - Left Panel: Agent tree (top) and Todo list (bottom)
    - Right Panel: Timeline of messages and tool calls
    - Bottom Panel: Smart Input (User Input)
    """

    def __init__(
        self,
        suggestion_provider,
        agent_id: AgentId,
        log_id: str,
        tool_results_id: str,
        **kwargs,
    ):
        self.agent_id = agent_id
        self.lifecycle = Lifecycle.RUNNING
        self.fed_by_others = False
        self.agent_tree = AgentTree(agent_id, classes="left-panel-top")
        self.todo_view = TodoView(
            agent_id,
            FileIntents(),
            FileTodos(),
            markdown_id=f"{log_id}-todos",
            id=f"{log_id}-secondary",
            classes="left-panel-bottom",
        )

        self.left_panel = ResizableVertical(
            self.agent_tree, self.todo_view, id="left-panel"
        )
        self.left_panel.set_bottom_visibility(self.todo_view.has_content)

        self.header = AgentHeader(str(agent_id))
        self.tool_log = ToolLog(id=tool_results_id)
        self.right_panel = Vertical(self.header, self.tool_log)

        self.split_view = ResizableHorizontal(
            self.left_panel, self.right_panel, id="split-view"
        )

        # Smart input for this specific agent
        self.smart_input = SmartInput(provider=suggestion_provider, id="user-input")

        super().__init__(self.split_view, self.smart_input, **kwargs)

    def mark_running(self) -> None:
        self.lifecycle = Lifecycle.RUNNING

    def mark_awaiting_input(self) -> None:
        self.lifecycle = Lifecycle.IDLE if self.fed_by_others else Lifecycle.WAITING

    def begin_replay(self) -> None:
        self.tool_log.begin_replay()

    def end_replay(self) -> None:
        self.tool_log.end_replay()

    def refresh_todos(self) -> None:
        self.todo_view.refresh_content()
        self.left_panel.set_bottom_visibility(self.todo_view.has_content)

    def on_thought(self, thought: str) -> None:
        self.tool_log.add_thought(thought)

    def on_tool_call(self, call_id: str, message: str) -> None:
        self.tool_log.add_tool_call(call_id, message)

    def on_tool_result(self, call_id: str, result: ToolResult) -> None:
        self.tool_log.add_tool_result(call_id, result)
        self.refresh_todos()

    def on_tool_cancelled(self, call_id: str) -> None:
        self.tool_log.add_tool_cancelled(call_id)
        self.refresh_todos()

    def write_message(self, message: str) -> None:
        self.tool_log.write(message)

    def add_user_message(self, message: str) -> None:
        self.tool_log.add_user_message(message)

    def add_assistant_message(self, message: str) -> None:
        self.tool_log.add_assistant_message(message, self.header.agent_name)

    def clear(self) -> None:
        self.tool_log.clear()
        self.todo_view.update("")
        self.left_panel.set_bottom_visibility(False)
