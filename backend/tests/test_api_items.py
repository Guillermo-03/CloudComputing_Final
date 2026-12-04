"""Items CRUD (#119) and photo keys / presigned GET (#121)."""

import uuid

import boto3
import pytest

BUCKET = "closet-photos-test"

A, B = "user-a", "user-b"


def item_body(**over):
    body = {
        "name": "  Grey crewneck sweater  ",
        "category": "top",
        "colors": ["#8A8D91"],
        "warmth": 4,
        "formality": 2,
        "brand": "Uniqlo",
    }
    body.update(over)
    return body


def create(app, sub=A, email=None, **over):
    status, body, _ = app.call("POST /items", sub=sub, email=email, body=item_body(**over))
    assert status == 201, body
    return body


def put_photo(sub, name="p.jpg"):
    key = f"uploads/{sub}/{name}"
    boto3.client("s3", region_name="us-east-1").put_object(Bucket=BUCKET, Key=key, Body=b"x")
    return key


def test_create_normalizes_and_returns_item(app, api_db):
    item = create(app, email="a@example.com")
    assert item["name"] == "Grey crewneck sweater"
    assert item["colors"] == ["#8a8d91"]
    assert item["availability"] == "available"
    assert item["tag_source"] == "manual"
    assert item["image_key"] is None and item["image_url"] is None
    assert item["source_url"] is None
    uuid.UUID(item["id"])
    assert item["created_at"].endswith("Z") and item["updated_at"].endswith("Z")
    assert api_db.run("SELECT sub, email FROM users") == [[A, "a@example.com"]]


def test_create_ignores_read_only_fields_from_a_draft(app):
    item = create(app, id="x", image_url="https://evil", created_at="then", tag_source="link")
    assert item["id"] != "x"
    assert item["tag_source"] == "link"


def test_create_requires_fields(app):
    status, body, _ = app.call("POST /items", body={})
    assert status == 400
    err = body["error"]
    assert err["code"] == "validation_failed"
    assert set(err["fields"]) == {"name", "category", "colors", "warmth", "formality"}


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", "   "),
        ("name", "x" * 81),
        ("name", 5),
        ("category", "hat"),
        ("colors", []),
        ("colors", ["#12345"]),
        ("colors", ["red"]),
        ("colors", "#123456"),
        ("colors", ["#123456"] * 6),
        ("warmth", 0),
        ("warmth", 6),
        ("warmth", "3"),
        ("warmth", True),
        ("formality", 2.5),
        ("brand", "b" * 61),
        ("source_url", "http://example.com/x"),
        ("source_url", "https://" + "a" * 2050),
        ("availability", "lost"),
        ("tag_source", "ai"),
        ("image_key", "uploads/user-b/x.jpg"),
        ("image_key", "uploads/user-a/../user-b/x.jpg"),
        ("image_key", "other/user-a/x.jpg"),
        ("image_key", "uploads/user-a-evil/x.jpg"),
    ],
)
def test_create_validation_errors(app, field, value):
    status, body, _ = app.call("POST /items", body=item_body(**{field: value}))
    assert status == 400, body
    assert body["error"]["code"] == "validation_failed"
    assert field in body["error"]["fields"]


def test_bad_json_returns_400(app):
    status, body, _ = app.call("POST /items", body="{nope")
    assert status == 400
    assert body["error"]["code"] == "bad_json"


def test_own_image_key_is_accepted_and_presigned(app):
    key = put_photo(A)
    item = create(app, image_key=key)
    assert item["image_key"] == key
    assert item["image_url"].startswith(f"https://{BUCKET}.s3.us-east-1.amazonaws.com/")
    assert key in item["image_url"]
    assert "X-Amz-Expires=3600" in item["image_url"]


def test_another_users_key_fails_on_create_and_patch(app):
    key_b = put_photo(B)
    status, body, _ = app.call("POST /items", sub=A, body=item_body(image_key=key_b))
    assert status == 400 and "image_key" in body["error"]["fields"]
    item = create(app, sub=A)
    status, body, _ = app.call(
        "PATCH /items/{id}", sub=A, path_params={"id": item["id"]}, body={"image_key": key_b}
    )
    assert status == 400 and "image_key" in body["error"]["fields"]


