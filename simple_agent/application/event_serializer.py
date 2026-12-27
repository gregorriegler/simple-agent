from collections.abc import Callable
from dataclasses import fields
from typing import Any, NamedTuple

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import AgentEvent
from simple_agent.application.on_complete import OnComplete
from simple_agent.application.tool_library import ToolCall
from simple_agent.application.tool_results import (
    SingleToolResult,
    ToolResult,
    ToolResultStatus,
)


class EventSerializer:
    @staticmethod
    def to_dict(event: AgentEvent) -> dict:
        data: dict[str, Any] = {"type": type(event).__name__}
        for field in fields(event):
            value = getattr(event, field.name)
            if field.type in INLINED:
                data.update(INLINED[field.type].write(value))
            elif field.type in CONVERTED:
                data[field.name] = CONVERTED[field.type].write(value)
            else:
                data[field.name] = value
        return data

    @staticmethod
    def from_dict(data: dict) -> AgentEvent:
        event_class = _event_class(data.get("type"))
        values = {}
        for field in fields(event_class):
            if field.type in INLINED:
                values[field.name] = INLINED[field.type].read(data)
            elif field.name not in data:
                continue
            elif field.type in CONVERTED:
                values[field.name] = CONVERTED[field.type].read(data[field.name])
            else:
                values[field.name] = data[field.name]
        return event_class(**values)


def _event_class(name: str | None) -> type[AgentEvent]:
    for event_class in AgentEvent.__subclasses__():
        if event_class.__name__ == name:
            return event_class
    raise ValueError(f"Unknown event type: {name}")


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


def _calls_to_list(calls: dict[str, ToolCall]) -> list[dict]:
    return [
        {"call_id": call_id, **_call_to_dict(call)} for call_id, call in calls.items()
    ]


def _calls_from_list(calls: list[dict]) -> dict[str, ToolCall]:
    return {call["call_id"]: _call_from_dict(call) for call in calls}


def _result_to_dict(result: ToolResult) -> dict:
    return {
        "result_message": result.message,
        "display_title": result.display_title,
        "display_body": result.display_body,
        "display_language": result.display_language,
        "status": _status_of(result).value,
    }


def _status_of(result: ToolResult) -> ToolResultStatus:
    if result.cancelled:
        return ToolResultStatus.CANCELLED
    return ToolResultStatus.SUCCESS if result.success else ToolResultStatus.FAILURE


def _result_from_dict(data: dict) -> ToolResult:
    if "status" not in data:
        raise ValueError("A tool result needs a status")
    return SingleToolResult(
        message=data.get("result_message", ""),
        display_title=data.get("display_title", ""),
        display_body=data.get("display_body", ""),
        display_language=data.get("display_language", ""),
        status=_status_from(data["status"]),
    )


def _optional_result_to_dict(result: ToolResult | None) -> dict:
    return _result_to_dict(result) if result is not None else {}


def _optional_result_from_dict(data: dict) -> ToolResult | None:
    return _result_from_dict(data) if "status" in data else None


def _status_from(raw: str) -> ToolResultStatus:
    try:
        return ToolResultStatus(raw)
    except ValueError:
        return ToolResultStatus.SUCCESS


class Conversion(NamedTuple):
    write: Callable[[Any], Any]
    read: Callable[[Any], Any]


CONVERTED: dict[Any, Conversion] = {
    AgentId: Conversion(lambda agent_id: agent_id.raw, AgentId),
    AgentType | None: Conversion(
        lambda agent_type: agent_type.raw if agent_type else "",
        lambda raw: AgentType(raw) if raw else None,
    ),
    OnComplete: Conversion(lambda on_complete: on_complete.value, OnComplete),
    dict[str, ToolCall]: Conversion(_calls_to_list, _calls_from_list),
}

# These fields are spread into the event's own record instead of nested in it.
INLINED: dict[Any, Conversion] = {
    ToolCall: Conversion(_call_to_dict, _call_from_dict),
    ToolResult: Conversion(_result_to_dict, _result_from_dict),
    ToolResult | None: Conversion(_optional_result_to_dict, _optional_result_from_dict),
}
