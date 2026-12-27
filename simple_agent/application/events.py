from dataclasses import dataclass, field, fields
from types import NoneType
from typing import ClassVar, get_args

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import ToolResult


@dataclass
class AgentEvent:
    agent_id: AgentId
    event_name: ClassVar[str] = "agent_event"

    def __post_init__(self) -> None:
        for each in fields(self):
            may_be_none = NoneType in get_args(each.type)
            if getattr(self, each.name) is None and not may_be_none:
                raise ValueError(f"{type(self).__name__} needs a {each.name}")


@dataclass
class AssistantThoughtEvent(AgentEvent):
    event_name: ClassVar[str] = "assistant_thought"
    thought: str = ""


@dataclass
class ToolCalledEvent(AgentEvent):
    event_name: ClassVar[str] = "tool_called"
    call_id: str
    call: ToolCall


@dataclass
class ToolResultEvent(AgentEvent):
    event_name: ClassVar[str] = "tool_result"
    call_id: str
    result: ToolResult


@dataclass
class CheckpointReachedEvent(AgentEvent):
    event_name: ClassVar[str] = "checkpoint_reached"


@dataclass
class ToolCancelledEvent(AgentEvent):
    event_name: ClassVar[str] = "tool_cancelled"
    call_id: str


@dataclass
class SessionStartedEvent(AgentEvent):
    event_name: ClassVar[str] = "session_started"
    is_continuation: bool = False


@dataclass
class SessionInterruptedEvent(AgentEvent):
    event_name: ClassVar[str] = "session_interrupted"


@dataclass
class ConversationClearedEvent(AgentEvent):
    event_name: ClassVar[str] = "conversation_cleared"


@dataclass
class SessionEndedEvent(AgentEvent):
    event_name: ClassVar[str] = "session_ended"


@dataclass
class UserPromptRequestedEvent(AgentEvent):
    event_name: ClassVar[str] = "user_prompt_requested"


@dataclass
class UserPromptedEvent(AgentEvent):
    event_name: ClassVar[str] = "user_prompted"
    input_text: str = ""


@dataclass
class AssistantRespondedEvent(AgentEvent):
    event_name: ClassVar[str] = "assistant_responded"
    response: str = ""
    model: str = ""
    input_tokens: int = 0
    tool_calls: dict[str, ToolCall] = field(default_factory=dict)


@dataclass
class AgentFinishedEvent(AgentEvent):
    event_name: ClassVar[str] = "agent_finished"
    result: ToolResult | None = None


@dataclass
class AgentStartedEvent(AgentEvent):
    event_name: ClassVar[str] = "agent_started"
    agent_name: str = ""
    model: str = ""
    agent_type: AgentType | None = None
    on_complete: OnComplete = OnComplete.HUMAN_REVIEW


@dataclass
class ErrorEvent(AgentEvent):
    event_name: ClassVar[str] = "error"
    message: str = ""


@dataclass
class ModelChangedEvent(AgentEvent):
    event_name: ClassVar[str] = "model_changed"
    old_model: str = ""
    new_model: str = ""


@dataclass
class AgentChangedEvent(AgentEvent):
    event_name: ClassVar[str] = "agent_changed"
    old_name: str = ""
    new_name: str = ""
    new_type: AgentType | None = None
