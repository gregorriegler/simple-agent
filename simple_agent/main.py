#!/usr/bin/env -S uv run --script

import argparse
import asyncio
import io
import os
import sys
from pathlib import Path
from typing import Any, Protocol, cast

from simple_agent.application.agent_factory import AgentFactory
from simple_agent.application.agent_id import AgentId
from simple_agent.application.agent_task_manager import AgentTaskManager
from simple_agent.application.event_bus import SimpleEventBus
from simple_agent.application.events import UserPromptRequestedEvent
from simple_agent.application.inboxes import AgentInboxes
from simple_agent.application.llm_stub import StubLLMProvider
from simple_agent.application.observation import Observation
from simple_agent.application.session import Session
from simple_agent.infrastructure.agent_library import create_agent_library
from simple_agent.infrastructure.command_line_args import CommandLineArgs
from simple_agent.infrastructure.configuration import get_starting_agent
from simple_agent.infrastructure.event_logger import EventLogger
from simple_agent.infrastructure.file_event_store import FileEventStore
from simple_agent.infrastructure.file_intents import FileIntents
from simple_agent.infrastructure.file_session_storage import FileSessionStorage
from simple_agent.infrastructure.file_system_agent_state_cleanup import (
    FileSystemAgentStateCleanup,
)
from simple_agent.infrastructure.file_todos import FileTodos
from simple_agent.infrastructure.git_change_reporter import GitChangeReporter
from simple_agent.infrastructure.llm import RemoteLLMProvider
from simple_agent.infrastructure.non_interactive_inboxes import NonInteractiveInboxes
from simple_agent.infrastructure.observer_library import create_observer_library
from simple_agent.infrastructure.project_tree import FileSystemProjectTree
from simple_agent.infrastructure.subscribe_events import (
    PostToApp,
    subscribe_events,
    subscribe_persistence,
)
from simple_agent.infrastructure.textual.textual_app import TextualApp
from simple_agent.infrastructure.user_configuration import (
    ConfigurationError,
    UserConfiguration,
)
from simple_agent.logging_config import setup_logging
from simple_agent.tools.all_tools import TOOL_DECLARATIONS, AllToolsFactory


class TextualRunStrategy(Protocol):
    allow_async: bool

    async def run(self, textual_app: TextualApp, run_session) -> TextualApp | None: ...


class ProductionTextualRunStrategy(TextualRunStrategy):
    allow_async = False

    async def run(self, textual_app: TextualApp, run_session) -> TextualApp | None:
        await textual_app.run_with_session_async(run_session)
        return None


class TestTextualRunStrategy(TextualRunStrategy):
    allow_async = True

    async def run(self, textual_app: TextualApp, run_session) -> TextualApp | None:
        async with textual_app.run_test() as pilot:
            if sys.platform == "win32":
                app_any = cast(Any, textual_app)
                app_any._original_stdout = io.StringIO()
                app_any._original_stderr = io.StringIO()
            cast(Any, textual_app)._pilot = pilot
            await pilot.pause()  # Wait for app to fully mount
            session_task = asyncio.create_task(run_session())
            await session_task

        return textual_app


