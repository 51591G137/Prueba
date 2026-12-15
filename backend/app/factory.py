"""FastAPI application factory with lifespan migrations, CORS, logging, and health probes."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import sqlalchemy as sa
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

import app.models  # noqa: F401
from app.billing.router import router as billing_router
from app.core.config import Settings, get_cached_settings
from app.core.database import create_db_engine, create_session_factory, run_migrations
from app.core.errors import ServiceUnavailableError, register_error_handlers
from app.core.logging import configure_logging
from app.customers.router import router as customers_router
from app.menu.router import router as menu_router
from app.orders.router import router as orders_router
from app.payments.router import router as payments_router
from app.reservations.router import router as reservations_router
from app.restaurants.router import router as restaurants_router
from app.tables.router import router as tables_router
from app.users.router import router as users_router

request_logger = logging.getLogger("app.http")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    resolved = settings or get_cached_settings()
    engine = create_db_engine(resolved.database_url)
    session_factory = create_session_factory(engine)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        configure_logging(resolved.log_level)
        if resolved.auto_migrate:
            run_migrations(engine)
        try:
            yield
        finally:
            engine.dispose()

    application = FastAPI(
        title=resolved.app_name,
        version=resolved.app_version,
        lifespan=lifespan,
    )
    application.state.settings = resolved
    application.state.engine = engine
    application.state.session_factory = session_factory

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.middleware("http")
    async def log_requests(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        request_logger.info(
            "%s %s -> %s",
            request.method,
            request.url.path,
            response.status_code,
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
            },
        )
        return response

    register_error_handlers(application)

    @application.get("/", tags=["system"])
    def root() -> dict[str, str]:
        """Service metadata."""
        return {
            "service": resolved.app_name,
            "version": resolved.app_version,
            "docs": "/docs",
            "health": "/health",
        }

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        """Liveness probe."""
        return {"status": "ok"}

    @application.get("/ready", tags=["system"])
    def ready(request: Request) -> dict[str, str]:
        """Readiness probe verifying database connectivity."""
        try:
            with request.app.state.engine.connect() as conn:
                conn.execute(sa.text("SELECT 1"))
        except Exception as exc:
            raise ServiceUnavailableError("Base de datos no disponible.") from exc
        return {"status": "ready", "database": "ok"}

    for router in (
        users_router,
        restaurants_router,
        tables_router,
        menu_router,
        payments_router,
        orders_router,
        billing_router,
        customers_router,
        reservations_router,
    ):
        application.include_router(router)

    return application
