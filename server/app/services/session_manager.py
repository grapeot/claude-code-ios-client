import asyncio
import json
import logging
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from ..core.config import settings
from ..models.schemas import (
    FileContent,
    FileDiff,
    FileNode,
    FileNodeType,
    Message,
    MessageRole,
    MessageWithParts,
    Part,
    PartType,
    PermissionDecision,
    PermissionResponse,
    Session,
    SessionStatus,
    SessionStatusType,
    TimeInfo,
    TodoItem,
    TodoItemStatus,
)

logger = logging.getLogger(__name__)


@dataclass
class PendingPermission:
    id: str
    session_id: str
    tool_name: str
    tool_input: dict[str, Any]
    description: str | None = None
    future: asyncio.Future = field(default_factory=lambda: asyncio.get_event_loop().create_future())


@dataclass
class SessionState:
    session: Session
    messages: list[MessageWithParts] = field(default_factory=list)
    todos: list[TodoItem] = field(default_factory=list)
    diffs: list[FileDiff] = field(default_factory=list)
    pending_permissions: dict[str, PendingPermission] = field(default_factory=dict)


class SessionManager:
    def __init__(self, event_broadcaster: "EventBroadcaster | None" = None):
        self.sessions: dict[str, SessionState] = {}
        self.event_broadcaster = event_broadcaster
        self._lock = asyncio.Lock()
        self._workspace_path = Path(settings.workspace_root).resolve()

    def _now_ms(self) -> int:
        return int(datetime.now().timestamp() * 1000)

    async def create_session(self, title: str | None = None, directory: str | None = None) -> Session:
        async with self._lock:
            session_id = str(uuid.uuid4())
            now = self._now_ms()
            
            cwd = directory or str(self._workspace_path)
            
            session = Session(
                id=session_id,
                title=title or f"Session {len(self.sessions) + 1}",
                directory=cwd,
                status=SessionStatus(type=SessionStatusType.IDLE),
                time=TimeInfo(created=now, updated=now),
                slug=session_id[:8],
            )
            
            self.sessions[session_id] = SessionState(session=session)
            
            await self._broadcast_session_updated(session)
            
            return session

    async def list_sessions(self) -> list[Session]:
        async with self._lock:
            return [state.session for state in self.sessions.values()]

    async def get_session(self, session_id: str) -> Session | None:
        async with self._lock:
            state = self.sessions.get(session_id)
            return state.session if state else None

    async def update_session(self, session_id: str, title: str) -> Session | None:
        async with self._lock:
            state = self.sessions.get(session_id)
            if not state:
                return None
            
            state.session.title = title
            state.session.time.updated = self._now_ms()
            
            await self._broadcast_session_updated(state.session)
            
            return state.session

    async def delete_session(self, session_id: str) -> bool:
        async with self._lock:
            if session_id not in self.sessions:
                return False
            
            del self.sessions[session_id]
            return True

    async def get_session_status(self, session_id: str) -> SessionStatus | None:
        async with self._lock:
            state = self.sessions.get(session_id)
            return state.session.status if state else None

    async def set_session_status(self, session_id: str, status: SessionStatus) -> None:
        async with self._lock:
            state = self.sessions.get(session_id)
            if state:
                state.session.status = status
                state.session.time.updated = self._now_ms()
                await self._broadcast_session_status(session_id, status)

    async def send_message(self, session_id: str, text: str, model: str | None = None) -> bool:
        async with self._lock:
            state = self.sessions.get(session_id)
            if not state:
                logger.warning("[Session] send_message: session %s not found", session_id[:8])
                return False

        cwd = state.session.directory
        logger.info("[Session] send_message: session %s, prompt=%s...", session_id[:8], text[:60])

        now = self._now_ms()
        message_id = str(uuid.uuid4())
        part_id = str(uuid.uuid4())

        user_message = Message(
            id=message_id,
            session_id=session_id,
            role=MessageRole.USER,
            time=TimeInfo(created=now, updated=now),
        )

        user_part = Part(
            id=part_id,
            message_id=message_id,
            session_id=session_id,
            type=PartType.TEXT,
            text=text,
        )

        state.messages.append(MessageWithParts(info=user_message, parts=[user_part]))

        await self._broadcast_message_updated(session_id, MessageWithParts(info=user_message, parts=[user_part]))

        await self.set_session_status(session_id, SessionStatus(type=SessionStatusType.BUSY, message="Processing..."))
        logger.info("[Session] Status -> BUSY, spawning agent task")

        assistant_message_id = str(uuid.uuid4())
        assistant_message = Message(
            id=assistant_message_id,
            session_id=session_id,
            role=MessageRole.ASSISTANT,
            model=model,
            time=TimeInfo(created=now, updated=now),
        )

        assistant_part = Part(
            id=str(uuid.uuid4()),
            message_id=assistant_message_id,
            session_id=session_id,
            type=PartType.TEXT,
            text="",
        )

        state.messages.append(MessageWithParts(info=assistant_message, parts=[assistant_part]))
        await self._broadcast_message_updated(session_id, MessageWithParts(info=assistant_message, parts=[assistant_part]))

        # Spawn background task to run Claude Agent SDK
        from .agent_service import run_query

        asyncio.create_task(
            run_query(
                prompt=text,
                cwd=cwd,
                session_manager=self,
                session_id=session_id,
                assistant_message_id=assistant_message_id,
                model=model,
            )
        )

        return True

    async def append_streaming_text(self, session_id: str, message_id: str, delta: str) -> None:
        async with self._lock:
            state = self.sessions.get(session_id)
            if not state:
                return
            
            for msg in state.messages:
                if msg.info.id == message_id:
                    for part in msg.parts:
                        if part.type == PartType.TEXT:
                            part.text = (part.text or "") + delta
                    
                    await self._broadcast_message_part_updated(
                        session_id, message_id, str(msg.parts[0].id), delta
                    )
                    break

    async def complete_message(self, session_id: str, message_id: str) -> None:
        async with self._lock:
            state = self.sessions.get(session_id)
            if not state:
                return
            
            for msg in state.messages:
                if msg.info.id == message_id:
                    msg.info.time.completed = self._now_ms()
                    break
        
        await self.set_session_status(session_id, SessionStatus(type=SessionStatusType.IDLE))

    async def get_messages(self, session_id: str) -> list[MessageWithParts]:
        async with self._lock:
            state = self.sessions.get(session_id)
            return state.messages.copy() if state else []

    async def add_permission_request(
        self, session_id: str, tool_name: str, tool_input: dict[str, Any], description: str | None = None
    ) -> PendingPermission:
        perm_id = str(uuid.uuid4())
        permission = PendingPermission(
            id=perm_id,
            session_id=session_id,
            tool_name=tool_name,
            tool_input=tool_input,
            description=description,
        )
        
        async with self._lock:
            state = self.sessions.get(session_id)
            if state:
                state.pending_permissions[perm_id] = permission
        
        await self._broadcast_permission_asked(permission)
        
        return permission

    async def resolve_permission(self, permission_id: str, response: PermissionResponse) -> bool:
        async with self._lock:
            for state in self.sessions.values():
                if permission_id in state.pending_permissions:
                    permission = state.pending_permissions.pop(permission_id)
                    if not permission.future.done():
                        permission.future.set_result(response)
                    return True
        return False

    async def wait_for_permission(self, permission: PendingPermission, timeout: float = 300.0) -> PermissionResponse:
        try:
            result = await asyncio.wait_for(permission.future, timeout=timeout)
            return result
        except asyncio.TimeoutError:
            return PermissionResponse(decision=PermissionDecision.DENY, reason="Timeout")

    async def get_todos(self, session_id: str) -> list[TodoItem]:
        async with self._lock:
            state = self.sessions.get(session_id)
            return state.todos.copy() if state else []

    async def update_todos(self, session_id: str, todos: list[TodoItem]) -> None:
        async with self._lock:
            state = self.sessions.get(session_id)
            if state:
                state.todos = todos
                await self._broadcast_todo_updated(session_id, todos)

    async def get_diffs(self, session_id: str) -> list[FileDiff]:
        async with self._lock:
            state = self.sessions.get(session_id)
            return state.diffs.copy() if state else []

    async def add_diff(self, session_id: str, diff: FileDiff) -> None:
        async with self._lock:
            state = self.sessions.get(session_id)
            if state:
                existing = [d for d in state.diffs if d.file != diff.file]
                existing.append(diff)
                state.diffs = existing

    async def _broadcast_session_updated(self, session: Session) -> None:
        if self.event_broadcaster:
            await self.event_broadcaster.broadcast({
                "type": "session.updated",
                "payload": {"info": session.model_dump()},
            })

    async def _broadcast_session_status(self, session_id: str, status: SessionStatus) -> None:
        if self.event_broadcaster:
            await self.event_broadcaster.broadcast({
                "type": "session.status",
                "sessionID": session_id,
                "payload": {"status": status.model_dump()},
            })

    async def _broadcast_message_updated(self, session_id: str, message: MessageWithParts) -> None:
        if self.event_broadcaster:
            await self.event_broadcaster.broadcast({
                "type": "message.updated",
                "sessionID": session_id,
                "payload": {"info": message.info.model_dump(), "parts": [p.model_dump() for p in message.parts]},
            })

    async def _broadcast_message_part_updated(
        self, session_id: str, message_id: str, part_id: str, delta: str
    ) -> None:
        if self.event_broadcaster:
            await self.event_broadcaster.broadcast({
                "type": "message.part.updated",
                "sessionID": session_id,
                "payload": {
                    "messageID": message_id,
                    "part": {"id": part_id, "messageID": message_id, "sessionID": session_id, "type": "text"},
                    "delta": delta,
                },
            })

    async def _broadcast_permission_asked(self, permission: PendingPermission) -> None:
        if self.event_broadcaster:
            await self.event_broadcaster.broadcast({
                "type": "permission.asked",
                "sessionID": permission.session_id,
                "payload": {
                    "permissionID": permission.id,
                    "tool": permission.tool_name,
                    "description": permission.description or permission.tool_name,
                },
            })

    async def _broadcast_todo_updated(self, session_id: str, todos: list[TodoItem]) -> None:
        if self.event_broadcaster:
            await self.event_broadcaster.broadcast({
                "type": "todo.updated",
                "sessionID": session_id,
                "payload": {"todos": [t.model_dump() for t in todos]},
            })


