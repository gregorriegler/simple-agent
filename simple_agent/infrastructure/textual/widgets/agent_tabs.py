import logging

from textual.css.query import NoMatches
from textual.widgets import ContentSwitcher

from simple_agent.application.agent_id import AgentId
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantSaidEvent,
    AssistantThoughtEvent,
    ConversationClearedEvent,
    ErrorEvent,
    ModelChangedEvent,
    SessionEndedEvent,
    SessionInterruptedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolDeclarations, call_header
from simple_agent.infrastructure.textual.widgets.agent_header import share_of_context
from simple_agent.infrastructure.textual.widgets.agent_tree import AgentTree, Lifecycle
from simple_agent.infrastructure.textual.widgets.agent_workspace import AgentWorkspace

logger = logging.getLogger(__name__)


class AgentTabs(ContentSwitcher):
    """
    Manages the tabs for different agents/sub-agents.
    Each tab contains an AgentWorkspace.
    """

    def __init__(
        self,
        suggestion_provider,
        root_agent_id: AgentId,
        declarations: ToolDeclarations,
        **kwargs,
    ):
        super().__init__(initial=self.panel_ids_for(root_agent_id)[0], **kwargs)
        self._suggestion_provider = suggestion_provider
        self._declarations = declarations
        self._root_agent_id = root_agent_id
        self._agent_workspaces: dict[AgentId, AgentWorkspace] = {}
        self._agent_lifecycles: dict[AgentId, Lifecycle] = {}
        self._agents_fed_by_others: set[AgentId] = set()
        self._replaying = False

    def on_mount(self) -> None:
        self._ensure_agent_tab_exists(self._root_agent_id)

    def begin_replay(self) -> None:
        self._replaying = True
        for workspace in self._agent_workspaces.values():
            workspace.begin_replay()

    def end_replay(self) -> None:
        self._replaying = False
        for workspace in self._agent_workspaces.values():
            workspace.end_replay()

    @property
    def active_workspace(self) -> AgentWorkspace | None:
        try:
            return self.visible_content
        except NoMatches:
            return None

    @staticmethod
    def panel_ids_for(agent_id: AgentId) -> tuple[str, str, str]:
        sanitized = agent_id.for_ui()
        tab_id = f"tab-{sanitized}"
        log_id = f"log-{sanitized}"
        tool_results_id = f"tool-results-{sanitized}"
        return tab_id, log_id, tool_results_id

    def has_agent_tab(self, agent_id: AgentId) -> bool:
        return agent_id in self._agent_workspaces

    def _add_tab(self, agent_id: AgentId) -> AgentWorkspace:
        tab_id, log_id, tool_results_id = self.panel_ids_for(agent_id)
        workspace = AgentWorkspace(
            suggestion_provider=self._suggestion_provider,
            agent_id=agent_id,
            log_id=log_id,
            tool_results_id=tool_results_id,
            id=tab_id,
        )
        if self._replaying:
            workspace.begin_replay()
        workspace.display = False
        self._agent_workspaces[agent_id] = workspace
        self.mount(workspace)

        if not self.current:
            self.current = tab_id
        return workspace

    def remove_subagent_tab(self, agent_id: AgentId) -> None:
        tab_id, _, _ = self.panel_ids_for(agent_id)
        parent = agent_id.parent()
        if self.current == tab_id:
            if parent and self.has_agent_tab(parent):
                self.activate_tab(parent)
            else:
                self.activate_tab(self._root_agent_id)
        self.get_child_by_id(tab_id).remove()
        self._agent_lifecycles.pop(agent_id, None)
        self._agents_fed_by_others.discard(agent_id)
        self._agent_workspaces.pop(agent_id, None)
        self._show_agents_in_trees()

    def _show_agents_in_trees(self) -> None:
        names = {
            agent_id: workspace.header.agent_name
            for agent_id, workspace in self._agent_workspaces.items()
        }
        for workspace in self._agent_workspaces.values():
            workspace.agent_tree.show_agents(names, self._agent_lifecycles)

    def _mark(self, agent_id: AgentId, lifecycle: Lifecycle) -> None:
        self._agent_lifecycles[agent_id] = lifecycle
        self._show_agents_in_trees()

    def _mark_awaiting_input(self, agent_id: AgentId) -> None:
        if agent_id in self._agents_fed_by_others:
            self._mark(agent_id, Lifecycle.IDLE)
        else:
            self._mark(agent_id, Lifecycle.WAITING)

    def on_agent_tree_agent_selected(self, event: AgentTree.AgentSelected) -> None:
        self.activate_tab(event.agent_id)

    def _close_tab(self, agent_id: AgentId) -> None:
        if not self.app.is_running:
            return
        if self.has_agent_tab(agent_id):
            self.remove_subagent_tab(agent_id)

    def switch_tab(self, direction: int) -> None:
        workspaces = list(self.query_children(AgentWorkspace))
        if len(workspaces) <= 1:
            return
        current_index = next(
            (i for i, w in enumerate(workspaces) if w.id == self.current), 0
        )
        new_index = (current_index + direction) % len(workspaces)
        self.current = workspaces[new_index].id
        self._focus_active_input()

    def activate_tab(self, agent_id: AgentId) -> None:
        tab_id, _, _ = self.panel_ids_for(agent_id)
        self.current = tab_id
        self.call_after_refresh(self._focus_active_input)

    def _focus_active_input(self) -> None:
        workspace = self.active_workspace
        if workspace and workspace.smart_input:
            workspace.smart_input.focus()

    def _awaits_human_review(self, agent_id: AgentId, event: AgentStartedEvent) -> bool:
        return (
            not self._replaying
            and agent_id != self._root_agent_id
            and event.on_complete is OnComplete.HUMAN_REVIEW
            and self.has_agent_tab(agent_id)
        )

    def handle_event(self, event) -> None:
        agent_id = getattr(event, "agent_id", None)
        if agent_id is None:
            return
        if isinstance(event, AgentStartedEvent):
            if event.on_complete is OnComplete.STOP_AND_WAIT:
                self._agents_fed_by_others.add(agent_id)
            self._ensure_agent_tab_exists(agent_id, event.agent_name, event.model)
            if self._awaits_human_review(agent_id, event):
                self.activate_tab(agent_id)
        elif isinstance(event, SessionEndedEvent):
            self._close_tab(agent_id)
        elif isinstance(event, AgentFinishedEvent):
            if agent_id != self._root_agent_id:
                self._close_tab(agent_id)
        elif workspace := self._agent_workspaces.get(agent_id):
            self._show_in(workspace, event)
        else:
            logger.warning(
                "Could not find workspace for agent %s to show %s",
                agent_id,
                type(event).__name__,
            )

    def _show_in(self, workspace: AgentWorkspace, event) -> None:
        agent_id = workspace.agent_id
        if isinstance(event, ConversationClearedEvent):
            workspace.clear()
            workspace.header.show(token_usage="")
        elif isinstance(event, UserPromptedEvent):
            self._mark(agent_id, Lifecycle.RUNNING)
            workspace.add_user_message(event.input_text)
        elif isinstance(event, AssistantSaidEvent):
            workspace.add_assistant_message(event.message)
        elif isinstance(event, AssistantThoughtEvent):
            workspace.on_thought(event.thought)
        elif isinstance(event, ToolCalledEvent):
            workspace.on_tool_call(
                event.call_id, f"🛠️ {call_header(event.call, self._declarations)}"
            )
        elif isinstance(event, ToolResultEvent):
            if event.result:
                workspace.on_tool_result(event.call_id, event.result)
        elif isinstance(event, ToolCancelledEvent):
            workspace.on_tool_cancelled(event.call_id)
        elif isinstance(event, SessionInterruptedEvent):
            workspace.write_message("\n[Session interrupted by user]")
        elif isinstance(event, SessionStartedEvent):
            workspace.write_message(
                "Continuing session"
                if event.is_continuation
                else "Starting new session"
            )
        elif isinstance(event, UserPromptRequestedEvent):
            self._mark_awaiting_input(agent_id)
            ends = "quit" if agent_id == self._root_agent_id else "end this subagent"
            workspace.write_message(
                f"\nWaiting for user input... (empty message to {ends})"
            )
        elif isinstance(event, ErrorEvent):
            workspace.write_message(f"\n**❌ Error: {event.message}**")
        elif isinstance(event, AssistantRespondedEvent):
            workspace.header.show(
                model=event.model,
                token_usage=share_of_context(event.model, event.input_tokens),
            )
        elif isinstance(event, ModelChangedEvent):
            workspace.header.show(model=event.new_model)
        elif isinstance(event, AgentChangedEvent):
            workspace.header.show(agent_name=event.new_name)
            self._show_agents_in_trees()

    def _ensure_agent_tab_exists(
        self, agent_id: AgentId, agent_name: str = "", model: str = ""
    ) -> None:
        if not self.app.is_running:
            return
        workspace = self._agent_workspaces.get(agent_id)
        if workspace is None:
            workspace = self._add_tab(agent_id)
            workspace.header.show(token_usage="0.0%" if model else "")
        workspace.header.show(agent_name=agent_name or None, model=model)
        self._show_agents_in_trees()
