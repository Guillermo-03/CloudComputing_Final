"""Client helper the ai Lambda uses to invoke api internal actions (#115)."""

import io
import json

import pytest

from ai_core import internal_client as ic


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


def test_invoke_sends_internal_event_and_returns_data(monkeypatch):
    monkeypatch.setenv("API_FUNCTION_NAME", "closet-api")
    fake = FakeLambda({"ok": True, "data": {"items": []}})
    assert ic.invoke_api("list_available_items", {"user_sub": "u"}, "rid", client=fake) == {
        "items": []
    }
    call = fake.calls[0]
    assert call["FunctionName"] == "closet-api"
    assert call["InvocationType"] == "RequestResponse"
    assert json.loads(call["Payload"]) == {
        "internal": True,
        "action": "list_available_items",
        "payload": {"user_sub": "u"},
        "request_id": "rid",
    }


def test_error_reply_raises_typed_error(monkeypatch):
    monkeypatch.setenv("API_FUNCTION_NAME", "closet-api")
    fake = FakeLambda({"ok": False, "error": {"code": "validation_failed", "message": "bad"}})
    with pytest.raises(ic.InternalCallError) as exc:
        ic.invoke_api("save_outfit_request", {}, "rid", client=fake)
    assert exc.value.code == "validation_failed"


def test_function_error_raises(monkeypatch):
    monkeypatch.setenv("API_FUNCTION_NAME", "closet-api")
    fake = FakeLambda({"errorMessage": "timeout"}, function_error="Unhandled")
    with pytest.raises(ic.InternalCallError) as exc:
        ic.invoke_api("ping", {}, "rid", client=fake)
    assert exc.value.code == "invoke_failed"


def test_missing_function_name(monkeypatch):
    monkeypatch.delenv("API_FUNCTION_NAME", raising=False)
    with pytest.raises(ic.InternalCallError):
        ic.invoke_api("ping", {}, "rid", client=FakeLambda({"ok": True, "data": {}}))