class FileService:
    def __init__(self):
        self._workspace_path = Path(settings.workspace_root).resolve()

    def _resolve_path(self, path: str) -> Path:
        target = (self._workspace_path / path).resolve() if path else self._workspace_path
        try:
            target.relative_to(self._workspace_path)
        except ValueError:
            raise ValueError("Path outside workspace")
        return target

    async def list_files(self, path: str = "") -> list[FileNode]:
        target = self._resolve_path(path)
        
        if not target.exists():
            return []
        
        if target.is_file():
            return [FileNode(
                name=target.name,
                path=str(target.relative_to(self._workspace_path)),
                type=FileNodeType.FILE,
            )]
        
        result = []
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
            if item.name.startswith("."):
                continue
            
            rel_path = str(item.relative_to(self._workspace_path))
            result.append(FileNode(
                name=item.name,
                path=rel_path,
                type=FileNodeType.DIRECTORY if item.is_dir() else FileNodeType.FILE,
            ))
        
        return result

    async def get_file_content(self, path: str) -> FileContent:
        target = self._resolve_path(path)
        
        if not target.exists():
            return FileContent(type="error", content=f"File not found: {path}")
        
        if target.is_dir():
            return FileContent(type="error", content=f"Is a directory: {path}")
        
        try:
            content = target.read_text(encoding="utf-8")
            return FileContent(type="text", content=content)
        except UnicodeDecodeError:
            return FileContent(type="binary", content=None)
        except Exception as e:
            return FileContent(type="error", content=str(e))


class EventBroadcaster:
    def __init__(self):
        self._subscribers: list[asyncio.Queue] = []

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        if queue in self._subscribers:
            self._subscribers.remove(queue)

    async def broadcast(self, event: dict[str, Any]) -> None:
        for queue in self._subscribers:
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass

    async def event_stream(self) -> AsyncIterator[str]:
        queue = self.subscribe()
        try:
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event)}\n\n"
        finally:
            self.unsubscribe(queue)
