from pathlib import Path

from simple_agent.application.session_storage import FixedSessionStorage, SessionStorage

TODO_SUFFIX = "todos.md"
INTENT_SUFFIX = "intent.md"
STATE_FILE_SUFFIXES = (TODO_SUFFIX, INTENT_SUFFIX)


STATE_FILE_PATTERN = ".{name}.{suffix}"


def state_file_globs() -> list[str]:
    return [
        STATE_FILE_PATTERN.format(name="*", suffix=suffix)
        for suffix in STATE_FILE_SUFFIXES
    ]


class AgentId:
    def __init__(self, raw_id: str, root: "SessionStorage | Path | None" = None):
        if not raw_id or not raw_id.strip():
            raise ValueError("Agent ID cannot be empty")
        self._raw_id = raw_id
        self._root = FixedSessionStorage(root) if isinstance(root, Path) else root

    def with_root(self, root: "SessionStorage | Path") -> "AgentId":
        return AgentId(self._raw_id, root=root)

    def with_suffix(self, suffix: str) -> "AgentId":
        if suffix:
            return AgentId(f"{self._raw_id}{suffix}", root=self._root)
        return self

    def create_subagent_id(
        self, agent_name: str, suffixer: "AgentIdSuffixer"
    ) -> "AgentId":
        base_id = AgentId(f"{self._raw_id}/{agent_name}", root=self._root)
        suffix = suffixer.suffix(base_id)
        return base_id.with_suffix(suffix)

    def has_parent(self) -> bool:
        return "/" in self._raw_id

    def parent(self) -> "AgentId | None":
        if "/" not in self._raw_id:
            return None
        parent_raw = self._raw_id.rsplit("/", 1)[0]
        return AgentId(parent_raw, root=self._root)

    def depth(self) -> int:
        return self._raw_id.count("/")

    @property
    def raw(self) -> str:
        return self._raw_id

    def for_filesystem(self) -> str:
        return self._raw_id.replace("/", "-").replace("\\", "-").replace(" ", "-")

    def todo_filename(self) -> Path:
        return self.state_filename(TODO_SUFFIX)

    def intent_filename(self) -> Path:
        return self.state_filename(INTENT_SUFFIX)

    def state_filename(self, suffix: str) -> Path:
        root = self._root.session_root() if self._root else Path(".")
        return root / STATE_FILE_PATTERN.format(
            name=self.for_filesystem(), suffix=suffix
        )

    def state_filenames(self) -> list[Path]:
        return [self.state_filename(suffix) for suffix in STATE_FILE_SUFFIXES]

    def for_ui(self) -> str:
        return self.for_filesystem()

    def __str__(self) -> str:
        return self._raw_id

    def __repr__(self) -> str:
        return f"AgentId('{self._raw_id}')"

    def __eq__(self, other) -> bool:
        if isinstance(other, AgentId):
            return self._raw_id == other._raw_id
        return False

    def __hash__(self) -> int:
        return hash(self._raw_id)


class AgentIdSuffixer:
    def __init__(self):
        self._counts: dict[AgentId, int] = {}
        self._taken: set[AgentId] = set()

    def take(self, agent_id: AgentId) -> None:
        """The id is in use already and is not given out again."""
        self._taken.add(agent_id)

    def suffix(self, base_id: AgentId) -> str:
        suffix = self._next_suffix(base_id)
        while base_id.with_suffix(suffix) in self._taken:
            suffix = self._next_suffix(base_id)
        return suffix

    def _next_suffix(self, base_id: AgentId) -> str:
        count = self._counts.get(base_id, 0) + 1
        self._counts[base_id] = count
        return "" if count == 1 else f"-{count}"
