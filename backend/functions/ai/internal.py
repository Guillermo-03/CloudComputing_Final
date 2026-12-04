"""Internal calls from the ai Lambda to the api Lambda (see docs/api.md, bottom)."""

from __future__ import annotations

import json
import os
from typing import Any

from ai_core.httpkit import ApiError, log

_client = None


def _lambda_client():
    global _client
    if _client is None:
        import boto3
        from botocore.config import Config

        _client = boto3.client(
            "lambda",
            config=Config(
                connect_timeout=3,
                read_timeout=15,
                retries={"mode": "standard", "total_max_attempts": 1},
            ),
        )
    return _client


def call(action: str, payload: dict, request_id: str, client: Any = None) -> Any:
    """Invoke `api` synchronously and return `data`, or raise ApiError(502)."""
    client = client or _lambda_client()
    event = {"internal": True, "action": action, "payload": payload, "request_id": request_id}
    try:
        resp = client.invoke(
            FunctionName=os.environ["API_FUNCTION_NAME"],
            InvocationType="RequestResponse",
            Payload=json.dumps(event, default=str).encode(),
        )
        raw = resp["Payload"].read()
        body = json.loads(raw) if raw else {}
    except Exception as exc:  # noqa: BLE001
        log("internal_call_failed", request_id, action=action, error=type(exc).__name__)
        raise ApiError(502, "upstream_failed", "The closet service is unavailable.") from exc
    if resp.get("FunctionError"):
        log("internal_call_failed", request_id, action=action, error=resp["FunctionError"])
        raise ApiError(502, "upstream_failed", "The closet service failed.")
    if not isinstance(body, dict) or body.get("ok") is not True:
        code = ((body or {}).get("error") or {}).get("code") if isinstance(body, dict) else None
        log("internal_call_failed", request_id, action=action, error=code or "bad_reply")
        raise ApiError(502, "upstream_failed", "The closet service failed.")
    return body.get("data")
