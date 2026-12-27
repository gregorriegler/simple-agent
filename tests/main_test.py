from unittest.mock import AsyncMock, patch

import pytest

from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_type import AgentType
from simple_agent.application.events import AgentStartedEvent
from simple_agent.application.llm_stub import StubLLMProvider
from simple_agent.infrastructure.command_line_args import CommandLineArgs
from simple_agent.infrastructure.file_event_store import FileEventStore
from simple_agent.infrastructure.file_session_storage import FileSessionStorage
from simple_agent.infrastructure.user_configuration import (
    ConfigurationError,
    UserConfiguration,
)
from simple_agent.main import main, main_async, parse_args, print_system_prompt_command


def test_parse_args_returns_joined_message():
    result = parse_args(["hello", "world"])

    assert result.continue_session is False
    assert result.start_message == "hello world"


def test_parse_args_sets_continue_flag_without_message():
    result = parse_args(["--continue"])

    assert result.continue_session is True
    assert result.start_message is None


def test_print_system_prompt_command_outputs_prompt(capsys, tmp_path):
    args = CommandLineArgs()
    user_config = UserConfiguration.create_stub()

    result = print_system_prompt_command(user_config, str(tmp_path), args)

    assert result is None
    assert "You are a Software Engineer" in capsys.readouterr().out


def test_print_system_prompt_command_prints_the_chosen_agent(capsys, tmp_path):
    (tmp_path / "custom.agent.md").write_text(
        "---\nname: Custom\n---\nI am custom.", encoding="utf-8"
    )
    (tmp_path / "other.agent.md").write_text(
        "---\nname: Other\n---\nI am other.", encoding="utf-8"
    )
    user_config = UserConfiguration(
        {"agents": {"path": str(tmp_path), "start": "other"}}, str(tmp_path)
    )

    print_system_prompt_command(
        user_config, str(tmp_path), CommandLineArgs(agent="custom")
    )

    assert "I am custom." in capsys.readouterr().out


def test_main_handles_configuration_error_gracefully(capsys):
    with patch(
        "simple_agent.main._run_main", side_effect=ConfigurationError("Missing API key")
    ):
        with pytest.raises(SystemExit) as excinfo:
            main()
        assert excinfo.value.code == 1
        captured = capsys.readouterr()
        assert "Configuration error: Missing API key" in captured.err


@pytest.fixture
def empty_project(monkeypatch, tmp_path):
    (tmp_path / ".simple-agent.toml").write_text("")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.chdir(tmp_path)


@pytest.mark.asyncio
async def test_main_starts_the_agent_chosen_on_the_command_line(
    monkeypatch, tmp_path, empty_project
):
    monkeypatch.setattr(
        "sys.argv", ["main.py", "--non-interactive", "--agent", "code-review", "Hi"]
    )

    await main_async(llm_provider=StubLLMProvider())

    sessions = tmp_path / ".simple-agent" / "sessions"
    storage = FileSessionStorage.create(sessions, True, cwd=tmp_path)
    events = FileEventStore(storage).load_all_events()
    started = next(e for e in events if isinstance(e, AgentStartedEvent))
    assert started.agent_type == AgentType("code-review")
    assert started.agent_id == AgentId("Code Review")


@pytest.mark.asyncio
async def test_main_hands_continue_and_message_to_the_session(
    monkeypatch, empty_project
):
    monkeypatch.setattr("sys.argv", ["main.py", "--continue", "Again"])

    with patch("simple_agent.main.Session") as session:
        session.return_value.run_async = AsyncMock()
        await main_async(llm_provider=StubLLMProvider())

    session.return_value.run_async.assert_awaited_once_with(True, "Again")
