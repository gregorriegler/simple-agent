from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import (
    AgentChangedEvent,
    AgentEvent,
    AgentFinishedEvent,
    AgentStartedEvent,
    AssistantRespondedEvent,
    AssistantSaidEvent,
    AssistantThoughtEvent,
    ConversationClearedEvent,
    ErrorEvent,
    ModelChangedEvent,
    SessionInterruptedEvent,
    SessionStartedEvent,
    ToolCalledEvent,
    ToolCancelledEvent,
    ToolResultEvent,
    UserPromptedEvent,
)
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import SingleToolResult, ToolResultStatus


class EventSerializer:
    @staticmethod
    def to_dict(event: AgentEvent) -> dict:
        agent_id_raw = event.agent_id.raw if event.agent_id else None

        if isinstance(event, UserPromptedEvent):
            return {
                "type": "UserPromptedEvent",
                "agent_id": agent_id_raw,
                "input_text": event.input_text,
            }
        elif isinstance(event, AssistantRespondedEvent):
            return {
                "type": "AssistantRespondedEvent",
                "agent_id": agent_id_raw,
                "response": event.response,
                "model": event.model,
                "token_usage_display": event.token_usage_display,
                "tool_calls": [
                    {"call_id": call_id, **_call_to_dict(call)}
                    for call_id, call in event.tool_calls.items()
                ],
            }
        elif isinstance(event, AssistantSaidEvent):
            return {
                "type": "AssistantSaidEvent",
                "agent_id": agent_id_raw,
                "message": event.message,
            }
        elif isinstance(event, AssistantThoughtEvent):
            return {
                "type": "AssistantThoughtEvent",
                "agent_id": agent_id_raw,
                "thought": event.thought,
            }
        elif isinstance(event, AgentStartedEvent):
            return {
                "type": "AgentStartedEvent",
                "agent_id": agent_id_raw,
                "agent_name": event.agent_name,
                "model": event.model,
                "agent_type": event.agent_type.raw if event.agent_type else "",
                "on_complete": event.on_complete.value,
            }
        elif isinstance(event, AgentFinishedEvent):
            return {
                "type": "AgentFinishedEvent",
                "agent_id": agent_id_raw,
            }
        elif isinstance(event, ToolCalledEvent):
            return {
                "type": "ToolCalledEvent",
                "agent_id": agent_id_raw,
                "call_id": event.call_id,
                **_call_to_dict(event.call or ToolCall("")),
            }
        elif isinstance(event, ToolResultEvent):
            status = "success"
            if event.result:
                if event.result.cancelled:
                    status = "cancelled"
                elif not event.result.success:
                    status = "failure"

            return {
                "type": "ToolResultEvent",
                "agent_id": agent_id_raw,
                "call_id": event.call_id,
                "result_message": event.result.message if event.result else "",
                "display_title": event.result.display_title if event.result else "",
                "display_body": event.result.display_body if event.result else "",
                "display_language": event.result.display_language
                if event.result
                else "",
                "status": status,
            }
        elif isinstance(event, ToolCancelledEvent):
            return {
                "type": "ToolCancelledEvent",
                "agent_id": agent_id_raw,
                "call_id": event.call_id,
            }
        elif isinstance(event, ConversationClearedEvent):
            return {
                "type": "ConversationClearedEvent",
                "agent_id": agent_id_raw,
            }
        elif isinstance(event, SessionStartedEvent):
            return {
                "type": "SessionStartedEvent",
                "agent_id": agent_id_raw,
                "is_continuation": event.is_continuation,
            }
        elif isinstance(event, ModelChangedEvent):
            return {
                "type": "ModelChangedEvent",
                "agent_id": agent_id_raw,
                "old_model": event.old_model,
                "new_model": event.new_model,
            }
        elif isinstance(event, AgentChangedEvent):
            return {
                "type": "AgentChangedEvent",
                "agent_id": agent_id_raw,
                "old_name": event.old_name,
                "new_name": event.new_name,
                "new_type": event.new_type.raw if event.new_type else "",
            }
        elif isinstance(event, SessionInterruptedEvent):
            return {
                "type": "SessionInterruptedEvent",
                "agent_id": agent_id_raw,
            }
        elif isinstance(event, ErrorEvent):
            return {
                "type": "ErrorEvent",
                "agent_id": agent_id_raw,
                "message": event.message,
            }
        else:
            raise ValueError(f"Unknown event type: {type(event).__name__}")

    @staticmethod
    def from_dict(data: dict) -> AgentEvent:
        event_type = data.get("type")
        agent_id = AgentId(data["agent_id"]) if data.get("agent_id") else None

        if event_type == "UserPromptedEvent":
            return UserPromptedEvent(
                agent_id=agent_id,
                input_text=data.get("input_text", ""),
            )
        elif event_type == "AssistantRespondedEvent":
            return AssistantRespondedEvent(
                agent_id=agent_id,
                response=data.get("response", ""),
                model=data.get("model", ""),
                token_usage_display=data.get("token_usage_display", ""),
                tool_calls={
                    call["call_id"]: _call_from_dict(call)
                    for call in data.get("tool_calls", [])
                },
            )
        elif event_type == "AssistantSaidEvent":
            return AssistantSaidEvent(
                agent_id=agent_id,
                message=data.get("message", ""),
            )
        elif event_type == "AssistantThoughtEvent":
            return AssistantThoughtEvent(
                agent_id=agent_id,
                thought=data.get("thought", ""),
            )
        elif event_type == "AgentStartedEvent":
            agent_type_str = data.get("agent_type", "")
            return AgentStartedEvent(
                agent_id=agent_id,
                agent_name=data.get("agent_name", ""),
                model=data.get("model", ""),
                agent_type=AgentType(agent_type_str) if agent_type_str else None,
                on_complete=OnComplete(
                    data.get("on_complete", OnComplete.HUMAN_REVIEW.value)
                ),
            )
        elif event_type == "AgentFinishedEvent":
            return AgentFinishedEvent(agent_id=agent_id)
        elif event_type == "ToolCalledEvent":
            return ToolCalledEvent(
                agent_id=agent_id,
                call_id=data.get("call_id", ""),
                call=_call_from_dict(data),
            )
        elif event_type == "ToolResultEvent":
            status_str = data.get("status", "success")
            try:
                status = ToolResultStatus(status_str)
            except ValueError:
                status = ToolResultStatus.SUCCESS

            return ToolResultEvent(
                agent_id=agent_id,
                call_id=data.get("call_id", ""),
                result=SingleToolResult(
                    message=data.get("result_message", ""),
                    display_title=data.get("display_title", ""),
                    display_body=data.get("display_body", ""),
                    display_language=data.get("display_language", ""),
                    status=status,
                ),
            )
        elif event_type == "ToolCancelledEvent":
            return ToolCancelledEvent(
                agent_id=agent_id,
                call_id=data.get("call_id", ""),
            )
        elif event_type == "ConversationClearedEvent":
            return ConversationClearedEvent(agent_id=agent_id)
        elif event_type == "SessionStartedEvent":
            return SessionStartedEvent(
                agent_id=agent_id,
                is_continuation=data.get("is_continuation", False),
            )
        elif event_type == "ModelChangedEvent":
            return ModelChangedEvent(
                agent_id=agent_id,
                old_model=data.get("old_model", ""),
                new_model=data.get("new_model", ""),
            )
        elif event_type == "AgentChangedEvent":
            return AgentChangedEvent(
                agent_id=agent_id,
                old_name=data.get("old_name", ""),
                new_name=data.get("new_name", ""),
                new_type=AgentType(data["new_type"]) if data.get("new_type") else None,
            )
        elif event_type == "SessionInterruptedEvent":
            return SessionInterruptedEvent(agent_id=agent_id)
        elif event_type == "ErrorEvent":
            return ErrorEvent(
                agent_id=agent_id,
                message=data.get("message", ""),
            )
        else:
            raise ValueError(f"Unknown event type: {event_type}")


def _call_to_dict(call: ToolCall) -> dict:
    return {
        "tool_name": call.name,
        "named_arguments": call.named_arguments,
        "provider_state": call.provider_state,
    }


def _call_from_dict(data: dict) -> ToolCall:
    return ToolCall(
        data.get("tool_name", ""),
        named_arguments=data.get("named_arguments") or {},
        provider_state=data.get("provider_state") or {},
    )