def test_list_newest_first_with_filters(app):
    first = create(app, name="One")
    second = create(app, name="Two", category="shoes", availability="laundry")
    status, body, _ = app.call("GET /items")
    assert status == 200
    assert [i["id"] for i in body["items"]] == [second["id"], first["id"]]
    _, body, _ = app.call("GET /items", query={"category": "shoes"})
    assert [i["id"] for i in body["items"]] == [second["id"]]
    _, body, _ = app.call("GET /items", query={"availability": "available"})
    assert [i["id"] for i in body["items"]] == [first["id"]]
    status, body, _ = app.call("GET /items", query={"category": "hat"})
    assert status == 400 and "category" in body["error"]["fields"]


def test_get_patch_delete_own_item(app):
    key = put_photo(A)
    item = create(app, image_key=key)
    pp = {"id": item["id"]}
    status, got, _ = app.call("GET /items/{id}", path_params=pp)
    assert status == 200 and got["id"] == item["id"]

    status, patched, _ = app.call(
        "PATCH /items/{id}",
        path_params=pp,
        body={"name": " New ", "colors": ["#ABCDEF", "#000000"], "brand": None},
    )
    assert status == 200, patched
    assert patched["name"] == "New"
    assert patched["colors"] == ["#abcdef", "#000000"]
    assert patched["brand"] is None
    assert patched["warmth"] == 4
    assert patched["updated_at"] >= item["updated_at"]

    status, body, _ = app.call("PATCH /items/{id}", path_params=pp, body={})
    assert status == 400
    status, body, _ = app.call("PATCH /items/{id}", path_params=pp, body={"name": None})
    assert status == 400 and "name" in body["error"]["fields"]

    status, body, resp = app.call("DELETE /items/{id}", path_params=pp)
    assert status == 204 and body is None
    assert resp["headers"]["x-request-id"]
    s3 = boto3.client("s3", region_name="us-east-1")
    assert s3.list_objects_v2(Bucket=BUCKET).get("KeyCount", 0) == 0
    status, _, _ = app.call("GET /items/{id}", path_params=pp)
    assert status == 404


def test_delete_still_succeeds_when_s3_delete_fails(app, monkeypatch, capsys):
    from functions.api import storage

    item = create(app, image_key=put_photo(A))

    def broken(key):
        raise RuntimeError("s3 down")

    monkeypatch.setattr(storage, "_delete", broken)
    status, _, _ = app.call("DELETE /items/{id}", path_params={"id": item["id"]})
    assert status == 204
    assert "photo_delete_failed" in capsys.readouterr().out


@pytest.mark.parametrize("bad_id", ["not-a-uuid", str(uuid.uuid4())])
def test_missing_or_malformed_id_is_404(app, bad_id):
    for route in ("GET /items/{id}", "PATCH /items/{id}", "DELETE /items/{id}"):
        status, body, _ = app.call(route, path_params={"id": bad_id}, body={"name": "x"})
        assert status == 404, route
        assert body["error"]["code"] == "not_found"


def test_user_b_gets_404_for_user_a_item_on_every_route(app, api_db):
    key = put_photo(A)
    item = create(app, sub=A, image_key=key)
    pp = {"id": item["id"]}

    status, body, _ = app.call("GET /items", sub=B)
    assert status == 200 and body["items"] == []
    for route, body in [
        ("GET /items/{id}", None),
        ("PATCH /items/{id}", {"name": "Stolen"}),
        ("DELETE /items/{id}", None),
    ]:
        status, resp_body, _ = app.call(route, sub=B, path_params=pp, body=body)
        assert status == 404, route
        assert resp_body["error"]["code"] == "not_found"

    # A's item is untouched, and its photo is still there.
    status, got, _ = app.call("GET /items/{id}", sub=A, path_params=pp)
    assert status == 200 and got["name"] == item["name"]
    s3 = boto3.client("s3", region_name="us-east-1")
    assert s3.list_objects_v2(Bucket=BUCKET)["KeyCount"] == 1
