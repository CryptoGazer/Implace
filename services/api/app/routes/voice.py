"""Voice input: a single-use ElevenLabs Scribe token for the browser (PLAN.md §8).

The ElevenLabs key stays on the server. The browser asks for a session, gets a websocket URL with
a token that works once (it expires after 15 minutes unused), and streams the microphone straight
to ElevenLabs Scribe Realtime; no audio passes through this API. The text comes back while the
pharmacist speaks and goes into the question field; the usual parse follows when it is sent.

    ELEVENLABS_API_KEY    off when empty: 503, and the screen falls back to the browser's own
                          speech recognition
    ELEVENLABS_STT_MODEL  default scribe_v2_realtime. On our DE/FR test questions it wrote ages
                          as digits and got "Peut-on vacciner" right; scribe_v3_live shows the
                          first words sooner but wrote "Peu ont vacciné" and "soixante-sept".

Like every /api route the token needs the pharmacist's sign-in when it is on (app/auth.py), so
the key's credit is not open to anyone who finds the server.

Keyterms bias the recognizer towards words it would otherwise mangle: vaccine brands (the same
list the answers keep neutral, llm.rag.BRANDS) and disease names per language ("Starrkrampf" came
back as "Stachkrampf" without them). ElevenLabs takes up to 100 terms, 1000 characters in all.

Privacy: on a standard plan ElevenLabs processes audio outside the EU and keeps it (zero retention
and EU residency are Enterprise only), so the demo dictates fictional cases, never a name.
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from functools import cache
from typing import Literal
from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.settings import ROOT_ENV
from llm.rag import BRANDS

log = logging.getLogger(__name__)
router = APIRouter()

TOKEN_URL = "https://api.elevenlabs.io/v1/single-use-token/realtime_scribe"
REALTIME_URL = "wss://api.elevenlabs.io/v1/speech-to-text/realtime"
SAMPLE_RATE = 16_000  # the browser sends 16-bit mono PCM at this rate
MAX_SESSION_S = 180  # one dictation; the screen also stops after a silence
TIMEOUT_S = 5.0
MAX_KEYTERMS, MAX_KEYTERM_CHARS = 100, 1000  # ElevenLabs' realtime limits

Lang = Literal["de", "fr", "it", "en"]

# Disease and clinical words the recognizer gets wrong without a hint, per language.
TERMS: dict[str, tuple[str, ...]] = {
    "de": ("Starrkrampf", "Wundstarrkrampf", "Gürtelrose", "Herpes zoster", "FSME",
           "Zeckenimpfung", "Pneumokokken", "Meningokokken", "Keuchhusten", "Diphtherie",
           "Masern", "Röteln", "Influenza", "RSV", "NYHA", "COPD"),
    "fr": ("tétanos", "zona", "coqueluche", "diphtérie", "pneumocoque", "méningocoque",
           "encéphalite à tiques", "rougeole", "rubéole", "VRS", "NYHA", "BPCO"),
    "it": ("tetano", "fuoco di Sant'Antonio", "pertosse", "difterite", "pneumococco",
           "meningococco", "encefalite da zecche", "morbillo", "rosolia", "RSV", "NYHA", "BPCO"),
    "en": ("tetanus", "shingles", "pertussis", "diphtheria", "pneumococcal", "meningococcal",
           "tick-borne encephalitis", "measles", "rubella", "RSV", "NYHA", "COPD"),
}  # fmt: skip


class VoiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT_ENV, extra="ignore")

    elevenlabs_api_key: str = ""
    elevenlabs_stt_model: str = "scribe_v2_realtime"


@cache
def get_voice_settings() -> VoiceSettings:
    return VoiceSettings()


class VoiceSession(BaseModel):
    """Where the browser streams the microphone: one session, one token."""

    url: str  # wss URL with the token and the session's settings
    sample_rate: int  # 16-bit mono PCM at this rate


def keyterms(lang: str) -> list[str]:
    """Brands first (they matter in every language), then the language's disease words."""
    return list(dict.fromkeys([*BRANDS, *TERMS.get(lang, ())]))


def _token(api_key: str) -> str:
    query = urlencode({"max_session_duration_seconds": MAX_SESSION_S})
    req = urllib.request.Request(
        f"{TOKEN_URL}?{query}", method="POST", headers={"xi-api-key": api_key}
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        return json.loads(resp.read())["token"]


def session_url(token: str, lang: str, model: str) -> str:
    params = [
        ("model_id", model),
        ("token", token),
        ("audio_format", f"pcm_{SAMPLE_RATE}"),
        ("language_code", lang),
        # The server closes a segment after a pause: the text is final while the pharmacist
        # is still speaking, not only when the microphone is switched off.
        ("commit_strategy", "vad"),
        *(("keyterms", term) for term in keyterms(lang)),
    ]
    return f"{REALTIME_URL}?{urlencode(params)}"


@router.get("/voice/token")
async def voice_token(lang: Lang = "de") -> VoiceSession:
    settings = get_voice_settings()
    if not settings.elevenlabs_api_key:
        raise HTTPException(status_code=503, detail="Voice input not connected")
    try:
        token = await run_in_threadpool(_token, settings.elevenlabs_api_key)
    except (OSError, KeyError, TypeError, ValueError) as e:
        # OSError covers HTTPError (a wrong key 401, no credit 402/429, ElevenLabs down), no
        # network and timeouts; the others an answer without a token.
        status = getattr(e, "code", type(e).__name__)
        log.warning("ElevenLabs token failed: %s", status)
        raise HTTPException(status_code=503, detail="Voice input unavailable") from None
    return VoiceSession(
        url=session_url(token, lang, settings.elevenlabs_stt_model), sample_rate=SAMPLE_RATE
    )
