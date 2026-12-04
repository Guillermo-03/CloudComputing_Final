"""Saved outfits and feedback events (#129)."""

import uuid

import pytest

from functions.api.handler import handler

A, B = "user-a", "user-b"


def internal(action, payload):
    return handler({"internal": True, "action": action, "payload": payload}, None)


def make_item(app, sub, name, category):
    status, body, _ = app.call(
        "POST /items",
        sub=sub,
        body={
            "name": name,
            "category": category,
            "colors": ["#111111"],
            "warmth": 3,
            "formality": 2,
        },
    )
    assert status == 201, body
    return body["id"]


@pytest.fixture
def seeded(app):
    """User A has one request with two outfits; user B has an item of their own."""
    top = make_item(app, A, "Tee", "top")
    bottom = make_item(app, A, "Jeans", "bottom")
    shoes = make_item(app, A, "Sneakers", "shoes")
    reply = internal(
        "save_outfit_request",
        {
            "user_sub": A,
            "request": {
                "weather": {"temp_c": 12.4, "summary": "cool"},
                "occasion": "dinner",
                "note": None,
                "model": "gpt-test",
                "prompt_version": "v1",
                "latency_ms": 900,
                "cost_usd": 0.0012,
                "fallback_used": False,
            },
            "outfits": [
                {"position": 1, "item_ids": [top, bottom, shoes], "reason": "Classic."},
                {"position": 2, "item_ids": [top, shoes, bottom], "reason": "Same, reordered."},
            ],
        },
    )
    assert reply["ok"], reply
    ids = [o["id"] for o in reply["data"]["outfits"]]
    b_item = make_item(app, B, "B tee", "top")
    return {"outfits": ids, "items": [top, bottom, shoes], "b_item": b_item}


def event(outfit_id, type_="save", ce=None, reason=None):
    return {
        "client_event_id": ce or str(uuid.uuid4()),
        "type": type_,
        "outfit_id": outfit_id,
        "reason": reason,
    }


def test_list_outfits_newest_first_with_items_expanded(app, seeded):
    status, body, _ = app.call("GET /outfits", sub=A)
    assert status == 200
    outfits = body["outfits"]
    assert len(outfits) == 2
    o = next(x for x in outfits if x["position"] == 1)
    assert o["item_ids"] == seeded["items"]
    assert [i["id"] for i in o["items"]] == seeded["items"]
    assert o["items"][0]["image_url"] is None
    assert o["saved"] is False and o["reason"] == "Classic."
    assert set(o) >= {"id", "request_id", "position", "item_ids", "items", "created_at"}


def test_patch_saved_and_filter(app, seeded):
    oid = seeded["outfits"][0]
    status, body, _ = app.call(
        "PATCH /outfits/{id}", sub=A, path_params={"id": oid}, body={"saved": True}
    )
    assert status == 200 and body["saved"] is True and body["id"] == oid
    assert len(body["items"]) == 3
    _, body, _ = app.call("GET /outfits", sub=A, query={"saved": "true"})
    assert [o["id"] for o in body["outfits"]] == [oid]
    status, body, _ = app.call("GET /outfits", sub=A, query={"saved": "maybe"})
    assert status == 400 and "saved" in body["error"]["fields"]


@pytest.mark.parametrize("body", [{}, {"saved": "yes"}, {"saved": 1}])
def test_patch_outfit_validation(app, seeded, body):
    status, resp, _ = app.call(
        "PATCH /outfits/{id}", sub=A, path_params={"id": seeded["outfits"][0]}, body=body
    )
    assert status == 400 and "saved" in resp["error"]["fields"]


def test_expanded_items_skip_deleted_items(app, seeded):
    app.call("DELETE /items/{id}", sub=A, path_params={"id": seeded["items"][0]})
    _, body, _ = app.call("GET /outfits", sub=A)
    o = body["outfits"][0]
    assert len(o["items"]) == 2


