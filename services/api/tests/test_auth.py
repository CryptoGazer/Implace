"""Pharmacist sign-in (app/auth.py): off by default, then every /api/* call needs a session."""

import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import create_app

ORIGIN = "http://localhost:3000"
PASSWORD = "demo-password-123"
PROTECTED_RESOURCE = "/api/source/dtp.booster.interval_by_age_at_last_dose:0"


@pytest.fixture
def signed(monkeypatch: pytest.MonkeyPatch):
    """Sign-in on with one user 'apotheke-demo'; a fast hash keeps the tests quick."""
    entry = f"apotheke-demo:{auth.hash_password(PASSWORD, iterations=1000)}"
    monkeypatch.setenv("AUTH_USERS", entry)
    monkeypatch.setenv("AUTH_SECRET", "x" * 40)
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")  # the test client speaks plain http
    auth.get_auth_settings.cache_clear()
    auth._failures.clear()
    yield TestClient(create_app())
    auth.get_auth_settings.cache_clear()


def test_off_by_default_everything_works_without_signing_in() -> None:
    client = TestClient(create_app())
    assert client.get(PROTECTED_RESOURCE).status_code == 200
    assert client.get("/api/auth/me").json() == {
        "enabled": False,
        "login": None,
        "expires_at": None,
    }


def test_without_a_session_the_api_answers_401_with_cors_headers(signed: TestClient) -> None:
    res = signed.get(PROTECTED_RESOURCE, headers={"Origin": ORIGIN})
    assert res.status_code == 401 and res.json() == {"detail": "Not signed in"}
    assert res.headers["access-control-allow-origin"] == ORIGIN  # the browser can read the 401
    assert signed.get("/api/health").status_code == 200  # monitoring stays open
    preflight = signed.options(
        "/api/reference",
        headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST"},
    )
    assert preflight.status_code == 200


def test_sign_in_sets_an_httponly_cookie_that_opens_the_api(signed: TestClient) -> None:
    res = signed.post("/api/auth/login", json={"login": "apotheke-demo", "password": PASSWORD})
    assert res.status_code == 200 and res.json()["login"] == "apotheke-demo"
    cookie = res.headers["set-cookie"]
    assert "implace_session=" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
    assert signed.get(PROTECTED_RESOURCE).status_code == 200  # the client keeps the cookie
    assert signed.get("/api/auth/me").json()["login"] == "apotheke-demo"
    assert signed.post("/api/auth/logout").status_code == 204
    assert signed.get(PROTECTED_RESOURCE).status_code == 401


def test_wrong_password_or_unknown_login_give_the_same_401(signed: TestClient) -> None:
    for body in ({"login": "apotheke-demo", "password": "nope"}, {"login": "x", "password": "y"}):
        res = signed.post("/api/auth/login", json=body)
        assert res.status_code == 401 and res.json() == {"detail": "Invalid login or password"}


def test_five_failures_block_the_address_for_a_while(signed: TestClient) -> None:
    for _ in range(auth.MAX_FAILURES):
        signed.post("/api/auth/login", json={"login": "apotheke-demo", "password": "nope"})
    res = signed.post("/api/auth/login", json={"login": "apotheke-demo", "password": PASSWORD})
    assert res.status_code == 429 and int(res.headers["retry-after"]) > 0


def test_forged_expired_or_removed_sessions_are_refused(signed: TestClient, monkeypatch) -> None:
    token, _ = auth.make_token("apotheke-demo")
    assert auth.read_token(token)["sub"] == "apotheke-demo"
    assert (
        signed.get(PROTECTED_RESOURCE, headers={"Authorization": f"Bearer {token}"}).status_code
        == 200
    )
    payload, signature = token.split(".")
    assert auth.read_token(payload + "." + signature[::-1]) is None  # forged
    assert auth.read_token(token, now=time.time() + 13 * 3600) is None  # expired after 12 h
    assert auth.read_token(auth.make_token("somebody-else")[0]) is None  # not a user
    monkeypatch.setenv("AUTH_USERS", "other:" + auth.hash_password("x" * 12, iterations=1000))
    auth.get_auth_settings.cache_clear()
    assert auth.read_token(token) is None  # removed from AUTH_USERS -> signed out


def test_password_hash_round_trip_and_bad_formats() -> None:
    stored = auth.hash_password("correct horse", iterations=1000)
    assert stored.startswith("pbkdf2:1000:") and "$" not in stored  # safe in .env and compose
    assert auth.check_password("correct horse", stored)
    assert not auth.check_password("wrong horse", stored)
    assert not auth.check_password("x", "garbage") and not auth.check_password("x", "md5:1:a:b")


def test_a_missing_secret_is_a_clear_error(monkeypatch) -> None:
    monkeypatch.setenv("AUTH_USERS", "a:" + auth.hash_password("x" * 12, iterations=1000))
    monkeypatch.setenv("AUTH_SECRET", "short")
    auth.get_auth_settings.cache_clear()
    with pytest.raises(RuntimeError, match="AUTH_SECRET"):
        auth.make_token("a")
