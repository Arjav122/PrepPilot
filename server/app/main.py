"""Application factory for the PrepPilot API."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(
        title="PrepPilot API",
        description="Your AI co-pilot for interview prep.",
    )

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        """Liveness: the process is up. Does not touch any other service."""
        return {"status": "ok"}

    return app


app = create_app()