def test_event_is_stored_once_on_retry(app, seeded, api_db):
    ev = event(seeded["outfits"][0], "save")
    status, body, _ = app.call("POST /events", sub=A, body=ev)
    assert status == 201 and body["duplicate"] is False
    first_id = body["id"]
    status, body, _ = app.call("POST /events", sub=A, body=ev)
    assert status == 200 and body == {"id": first_id, "duplicate": True}
    assert api_db.run("SELECT count(*) FROM events") == [[1]]


def test_save_and_unsave_events_set_outfit_saved(app, seeded):
    oid = seeded["outfits"][1]
    app.call("POST /events", sub=A, body=event(oid, "save"))
    _, body, _ = app.call("GET /outfits", sub=A, query={"saved": "true"})
    assert [o["id"] for o in body["outfits"]] == [oid]
    app.call("POST /events", sub=A, body=event(oid, "unsave"))
    _, body, _ = app.call("GET /outfits", sub=A, query={"saved": "true"})
    assert body["outfits"] == []


def test_reject_with_reason_and_wore(app, seeded):
    oid = seeded["outfits"][0]
    status, _, _ = app.call("POST /events", sub=A, body=event(oid, "reject", reason="too warm"))
    assert status == 201
    status, _, _ = app.call("POST /events", sub=A, body=event(oid, "wore"))
    assert status == 201


@pytest.mark.parametrize(
    "mut,field",
    [
        ({"client_event_id": "nope"}, "client_event_id"),
        ({"client_event_id": None}, "client_event_id"),
        ({"type": "like"}, "type"),
        ({"outfit_id": "nope"}, "outfit_id"),
        ({"reason": "x" * 201, "type": "reject"}, "reason"),
        ({"reason": "why", "type": "save"}, "reason"),
    ],
)
def test_event_validation(app, seeded, mut, field):
    body = event(seeded["outfits"][0], "save")
    body.update(mut)
    status, resp, _ = app.call("POST /events", sub=A, body=body)
    assert status == 400, resp
    assert field in resp["error"]["fields"]


def test_event_on_unknown_outfit_is_404(app, seeded):
    status, body, _ = app.call("POST /events", sub=A, body=event(str(uuid.uuid4())))
    assert status == 404


def test_user_b_cannot_see_or_act_on_user_a_outfits(app, seeded, api_db):
    oid = seeded["outfits"][0]
    status, body, _ = app.call("GET /outfits", sub=B)
    assert status == 200 and body["outfits"] == []
    _, body, _ = app.call("GET /outfits", sub=B, query={"saved": "true"})
    assert body["outfits"] == []

    status, body, _ = app.call(
        "PATCH /outfits/{id}", sub=B, path_params={"id": oid}, body={"saved": True}
    )
    assert status == 404 and body["error"]["code"] == "not_found"

    for t in ("save", "unsave", "reject", "wore"):
        status, body, _ = app.call("POST /events", sub=B, body=event(oid, t))
        assert status == 404, t

    # B replaying A's client_event_id must not learn about or touch A's event.
    ev = event(oid, "save")
    assert app.call("POST /events", sub=A, body=ev)[0] == 201
    b_outfits = internal(
        "save_outfit_request",
        {
            "user_sub": B,
            "request": {"fallback_used": True},
            "outfits": [{"position": 1, "item_ids": [seeded["b_item"]], "reason": "B"}],
        },
    )["data"]["outfits"]
    replay = dict(ev, outfit_id=b_outfits[0]["id"])
    status, body, _ = app.call("POST /events", sub=B, body=replay)
    assert status == 404

    assert api_db.run("SELECT user_sub, count(*) FROM events GROUP BY user_sub") == [[A, 1]]
    assert api_db.run("SELECT saved FROM outfits WHERE id = CAST(:i AS uuid)", i=oid) == [[True]]
    _, body, _ = app.call(
        "PATCH /outfits/{id}", sub=A, path_params={"id": oid}, body={"saved": False}
    )
    assert body["saved"] is False


def test_malformed_outfit_id_is_404(app, seeded):
    status, _, _ = app.call(
        "PATCH /outfits/{id}", sub=A, path_params={"id": "x"}, body={"saved": True}
    )
    assert status == 404
