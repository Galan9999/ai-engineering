from collections import deque
from dataclasses import dataclass, field
from datetime import UTC, datetime
from uuid import uuid4

from pydantic import BaseModel, Field

DEFAULT_MAX_TURNS = 6


class ProjectMetadata(BaseModel):
    project_name: str | None = None
    assumed_team_size: int | None = Field(default=None, ge=1, le=200)
    mentioned_technologies: list[str] = Field(default_factory=list)
    agreed_scope: str | None = None
    constraints: list[str] = Field(default_factory=list)
    rejected_options: list[str] = Field(default_factory=list)

    def is_empty(self) -> bool:
        return self == ProjectMetadata()

    def merge(self, update: "ProjectMetadata") -> "ProjectMetadata":
        return ProjectMetadata(
            project_name=update.project_name or self.project_name,
            assumed_team_size=update.assumed_team_size or self.assumed_team_size,
            mentioned_technologies=_union(
                self.mentioned_technologies, update.mentioned_technologies
            ),
            agreed_scope=update.agreed_scope or self.agreed_scope,
            constraints=_union(self.constraints, update.constraints),
            rejected_options=_union(self.rejected_options, update.rejected_options),
        )


def _union(current: list[str], new: list[str]) -> list[str]:
    known = {item.strip().lower() for item in current}
    merged = list(current)
    for item in new:
        key = item.strip().lower()
        if key and key not in known:
            known.add(key)
            merged.append(item.strip())
    return merged


@dataclass(frozen=True)
class Turn:
    user: str
    assistant: str


class ConversationHistory:
    def __init__(self, max_turns: int = DEFAULT_MAX_TURNS) -> None:
        if max_turns < 1:
            raise ValueError("max_turns must be at least 1")
        self.max_turns = max_turns
        self._turns: deque[Turn] = deque(maxlen=max_turns)

    def add_turn(self, user: str, assistant: str) -> None:
        self._turns.append(Turn(user=user, assistant=assistant))

    @property
    def turns(self) -> list[Turn]:
        return list(self._turns)

    def __len__(self) -> int:
        return len(self._turns)

    def to_messages_list(self, system_prompt: str) -> list[dict[str, str]]:
        messages = [{"role": "system", "content": system_prompt}]
        for turn in self._turns:
            messages.append({"role": "user", "content": turn.user})
            messages.append({"role": "assistant", "content": turn.assistant})
        return messages


@dataclass
class Session:
    history: ConversationHistory
    metadata: ProjectMetadata = field(default_factory=ProjectMetadata)
    session_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
