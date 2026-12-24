"""FastAPI application factory and process entrypoint.

``create_app`` wires configuration, structured logging, CORS, the database,
readiness registry, error handlers, and routers together. The lifespan handler
owns startup and shutdown so the same construction path is used by the ASGI
server and the test suite.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import TypedDict

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from sahana_api.auth.delivery import build_code_sender, make_sign_in_check
from sahana_api.auth.tokens import TokenSigner
from sahana_api.cag.cache import CagCache
from sahana_api.config import Settings, get_settings
from sahana_api.db.engine import Database
from sahana_api.db.health import make_postgres_check
from sahana_api.embeddings.base import EmbeddingError
from sahana_api.embeddings.factory import build_kb_embedder, build_local_embedder
from sahana_api.errors import register_exception_handlers
from sahana_api.graph.pipeline import build_graph
from sahana_api.kb.retriever import KnowledgeRetriever
from sahana_api.llm.health import make_llm_check
from sahana_api.llm.registry import ModelRegistry, build_model_registry
from sahana_api.logging import configure_logging, get_logger
from sahana_api.metrics import router as metrics_router
from sahana_api.middleware import BodySizeLimitMiddleware, CorrelationIdMiddleware
from sahana_api.ratelimit import RateLimiter
from sahana_api.readiness import ReadinessRegistry, not_configured
from sahana_api.routers import (
    auth_router,
    chat_router,
    health_router,
    patients_router,
    sessions_router,
)
from sahana_api.tools.tavily import build_tavily_client, make_tavily_check
from sahana_api.tools.wiring import build_real_deps
from sahana_api.vector.client import VectorStore
from sahana_api.vector.health import make_qdrant_check
from sahana_api.version import __version__


class RootResponse(TypedDict):
    """Courtesy landing payload returned from ``GET /``."""

    name: str
    version: str


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Configure logging, open the database, and register readiness checks."""
    settings: Settings = app.state.settings
    configure_logging(settings)
    logger = get_logger("sahana_api.lifespan")

    registry: ReadinessRegistry = app.state.readiness
    registry.register(make_sign_in_check(settings))
    database: Database | None = None
    if settings.database_url is not None:
        database = Database.from_settings(settings)
        registry.register(make_postgres_check(database))
        logger.info("database.configured")
    else:
        registry.register(not_configured("postgres", "database_url"))
        logger.warning("database.not_configured")
    app.state.db = database

    vector: VectorStore | None = None
    if settings.qdrant_url is not None:
        vector = VectorStore.from_settings(settings)
        registry.register(make_qdrant_check(vector.client))
        logger.info("vector_store.configured")
    else:
        registry.register(not_configured("qdrant", "qdrant_url"))
        logger.warning("vector_store.not_configured")
    app.state.vector = vector

    # The LLM registry is always built (fake or live) and its readiness check is
    # always registered; missing live config makes readiness not-ready.
    models: ModelRegistry = build_model_registry(settings)
    registry.register(make_llm_check(settings))
    app.state.llm = models
    logger.info(
        "llm.configured", mode=settings.resolved_llm_mode, roles=sorted(models.configured_roles())
    )

    registry.register(make_tavily_check(settings))
    tavily = build_tavily_client(settings)
    logger.info("tavily.configured", mode=settings.resolved_tavily_mode)

    # Compile the decision graph once and reuse it. The CAG cache is attached when
    # a vector store is configured; otherwise the graph runs without a cache.
    cag_cache: CagCache | None = None
    retriever: KnowledgeRetriever | None = None
    warm_up: asyncio.Task[None] | None = None
    if vector is not None:
        cag_cache = CagCache(
            vector.client,
            settings.qdrant_cag_collection,
            build_local_embedder(settings),
            similarity_threshold=settings.cag_similarity_threshold,
            ttl_seconds=settings.cag_ttl_seconds,
            cacheable_routes=settings.cag_cacheable_routes,
        )
        warm_up = asyncio.create_task(cag_cache.warm_up())
        try:
            retriever = KnowledgeRetriever(
                vector.client,
                settings.qdrant_kb_collection,
                build_kb_embedder(settings),
            )
        except EmbeddingError:
            logger.warning("kb_retriever.not_configured")
    session_provider = None if database is None else database.sessionmaker
    app.state.cag = cag_cache
    app.state.graph = build_graph(
        build_real_deps(
            settings,
            models,
            cag_cache,
            session_provider=session_provider,
            retriever=retriever,
            tavily=tavily,
        )
    )
    logger.info("graph.compiled", cag_enabled=cag_cache is not None)

    logger.info(
        "application.startup",
        app_name=settings.app_name,
        app_env=settings.app_env,
        version=__version__,
    )
    try:
        yield
    finally:
        if warm_up is not None:
            warm_up.cancel()
        if database is not None:
            await database.dispose()
        if vector is not None:
            await vector.close()
        await models.aclose()
        logger.info("application.shutdown", version=__version__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and return a configured :class:`FastAPI` application.

    A ``settings`` instance may be supplied to override the cached singleton,
    which keeps tests hermetic.
    """
    resolved = settings or get_settings()

    app = FastAPI(
        title=resolved.app_name,
        version=__version__,
        summary="Hospital patient assistant API.",
        lifespan=lifespan,
    )
    app.state.settings = resolved
    app.state.readiness = ReadinessRegistry()
    app.state.db = None
    app.state.vector = None
    app.state.llm = None
    app.state.cag = None
    app.state.graph = None
    app.state.rate_limiter = RateLimiter(resolved)
    app.state.tokens = TokenSigner.from_settings(resolved)
    app.state.code_sender = build_code_sender(resolved)

    # Middleware is applied outermost-first in reverse add order, giving the flow:
    # correlation id -> CORS -> body-size limit -> app. The correlation id wraps
    # everything so even a rejected request carries an X-Request-ID header.
    app.add_middleware(BodySizeLimitMiddleware, max_bytes=resolved.max_request_bytes)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(CorrelationIdMiddleware)

    register_exception_handlers(app)

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(patients_router)
    app.include_router(sessions_router)
    app.include_router(chat_router)
    app.include_router(metrics_router)

    @app.get("/", summary="Service landing", tags=["meta"])
    async def root() -> RootResponse:
        """Return the service name and version."""
        return {"name": resolved.app_name, "version": __version__}

    return app


app = create_app()
