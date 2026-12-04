"""Internal invoke actions (ai -> api) (#115)."""

import json
import uuid

import pytest

from functions.api.handler import handler

A, B = "user-a", "user-b"


def call(action, payload=None, **extra):
    ev = {"internal": True, "action": action, "payload": payload or {}, "request_id": "r-1"}
    ev.update(extra)
    reply = handler(ev, None)
    json.dumps(reply)  # Lambda must be able to serialize it
    return reply


def add_item(app, sub, name="Tee", category="top", availability="available"):
    status, body, _ = app.call(
        "POST /items",
        sub=sub,
        body={
            "name": name,
            "category": category,
            "colors": ["#222222"],
            "warmth": 2,
            "formality": 3,
            "availability": availability,
        },
    )
    assert status == 201, body
    return body["id"]


def test_unknown_action_is_typed_error(api_db):
    for action in ("drop_tables", None, "__init__", "dispatch"):
        reply = call(action)
        assert reply["ok"] is False
        assert reply["error"]["code"] == "unknown_action"


def test_ping_returns_db_version_and_extensions(api_db):
    reply = call("ping")
    assert reply["ok"] is True
    data = reply["data"]
    assert set(data) == {"db_version", "extensions"}
    assert data["db_version"].startswith("PostgreSQL 16")
    assert "vector" in data["extensions"] and "plpgsql" in data["extensions"]
    assert data["extensions"] == sorted(data["extensions"])


def test_migrate_action_is_idempotent(api_db):
    assert call("migrate") == {"ok": True, "data": {"applied": []}}


def test_migrate_action_on_empty_database(db_url, monkeypatch):
    from functions.api import db as apidb

    monkeypatch.setenv("LOCAL_DATABASE_URL", db_url)
    apidb.reset()
    try:
        assert call("migrate")["data"]["applied"][0] == "001_core.sql"
    finally:
        apidb.reset()


def test_ensure_user(api_db):
    assert call("ensure_user", {"user_sub": A, "email": "a@example.com"}) == {
        "ok": True,
        "data": {"ok": True},
    }
    assert api_db.run("SELECT sub, email FROM users") == [[A, "a@example.com"]]


@pytest.mark.parametrize("payload", [{}, {"user_sub": ""}, {"user_sub": 5}])
def test_user_actions_require_user_sub(api_db, payload):
    for action in ("ensure_user", "list_available_items", "save_outfit_request"):
        reply = call(action, payload)
        assert reply["ok"] is False
        assert reply["error"]["code"] == "validation_failed"


def test_list_available_items_scoped_and_available_only(app):
    mine = add_item(app, A, "Mine")
    add_item(app, A, "Dirty", availability="laundry")
    add_item(app, B, "Theirs")
    reply = call("list_available_items", {"user_sub": A})
    assert reply["ok"]
    items = reply["data"]["items"]
    assert [i["id"] for i in items] == [mine]
    assert "image_url" in items[0]


def test_list_available_items_caps_at_150(app, api_db):
    call("ensure_user", {"user_sub": A})
    api_db.run(
        "INSERT INTO items (user_sub, name, category, colors, warmth, formality) "
        "SELECT 'user-a', 'Tee ' || g, 'top', '{#000000}', 3, 3 FROM generate_series(1, 160) g"
    )
    assert len(call("list_available_items", {"user_sub": A})["data"]["items"]) == 150


def _save_payload(sub, item_ids, **req):
    return {
        "user_sub": sub,
        "request": {
            "weather": {"temp_c": 10},
            "occasion": "work",
            "note": "n",
            "model": "m",
            "prompt_version": "v1",
            "latency_ms": 5,
            "cost_usd": 0.5,
            "fallback_used": False,
            **req,
        },
        "outfits": [{"position": 1, "item_ids": item_ids, "reason": "r"}],
    }


def test_save_outfit_request_creates_user_and_rows(app, api_db):
    a_item = add_item(app, A)
    reply = call("save_outfit_request", _save_payload(A, [a_item]))
    assert reply["ok"], reply
    data = reply["data"]
    uuid.UUID(data["request_id"])
    (o,) = data["outfits"]
    assert o["request_id"] == data["request_id"]
    assert o["item_ids"] == [a_item]
    assert [i["id"] for i in o["items"]] == [a_item]
    assert o["saved"] is False
    row = api_db.run(
        "SELECT user_sub, occasion, cost_usd::text, fallback_used, weather FROM outfit_requests"
    )
    assert row == [[A, "work", "0.500000", False, {"temp_c": 10}]]


def test_save_outfit_request_ensures_a_new_user(app, api_db):
    reply = call(
        "save_outfit_request",
        {"user_sub": "brand-new", "request": {"fallback_used": True}, "outfits": []},
    )
    assert reply["ok"], reply
    assert reply["data"]["outfits"] == []
    assert api_db.run("SELECT count(*) FROM users WHERE sub = 'brand-new'") == [[1]]


def test_save_outfit_request_with_no_outfits_and_null_model(app, api_db):
    """Fallback case: the LLM failed or is off and the closet can't form an outfit."""
    payload = _save_payload(A, [], model=None, prompt_version=None, fallback_used=True)
    payload["outfits"] = []
    reply = call("save_outfit_request", payload)
    assert reply["ok"], reply
    assert reply["data"]["outfits"] == []
    uuid.UUID(reply["data"]["request_id"])
    rows = api_db.run("SELECT id::text, model, prompt_version, fallback_used FROM outfit_requests")
    assert rows == [[reply["data"]["request_id"], None, None, True]]
    assert api_db.run("SELECT count(*) FROM outfits") == [[0]]


def test_save_outfit_request_rejects_foreign_or_unavailable_items(app, api_db):
    a_item = add_item(app, A)
    b_item = add_item(app, B)
    dirty = add_item(app, A, "Dirty", availability="laundry")
    for ids in ([a_item, b_item], [dirty], [str(uuid.uuid4())], ["not-a-uuid"]):
        reply = call("save_outfit_request", _save_payload(A, ids))
        assert reply["ok"] is False, ids
        assert reply["error"]["code"] == "validation_failed"
    # One transaction: nothing half-saved.
    assert api_db.run("SELECT count(*) FROM outfit_requests") == [[0]]
    assert api_db.run("SELECT count(*) FROM outfits") == [[0]]


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.update(outfits="x"),
        lambda p: p.update(request="x"),
        lambda p: p["request"].update(occasion="o" * 41),
        lambda p: p["request"].update(latency_ms="slow"),
        lambda p: p["request"].update(fallback_used="no"),
        lambda p: p["outfits"][0].update(position=0),
        lambda p: p["outfits"][0].update(item_ids="x"),
        lambda p: p["outfits"].append(dict(p["outfits"][0])),  # duplicate position
    ],
)
def test_save_outfit_request_validates_payload(app, mutate):
    a_item = add_item(app, A)
    payload = _save_payload(A, [a_item])
    mutate(payload)
    reply = call("save_outfit_request", payload)
    assert reply["ok"] is False
    assert reply["error"]["code"] == "validation_failed"


def test_internal_errors_are_typed(api_db, monkeypatch):
    from functions.api import internal

    def boom(payload):
        raise RuntimeError("x")

    monkeypatch.setitem(internal.ACTIONS, "ping", boom)
    reply = call("ping")
    assert reply == {
        "ok": False,
        "error": {"code": "internal", "message": reply["error"]["message"]},
    }
