"""POST /uploads presigned POST (#121)."""

import base64
import json
import uuid

import pytest
import requests

BUCKET = "closet-photos-test"


def _policy(fields):
    return json.loads(base64.b64decode(fields["policy"]))


@pytest.mark.parametrize(
    "ct,ext", [("image/jpeg", "jpg"), ("image/png", "png"), ("image/webp", "webp")]
)
def test_presigned_post_for_own_prefix(api, aws_env, ct, ext):
    status, body, resp = api.call("POST /uploads", sub="user-a", body={"content_type": ct})
    assert status == 200, body
    uid = body["upload_id"]
    uuid.UUID(uid)
    assert body["key"] == f"uploads/user-a/{uid}.{ext}"
    assert body["max_bytes"] == 5242880
    assert body["expires_in"] == 300
    assert body["url"] == f"https://{BUCKET}.s3.us-east-1.amazonaws.com/"
    fields = body["fields"]
    assert fields["key"] == body["key"]
    assert fields["Content-Type"] == ct
    conds = _policy(fields)["conditions"]
    assert {"Content-Type": ct} in conds
    assert ["content-length-range", 1, 5242880] in conds
    assert {"bucket": BUCKET} in conds
    assert {"key": body["key"]} in conds
    assert resp["headers"]["x-request-id"]


@pytest.mark.parametrize("body", [{}, {"content_type": "image/gif"}, {"content_type": 5}])
def test_rejects_non_image_types(api, aws_env, body):
    status, resp, _ = api.call("POST /uploads", body=body)
    assert status == 400
    assert resp["error"]["code"] == "validation_failed"
    assert "content_type" in resp["error"]["fields"]


def test_upload_through_the_form_lands_in_the_callers_prefix(api, aws_env):
    import boto3

    _, body, _ = api.call("POST /uploads", sub="user-a", body={"content_type": "image/png"})
    r = requests.post(
        body["url"],
        data=body["fields"],
        files={"file": ("x.png", b"\x89PNG..", "image/png")},
        timeout=10,
    )
    assert r.status_code in (200, 204), r.text
    keys = [
        o["Key"]
        for o in boto3.client("s3", region_name="us-east-1")
        .list_objects_v2(Bucket=BUCKET)
        .get("Contents", [])
    ]
    assert keys == [body["key"]]
