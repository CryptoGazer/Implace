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
        "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
        "thinkingmachines/Inkling-2-Small",
    )
    assert route("rag", s)[:2] == (
        "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast",
        "moonshotai/Kimi-K3.1-Pro",
    )


def test_primary_answers_with_thinking_off(calls: list[dict]) -> None:
    script.clear()
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "json_schema")] = '{"ok": true}'
    r = chat_json("parse", MSGS, SCHEMA)
    assert r.data == {"ok": True} and not r.fallback_used
    body = calls[0]["body"]
    assert body["temperature"] == 0
    assert body["chat_template_kwargs"]["thinking"] is False
    assert body["response_format"]["json_schema"]["strict"] is True
    assert calls[0]["timeout"] <= 3.0


def test_timeout_goes_to_fallback_without_retrying_primary(calls: list[dict]) -> None:
    script.clear()
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "json_schema")] = TimeoutError("timed out")
    script[("thinkingmachines/Inkling-2-Small", "json_schema")] = '{"ok": false}'
    r = chat_json("parse", MSGS, SCHEMA)
    assert r.model == "thinkingmachines/Inkling-2-Small" and r.fallback_used
    assert [c["model"] for c in calls].count("deepseek-ai/DeepSeek-V4.1-Flash-1017-fast") == 1


@pytest.mark.parametrize("failure", [http_error(529), http_error(500), "not json at all"])
def test_overload_or_broken_json_goes_to_fallback(calls: list[dict], failure: object) -> None:
    script.clear()
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "json_schema")] = failure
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
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "json_schema")] = bad
    script[("moonshotai/Kimi-K3.1-Pro", "json_schema")] = '{"ok": true}'
    r = chat_json("rag", MSGS, SCHEMA)
    assert r.model == "moonshotai/Kimi-K3.1-Pro" and r.data == {"ok": True}


def test_content_as_text_parts_is_read(calls: list[dict]) -> None:
    script.clear()
    parts = [{"type": "text", "text": '{"ok": '}, {"type": "text", "text": "true}"}]
    script[("deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "json_schema")] = {
        "choices": [{"message": {"content": parts}, "finish_reason": "stop"}]
    }
    assert chat_json("parse", MSGS, SCHEMA).data == {"ok": True}


# ----------------------------------------------------------------------------- embeddings


def _embed_setup(monkeypatch: pytest.MonkeyPatch, reply_or_error: object) -> list[dict]:
    monkeypatch.setattr(client, "get_llm_settings", lambda: LLMSettings(_env_file=None))
    seen: list[dict] = []

    def fake(url: str, key: str, body: dict, timeout: float) -> dict:
        seen.append({"url": url, "body": body, "timeout": timeout})
        if isinstance(reply_or_error, BaseException):
            raise reply_or_error
        return reply_or_error  # type: ignore[return-value]

    monkeypatch.setattr(client, "_post", fake)
    return seen


def test_embed_keeps_input_order_and_asks_for_1024_dimensions(monkeypatch) -> None:
    data = [
        {"index": 1, "embedding": [0.0] * 1023 + [2.0]},
        {"index": 0, "embedding": [1.0] * 1024},
    ]
    seen = _embed_setup(monkeypatch, {"data": data})
    first, second = client.embed(["a", "b"])
    assert first[0] == 1.0 and second[-1] == 2.0
    assert seen[0]["url"].endswith("/embeddings")
    assert seen[0]["body"] == {
        "model": "Qwen/Qwen3-Embedding-8B",
        "input": ["a", "b"],
        "dimensions": 1024,
    }


@pytest.mark.parametrize(
    "outcome",
    [
        TimeoutError("slow"),
        http_error(503),
        {"data": [{"index": 0, "embedding": [1.0] * 8}]},
        {"x": 1},
    ],
)
def test_embed_failure_or_wrong_shape_is_an_honest_error(monkeypatch, outcome) -> None:
    _embed_setup(monkeypatch, outcome)
    with pytest.raises(LLMUnavailable):
        client.embed(["a"])


def test_embed_nothing_makes_no_call(monkeypatch) -> None:
    assert _embed_setup(monkeypatch, AssertionError("no call")) == [] and client.embed([]) == []


def test_rag_review_role_is_the_fallback_model_alone() -> None:
    s = LLMSettings(_env_file=None)
    assert route("rag_review", s) == ("moonshotai/Kimi-K3.1-Pro", "", s.rag_timeout_s)


# ----------------------------------------------------------------------------- hedging


def _hedge_setup(monkeypatch, delays: dict, fail: set = frozenset()) -> list[str]:
    """Fake provider: each model answers after delays[model] seconds (or fails)."""
    import time as _time

    settings = LLMSettings(_env_file=None, rag_hedge_s=0.05, rag_timeout_s=2.0, embed_hedge_s=0.05)
    monkeypatch.setattr(client, "get_llm_settings", lambda: settings)
    asked: list[str] = []

    def fake(url: str, key: str, body: dict, timeout: float) -> dict:
        model = body.get("model", "")
        asked.append(model if "messages" in body else "embed")
        _time.sleep(delays.get(model if "messages" in body else "embed", 0))
        if model in fail:
            raise TimeoutError("stalled")
        if "messages" not in body:
            return {"data": [{"index": 0, "embedding": [0.5] * 1024}]}
        return reply('{"ok": true}')

    monkeypatch.setattr(client, "_post", fake)
    return asked


def test_a_slow_primary_is_hedged_and_the_first_good_answer_wins(monkeypatch) -> None:
    deepseek, kimi = "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "moonshotai/Kimi-K3.1-Pro"
    asked = _hedge_setup(monkeypatch, {deepseek: 0.5, kimi: 0.0})
    res = chat_json("rag", MSGS, SCHEMA)
    assert asked == [deepseek, kimi] and res.model == kimi and res.fallback_used


def test_a_fast_primary_costs_one_call(monkeypatch) -> None:
    asked = _hedge_setup(monkeypatch, {})
    assert chat_json("rag", MSGS, SCHEMA).fallback_used is False and len(asked) == 1


def test_hedged_calls_both_failing_is_an_honest_error(monkeypatch) -> None:
    deepseek, kimi = "deepseek-ai/DeepSeek-V4.1-Flash-1017-fast", "moonshotai/Kimi-K3.1-Pro"
    _hedge_setup(monkeypatch, {deepseek: 0.2, kimi: 0.0}, fail={deepseek, kimi})
    with pytest.raises(LLMUnavailable) as err:
        chat_json("rag", MSGS, SCHEMA)
    assert deepseek in str(err.value) and kimi in str(err.value)


def test_a_slow_query_embedding_gets_a_second_request(monkeypatch) -> None:
    asked = _hedge_setup(monkeypatch, {"embed": 0.15})
    assert len(client.embed(["frage"])[0]) == 1024 and asked == ["embed", "embed"]
    asked.clear()
    client.embed(["batch"], timeout=30)  # ingest: never doubled
    assert asked == ["embed"]
