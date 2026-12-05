"""FastAPI entry point: `uv run uvicorn app.main:app --reload`."""

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import auth, health
from app.routes import admin, ask, assess, booklet, explainer, sources, voice
from app.settings import get_settings
from app.timing import TimingMiddleware
from llm.client import LLMUnavailable


async def model_unavailable(request: Request, exc: Exception) -> JSONResponse:
    """Both language models failed: say so, never guess (the screen shows it and offers a retry)."""
    return JSONResponse(status_code=503, content={"detail": "Language model unavailable"})


def create_app() -> FastAPI:
    app = FastAPI(title="Trusted Vaccine Navigator API", version="0.1.0")
    # Sign-in first, so that CORS wraps it (off unless AUTH_USERS is set: app/auth.py).
    auth.install(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origins,
        allow_credentials=True,  # the session cookie, when the web app is on another origin
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Server-Timing"],
    )
    # Added last so it wraps everything, including CORS and error responses.
    app.add_middleware(TimingMiddleware)
    for module in (health, assess, booklet, ask, sources, explainer, admin, voice):
        app.include_router(module.router, prefix="/api")
    app.add_exception_handler(LLMUnavailable, model_unavailable)
    return app


app = create_app()
