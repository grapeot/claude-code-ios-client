import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

# Ensure app loggers show in uvicorn output
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(name)s: %(message)s",
)
from fastapi.middleware.cors import CORSMiddleware

from .api import init_services, router
from .core.config import settings
from .services import EventBroadcaster, FileService, SessionManager

event_broadcaster = EventBroadcaster()
session_manager = SessionManager(event_broadcaster=event_broadcaster)
file_service = FileService()


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_services(event_broadcaster, session_manager, file_service)
    yield


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
async def root() -> dict[str, str]:
    return {"name": settings.app_name, "status": "running"}
