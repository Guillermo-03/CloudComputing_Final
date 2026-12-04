"""HTTP plumbing shared by the api and ai Lambdas (API Gateway HTTP API, payload v2).

Errors use one shape: {"error": {"code", "message", "request_id", ["fields"]}}.
Every log line is JSON and carries the request ID.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import sys
import time
import uuid
from dataclasses import dataclass, field
from typing import Any

_logger = logging.getLogger("ai_closet")
if not _logger.handlers:
    _h = logging.StreamHandler(sys.stdout)
    _h.setFormatter(logging.Formatter("%(message)s"))
    _logger.addHandler(_h)
_logger.setLevel(logging.INFO)
_logger.propagate = False

ORIGIN_HEADER = "x-origin-verify"


class ApiError(Exception):
    """Raise anywhere in a handler to return a typed error response."""

    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        fields: dict[str, str] | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.fields = fields


def bad_request(message: str, fields: dict[str, str] | None = None) -> ApiError:
    return ApiError(400, "validation_failed", message, fields)


def not_found(message: str = "Not found.") -> ApiError:
    return ApiError(404, "not_found", message)


@dataclass
class Request:
    method: str
    path: str
    route_key: str
    headers: dict[str, str]
    query: dict[str, str]
    path_params: dict[str, str]
    raw_body: str | None
    request_id: str
    user_sub: str | None
    email: str | None
    source_ip: str | None
    started: float = field(default_factory=time.monotonic)

    def json(self) -> dict[str, Any]:
        if not self.raw_body:
            return {}
        try:
            data = json.loads(self.raw_body)
        except (ValueError, TypeError) as exc:
            raise ApiError(400, "bad_json", "Request body is not valid JSON.") from exc
        if not isinstance(data, dict):
            raise ApiError(400, "bad_json", "Request body must be a JSON object.")
        return data


def parse_event(event: dict[str, Any]) -> Request:
    """Turn an API Gateway HTTP API (v2) event into a Request."""
    ctx = event.get("requestContext") or {}
    http = ctx.get("http") or {}
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    claims = ((ctx.get("authorizer") or {}).get("jwt") or {}).get("claims") or {}
    body = event.get("body")
    if body is not None and event.get("isBase64Encoded"):
        import base64

        body = base64.b64decode(body).decode("utf-8", errors="replace")
    return Request(
        method=(http.get("method") or "GET").upper(),
        path=http.get("path") or event.get("rawPath") or "/",
        route_key=event.get("routeKey") or "",
        headers=headers,
        query=dict(event.get("queryStringParameters") or {}),
        path_params=dict(event.get("pathParameters") or {}),
        raw_body=body,
        request_id=ctx.get("requestId") or str(uuid.uuid4()),
        user_sub=claims.get("sub"),
        email=claims.get("email"),
        source_ip=http.get("sourceIp"),
    )


def check_origin(req: Request) -> None:
    """Reject requests that did not come through Cloudflare.

    Cloudflare adds X-Origin-Verify with a shared secret. If ORIGIN_VERIFY_SECRET
    is unset the check fails closed, unless ALLOW_MISSING_ORIGIN_SECRET=true
    (local development and tests only).
    """
    expected = os.environ.get("ORIGIN_VERIFY_SECRET", "")
    if not expected:
        if os.environ.get("ALLOW_MISSING_ORIGIN_SECRET", "").lower() == "true":
            return
        raise ApiError(403, "forbidden", "Forbidden.")
    got = req.headers.get(ORIGIN_HEADER, "")
    if not hmac.compare_digest(got.encode(), expected.encode()):
        raise ApiError(403, "forbidden", "Forbidden.")


def require_user(req: Request) -> str:
    if not req.user_sub:
        raise ApiError(401, "unauthorized", "Sign in required.")
    return req.user_sub


def response(
    status: int, body: Any = None, request_id: str | None = None, headers: dict | None = None
) -> dict[str, Any]:
    out_headers = {"content-type": "application/json"}
    if request_id:
        out_headers["x-request-id"] = request_id
    if headers:
        out_headers.update(headers)
    resp: dict[str, Any] = {"statusCode": status, "headers": out_headers}
    if body is not None:
        resp["body"] = json.dumps(body, default=str, separators=(",", ":"))
    return resp


def error_response(err: ApiError, request_id: str) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "code": err.code,
        "message": err.message,
        "request_id": request_id,
    }
    if err.fields:
        payload["fields"] = err.fields
    return response(err.status, {"error": payload}, request_id)


def log(event: str, request_id: str | None, **fields: Any) -> None:
    """One JSON line per call; never pass secrets or tokens here."""
    rec = {"event": event, "request_id": request_id, **fields}
    _logger.info(json.dumps(rec, default=str, separators=(",", ":")))
