"""FastAPI application factory with lifespan migrations, security headers, CORS, and probes."""

import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable, MutableMapping
from contextlib import asynccontextmanager
from typing import Any

import sqlalchemy as sa
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

import app.models  # noqa: F401
from app.access.router import router as access_router
from app.billing.router import router as billing_router
from app.core.config import Settings, get_cached_settings
from app.core.database import create_db_engine, create_session_factory, run_migrations
from app.core.errors import PayloadTooLargeError, ServiceUnavailableError, register_error_handlers
from app.core.logging import configure_logging
from app.core.ratelimit import RateLimiter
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
        docs_url="/docs" if resolved.docs_enabled else None,
        redoc_url="/redoc" if resolved.docs_enabled else None,
        openapi_url="/openapi.json" if resolved.docs_enabled else None,
    )
    application.state.settings = resolved
    application.state.engine = engine
    application.state.session_factory = session_factory
    application.state.rate_limiter = RateLimiter()

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Manage-Token", "X-Requested-With"],
    )

    @application.middleware("http")
    async def security_and_logging_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        start = time.perf_counter()
        max_bytes = resolved.max_request_body_bytes
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                if int(content_length) > max_bytes:
                    return JSONResponse(
                        status_code=413,
                        content={"error": "El cuerpo de la petición supera el tamaño máximo permitido."},
                    )
            except ValueError:
                return JSONResponse(status_code=400, content={"error": "Cabecera Content-Length no válida."})

        received_bytes = 0
        original_receive = request._receive

        async def limited_receive() -> MutableMapping[str, Any]:
            nonlocal received_bytes
            message = await original_receive()
            body = message.get("body")
            if isinstance(body, bytes):
                received_bytes += len(body)
                if received_bytes > max_bytes:
                    raise PayloadTooLargeError()
            return message

        request._receive = limited_receive
        try:
            response = await call_next(request)
        except PayloadTooLargeError as exc:
            response = JSONResponse(status_code=exc.status_code, content={"error": exc.message})

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        if request.url.path.startswith("/api/auth/"):
            response.headers["Cache-Control"] = "no-store"
        if resolved.is_production:
            response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")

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
            "docs": "/docs" if resolved.docs_enabled else "",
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
        access_router,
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
