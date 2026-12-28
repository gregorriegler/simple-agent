"""Global pytest configuration for all tests."""

import os
import sys

import pytest
from approvaltests import set_default_reporter

try:
    from approvaltests.reporters import ReportWithWinMerge
except ImportError:
    ReportWithWinMerge = None

from . import creation
from .approve_sh_reporter import ApproveShReporter


@pytest.fixture(scope="session", autouse=True)
def configure_approvals():
    # Fix Unicode encoding issues on Windows
    if sys.platform == "win32":
        from approvaltests.string_writer import StringWriter

        # Monkey-patch the write_received_file method to use UTF-8 encoding
        def utf8_write_received_file(self, received_file):
            """Write the received file using UTF-8 encoding with normalized line endings."""
            # Normalize line endings to LF to match .gitattributes and .editorconfig
            content = self.contents.replace("\r\n", "\n").replace("\r", "\n")
            with open(received_file, "w", encoding="utf-8", newline="\n") as file:
                file.write(content)
            return received_file

        StringWriter.write_received_file = utf8_write_received_file

    use_approve_sh_reporter = os.getenv("USE_APPROVE_SH_REPORTER", "False").lower() in (
        "true",
        "1",
        "t",
    )
    if use_approve_sh_reporter or sys.platform != "win32":
        set_default_reporter(ApproveShReporter())
    elif ReportWithWinMerge:
        set_default_reporter(ReportWithWinMerge())


@pytest.fixture(scope="session")
def tool_library():
    """Session-scoped fixture for tool library to avoid repeated initialization."""
    return creation.create_all_tools_for_test()


@pytest.fixture
def agent_task_manager():
    """Fixture to provide an AgentTaskManager instance."""
    from simple_agent.application.agent_task_manager import AgentTaskManager

    return AgentTaskManager()


@pytest.fixture
def create_brain():
    return creation.create_brain


@pytest.fixture
def create_agent():
    return creation.create_agent


@pytest.fixture
def create_agent_factory():
    return creation.create_agent_factory


@pytest.fixture
def create_brain_factory():
    return creation.create_brain_factory


@pytest.fixture
def create_observation():
    return creation.create_observation


@pytest.fixture
def create_session():
    return creation.create_session
