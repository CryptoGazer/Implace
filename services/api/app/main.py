"""FastAPI entry point: `uv run uvicorn app.main:app --reload`."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import auth, health
from app.routes import admin, ask, assess, booklet, explainer, sources
from app.settings import get_settings
from app.timing import TimingMiddleware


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
    for module in (health, assess, booklet, ask, sources, explainer, admin):
        app.include_router(module.router, prefix="/api")
    return app


app = create_app()
