"""Typed application exceptions and centralized FastAPI error handlers."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)


class ErrorResponse(BaseModel):
    """Standard JSON error payload returned by all endpoints."""

    error: str
    details: list[dict[str, object]] | None = None


class AppError(Exception):
    """Base domain/API error mapped to JSON {"error": "<message>"}."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class ValidationAppError(AppError):
    """Raised when domain input validation fails (HTTP 400)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=400)


class AuthenticationError(AppError):
    """Raised when authentication is missing or invalid (HTTP 401)."""

    def __init__(self, message: str = "No autenticado. Inicia sesión.") -> None:
        super().__init__(message, status_code=401)


class PermissionDeniedError(AppError):
    """Raised when the authenticated user lacks membership or privilege (HTTP 403)."""

    def __init__(self, message: str = "No tienes permiso para realizar esta acción.") -> None:
        super().__init__(message, status_code=403)


class NotFoundError(AppError):
    """Raised when a requested active resource does not exist (HTTP 404)."""

    def __init__(self, message: str = "No encontrado.") -> None:
        super().__init__(message, status_code=404)


class ConflictError(AppError):
    """Raised when an operation conflicts with current resource state (HTTP 409)."""

    def __init__(self, message: str) -> None:
        super().__init__(message, status_code=409)


class PayloadTooLargeError(AppError):
    """Raised when the request payload exceeds max_request_body_bytes (HTTP 413)."""

    def __init__(
        self,
        message: str = "El cuerpo de la petición supera el tamaño máximo permitido.",
    ) -> None:
        super().__init__(message, status_code=413)


class TooManyRequestsError(AppError):
    """Raised when a client exceeds a route rate limit (HTTP 429)."""

    def __init__(
        self,
        message: str = "Demasiadas peticiones. Inténtalo de nuevo más tarde.",
        retry_after: int = 60,
    ) -> None:
        super().__init__(message, status_code=429)
        self.retry_after = retry_after


class ServiceUnavailableError(AppError):
    """Raised when a required dependency such as the database is unavailable (HTTP 503)."""

    def __init__(self, message: str = "Servicio no disponible.") -> None:
        super().__init__(message, status_code=503)


def _sanitize_validation_errors(errors: object) -> list[dict[str, object]]:
    """Convert Pydantic error dictionaries into JSON-serializable dicts."""
    if not isinstance(errors, list | tuple):
        return []
    cleaned: list[dict[str, object]] = []
    for err in errors:
        if not isinstance(err, dict):
            continue
        item: dict[str, object] = {
            "loc": list(err.get("loc", ())),
            "msg": str(err.get("msg", "Dato no válido.")),
            "type": str(err.get("type", "value_error")),
        }
        cleaned.append(item)
    return cleaned


def register_error_handlers(app: FastAPI) -> None:
    """Attach centralized JSON exception handlers to the FastAPI app."""

    @app.exception_handler(TooManyRequestsError)
    async def handle_rate_limit_error(_request: Request, exc: TooManyRequestsError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.message},
            headers={"Retry-After": str(exc.retry_after)},
        )

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=exc.status_code, content={"error": exc.message})

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        details = _sanitize_validation_errors(exc.errors())
        first_msg = str(details[0]["msg"]) if details else "Datos de entrada no válidos."
        if first_msg.startswith("Value error, "):
            first_msg = first_msg[len("Value error, ") :]
        return JSONResponse(status_code=400, content={"error": first_msg, "details": details})

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
        message = "No encontrado." if exc.status_code == 404 else str(exc.detail)
        return JSONResponse(status_code=exc.status_code, content={"error": message})

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", exc)
        return JSONResponse(status_code=500, content={"error": "Error interno del servidor."})
