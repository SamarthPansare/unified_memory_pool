from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from ump.api.middleware import RequestLoggingMiddleware
from ump.api.routes.health import router as health_router
from ump.api.routes.memory import router as memory_router
from ump.api.routes.projects import router as projects_router
from ump.core.memory_store import MemoryStore
from ump.core.structured_store import StructuredStore

logging.basicConfig(level=logging.INFO)


def create_app() -> FastAPI:
    """Construct and configure the FastAPI application.

    Stores are initialised once during lifespan startup and attached to
    ``app.state`` so that route handlers can reach them via
    ``request.app.state``.

    Returns:
        FastAPI: The configured application instance.
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
        data_dir = os.environ.get("UMP_DATA_DIR", "./data")
        os.makedirs(data_dir, exist_ok=True)

        app.state.data_dir = data_dir
        app.state.memory_store = MemoryStore(persist_dir=os.path.join(data_dir, "chroma"))
        app.state.structured_store = StructuredStore(
            db_path=os.path.join(data_dir, "structured.db")
        )
        yield

    app = FastAPI(title="Unified Memory Pool API", lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"https?://localhost(:\d+)?",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestLoggingMiddleware)

    app.include_router(memory_router, prefix="/api")
    app.include_router(projects_router, prefix="/api")
    app.include_router(health_router, prefix="/api")

    return app
