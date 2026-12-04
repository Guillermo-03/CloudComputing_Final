"""Internal actions invoked by the ai Lambda (lambda:InvokeFunction, never HTTP).

Event: {"internal": true, "action": str, "payload": dict, "request_id": str}
Reply: {"ok": true, "data": ...} or {"ok": false, "error": {"code", "message"}}

handler.py routes here only when the event has no requestContext.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from typing import Any

from ai_core.httpkit import ApiError, bad_request, log

from . import db
from .repo import UserRepo
from .routes import outfit_view, with_image_url
from .validation import is_uuid

MAX_AVAILABLE_ITEMS = 150


def _repo(payload: dict[str, Any]) -> UserRepo:
    sub = payload.get("user_sub")
    if not isinstance(sub, str) or not sub.strip():
        raise bad_request("user_sub is required.", {"user_sub": "Required."})
    return UserRepo(db.get_connection(), sub)


def ping(payload: dict[str, Any]) -> dict[str, Any]:
    conn = db.get_connection()
    return {
        "db_version": conn.run("SELECT version()")[0][0],
        "extensions": [r[0] for r in conn.run("SELECT extname FROM pg_extension ORDER BY 1")],
    }


def migrate(payload: dict[str, Any]) -> dict[str, Any]:
    from db.migrate import migrate as run_migrations

    return {"applied": run_migrations(db.get_connection())}


def ensure_user(payload: dict[str, Any]) -> dict[str, Any]:
    email = payload.get("email")
    _repo(payload).ensure_user(email if isinstance(email, str) else None)
    return {"ok": True}


def list_available_items(payload: dict[str, Any]) -> dict[str, Any]:
    items = _repo(payload).list_available_items(limit=MAX_AVAILABLE_ITEMS)
    return {"items": [with_image_url(i) for i in items]}


_OPTIONAL_TEXT = {"occasion": 40, "note": 200, "model": 100, "prompt_version": 40}


def _check_request(request: Any) -> dict[str, Any]:
    if not isinstance(request, dict):
        raise bad_request("request must be an object.", {"request": "Must be an object."})
    errors: dict[str, str] = {}
    for field, limit in _OPTIONAL_TEXT.items():
        value = request.get(field)
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            errors[field] = f"Must be a string of up to {limit} characters."
    weather = request.get("weather")
    if weather is not None and not isinstance(weather, dict):
        errors["weather"] = "Must be an object."
    latency = request.get("latency_ms")
    if latency is not None and (
        isinstance(latency, bool) or not isinstance(latency, int) or latency < 0
    ):
        errors["latency_ms"] = "Must be a non-negative integer."
    cost = request.get("cost_usd")
    if cost is not None and (
        isinstance(cost, bool) or not isinstance(cost, int | float) or not 0 <= cost < 10_000
    ):
        errors["cost_usd"] = "Must be a non-negative number."
    if not isinstance(request.get("fallback_used", False), bool):
        errors["fallback_used"] = "Must be true or false."
    if errors:
        raise bad_request("Invalid request.", errors)
    return request


def _check_outfits(outfits: Any) -> list[dict[str, Any]]:
    if not isinstance(outfits, list) or len(outfits) > 10:
        raise bad_request("outfits must be a list.", {"outfits": "Must be a list of up to 10."})
    clean = []
    for n, o in enumerate(outfits):
        pos = o.get("position") if isinstance(o, dict) else None
        ids = o.get("item_ids") if isinstance(o, dict) else None
        reason = o.get("reason") if isinstance(o, dict) else None
        if (
            isinstance(pos, bool)
            or not isinstance(pos, int)
            or not 1 <= pos <= 10
            or not isinstance(ids, list)
            or not 1 <= len(ids) <= 10
            or not all(is_uuid(i) for i in ids)
            or (reason is not None and (not isinstance(reason, str) or len(reason) > 1000))
        ):
            raise bad_request(
                "Invalid outfit.",
                {f"outfits[{n}]": "Needs position 1-10, 1-10 item UUIDs and a short reason."},
            )
        clean.append({"position": pos, "item_ids": [i.lower() for i in ids], "reason": reason})
    positions = [o["position"] for o in clean]
    if len(set(positions)) != len(positions):
        raise bad_request("Invalid outfits.", {"outfits": "Each outfit needs a unique position."})
    return clean


def save_outfit_request(payload: dict[str, Any]) -> dict[str, Any]:
    repo = _repo(payload)
    request = _check_request(payload.get("request"))
    outfits = _check_outfits(payload.get("outfits", []))
    try:
        saved = repo.save_outfit_request(request, outfits)
    except LookupError as exc:
        raise bad_request(str(exc), {"item_ids": str(exc)}) from exc
    return {
        "request_id": saved["request_id"],
        "outfits": [outfit_view(o) for o in saved["outfits"]],
    }


ACTIONS: dict[str, Callable[[dict[str, Any]], dict[str, Any]]] = {
    "ping": ping,
    "migrate": migrate,
    "list_available_items": list_available_items,
    "ensure_user": ensure_user,
    "save_outfit_request": save_outfit_request,
}


def _error(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message}}


def dispatch(event: dict[str, Any]) -> dict[str, Any]:
    started = time.monotonic()
    request_id = event.get("request_id")
    if not isinstance(request_id, str) or not request_id:
        request_id = str(uuid.uuid4())
    action = event.get("action")
    fn = ACTIONS.get(action) if isinstance(action, str) else None
    payload = event.get("payload")
    if fn is None:
        reply = _error("unknown_action", "Unknown internal action.")
    elif payload is not None and not isinstance(payload, dict):
        reply = _error("validation_failed", "payload must be an object.")
    else:
        try:
            # Round-trip through JSON so the Lambda runtime can always serialize it.
            data = json.loads(json.dumps(fn(payload or {}), default=str))
            reply = {"ok": True, "data": data}
        except ApiError as exc:
            reply = _error(exc.code, exc.message)
        except Exception as exc:  # noqa: BLE001
            log("internal_unhandled_error", request_id, action=action, error=repr(exc))
            reply = _error("internal", "Internal error.")
    log(
        "internal",
        request_id,
        action=action if fn else "unknown",
        ok=reply["ok"],
        latency_ms=round((time.monotonic() - started) * 1000, 1),
    )
    return reply
