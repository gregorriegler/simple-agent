from dataclasses import dataclass


@dataclass
class CommandLineArgs:
    continue_session: bool = False
    start_message: str | None = None
    show_system_prompt: bool = False
    stub_llm: bool = False
    non_interactive: bool = False
    agent: str | None = None
