from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

settings = get_settings()


# --------------------------------------------------------------------------- #
# Lifespan — startup / shutdown hooks
# --------------------------------------------------------------------------- #
@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Run startup tasks before yielding, then shutdown tasks after."""
    # Future: initialise DB connection pool, vector store, etc.
    print(f"[startup] {settings.APP_NAME} v{settings.APP_VERSION} — provider={settings.LLM_PROVIDER}")
    yield
    # Future: close DB sessions, flush buffers, etc.
    print("[shutdown] Cleaning up resources.")


# --------------------------------------------------------------------------- #
# App factory
# --------------------------------------------------------------------------- #
def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    from app.api.routes import chat, documents
    app.include_router(documents.router, prefix="/api/v1/documents", tags=["documents"])
    app.include_router(chat.router,      prefix="/api/v1/chat",      tags=["chat"])

    # Uncomment as they are implemented:
    # from app.api.routes import reports, audit
    # app.include_router(reports.router, prefix="/api/v1/reports", tags=["reports"])
    # app.include_router(audit.router,   prefix="/api/v1/audit",   tags=["audit"])

    return app


app = create_app()


# --------------------------------------------------------------------------- #
# Health endpoint
# --------------------------------------------------------------------------- #
@app.get("/health", tags=["meta"])
async def health() -> dict:
    """Liveness probe — returns app name, version, and active LLM provider."""
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "llm_provider": settings.LLM_PROVIDER,
    }
