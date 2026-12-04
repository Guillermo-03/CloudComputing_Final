import io
import json

import pytest

from ai_core.httpkit import ApiError
from functions.ai import internal


class FakeLambda:
    def __init__(self, reply, function_error=None):
        self.reply = reply
        self.function_error = function_error
        self.calls = []

    def invoke(self, **kw):
        self.calls.append(kw)
        out = {"StatusCode": 200, "Payload": io.BytesIO(json.dumps(self.reply).encode())}
        if self.function_error:
            out["FunctionError"] = self.function_error
        return out


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("API_FUNCTION_NAME", "closet-api")


def test_call_sends_contract_payload_and_unwraps():
    fake = FakeLambda({"ok": True, "data": {"items": []}})
    assert internal.call("list_available_items", {"user_sub": "u1"}, "req-1", client=fake) == {
        "items": []
    }
    kw = fake.calls[0]
    assert kw["FunctionName"] == "closet-api"
    assert kw["InvocationType"] == "RequestResponse"
    assert json.loads(kw["Payload"]) == {
        "internal": True,
        "action": "list_available_items",
        "payload": {"user_sub": "u1"},
        "request_id": "req-1",
    }


def test_ok_false_raises_upstream_failed():
    fake = FakeLambda({"ok": False, "error": {"code": "db_down", "message": "x"}})
    with pytest.raises(ApiError) as e:
        internal.call("ping", {}, "r", client=fake)
    assert e.value.status == 502 and e.value.code == "upstream_failed"


def test_function_error_raises_upstream_failed():
    fake = FakeLambda({"errorMessage": "boom"}, function_error="Unhandled")
    with pytest.raises(ApiError) as e:
        internal.call("ping", {}, "r", client=fake)
    assert e.value.status == 502


def test_invoke_exception_raises_upstream_failed():
    class Broken:
        def invoke(self, **kw):
            raise RuntimeError("network")

    with pytest.raises(ApiError) as e:
        internal.call("ping", {}, "r", client=Broken())
    assert e.value.status == 502


def test_timeout_builds_client_with_read_timeout(monkeypatch):
    made = []
    fake = FakeLambda({"ok": True, "data": 1})

    def factory(read_timeout):
        made.append(read_timeout)
        return fake

    monkeypatch.setattr(internal, "_make_client", factory)
    monkeypatch.setattr(internal, "_clients", {})
    assert internal.call("ping", {}, "r", timeout=6.7) == 1
    assert made == [6.7]
    internal.call("ping", {}, "r", timeout=6.7)
    assert made == [6.7]  # cached per timeout


def test_client_config_single_attempt(monkeypatch):
    seen = {}

    def fake_client(service, config=None):
        seen["service"], seen["config"] = service, config
        return object()

    import boto3

    monkeypatch.setattr(boto3, "client", fake_client)
    internal._make_client(4.0)
    assert seen["service"] == "lambda"
    assert seen["config"].read_timeout == 4.0
    assert seen["config"].retries["total_max_attempts"] == 1  # one attempt, no retry
