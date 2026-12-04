"""Client the ai Lambda uses to call the api Lambda's internal actions.

    data = invoke_api("list_available_items", {"user_sub": sub}, request_id)

Raises InternalCallError(code, message) when the invoke fails or api replies ok:false.
The api function name comes from API_FUNCTION_NAME.
"""

from __future__ import annotations

import json
import os
from typing import Any

_client = None


class InternalCallError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _lambda():
    global _client
    if _client is None:
        import boto3

        _client = boto3.client("lambda")
    return _client


def invoke_api(action: str, payload: dict[str, Any], request_id: str, client=None) -> Any:
    name = os.environ.get("API_FUNCTION_NAME", "")
    if not name:
        raise InternalCallError("not_configured", "API_FUNCTION_NAME is not set.")
    event = {"internal": True, "action": action, "payload": payload, "request_id": request_id}
    resp = (client or _lambda()).invoke(
        FunctionName=name,
        InvocationType="RequestResponse",
        Payload=json.dumps(event, default=str).encode(),
    )
    raw = resp["Payload"].read()
    if resp.get("FunctionError"):
        raise InternalCallError("invoke_failed", f"api {action} failed: {raw[:200]!r}")
    reply = json.loads(raw)
    if not isinstance(reply, dict) or not reply.get("ok"):
        err = (reply or {}).get("error") or {} if isinstance(reply, dict) else {}
        raise InternalCallError(err.get("code", "internal"), err.get("message", ""))
    return reply.get("data")
