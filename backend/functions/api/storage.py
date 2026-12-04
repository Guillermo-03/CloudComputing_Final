"""S3 photo storage: presigned POST for uploads, presigned GET for viewing, delete.

Uses the regional virtual-hosted URL form (s3v4) so browser uploads work with the
bucket's CORS rules. The bucket comes from PHOTO_BUCKET.
"""

from __future__ import annotations

import os
import uuid
from typing import Any

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
UPLOAD_EXPIRES = 300
GET_EXPIRES = 3600
CONTENT_TYPES = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}

_client = None


def reset() -> None:
    global _client
    _client = None


def bucket() -> str:
    name = os.environ.get("PHOTO_BUCKET", "")
    if not name:
        raise RuntimeError("PHOTO_BUCKET is not set")
    return name


def s3():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        _client = boto3.client(
            "s3",
            region_name=os.environ.get("AWS_REGION") or "us-east-1",
            # Regional host (bucket.s3.<region>.amazonaws.com) even in us-east-1: the
            # global host can 307-redirect new buckets, which breaks CORS uploads.
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "virtual", "us_east_1_regional_endpoint": "regional"},
            ),
        )
    return _client


def user_prefix(sub: str) -> str:
    return "uploads/" + sub + "/"


def presign_upload(sub: str, content_type: str) -> dict[str, Any]:
    ext = CONTENT_TYPES[content_type]
    upload_id = str(uuid.uuid4())
    key = user_prefix(sub) + upload_id + "." + ext
    post = s3().generate_presigned_post(
        Bucket=bucket(),
        Key=key,
        Fields={"Content-Type": content_type},
        Conditions=[
            {"Content-Type": content_type},
            ["content-length-range", 1, MAX_UPLOAD_BYTES],
        ],
        ExpiresIn=UPLOAD_EXPIRES,
    )
    return {
        "upload_id": upload_id,
        "key": key,
        "url": post["url"],
        "fields": post["fields"],
        "max_bytes": MAX_UPLOAD_BYTES,
        "expires_in": UPLOAD_EXPIRES,
    }


def presign_get(key: str | None) -> str | None:
    if not key or not os.environ.get("PHOTO_BUCKET"):
        return None
    return s3().generate_presigned_url(
        "get_object", Params={"Bucket": bucket(), "Key": key}, ExpiresIn=GET_EXPIRES
    )


def _delete(key: str) -> None:
    s3().delete_object(Bucket=bucket(), Key=key)


def delete_photo(key: str, request_id: str | None = None) -> bool:
    """Best-effort delete; failures are logged, never raised."""
    from ai_core.httpkit import log

    try:
        _delete(key)
        return True
    except Exception as exc:  # noqa: BLE001
        log("photo_delete_failed", request_id, key=key, error=type(exc).__name__)
        return False
