"""One entry point for every Nebius chat call: task role -> primary model, timeout, fallback model.

Roles, models and timeouts come from the repo-root .env (chosen by eval, see docs/models.md):
    booklet  NEBIUS_VLM_MODEL       -> NEBIUS_VLM_FALLBACK_MODEL       VLM_TIMEOUT_S
    parse    NEBIUS_LLM_FAST_MODEL  -> NEBIUS_LLM_FAST_FALLBACK_MODEL  PARSE_TIMEOUT_S
    rag      NEBIUS_LLM_MODEL       -> NEBIUS_LLM_FALLBACK_MODEL       RAG_TIMEOUT_S
    rag_review  NEBIUS_LLM_FALLBACK_MODEL alone                        RAG_TIMEOUT_S
    booklet_text NEBIUS_LLM_MODEL   -> NEBIUS_LLM_FALLBACK_MODEL       BOOKLET_TEXT_TIMEOUT_S
    (a second reading when the RAG model found nothing: llm/rag.py)

Every call: thinking off, temperature 0, strict JSON schema (json_object if a model rejects it).
The same model is never retried: a stalled or overloaded model (HTTP 529, timeout, broken JSON)
is replaced by the fallback at once, so the worst case stays inside the 30 s budget (PLAN 7.1).
Standard library HTTP only, so the API needs no extra dependency.
"""

from __future__ import annotations

import http.client
import json
import logging
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
NO_THINKING = {"chat_template_kwargs": {"thinking": False, "enable_thinking": False}}

Role = Literal["booklet", "booklet_text", "parse", "rag", "rag_review"]
log = logging.getLogger("llm")


class LLMSettings(BaseSettings):
    """Defaults are the eval winners of 2026-12-05; .env overrides them."""

    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    nebius_api_key: str = ""
    nebius_base_url: str = "https://api.tokenfactory.nebius.com/v1/"
    nebius_vlm_model: str = "Qwen/Qwen3.8-27B"
    nebius_vlm_fallback_model: str = "nvidia/Nemotron-3.5-Super-VL"
    nebius_llm_fast_model: str = "thinkingmachines/Inkling-2-Small"
    nebius_llm_fast_fallback_model: str = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    nebius_llm_model: str = "deepseek-ai/DeepSeek-V4.1-Flash-1017"
    nebius_llm_fallback_model: str = "moonshotai/Kimi-K3.1-Pro"
    vlm_timeout_s: float = 6.0
    parse_timeout_s: float = 3.0
    rag_timeout_s: float = 6.0
    # Typed booklet entries: a list of 10-15 rows is a longer answer than a RAG reply.
    booklet_text_timeout_s: float = 10.0
    # Embeddings for the knowledge base (kb/). The vector space belongs to the model, so there is
    # no fallback model: a failed query embedding means full-text search only.
    embed_model: str = "Qwen/Qwen3-Embedding-8B"
    embed_dim: int = 1024  # column vector(1024) in db/migrations/001_init.sql
    embed_timeout_s: float = 4.0


@cache
def get_llm_settings() -> LLMSettings:
    return LLMSettings()


def live() -> bool:
    """True when a Nebius key is configured. Without one the AI seams keep their B2 mocks
    (CI, offline development); tests blank the key (tests/conftest.py)."""
    return bool(get_llm_settings().nebius_api_key)


def route(role: Role, s: LLMSettings) -> tuple[str, str, float]:
    """(primary model, fallback model, timeout in seconds per attempt) for a task role."""
    return {
        "booklet": (s.nebius_vlm_model, s.nebius_vlm_fallback_model, s.vlm_timeout_s),
        "parse": (s.nebius_llm_fast_model, s.nebius_llm_fast_fallback_model, s.parse_timeout_s),
        "rag": (s.nebius_llm_model, s.nebius_llm_fallback_model, s.rag_timeout_s),
        "rag_review": (s.nebius_llm_fallback_model, "", s.rag_timeout_s),
        "booklet_text": (
            s.nebius_llm_model,
            s.nebius_llm_fallback_model,
            s.booklet_text_timeout_s,
        ),
    }[role]


@dataclass
class LLMResult:
    data: dict[str, Any]
    model: str
    seconds: float
    fallback_used: bool
    usage: dict[str, Any] = field(default_factory=dict)


class LLMUnavailable(RuntimeError):
    """Primary and fallback both failed: the caller shows an honest error, never a guess."""


class MalformedReply(ValueError):
    """The provider answered, but not with a usable chat completion: treated like a failure."""


