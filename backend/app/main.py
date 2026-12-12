"""App factory (T037): routers, CORS, error envelope, and the provider container."""

from __future__ import annotations

import logging
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import (
    ApiError,
    api_error_handler,
    unhandled_error_handler,
    validation_error_handler,
)
from app.config import Settings, get_settings


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Start the indexing loop in this process when APP_RUN_WORKER=1 (tests never run lifespan)."""
    settings: Settings = app.state.settings
    providers: Providers = app.state.providers
    if settings.run_worker:
        if providers.embedding is None:
            logging.getLogger("repomind").warning(
                "APP_RUN_WORKER is set but providers are not configured; worker not started"
            )
        else:
            from app.jobs.worker import run_in_background

            run_in_background(providers)
            logging.getLogger("repomind").info("indexing worker started in this process")
    yield


@dataclass
class Providers:
    """Injected collaborators. Tests pass fakes; production passes the real clients."""

    embedding: Any = None
    generation: Any = None
    visibility: Any = None
    cloner: Any = None
    extras: dict[str, Any] = field(default_factory=dict)


def cors_preview_regex(project: str) -> str | None:
    """Anchored pattern https://<project>-[a-z0-9-]+.vercel.app (plan, CORS row)."""
    if not project:
        return None
    return rf"^https://{re.escape(project)}-[a-z0-9-]+\.vercel\.app$"


def create_app(settings: Settings | None = None, providers: Providers | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title="RepoMind", version="0.1.0", lifespan=_lifespan)
    app.state.settings = settings
    app.state.providers = providers or Providers()

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_origin_regex=cors_preview_regex(settings.frontend_preview_project),
        allow_credentials=False,
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.add_exception_handler(ApiError, api_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    from app.api.routes import ask as ask_routes
    from app.api.routes import auth as auth_routes
    from app.api.routes import impact as impact_routes
    from app.api.routes import ingest as ingest_routes
    from app.api.routes import jobs as jobs_routes
    from app.api.routes import repos as repos_routes
    from app.api.routes import tokens as tokens_routes

    app.include_router(auth_routes.router)
    app.include_router(ingest_routes.router)
    app.include_router(jobs_routes.router)
    app.include_router(ask_routes.router)
    app.include_router(repos_routes.router)
    app.include_router(impact_routes.router)
    app.include_router(tokens_routes.router)

    @app.get("/health")
    def health() -> dict:
        """Liveness for the host. Reveals nothing about data or configuration."""
        return {"status": "ok"}

    return app


def _uvicorn_providers() -> Providers:
    """Real clients when their keys are configured (T086). Without keys, ingest and ask refuse."""
    import logging

    from app.providers import build_production_providers

    try:
        return build_production_providers()
    except RuntimeError as exc:
        logging.getLogger("repomind").warning("providers not configured: %s", exc)
        return Providers()


# uvicorn entry point: uvicorn app.main:app. Production refuses to start without thresholds (T022).
app = create_app(providers=_uvicorn_providers())