async def _run_main(
    run_strategy: TextualRunStrategy, event_subscriber=None, llm_provider=None
):
    args = parse_args()
    cwd = os.getcwd()
    user_config = UserConfiguration.create_from_args(args, cwd)

    if args.show_system_prompt:
        setup_logging(user_config=user_config)
        return print_system_prompt_command(user_config, cwd, args)

    if args.non_interactive:
        inboxes = NonInteractiveInboxes()
    else:
        inboxes = AgentInboxes()

    agent_library = create_agent_library(user_config)

    session_storage = FileSessionStorage.create(
        Path(cwd) / ".simple-agent" / "sessions",
        continue_session=args.continue_session,
        cwd=Path(cwd),
    )
    setup_logging(
        user_config=user_config,
        log_file=session_storage.session_root() / "session.log",
    )
    agent_state_cleanup = FileSystemAgentStateCleanup(session_storage)
    event_store = FileEventStore(session_storage)

    if not args.continue_session:
        agent_state_cleanup.cleanup_all()

    event_logger = EventLogger()
    event_bus = SimpleEventBus()

    intents = FileIntents()
    tool_library_factory = AllToolsFactory(intents, FileTodos())

    if llm_provider is None:
        if args.stub_llm:
            llm_provider = StubLLMProvider()
        else:
            llm_provider = RemoteLLMProvider(user_config)

    project_tree = FileSystemProjectTree(Path(cwd))

    starting_agent_type = get_starting_agent(user_config, args)
    starting_agent = agent_library.read_agent_definition(starting_agent_type)
    starting_agent_id = AgentId(starting_agent.agent_name()).with_root(session_storage)
    agent_task_manager = AgentTaskManager()

    textual_app = TextualApp(
        inboxes,
        starting_agent_id,
        agent_task_manager=agent_task_manager,
        available_models=llm_provider.get_available_models(),
        available_agents=agent_library.list_agent_types(),
        declarations=TOOL_DECLARATIONS,
    )
    observation = Observation(
        event_bus,
        create_observer_library(user_config),
        GitChangeReporter(Path(cwd)),
        agent_task_manager,
        intents,
        inboxes,
    )
    agent_factory = AgentFactory(
        event_bus,
        tool_library_factory,
        agent_library,
        inboxes,
        llm_provider,
        project_tree,
        event_store=event_store,
        agent_task_manager=agent_task_manager,
        observation=observation,
    )
    session = Session(
        starting_agent_id,
        starting_agent_type,
        event_bus=event_bus,
        agent_factory=agent_factory,
        inboxes=inboxes,
        event_store=event_store,
        history_display=PostToApp(textual_app),
        agent_task_manager=agent_task_manager,
        on_replay_complete=textual_app.end_replay,
        observation=observation,
    )
    subscribe_events(event_bus, event_logger, agent_state_cleanup, textual_app)
    subscribe_persistence(event_bus, event_store, session_storage)
    if event_subscriber:
        event_subscriber(event_bus, textual_app)

    async def run_session():
        if args.continue_session:
            textual_app.begin_replay()
        await session.run_async(args.continue_session, args.start_message)

    return await run_strategy.run(textual_app, run_session)


def main():
    try:
        return asyncio.run(_run_main(ProductionTextualRunStrategy()))
    except ConfigurationError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        sys.exit(1)


class AnswerPromptRequest:
    def __init__(self, on_prompt, textual_app):
        self._on_prompt = on_prompt
        self._textual_app = textual_app

    def handle(self, event: UserPromptRequestedEvent) -> None:
        asyncio.create_task(self._on_prompt(self._textual_app, event.agent_id))


async def main_async(on_user_prompt_requested=None, llm_provider=None):
    on_prompt = on_user_prompt_requested

    def subscribe_prompt(event_bus, textual_app):
        if not on_prompt:
            return
        event_bus.subscribe(
            UserPromptRequestedEvent, AnswerPromptRequest(on_prompt, textual_app)
        )

    return await _run_main(
        TestTextualRunStrategy(), subscribe_prompt, llm_provider=llm_provider
    )


def print_system_prompt_command(user_config, cwd, args):
    agent_library = create_agent_library(user_config)
    agent_definition = agent_library.read_agent_definition(
        get_starting_agent(user_config, args)
    )
    system_prompt = agent_definition.prompt().render(FileSystemProjectTree(Path(cwd)))
    print(system_prompt)
    return


def parse_args(argv=None) -> CommandLineArgs:
    parser = argparse.ArgumentParser(description="Simple Agent")
    parser.add_argument(
        "-a", "--agent", action="store", type=str, help="Defines the starting agent"
    )
    parser.add_argument(
        "-c", "--continue", action="store_true", help="Continue previous session"
    )
    parser.add_argument(
        "-s",
        "--system-prompt",
        action="store_true",
        help="Print the current system prompt including AGENTS.md content",
    )
    parser.add_argument(
        "-ni",
        "--non-interactive",
        action="store_true",
        help="Run in non-interactive mode (no user input prompts)",
    )
    parser.add_argument("--stub", action="store_true", help="Use LLM stub for testing")
    parser.add_argument("message", nargs="*", help="Message to send to the agent")
    parsed = parser.parse_args(argv)
    return CommandLineArgs(
        continue_session=bool(getattr(parsed, "continue")),
        start_message=build_start_message(parsed.message),
        show_system_prompt=bool(parsed.system_prompt),
        stub_llm=bool(parsed.stub),
        non_interactive=bool(parsed.non_interactive),
        agent=parsed.agent,
    )


def build_start_message(message_parts):
    if not message_parts:
        return None
    return " ".join(message_parts)


if __name__ == "__main__":
    main()