def _post(url: str, api_key: str, body: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    # Non-streaming: the body arrives only when generation ends, so the socket timeout
    # bounds the whole wait for the answer.
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def reply_text(resp: object) -> str:
    """Text of the first choice; content may be a string or a list of text parts."""
    choices = resp.get("choices") if isinstance(resp, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise MalformedReply("reply has no choices")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        content = "".join(
            p.get("text") or "" for p in content if isinstance(p, dict) and p.get("type") == "text"
        )
    if not isinstance(content, str) or not content.strip():
        raise MalformedReply(f"empty reply (finish={choices[0].get('finish_reason')})")
    return content


def parse_json(text: str | None) -> dict | None:
    """The JSON object in a model reply (tolerates ```json fences); None if there is none."""
    if not isinstance(text, str) or not text:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        data = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            data = json.loads(text[start : end + 1])
        except ValueError:
            return None
    return data if isinstance(data, dict) else None


def _call(
    s: LLMSettings, model: str, messages: list, schema: dict, max_tokens: int, timeout: float
) -> tuple[dict, dict]:
    deadline = time.monotonic() + timeout
    formats = [
        {"type": "json_schema", "json_schema": {"name": "out", "schema": schema, "strict": True}},
        {"type": "json_object"},
    ]
    for fmt in formats:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError(f"no answer within {timeout:.0f} s")
        body = {
            "model": model,
            "messages": messages,
            "temperature": 0,
            "max_tokens": max_tokens,
            "response_format": fmt,
            **NO_THINKING,
        }
        try:
            resp = _post(
                s.nebius_base_url.rstrip("/") + "/chat/completions",
                s.nebius_api_key,
                body,
                remaining,
            )
        except urllib.error.HTTPError as e:
            if e.code in (400, 422) and fmt is formats[0]:
                continue  # this model does not take a strict schema: ask for a JSON object
            raise
        data = parse_json(reply_text(resp))
        if data is None:
            raise MalformedReply("no JSON object in the reply")
        # A strict schema is a request, not a guarantee: `{}` or a half object is not an answer.
        missing = [k for k in schema.get("required", []) if k not in data]
        if missing:
            raise MalformedReply(f"reply lacks required fields {missing}")
        usage = resp.get("usage")
        return data, usage if isinstance(usage, dict) else {}
    raise ValueError("unreachable")


def chat_json(role: Role, messages: list, schema: dict, max_tokens: int = 800) -> LLMResult:
    """Ask the role's primary model; on timeout, HTTP error or broken JSON ask the fallback."""
    s = get_llm_settings()
    primary, fallback, timeout = route(role, s)
    errors = []
    for model in dict.fromkeys(m for m in (primary, fallback) if m):
        t0 = time.perf_counter()
        try:
            data, usage = _call(s, model, messages, schema, max_tokens, timeout)
        # OSError covers URLError, timeouts and dropped connections; ValueError covers broken
        # JSON and MalformedReply. Any of them -> next model, never a crash of the whole request.
        except (OSError, http.client.HTTPException, ValueError) as e:
            seconds = time.perf_counter() - t0
            log.warning("llm role=%s model=%s failed after %.1fs: %s", role, model, seconds, e)
            errors.append(f"{model}: {e}")
            continue
        seconds = time.perf_counter() - t0
        log.info("llm role=%s model=%s %.2fs fallback=%s", role, model, seconds, model != primary)
        return LLMResult(data, model, seconds, model != primary, usage)
    raise LLMUnavailable(f"{role}: " + "; ".join(errors))


def embed(texts: list[str], timeout: float | None = None) -> list[list[float]]:
    """Embedding vectors (EMBED_DIM floats each), in the order of `texts`.

    Raises LLMUnavailable on any failure: the caller decides (ingest retries, search falls back
    to full-text only). Batches are the caller's job: the provider takes at most ~16 inputs.
    """
    if not texts:
        return []
    s = get_llm_settings()
    body = {"model": s.embed_model, "input": texts, "dimensions": s.embed_dim}
    t0 = time.perf_counter()
    try:
        resp = _post(
            s.nebius_base_url.rstrip("/") + "/embeddings",
            s.nebius_api_key,
            body,
            timeout or s.embed_timeout_s,
        )
        rows = sorted(resp["data"], key=lambda d: d["index"])
        vectors = [list(map(float, d["embedding"])) for d in rows]
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as e:
        log.warning("embed n=%d failed after %.1fs: %s", len(texts), time.perf_counter() - t0, e)
        raise LLMUnavailable(f"embed: {e}") from e
    if len(vectors) != len(texts) or any(len(v) != s.embed_dim for v in vectors):
        raise LLMUnavailable(f"embed: expected {len(texts)} vectors of {s.embed_dim} floats")
    log.info("embed n=%d %.2fs", len(texts), time.perf_counter() - t0)
    return vectors
