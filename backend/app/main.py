"""Minimal FastAPI entrypoint for Phase 2 boundary verification."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    """Create the FastAPI application instance."""
    application = FastAPI(title="unavidamejor-api", version="0.1.0")

    @application.get("/health")
    def health() -> dict[str, str]:
        """Liveness probe."""
        return {"status": "ok"}

    return application


app = create_app()
