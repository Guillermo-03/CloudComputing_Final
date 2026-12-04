"""Internal calls from the ai Lambda to the api Lambda (see docs/api.md, bottom)."""

from __future__ import annotations

import json
import os
from typing import Any

from ai_core.httpkit import ApiError, log

DEFAULT_READ_TIMEOUT = 15.0
_clients: dict[float, Any] = {}


def _make_client(read_timeout: float):
    import boto3
    from botocore.config import Config

    # One attempt only: save_outfit_request is not idempotent, and the caller owns the budget.
    return boto3.client(
        "lambda",
        config=Config(
            connect_timeout=min(3.0, read_timeout),
            read_timeout=read_timeout,
            retries={"mode": "standard", "total_max_attempts": 1},
        ),
    )


def _lambda_client(read_timeout: float):
    key = round(max(1.0, read_timeout), 1)
    if key not in _clients:
        _clients[key] = _make_client(key)
    return _clients[key]


def call(
    action: str,
    payload: dict,
    request_id: str,
    client: Any = None,
    timeout: float | None = None,
) -> Any:
    """Invoke `api` synchronously and return `data`, or raise ApiError(502).

    `timeout` is the read timeout in seconds (the caller passes its remaining budget).
    """
    client = client or _lambda_client(timeout if timeout is not None else DEFAULT_READ_TIMEOUT)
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
