from pydantic import BaseModel, Field
from typing import Any
from enum import Enum


def _parse_model_str(s: str | None) -> tuple[str | None, str | None]:
    """Parse 'provider/modelID' into (providerID, modelID)."""
    if not s or "/" not in s:
        return ("anthropic", s) if s else (None, None)
    parts = s.split("/", 1)
    return (parts[0] or None, parts[1] or None)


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


# --- iOS-compatible response models (camelCase for GET /session/{id}/message) ---

class MessageInfoResponse(BaseModel):
    """Message info in camelCase for iOS client."""

    id: str
    session_id: str = Field(serialization_alias="sessionID")
    role: str
    parent_id: str | None = Field(default=None, serialization_alias="parentID")
    provider_id: str | None = Field(default=None, serialization_alias="providerID")
    model_id: str | None = Field(default=None, serialization_alias="modelID")
    model: dict[str, str] | None = None  # { providerID, modelID } when present
    error: dict[str, Any] | None = None  # { name, data: { message } } when present
    time: dict[str, int | None]  # { created, completed }
    finish: str | None = None
    tokens: dict[str, Any] | None = None
    cost: float | None = None

    @classmethod
    def from_message(cls, m: "Message") -> "MessageInfoResponse":
        provider_id, model_id = _parse_model_str(m.model)
        time_dict: dict[str, int | None] = {"created": m.time.created, "completed": m.time.completed}
        error_dict = None
        if m.error:
            error_dict = {"name": "Error", "data": {"message": m.error}}
        model_dict = None
        if provider_id and model_id:
            model_dict = {"providerID": provider_id, "modelID": model_id}
        return cls(
            id=m.id,
            session_id=m.session_id,
            role=m.role.value,
            parent_id=m.parent_id,
            provider_id=provider_id,
            model_id=model_id,
            model=model_dict,
            error=error_dict,
            time=time_dict,
            cost=m.cost,
        )


class PartResponse(BaseModel):
    """Part in camelCase for iOS client."""

    id: str
    message_id: str = Field(serialization_alias="messageID")
    session_id: str = Field(serialization_alias="sessionID")
    type: str
    text: str | None = None
    tool: str | None = None
    call_id: str | None = Field(default=None, serialization_alias="callID")
    state: dict[str, Any] | str | None = None
    metadata: dict[str, Any] | None = None
    files: list[dict[str, Any]] | None = None

    @classmethod
    def from_part(cls, p: "Part") -> "PartResponse":
        return cls(
            id=p.id,
            message_id=p.message_id,
            session_id=p.session_id,
            type=p.type.value,
            text=p.text,
            tool=p.tool,
            call_id=p.call_id,
            state=p.state,
            metadata=p.metadata,
        )


class MessageWithPartsResponse(BaseModel):
    """MessageWithParts in camelCase for iOS client."""

    info: MessageInfoResponse
    parts: list[PartResponse]

    @classmethod
    def from_message_with_parts(cls, m: "MessageWithParts") -> "MessageWithPartsResponse":
        return cls(
            info=MessageInfoResponse.from_message(m.info),
            parts=[PartResponse.from_part(p) for p in m.parts],
        )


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
