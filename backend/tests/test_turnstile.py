import io
import json
from urllib.parse import parse_qs

import pytest

from ai_core import turnstile


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


@pytest.fixture
def post(monkeypatch):
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "ts-secret-not-real")
    state = {"reply": {"success": True}, "calls": []}

    def fake_urlopen(req, timeout=None):
        state["calls"].append({"req": req, "timeout": timeout})
        if isinstance(state["reply"], BaseException):
            raise state["reply"]
        return FakeResp(json.dumps(state["reply"]).encode())

    monkeypatch.setattr(turnstile, "urlopen", fake_urlopen)
    return state


def test_valid_token(post):
    assert turnstile.verify("tok", "1.2.3.4") is True
    req = post["calls"][0]["req"]
    assert req.full_url == "https://challenges.cloudflare.com/turnstile/v0/siteverify"
    form = parse_qs(req.data.decode())
    assert form == {"secret": ["ts-secret-not-real"], "response": ["tok"], "remoteip": ["1.2.3.4"]}


def test_invalid_token(post):
    post["reply"] = {"success": False, "error-codes": ["invalid-input-response"]}
    assert turnstile.verify("tok", None) is False


def test_missing_token_skips_network(post):
    assert turnstile.verify("", "1.2.3.4") is False
    assert turnstile.verify(None, "1.2.3.4") is False
    assert post["calls"] == []


def test_network_failure_fails_closed(post):
    post["reply"] = TimeoutError("slow")
    assert turnstile.verify("tok", "1.2.3.4") is False


def test_secret_unset_is_misconfig(post, monkeypatch):
    monkeypatch.delenv("TURNSTILE_SECRET_KEY")
    with pytest.raises(turnstile.TurnstileMisconfigured):
        turnstile.verify("tok", "1.2.3.4")


def test_timeout_is_3_seconds(post):
    turnstile.verify("tok", None)
    assert post["calls"][0]["timeout"] == 3
    assert "remoteip" not in parse_qs(post["calls"][0]["req"].data.decode())
