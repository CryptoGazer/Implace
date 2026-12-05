"""Pharmacist sign-in: who may use the API (and spend the model credits) on a deployed server.

Off unless AUTH_USERS is set, so local development, tests and CI work without signing in.

    AUTH_USERS     comma-separated "login:pbkdf2:<iterations>:<salt hex>:<hash hex>" entries;
                   make one with `python -m app.auth hash <login>` (asks for the password)
    AUTH_SECRET    key that signs sessions (`python -m app.auth secret` prints a random one);
                   changing it signs everyone out
    AUTH_TTL_HOURS session length, default 12 (one pharmacy shift)
    AUTH_COOKIE_SECURE  default true (HTTPS); false only for plain http on a LAN

How it works, without a database and without new dependencies (stateless, like the API):
- POST /api/auth/login {login, password}: PBKDF2-SHA256 check, then a session cookie
  `implace_session` = base64url({"sub", "exp"}) + "." + HMAC-SHA256 signature; HttpOnly (page
  scripts cannot read it), SameSite=Lax, Secure. Nothing about the session is stored server-side.
- Every /api/* request except /api/health and /api/auth/* needs a valid, unexpired session of a
  user still listed in AUTH_USERS (removing a user signs them out); otherwise 401 "Not signed in".
  `Authorization: Bearer <same token>` works too (curl, a native client).
- Five failed sign-ins from one address within five minutes -> 429 with Retry-After.
- POST /api/auth/logout clears the cookie; GET /api/auth/me says whether sign-in is on and who.
Production would sign pharmacists in through HIN (the Swiss health professionals' login) or the
pharmacy's own identity provider; the session check would stay the same.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
import secrets
import sys
import threading
import time
from collections import deque
from functools import cache
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"
COOKIE = "implace_session"
ITERATIONS = 600_000  # OWASP 2023 for PBKDF2-HMAC-SHA256
OPEN_PATHS = ("/api/health", "/api/auth/")
MAX_FAILURES, FAILURE_WINDOW_S = 5, 300


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    auth_users: str = ""
    auth_secret: str = ""
    auth_ttl_hours: float = 12.0
    auth_cookie_secure: bool = True


@cache
def get_auth_settings() -> AuthSettings:
    return AuthSettings()


def enabled() -> bool:
    return bool(get_auth_settings().auth_users.strip())


# ----------------------------------------------------------------------------- passwords


def hash_password(password: str, iterations: int = ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2:{iterations}:{salt.hex()}:{digest.hex()}"


def check_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt, digest = stored.split(":")
        if scheme != "pbkdf2":
            return False
        mine = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt), int(iterations)
        )
        return hmac.compare_digest(mine, bytes.fromhex(digest))
    except (ValueError, TypeError):
        return False


def users() -> dict[str, str]:
    """login -> stored hash, from AUTH_USERS."""
    out = {}
    for entry in get_auth_settings().auth_users.split(","):
        login, _, stored = entry.strip().partition(":")
        if login and stored:
            out[login] = stored
    return out


@cache
def _dummy() -> str:
    """A hash to check against when the login is unknown, so both cases take the same time."""
    return hash_password(secrets.token_hex(8))


# ----------------------------------------------------------------------------- sessions


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _key() -> bytes:
    secret = get_auth_settings().auth_secret
    if len(secret) < 32:
        raise RuntimeError("AUTH_SECRET must be set (32+ characters) when AUTH_USERS is set")
    return secret.encode()


def make_token(login: str, now: float | None = None) -> tuple[str, int]:
    exp = int((now or time.time()) + get_auth_settings().auth_ttl_hours * 3600)
    payload = _b64(json.dumps({"sub": login, "exp": exp}, separators=(",", ":")).encode())
    signature = _b64(hmac.new(_key(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}", exp


def read_token(token: str | None, now: float | None = None) -> dict | None:
    """The session's claims, or None if missing, forged, expired or of a removed user."""
    if not token or token.count(".") != 1:
        return None
    payload, signature = token.split(".")
    expected = _b64(hmac.new(_key(), payload.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        claims = json.loads(_unb64(payload))
    except (ValueError, binascii.Error):
        return None
    if not isinstance(claims, dict) or claims.get("exp", 0) < (now or time.time()):
        return None
    return claims if claims.get("sub") in users() else None


def token_of(headers: dict[str, str], cookies: dict[str, str]) -> str | None:
    bearer = headers.get("authorization", "")
    if bearer.lower().startswith("bearer "):
        return bearer[7:].strip()
    return cookies.get(COOKIE)


# ----------------------------------------------------------------------------- throttling

_failures: dict[str, deque[float]] = {}
_lock = threading.Lock()


def _blocked_for(address: str, now: float) -> int:
    with _lock:
        recent = _failures.setdefault(address, deque())
        while recent and now - recent[0] > FAILURE_WINDOW_S:
            recent.popleft()
        return int(FAILURE_WINDOW_S - (now - recent[0])) + 1 if len(recent) >= MAX_FAILURES else 0


def _failed(address: str, now: float) -> None:
    with _lock:
        _failures.setdefault(address, deque()).append(now)


# ----------------------------------------------------------------------------- routes

router = APIRouter()


class LoginRequest(BaseModel):
    login: str
    password: str


class SessionInfo(BaseModel):
    enabled: bool
    login: str | None = None
    expires_at: int | None = None  # unix seconds


@router.post("/auth/login")
def login(body: LoginRequest, request: Request, response: Response) -> SessionInfo:
    if not enabled():
        return SessionInfo(enabled=False)
    address = request.client.host if request.client else "?"
    now = time.time()
    wait = _blocked_for(address, now)
    if wait:
        raise HTTPException(429, "Too many attempts", headers={"Retry-After": str(wait)})
    stored = users().get(body.login.strip())
    ok = check_password(body.password, stored or _dummy()) and stored is not None
    if not ok:
        _failed(address, now)
        raise HTTPException(401, "Invalid login or password")
    token, exp = make_token(body.login.strip(), now)
    s = get_auth_settings()
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(s.auth_ttl_hours * 3600),
        httponly=True,
        secure=s.auth_cookie_secure,
        samesite="lax",
        path="/",
    )
    return SessionInfo(enabled=True, login=body.login.strip(), expires_at=exp)


@router.post("/auth/logout", status_code=204)
def logout(response: Response) -> None:
    response.delete_cookie(COOKIE, path="/")


@router.get("/auth/me")
def me(request: Request) -> SessionInfo:
    if not enabled():
        return SessionInfo(enabled=False)
    claims = read_token(token_of(dict(request.headers), request.cookies))
    if claims is None:
        return SessionInfo(enabled=True)
    return SessionInfo(enabled=True, login=claims["sub"], expires_at=claims["exp"])


# ----------------------------------------------------------------------------- the gate


class SessionGate:
    """ASGI middleware: /api/* needs a session when sign-in is on. Added before CORS, so CORS
    wraps it and a 401 still carries the CORS headers the browser needs to read it."""

    def __init__(self, app) -> None:  # noqa: ANN001
        self.app = app

    async def __call__(self, scope, receive, send) -> None:  # noqa: ANN001
        if scope["type"] == "http" and enabled() and self._guarded(scope):
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            cookies = _cookies(headers.get("cookie", ""))
            if read_token(token_of(headers, cookies)) is None:
                body = b'{"detail":"Not signed in"}'
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"),
                                        (b"content-length", str(len(body)).encode())]})  # fmt: skip
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)

    @staticmethod
    def _guarded(scope: dict) -> bool:
        path = scope.get("path", "")
        if scope.get("method") == "OPTIONS" or not path.startswith("/api/"):
            return False
        return not any(path == p or (p.endswith("/") and path.startswith(p)) for p in OPEN_PATHS)


def _cookies(header: str) -> dict[str, str]:
    out = {}
    for part in header.split(";"):
        name, _, value = part.strip().partition("=")
        if name:
            out[name] = value
    return out


def install(app: FastAPI) -> None:
    """Sign-in routes and the session gate. Call before CORS is added (see SessionGate)."""
    app.include_router(router, prefix="/api")
    app.add_middleware(SessionGate)


# ----------------------------------------------------------------------------- CLI


def main(argv: list[str]) -> int:
    """python -m app.auth hash <login>   -> an AUTH_USERS entry (the password is asked for)
    python -m app.auth secret          -> a random AUTH_SECRET"""
    import getpass

    if argv[:1] == ["secret"]:
        print(secrets.token_urlsafe(48))
        return 0
    if argv[:1] == ["hash"] and len(argv) == 2:
        first = getpass.getpass("Password: ")
        if len(first) < 10 or first != getpass.getpass("Again: "):
            print("passwords differ or are shorter than 10 characters", file=sys.stderr)
            return 1
        print(f"{argv[1]}:{hash_password(first)}")
        return 0
    print(main.__doc__, file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
