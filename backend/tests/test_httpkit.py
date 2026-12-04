import json

import pytest

from ai_core import httpkit


def make_event(headers=None, body=None, sub="user-a"):
    return {
        "routeKey": "GET /items",
        "rawPath": "/items",
        "headers": headers or {},
        "body": body,
        "requestContext": {
            "requestId": "req-1",
            "http": {"method": "GET", "path": "/items", "sourceIp": "1.2.3.4"},
            "authorizer": {"jwt": {"claims": {"sub": sub, "email": "a@example.com"}}},
        },
    }


def test_parse_event_reads_claims_and_lowercases_headers():
    req = httpkit.parse_event(make_event(headers={"X-Origin-Verify": "s"}))
    assert req.user_sub == "user-a"
    assert req.headers["x-origin-verify"] == "s"
    assert req.request_id == "req-1"


def test_origin_check_rejects_missing_or_wrong_header(monkeypatch):
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", "right")
    for headers in ({}, {"x-origin-verify": "wrong"}):
        with pytest.raises(httpkit.ApiError) as e:
            httpkit.check_origin(httpkit.parse_event(make_event(headers=headers)))
        assert e.value.status == 403
    httpkit.check_origin(httpkit.parse_event(make_event(headers={"x-origin-verify": "right"})))


def test_origin_check_fails_closed_without_secret(monkeypatch):
    monkeypatch.delenv("ORIGIN_VERIFY_SECRET", raising=False)
    monkeypatch.delenv("ALLOW_MISSING_ORIGIN_SECRET", raising=False)
    with pytest.raises(httpkit.ApiError):
        httpkit.check_origin(httpkit.parse_event(make_event()))


def test_error_response_shape():
    err = httpkit.bad_request("Bad.", {"warmth": "1-5"})
    resp = httpkit.error_response(err, "req-9")
    body = json.loads(resp["body"])
    assert resp["statusCode"] == 400
    assert resp["headers"]["x-request-id"] == "req-9"
    assert body == {
        "error": {
            "code": "validation_failed",
            "message": "Bad.",
            "request_id": "req-9",
            "fields": {"warmth": "1-5"},
        }
    }


def test_bad_json_raises():
    req = httpkit.parse_event(make_event(body="{nope"))
    with pytest.raises(httpkit.ApiError) as e:
        req.json()
    assert e.value.code == "bad_json"


def test_log_line_has_request_id(capsys):
    httpkit.log("hello", "req-7", n=1)
    line = json.loads(capsys.readouterr().out.strip())
    assert line == {"event": "hello", "request_id": "req-7", "n": 1}
