"""FastAPI application entrypoint for Nexus Chatbot."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.dependencies import close_chat_service, get_chat_service
from app.api.routes import auth, chat, conversations, health, test_runs
from app.core.config import settings
from app.core.logging import configure_logging


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Initialize logging/services on startup and clean up on shutdown."""
    configure_logging()
    service = get_chat_service()
    if service.mongo.ping():
        ro_ok, ro_msg = service.mongo.is_read_only()
        if not ro_ok:
            if settings.app_env.lower() == "production":
                raise RuntimeError(f"Refusing to start in production: {ro_msg}")
            logger.warning("Read-only check warning: %s", ro_msg)
    try:
        yield
    finally:
        close_chat_service()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    lifespan=lifespan,
)

_DEV_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|"
    r"172\.(1[6-9]|2\d|3[0-1])\.\d+\.\d+|192\.168\.\d+\.\d+)(:\d+)?$"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_origin_regex=None if settings.app_env.lower() == "production" else _DEV_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(health.router)
app.include_router(chat.router)
app.include_router(conversations.router)
app.include_router(test_runs.router)
