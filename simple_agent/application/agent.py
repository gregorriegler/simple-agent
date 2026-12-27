import asyncio
from dataclasses import replace
from typing import Protocol

from simple_agent.logging_config import get_logger

from .agent_id import AgentId
from .agent_type import AgentType
from .brain import Brain
from .event_bus import EventBus
from .events import (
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
    UserPromptedEvent,
    UserPromptRequestedEvent,
)
from .inbox import Inbox
from .llm import LLMProvider, Messages
from .on_complete import OnComplete
from .slash_command_registry import CommandParseError, SlashCommandRegistry
from .slash_commands import (
    AgentCommand,
    ClearCommand,
    ModelCommand,
    SlashCommandVisitor,
)
from .tool_results import SingleToolResult, ToolResult, ToolResultStatus
from .tools_executor import ToolsExecutor
from .truncation import truncate

logger = get_logger(__name__)


class BrainFactory(Protocol):
    def build_brain(
        self, agent_id: AgentId, agent_type: AgentType, inbox: Inbox
    ) -> Brain: ...


class Agent(SlashCommandVisitor):
    def __init__(
        self,
        agent_id: AgentId,
        brain: Brain,
        llm_provider: LLMProvider,
        inbox: Inbox,
        event_bus: EventBus,
        context: Messages,
        agent_type: AgentType | None = None,
        available_agents: list[str] | None = None,
        brain_factory: BrainFactory | None = None,
        on_complete: OnComplete = OnComplete.HUMAN_REVIEW,
    ):
        self.agent_id = agent_id
        self.on_complete = on_complete
        self.brain = brain
        self.agent_type = agent_type
        self.llm_provider = llm_provider
        self.inbox = inbox
        self.event_bus = event_bus
        self.context: Messages = context
        self.tools_executor = self._tools_executor(brain)
        self.brain_factory = brain_factory
        self.slash_command_registry = SlashCommandRegistry(
            available_models=llm_provider.get_available_models(),
            available_agents=available_agents,
        )

    def update_brain(self, brain: Brain, agent_type: AgentType) -> None:
        old_name = self.brain.name
        old_model = self.brain.llm.model
        self.brain = brain
        self.tools_executor = self._tools_executor(brain)
        self.context.seed_system_prompt(brain.system_prompt)
        if old_model != brain.llm.model:
            self.event_bus.publish(
                ModelChangedEvent(self.agent_id, old_model, brain.llm.model)
            )
        self.event_bus.publish(
            AgentChangedEvent(
                self.agent_id,
                old_name=old_name,
                new_name=brain.name,
                new_type=agent_type,
            )
        )

    def _tools_executor(self, brain: Brain) -> ToolsExecutor:
        return ToolsExecutor(
            brain.tools,
            self.event_bus,
            self.agent_id,
            on_result=self.context.tool_result,
        )

    async def start(self):
        self.event_bus.publish(
            AgentStartedEvent(
                self.agent_id,
                self.brain.name,
                self.brain.llm.model,
                self.agent_type,
                on_complete=self.on_complete,
            )
        )
        result: ToolResult | None = None
        try:
            result = await self._work_until_done()
            return result
        finally:
            if not self.inbox.is_shut_down():
                self.event_bus.publish(AgentFinishedEvent(self.agent_id, result))
            self.event_bus.publish(SessionEndedEvent(self.agent_id))

    async def _work_until_done(self) -> ToolResult:
        try:
            tool_result: ToolResult = SingleToolResult()

            while True:
                try:
                    prompt = await self.user_prompts()
                    if not prompt:
                        break
                    tool_result = await self.run_tool_loop()
                    if self._closes_on(tool_result):
                        break
                except asyncio.CancelledError:
                    # ESC pressed - interrupt current operation but continue session
                    self.event_bus.publish(SessionInterruptedEvent(self.agent_id))
                    continue

            return tool_result
        except (EOFError, KeyboardInterrupt):
            return SingleToolResult()

    def _closes_on(self, tool_result: ToolResult) -> bool:
        return self.on_complete is OnComplete.CLOSE and not tool_result.do_continue()

    async def user_prompts(self):
        if self.inbox.is_empty():
            self.event_bus.publish(UserPromptRequestedEvent(self.agent_id))
        prompt = await self.inbox.read_async()

        while prompt and self._is_slash_command(prompt):
            await self._handle_slash_command(prompt)
            self.event_bus.publish(UserPromptRequestedEvent(self.agent_id))
            prompt = await self.inbox.read_async()

        if prompt:
            prompt = self._user_says(prompt)
        return prompt

    def _user_says(self, message: str) -> str:
        message = truncate(message)
        self.context.user_says(message)
        self.event_bus.publish(UserPromptedEvent(self.agent_id, message))
        return message

    def _is_slash_command(self, prompt: str) -> bool:
        """Check if the prompt is a registered slash command."""
        if not prompt.startswith("/"):
            return False

        command_name = prompt.split()[0]
        all_commands = self.slash_command_registry.get_all_commands()
        return command_name in all_commands

    async def _handle_slash_command(self, prompt: str):
        try:
            command = self.slash_command_registry.parse(prompt)
            await command.accept(self)
        except CommandParseError as e:
            self.event_bus.publish(ErrorEvent(self.agent_id, str(e)))

    async def clear_conversation(self, command: ClearCommand) -> None:
        self.context.clear()
        self.event_bus.publish(ConversationClearedEvent(self.agent_id))

    async def change_model(self, command: ModelCommand) -> None:
        old_model = self.brain.llm.model
        try:
            new_llm = self.llm_provider.get(
                command.model_name, tools=self.brain.tools.tools
            )
            self.brain = replace(self.brain, llm=new_llm)
            self.event_bus.publish(
                ModelChangedEvent(self.agent_id, old_model, command.model_name)
            )
        except Exception as e:
            self.event_bus.publish(ErrorEvent(self.agent_id, str(e)))

    async def visit_agent_command(self, command: AgentCommand) -> None:
        if self.brain_factory is None:
            self.event_bus.publish(
                ErrorEvent(self.agent_id, "Agent switching is not available")
            )
            return
        try:
            agent_type = AgentType(command.agent_name)
            brain = self.brain_factory.build_brain(
                self.agent_id, agent_type, self.inbox
            )
            self.update_brain(brain, agent_type)
        except Exception as e:
            self.event_bus.publish(ErrorEvent(self.agent_id, str(e)))

    def _append_pending_user_messages(self) -> None:
        for message in self.inbox.drain():
            self._user_says(message)

    async def run_tool_loop(self):
        try:
            tool_result: ToolResult = SingleToolResult()
            while tool_result.do_continue():
                response = await self.brain.respond(self.context.to_list())
                if response.thought:
                    self.event_bus.publish(
                        AssistantThoughtEvent(self.agent_id, response.thought)
                    )
                turn = self.brain.tools.resolve_tool_calls(
                    response.tool_calls, response.message
                )
                invocations = self.tools_executor.identify(turn.invocations)
                tool_calls = {
                    call_id: invocation.call
                    for call_id, invocation in invocations.items()
                }
                self.context.assistant_says(response.answer, list(tool_calls.values()))
                self.event_bus.publish(
                    AssistantRespondedEvent(
                        self.agent_id,
                        response.answer,
                        model=response.model,
                        token_usage_display=response.token_usage_display(),
                        tool_calls=tool_calls,
                    )
                )

                if response.message:
                    self.event_bus.publish(
                        AssistantSaidEvent(self.agent_id, response.message)
                    )

                if not invocations:
                    break

                tool_result = await self.tools_executor.execute_tool_calls(invocations)
                if tool_result.do_continue():
                    self._append_pending_user_messages()

            return tool_result
        except asyncio.CancelledError:
            raise
        except KeyboardInterrupt:
            self.event_bus.publish(SessionInterruptedEvent(self.agent_id))
            raise
        except Exception as e:
            self.event_bus.publish(ErrorEvent(self.agent_id, str(e)))
            return SingleToolResult(
                message=str(e),
                status=ToolResultStatus.FAILURE,
                completes=True,
            )
