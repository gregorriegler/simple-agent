from dataclasses import dataclass, fields
from types import NoneType
from typing import ClassVar, get_args

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import ToolResult


@dataclass(frozen=True)
class AgentEvent:
    agent_id: AgentId
    event_name: ClassVar[str] = "agent_event"

    def __post_init__(self) -> None:
        for each in fields(self):
            may_be_none = NoneType in get_args(each.type)
            if getattr(self, each.name) is None and not may_be_none:
                raise ValueError(f"{type(self).__name__} needs a {each.name}")


@dataclass(frozen=True)
class AssistantThoughtEvent(AgentEvent):
    event_name: ClassVar[str] = "assistant_thought"
    thought: str


@dataclass(frozen=True)
class ToolCalledEvent(AgentEvent):
    event_name: ClassVar[str] = "tool_called"
    call_id: str
    call: ToolCall


@dataclass(frozen=True)
class ToolResultEvent(AgentEvent):
    event_name: ClassVar[str] = "tool_result"
    call_id: str
    result: ToolResult


@dataclass(frozen=True)
class CheckpointReachedEvent(AgentEvent):
    event_name: ClassVar[str] = "checkpoint_reached"


@dataclass(frozen=True)
class ToolCancelledEvent(AgentEvent):
    event_name: ClassVar[str] = "tool_cancelled"
    call_id: str


@dataclass(frozen=True)
class SessionStartedEvent(AgentEvent):
    event_name: ClassVar[str] = "session_started"
    is_continuation: bool


@dataclass(frozen=True)
class SessionInterruptedEvent(AgentEvent):
    event_name: ClassVar[str] = "session_interrupted"


@dataclass(frozen=True)
class ConversationClearedEvent(AgentEvent):
    event_name: ClassVar[str] = "conversation_cleared"


@dataclass(frozen=True)
class SessionEndedEvent(AgentEvent):
    event_name: ClassVar[str] = "session_ended"


@dataclass(frozen=True)
class UserPromptRequestedEvent(AgentEvent):
    event_name: ClassVar[str] = "user_prompt_requested"


@dataclass(frozen=True)
class UserPromptedEvent(AgentEvent):
    event_name: ClassVar[str] = "user_prompted"
    input_text: str


@dataclass(frozen=True)
class AssistantRespondedEvent(AgentEvent):
    event_name: ClassVar[str] = "assistant_responded"
    response: str
    model: str
    input_tokens: int
    tool_calls: dict[str, ToolCall]


@dataclass(frozen=True)
class AgentFinishedEvent(AgentEvent):
    event_name: ClassVar[str] = "agent_finished"
    result: ToolResult | None


@dataclass(frozen=True)
class AgentStartedEvent(AgentEvent):
    event_name: ClassVar[str] = "agent_started"
    agent_name: str
    model: str
    agent_type: AgentType
    on_complete: OnComplete


@dataclass(frozen=True)
class ErrorEvent(AgentEvent):
    event_name: ClassVar[str] = "error"
    message: str


@dataclass(frozen=True)
class ModelChangedEvent(AgentEvent):
    event_name: ClassVar[str] = "model_changed"
    old_model: str
    new_model: str


@dataclass(frozen=True)
class AgentChangedEvent(AgentEvent):
    event_name: ClassVar[str] = "agent_changed"
    old_name: str
    new_name: str
    new_type: AgentType
