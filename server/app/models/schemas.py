from pydantic import BaseModel
from typing import Any
from enum import Enum


class SessionStatusType(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
    ERROR = "error"


class SessionStatus(BaseModel):
    type: SessionStatusType
    message: str | None = None


class TimeInfo(BaseModel):
    created: int
    updated: int
    completed: int | None = None


class SessionSummary(BaseModel):
    """OpenCode-compatible summary for Session."""

    additions: int = 0
    deletions: int = 0
    files: int = 0


class Session(BaseModel):
    """OpenCode-compatible Session. iOS client expects slug, projectID, version, etc."""

    id: str
    title: str
    directory: str
    status: SessionStatus
    time: TimeInfo
    slug: str = ""
    projectID: str = "default"
    parentID: str | None = None
    version: str = "1"
    share: dict | None = None
    summary: SessionSummary | None = None


class SessionCreate(BaseModel):
    title: str | None = None
    directory: str | None = None


class SessionUpdate(BaseModel):
    title: str


class MessageRole(str, Enum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class PartType(str, Enum):
    TEXT = "text"
    TOOL = "tool"
    REASONING = "reasoning"
    PATCH = "patch"
    STEP_START = "step-start"
    STEP_FINISH = "step-finish"


class Part(BaseModel):
    id: str
    message_id: str
    session_id: str
    type: PartType
    text: str | None = None
    tool: str | None = None
    call_id: str | None = None
    state: dict[str, Any] | str | None = None
    metadata: dict[str, Any] | None = None


class Message(BaseModel):
    id: str
    session_id: str
    role: MessageRole
    parent_id: str | None = None
    model: str | None = None
    tokens: dict[str, int] | None = None
    cost: float | None = None
    error: str | None = None
    time: TimeInfo


class MessageWithParts(BaseModel):
    info: Message
    parts: list[Part]


class PartInput(BaseModel):
    """iOS client sends parts[].type and parts[].text."""

    type: str = "text"
    text: str


class ModelInput(BaseModel):
    """iOS client sends model.providerID and model.modelID."""

    providerID: str
    modelID: str


class MessageSend(BaseModel):
    """Accepts both simple format (text) and iOS format (parts, agent, model)."""

    text: str | None = None
    parts: list[PartInput] | None = None
    agent: str | None = None
    model: str | ModelInput | None = None

    def get_text(self) -> str:
        if self.text:
            return self.text
        if self.parts:
            for p in self.parts:
                if p.type == "text":
                    return p.text
        raise ValueError("Either text or parts with type=text required")

    def get_model_str(self) -> str | None:
        if self.model is None:
            return None
        if isinstance(self.model, str):
            return self.model
        return f"{self.model.providerID}/{self.model.modelID}"


class PermissionDecision(str, Enum):
    ALLOW = "allow"
    DENY = "deny"


class PermissionResponse(BaseModel):
    decision: PermissionDecision
    reason: str | None = None


class FileNodeType(str, Enum):
    FILE = "file"
    DIRECTORY = "directory"


class FileNode(BaseModel):
    name: str
    path: str
    type: FileNodeType
    ignored: bool = False


class FileContent(BaseModel):
    type: str
    content: str | None = None


class FileDiff(BaseModel):
    file: str
    before: str
    after: str
    additions: int
    deletions: int
    status: str | None = None


class TodoItemStatus(str, Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class TodoItem(BaseModel):
    id: str
    content: str
    status: TodoItemStatus
    priority: str = "medium"


class SSEEventType(str, Enum):
    SESSION_STATUS = "session.status"
    SESSION_UPDATED = "session.updated"
    MESSAGE_UPDATED = "message.updated"
    MESSAGE_PART_UPDATED = "message.part.updated"
    PERMISSION_ASKED = "permission.asked"
    TODO_UPDATED = "todo.updated"


class SSEEvent(BaseModel):
    type: str
    session_id: str | None = None
    payload: dict[str, Any]


class HealthResponse(BaseModel):
    healthy: bool
    version: str | None = None
