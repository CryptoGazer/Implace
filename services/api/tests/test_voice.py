"""Voice input token (app/routes/voice.py): the key stays here, the browser gets one session."""

import io
import json
import urllib.error
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import create_app
from app.routes import voice

KEY = "test-key"


@pytest.fixture
def elevenlabs(monkeypatch: pytest.MonkeyPatch) -> dict:
    """A fake key and a fake ElevenLabs that records each token request."""
    state: dict = {"requests": [], "fail": None}

    def urlopen(req, timeout):
        state["requests"].append((req, timeout))
        if state["fail"] is not None:
            raise state["fail"]
        return io.BytesIO(json.dumps({"token": "sutkn_fake"}).encode())

    monkeypatch.setenv("ELEVENLABS_API_KEY", KEY)
    voice.get_voice_settings.cache_clear()
    monkeypatch.setattr(voice.urllib.request, "urlopen", urlopen)
    return state


def query(url: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(url).query)


def test_without_a_key_voice_input_is_off_and_nothing_is_called(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []
    monkeypatch.setattr(voice.urllib.request, "urlopen", lambda *a, **k: calls.append(a))
    res = TestClient(create_app()).get("/api/voice/token")
    assert res.status_code == 503 and res.json() == {"detail": "Voice input not connected"}
    assert calls == []  # the screen falls back to the browser's recognition


def test_token_is_asked_with_the_key_and_the_browser_gets_only_the_session(
    elevenlabs: dict,
) -> None:
    res = TestClient(create_app()).get("/api/voice/token", params={"lang": "fr"})
    assert res.status_code == 200, res.text
    assert KEY not in res.text  # the key never leaves the server

    [(req, timeout)] = elevenlabs["requests"]
    assert req.get_method() == "POST" and req.get_header("Xi-api-key") == KEY
    assert req.full_url.startswith(voice.TOKEN_URL) and timeout == voice.TIMEOUT_S
    assert query(req.full_url) == {"max_session_duration_seconds": [str(voice.MAX_SESSION_S)]}

    data = res.json()
    assert data["sample_rate"] == 16000
    url = urlsplit(data["url"])
    assert (url.scheme, url.netloc, url.path) == (
        "wss",
        "api.elevenlabs.io",
        "/v1/speech-to-text/realtime",
    )
    q = query(data["url"])
    assert q["token"] == ["sutkn_fake"] and q["model_id"] == ["scribe_v2_realtime"]
    assert q["audio_format"] == ["pcm_16000"] and q["language_code"] == ["fr"]
    assert q["commit_strategy"] == ["vad"]
    assert {"Shingrix", "FSME-Immun", "Td-pur", "zona", "tétanos"} <= set(q["keyterms"])
    assert "Starrkrampf" not in q["keyterms"]  # the German words go to German sessions


def test_model_comes_from_the_settings(elevenlabs: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ELEVENLABS_STT_MODEL", "scribe_v3_live")
    voice.get_voice_settings.cache_clear()
    data = TestClient(create_app()).get("/api/voice/token").json()
    assert query(data["url"])["model_id"] == ["scribe_v3_live"]
    assert query(data["url"])["language_code"] == ["de"]  # German unless the screen says


@pytest.mark.parametrize(
    "error",
    [
        urllib.error.HTTPError(voice.TOKEN_URL, 401, "Unauthorized", None, None),  # wrong key
        urllib.error.URLError("no network"),
        TimeoutError(),
        KeyError("token"),
    ],
)
def test_elevenlabs_failing_is_503_without_details(elevenlabs: dict, error: Exception) -> None:
    elevenlabs["fail"] = error
    res = TestClient(create_app()).get("/api/voice/token")
    assert res.status_code == 503 and res.json() == {"detail": "Voice input unavailable"}


def test_unknown_language_is_refused(elevenlabs: dict) -> None:
    assert TestClient(create_app()).get("/api/voice/token?lang=xx").status_code == 422
    assert elevenlabs["requests"] == []


@pytest.mark.parametrize("lang", ["de", "fr", "it", "en"])
def test_keyterms_stay_within_the_elevenlabs_limits(lang: str) -> None:
    terms = voice.keyterms(lang)
    assert len(terms) == len(set(terms)) <= voice.MAX_KEYTERMS
    assert sum(len(t) for t in terms) <= voice.MAX_KEYTERM_CHARS
    assert all(t.strip() == t and t for t in terms)
    assert "Shingrix" in terms and set(voice.TERMS[lang]) <= set(terms)


def test_token_needs_the_pharmacists_sign_in(
    elevenlabs: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The key's credit is not open to anyone who finds the server."""
    monkeypatch.setenv("AUTH_USERS", f"apotheke-demo:{auth.hash_password('pw-123456', 1000)}")
    monkeypatch.setenv("AUTH_SECRET", "x" * 40)
    monkeypatch.setenv("AUTH_COOKIE_SECURE", "false")
    auth.get_auth_settings.cache_clear()
    auth._failures.clear()
    client = TestClient(create_app())
    assert client.get("/api/voice/token").status_code == 401
    assert elevenlabs["requests"] == []
    login = {"login": "apotheke-demo", "password": "pw-123456"}
    assert client.post("/api/auth/login", json=login).status_code == 200
    assert client.get("/api/voice/token").status_code == 200
