"""api Lambda skeleton: routing, errors, request IDs, logging, internal guard (#113, #115)."""

import json

import pytest

from functions.api import handler as h
from functions.api import router


def _logs(capsys):
    return [json.loads(line) for line in capsys.readouterr().out.splitlines() if line.strip()]


def test_missing_origin_header_returns_403(api):
    status, body, resp = api.call("GET /items", headers={})
    assert status == 403
    assert body["error"]["code"] == "forbidden"
    assert body["error"]["request_id"] == resp["headers"]["x-request-id"]


def test_wrong_origin_header_returns_403(api):
    status, body, _ = api.call("GET /items", headers={"x-origin-verify": "nope"})
    assert status == 403


def test_unknown_route_returns_404_in_error_format(api):
    status, body, resp = api.call("GET /nope")
    assert status == 404
    assert body == {
        "error": {
            "code": "not_found",
            "message": body["error"]["message"],
            "request_id": resp["headers"]["x-request-id"],
        }
    }


def test_missing_sub_returns_401(api):
    status, body, _ = api.call("GET /items", sub=None)
    assert status == 401
    assert body["error"]["code"] == "unauthorized"


def test_unhandled_exception_returns_500_internal_and_logs(api, monkeypatch, capsys):
    def boom(req, ctx):
        raise RuntimeError("secret-ish detail")

    monkeypatch.setitem(router.ROUTES, "GET /items", boom)
    status, body, _ = api.call("GET /items")
    assert status == 500
    assert body["error"]["code"] == "internal"
    assert "secret-ish" not in body["error"]["message"]
    logs = _logs(capsys)
    assert any(r["event"] == "unhandled_error" for r in logs)


def test_every_log_line_has_request_id_and_one_request_line(api, monkeypatch, capsys):
    def ok(req, ctx):
        h.log("inside_route", req.request_id, note="x")
        return h.response(200, {"fine": True}, req.request_id)

    monkeypatch.setitem(router.ROUTES, "GET /items", ok)
    status, body, _ = api.call("GET /items")
    assert status == 200
    logs = _logs(capsys)
    assert logs and all(r.get("request_id") for r in logs)
    req_lines = [r for r in logs if r["event"] == "request"]
    assert len(req_lines) == 1
    line = req_lines[0]
    assert line["route"] == "GET /items"
    assert line["status"] == 200
    assert isinstance(line["latency_ms"], int | float)
    assert line["request_id"] == "req-1"


def test_error_requests_are_logged_with_status(api, capsys):
    api.call("GET /nope")
    line = [r for r in _logs(capsys) if r["event"] == "request"][0]
    assert line["status"] == 404


def test_default_route_key_matches_by_method_and_path(api, monkeypatch):
    seen = {}

    def ok(req, ctx):
        seen.update(req.path_params)
        return h.response(200, {}, req.request_id)

    monkeypatch.setitem(router.ROUTES, "GET /items/{id}", ok)
    ev = api.event("GET /items/{id}", path_params={"id": "abc"})
    ev["routeKey"] = "$default"
    ev["pathParameters"] = None
    assert h.handler(ev, None)["statusCode"] == 200
    assert seen == {"id": "abc"}


def test_router_match():
    assert router.match("GET /items", "GET", "/items")[0] is router.ROUTES["GET /items"]
    assert router.match("$default", "PATCH", "/outfits/x1")[1] == {"id": "x1"}
    assert router.match("$default", "GET", "/items/a/b") == (None, {})
    assert router.match("GET /nope", "GET", "/nope") == (None, {})


# --- internal guard ----------------------------------------------------------


def test_internal_event_without_request_context_reaches_dispatcher(monkeypatch):
    called = {}
    monkeypatch.setattr(h.internal, "dispatch", lambda ev: called.setdefault("ev", ev) or {})
    h.handler({"internal": True, "action": "ping", "payload": {}}, None)
    assert called["ev"]["action"] == "ping"


@pytest.mark.parametrize(
    "event_mut",
    [
        # API Gateway event that also carries a top-level internal flag.
        lambda ev: ev.update({"internal": True, "action": "ping", "payload": {}}),
        # HTTP body asking for the internal path.
        lambda ev: ev.update({"body": json.dumps({"internal": True, "action": "ping"})}),
    ],
)
def test_http_events_never_reach_internal_actions(api, monkeypatch, event_mut):
    def fail(ev):
        raise AssertionError("internal dispatch reached from HTTP")

    monkeypatch.setattr(h.internal, "dispatch", fail)
    ev = api.event("POST /nope")
    event_mut(ev)
    resp = h.handler(ev, None)
    assert resp["statusCode"] == 404
    assert "error" in json.loads(resp["body"])


def test_internal_flag_must_be_literal_true(monkeypatch):
    monkeypatch.setattr(
        h.internal, "dispatch", lambda ev: (_ for _ in ()).throw(AssertionError("reached"))
    )
    resp = h.handler({"internal": "true", "action": "ping"}, None)
    assert resp["statusCode"] in (403, 404)


def test_non_dict_event_is_rejected_cleanly():
    resp = h.handler(["not", "an", "event"], None)
    assert resp["statusCode"] in (400, 403, 404)
