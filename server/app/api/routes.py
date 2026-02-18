import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse

from ..models.schemas import (
    FileContent,
    FileNode,
    HealthResponse,
    MessageSend,
    MessageWithParts,
    PermissionResponse,
    Session,
    SessionCreate,
    SessionStatus,
    SessionUpdate,
    TodoItem,
)
from ..services import EventBroadcaster, FileService, SessionManager

router = APIRouter()
logger = logging.getLogger(__name__)

session_manager: SessionManager | None = None
file_service: FileService | None = None
event_broadcaster: EventBroadcaster | None = None


def init_services(broadcaster: EventBroadcaster, manager: SessionManager, files: FileService) -> None:
    global event_broadcaster, session_manager, file_service
    event_broadcaster = broadcaster
    session_manager = manager
    file_service = files


@router.get("/global/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse(healthy=True, version="0.1.0")


@router.get("/session", response_model=list[Session])
async def list_sessions() -> list[Session]:
    assert session_manager is not None
    return await session_manager.list_sessions()


@router.get("/session/status")
async def get_all_session_status() -> dict[str, SessionStatus]:
    """Must be defined before /session/{session_id} to avoid 'status' being matched as session_id."""
    assert session_manager is not None
    sessions = await session_manager.list_sessions()
    result = {}
    for session in sessions:
        status = await session_manager.get_session_status(session.id)
        if status:
            result[session.id] = status
    return result


@router.get("/config/providers")
async def get_config_providers() -> dict:
    """OpenCode-compatible: providers list and default. Returns empty for MVP."""
    return {"providers": [], "default": None}


@router.get("/file/status")
async def get_file_status() -> list[dict]:
    """OpenCode-compatible: git file status. Returns empty for MVP."""
    return []


@router.post("/session", response_model=Session)
async def create_session(body: SessionCreate) -> Session:
    assert session_manager is not None
    return await session_manager.create_session(title=body.title, directory=body.directory)


@router.get("/session/{session_id}", response_model=Session)
async def get_session(session_id: str) -> Session:
    assert session_manager is not None
    session = await session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.patch("/session/{session_id}", response_model=Session)
async def update_session(session_id: str, body: SessionUpdate) -> Session:
    assert session_manager is not None
    session = await session_manager.update_session(session_id, body.title)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.delete("/session/{session_id}")
async def delete_session(session_id: str) -> dict[str, str]:
    assert session_manager is not None
    success = await session_manager.delete_session(session_id)
    if not success:
        raise HTTPException(status_code=404, detail="Session not found")
    return {"status": "deleted"}


@router.get("/session/{session_id}/message")
async def get_messages(session_id: str):
    """Return messages in camelCase for iOS client compatibility."""
    assert session_manager is not None
    session = await session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    messages = await session_manager.get_messages(session_id)
    from fastapi.responses import JSONResponse
    from ..models.schemas import MessageWithPartsResponse

    response_data = [
        MessageWithPartsResponse.from_message_with_parts(m).model_dump(mode="json", by_alias=True)
        for m in messages
    ]
    logger.debug("[API] get_messages: session=%s count=%d", session_id[:8], len(response_data))
    return JSONResponse(content=response_data)


@router.post("/session/{session_id}/prompt_async", status_code=204)
async def send_message(session_id: str, body: MessageSend) -> None:
    assert session_manager is not None
    logger.info("[API] prompt_async: session=%s", session_id[:8])
    session = await session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    try:
        text = body.get_text()
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    success = await session_manager.send_message(session_id, text, body.get_model_str())
    if not success:
        raise HTTPException(status_code=500, detail="Failed to send message")
    logger.info("[API] prompt_async: accepted, agent task spawned")


@router.post("/session/{session_id}/abort", status_code=200)
async def abort_session(session_id: str) -> dict[str, str]:
    assert session_manager is not None
    await session_manager.set_session_status(
        session_id, SessionStatus(type="idle", message="Aborted by user")
    )
    return {"status": "aborted"}


@router.post("/session/{session_id}/summarize", status_code=200)
async def summarize_session(session_id: str) -> dict[str, str]:
    return {"status": "summarized"}


@router.get("/session/{session_id}/diff")
async def get_session_diff(session_id: str):
    assert session_manager is not None
    session = await session_manager.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return await session_manager.get_diffs(session_id)


@router.get("/session/{session_id}/todo", response_model=list[TodoItem])
async def get_session_todos(session_id: str) -> list[TodoItem]:
    assert session_manager is not None
    return await session_manager.get_todos(session_id)


@router.post("/permissions/{permission_id}", status_code=200)
async def respond_permission(permission_id: str, body: PermissionResponse) -> dict[str, str]:
    assert session_manager is not None
    success = await session_manager.resolve_permission(permission_id, body)
    if not success:
        raise HTTPException(status_code=404, detail="Permission not found")
    return {"status": "resolved"}


@router.get("/file", response_model=list[FileNode])
async def list_files(path: str = Query(default="")) -> list[FileNode]:
    assert file_service is not None
    return await file_service.list_files(path)


@router.get("/file/content", response_model=FileContent)
async def get_file_content(path: str = Query(...)) -> FileContent:
    assert file_service is not None
    return await file_service.get_file_content(path)


@router.get("/global/event")
async def sse_events() -> StreamingResponse:
    assert event_broadcaster is not None
    return StreamingResponse(
        event_broadcaster.event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )
