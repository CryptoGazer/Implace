# Implace API (FastAPI) for the demo server. Build context: the repository root.
# Runtime needs no data/ and no dev tools: PDFs are ingested from a laptop (`make ingest`).
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1

WORKDIR /app/services/api
COPY services/api/pyproject.toml services/api/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY services/api/ ./

RUN useradd --system --uid 10001 implace && chown -R implace /app
USER implace
EXPOSE 8000
# --proxy-headers: the client address comes from Caddy, so the sign-in throttle sees real users.
CMD ["/app/services/api/.venv/bin/uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", \
     "--proxy-headers", "--forwarded-allow-ips", "*"]
