import io
import json
import urllib.error

import pytest

from ai_core import llm

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["name", "category", "colors", "warmth", "brand"],
    "properties": {
        "name": {"type": "string"},
        "category": {"type": "string", "enum": ["top", "bottom"]},
        "colors": {
            "type": "array",
            "minItems": 1,
            "maxItems": 2,
            "items": {"type": "string", "pattern": "^#[0-9a-fA-F]{6}$"},
        },
        "warmth": {"type": "integer", "minimum": 1, "maximum": 5},
        "brand": {"type": ["string", "null"]},
    },
}

GOOD = {"name": "Tee", "category": "top", "colors": ["#ffffff"], "warmth": 2, "brand": None}


class FakeResp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def completion(content, prompt_tokens=100, completion_tokens=20):
    body = {
        "choices": [{"message": {"content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens},
    }
    return FakeResp(json.dumps(body).encode())


def http_error(code):
    return urllib.error.HTTPError("https://api.openai.com", code, "err", {}, io.BytesIO(b"{}"))


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-not-real")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.delenv("AI_DISABLED", raising=False)
    monkeypatch.setenv("OPENAI_PRICE_IN_PER_1M", "2")
    monkeypatch.setenv("OPENAI_PRICE_OUT_PER_1M", "8")
    monkeypatch.setattr(llm, "_sleep", lambda s: None)


def script(monkeypatch, *outcomes):
    """Make urlopen return or raise each outcome in turn; returns the captured requests."""
    calls = []
    queue = list(outcomes)

    def fake_urlopen(req, timeout=None):
        calls.append({"req": req, "timeout": timeout})
        out = queue.pop(0)
        if isinstance(out, BaseException):
            raise out
        return out

    monkeypatch.setattr(llm, "urlopen", fake_urlopen)
    return calls


def run(**kw):
    return llm.complete_json(
        prompt="tag_item",
        version=1,
        schema_name="tags",
        schema=SCHEMA,
        user_text="hello",
        **kw,
    )


def log_lines(capsys):
    out = capsys.readouterr().out.strip().splitlines()
    return [json.loads(x) for x in out if '"llm_call"' in x]


def test_success_returns_data_and_metadata(monkeypatch, capsys):
    calls = script(monkeypatch, completion(json.dumps(GOOD)))
    res = run()
    assert res.data == GOOD
    assert res.prompt_version == "tag_item.v1"
    assert res.model == "test-model"
    assert res.cost_usd == pytest.approx((100 * 2 + 20 * 8) / 1_000_000)
    body = json.loads(calls[0]["req"].data)
    assert body["model"] == "test-model"
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    assert calls[0]["req"].get_header("Authorization") == "Bearer sk-test-not-real"
    assert calls[0]["timeout"] == 20
    lines = log_lines(capsys)
    assert len(lines) == 1
    assert lines[0]["ok"] is True
    assert lines[0]["prompt_tokens"] == 100 and lines[0]["completion_tokens"] == 20
    assert "sk-test-not-real" not in json.dumps(lines)


def test_timeout_then_retry_succeeds(monkeypatch, capsys):
    calls = script(monkeypatch, TimeoutError("slow"), completion(json.dumps(GOOD)))
    assert run().data == GOOD
    assert len(calls) == 2
    lines = log_lines(capsys)
    assert len(lines) == 1 and lines[0]["attempts"] == 2


def test_urlerror_timeout_is_retried(monkeypatch):
    calls = script(
        monkeypatch, urllib.error.URLError(TimeoutError("t")), completion(json.dumps(GOOD))
    )
    assert run().data == GOOD
    assert len(calls) == 2


@pytest.mark.parametrize("code", [429, 500, 503])
def test_retry_on_429_and_5xx(monkeypatch, code):
    calls = script(monkeypatch, http_error(code), completion(json.dumps(GOOD)))
    assert run().data == GOOD
    assert len(calls) == 2


def test_only_one_retry(monkeypatch, capsys):
    calls = script(monkeypatch, TimeoutError(), TimeoutError(), completion("{}"))
    with pytest.raises(llm.LLMError):
        run()
    assert len(calls) == 2
    lines = log_lines(capsys)
    assert len(lines) == 1 and lines[0]["ok"] is False


def test_400_is_not_retried(monkeypatch):
    calls = script(monkeypatch, http_error(400))
    with pytest.raises(llm.LLMError):
        run()
    assert len(calls) == 1


def test_invalid_json_raises(monkeypatch, capsys):
    script(monkeypatch, completion("not json {"))
    with pytest.raises(llm.LLMError):
        run()
    assert log_lines(capsys)[0]["ok"] is False


@pytest.mark.parametrize(
    "bad",
    [
        {**GOOD, "category": "hat"},
        {**GOOD, "warmth": 9},
        {**GOOD, "warmth": "2"},
        {**GOOD, "warmth": True},
        {**GOOD, "colors": []},
        {**GOOD, "colors": ["red"]},
        {**GOOD, "colors": ["#ffffff", "#000000", "#111111"]},
        {k: v for k, v in GOOD.items() if k != "brand"},
        {**GOOD, "extra": 1},
        {**GOOD, "brand": 5},
        ["not", "an", "object"],
    ],
)
def test_schema_violation_never_reaches_caller(monkeypatch, bad):
    script(monkeypatch, completion(json.dumps(bad)))
    with pytest.raises(llm.LLMError):
        run()


def test_refusal_raises(monkeypatch):
    body = {"choices": [{"message": {"content": None, "refusal": "no"}}], "usage": {}}
    script(monkeypatch, FakeResp(json.dumps(body).encode()))
    with pytest.raises(llm.LLMError):
        run()


def test_kill_switch_blocks_before_network(monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "true")
    calls = script(monkeypatch)
    with pytest.raises(llm.AIDisabled):
        run()
    assert calls == []


def test_missing_model_is_an_error(monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL")
    calls = script(monkeypatch)
    with pytest.raises(llm.LLMError):
        run()
    assert calls == []


def test_image_is_sent_as_data_url(monkeypatch):
    calls = script(monkeypatch, completion(json.dumps(GOOD)))
    run(image=(b"\xff\xd8jpeg", "image/jpeg"))
    body = json.loads(calls[0]["req"].data)
    parts = body["messages"][-1]["content"]
    img = [p for p in parts if p["type"] == "image_url"][0]
    assert img["image_url"]["url"].startswith("data:image/jpeg;base64,")


def test_load_prompt_by_name_and_version():
    text = llm.load_prompt("tag_item", 1)
    assert "category" in text
    with pytest.raises(llm.LLMError):
        llm.load_prompt("../secrets", 1)
    with pytest.raises(llm.LLMError):
        llm.load_prompt("tag_item", 99)


def test_deadline_skips_retry_when_no_time_left(monkeypatch):
    import time

    calls = script(monkeypatch, TimeoutError(), completion(json.dumps(GOOD)))
    with pytest.raises(llm.LLMError):
        run(deadline=time.monotonic() + 0.5)
    assert len(calls) <= 1
