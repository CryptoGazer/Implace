"""LLM client (Pasha): role routing, timeout -> fallback, JSON-mode downgrade. No network."""

import io
import urllib.error

import pytest

from llm import client
from llm.client import LLMSettings, LLMUnavailable, chat_json, parse_json, route

SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
MSGS = [{"role": "user", "content": "q"}]


def reply(content: str) -> dict:
    return {
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 3},
    }


def http_error(code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError("u", code, "err", {}, io.BytesIO(b""))  # type: ignore[arg-type]


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    """Records every request; each test sets `script` to decide what the fake API does."""
    monkeypatch.setattr(client, "get_llm_settings", lambda: LLMSettings(_env_file=None))
    seen: list[dict] = []
    monkeypatch.setattr(client, "_post", lambda url, key, body, timeout: _fake(seen, body, timeout))
    return seen


script: dict = {}


def _fake(seen: list[dict], body: dict, timeout: float) -> dict:
    seen.append(
        {
            "model": body["model"],
            "fmt": body["response_format"]["type"],
            "body": body,
            "timeout": timeout,
        }
    )
    action = script[(body["model"], body["response_format"]["type"])]
    if isinstance(action, BaseException):
        raise action
    return action if isinstance(action, dict) else reply(action)


def test_defaults_are_the_eval_winners() -> None:
    s = LLMSettings(_env_file=None)
    assert route("booklet", s) == ("Qwen/Qwen3.8-27B", "nvidia/Nemotron-3.5-Super-VL", 6.0)
    assert route("parse", s)[:2] == (
        "thinkingmachines/Inkling-2-Small",
        "deepseek-ai/DeepSeek-V4.1-Flash-1017",
    )
    assert route("rag", s)[:2] == (
        "deepseek-ai/DeepSeek-V4.1-Flash-1017",
        "moonshotai/Kimi-K3.1-Pro",
    )


def test_primary_answers_with_thinking_off(calls: list[dict]) -> None:
    script.clear()
    script[("thinkingmachines/Inkling-2-Small", "json_schema")] = '{"ok": true}'
    r = chat_json("parse", MSGS, SCHEMA)
    assert r.data == {"ok": True} and not r.fallback_used
    body = calls[0]["body"]
    assert body["temperature"] == 0
    assert body["chat_template_kwargs"]["thinking"] is False
    assert body["response_format"]["json_schema"]["strict"] is True
    assert calls[0]["timeout"] <= 3.0


def test_timeout_goes_to_fallback_without_retrying_primary(calls: list[dict]) -> None:
    script.clear()
    script[("thinkingmachines/Inkling-2-Small", "json_schema")] = TimeoutError("timed out")
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017", "json_schema")] = '{"ok": false}'
    r = chat_json("parse", MSGS, SCHEMA)
    assert r.model == "deepseek-ai/DeepSeek-V4.1-Flash-1017" and r.fallback_used
    assert [c["model"] for c in calls].count("thinkingmachines/Inkling-2-Small") == 1


@pytest.mark.parametrize("failure", [http_error(529), http_error(500), "not json at all"])
def test_overload_or_broken_json_goes_to_fallback(calls: list[dict], failure: object) -> None:
    script.clear()
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017", "json_schema")] = failure
    script[("moonshotai/Kimi-K3.1-Pro", "json_schema")] = '{"ok": true}'
    assert chat_json("rag", MSGS, SCHEMA).model == "moonshotai/Kimi-K3.1-Pro"


def test_schema_rejected_downgrades_to_json_object_on_same_model(calls: list[dict]) -> None:
    script.clear()
    script[("Qwen/Qwen3.8-27B", "json_schema")] = http_error(400)
    script[("Qwen/Qwen3.8-27B", "json_object")] = '```json\n{"ok": true}\n```'
    r = chat_json("booklet", MSGS, SCHEMA)
    assert r.model == "Qwen/Qwen3.8-27B" and not r.fallback_used
    assert [c["fmt"] for c in calls] == ["json_schema", "json_object"]


def test_both_down_raises_honest_error(calls: list[dict]) -> None:
    script.clear()
    script[("Qwen/Qwen3.8-27B", "json_schema")] = http_error(529)
    script[("nvidia/Nemotron-3.5-Super-VL", "json_schema")] = TimeoutError("timed out")
    with pytest.raises(LLMUnavailable, match="booklet"):
        chat_json("booklet", MSGS, SCHEMA)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"a": 1}', {"a": 1}),
        ('Here: {"a": 1} done', {"a": 1}),
        ("[1, 2]", None),
        ("", None),
    ],
)
def test_parse_json(text: str, expected: dict | None) -> None:
    assert parse_json(text) == expected


@pytest.mark.parametrize(
    "bad",
    [
        {"choices": [{"message": None, "finish_reason": "stop"}]},
        {"choices": []},
        {"error": "upstream"},
        reply("{}"),
        reply('{"other": 1}'),
        {"choices": [{"message": {"content": [{"type": "image_url"}]}}]},
    ],
)
def test_malformed_reply_goes_to_fallback(calls: list[dict], bad: dict) -> None:
    script.clear()
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017", "json_schema")] = bad
    script[("moonshotai/Kimi-K3.1-Pro", "json_schema")] = '{"ok": true}'
    r = chat_json("rag", MSGS, SCHEMA)
    assert r.model == "moonshotai/Kimi-K3.1-Pro" and r.data == {"ok": True}


def test_content_as_text_parts_is_read(calls: list[dict]) -> None:
    script.clear()
    parts = [{"type": "text", "text": '{"ok": '}, {"type": "text", "text": "true}"}]
    script[("thinkingmachines/Inkling-2-Small", "json_schema")] = {
        "choices": [{"message": {"content": parts}, "finish_reason": "stop"}]
    }
    assert chat_json("parse", MSGS, SCHEMA).data == {"ok": True}
