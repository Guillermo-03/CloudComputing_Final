"""api Lambda entry point: functions.api.handler.handler.

Two kinds of events:
- Internal invokes from the ai Lambda: {"internal": true, ...} with NO requestContext.
- API Gateway HTTP API (payload v2) requests: origin check, route, auth, handler.

An API Gateway event always has requestContext, so HTTP traffic can never reach the
internal actions, whatever its body or extra fields say.
"""

from __future__ import annotations

import time
from typing import Any

from ai_core.httpkit import (
    ApiError,
    check_origin,
    error_response,
    log,
    not_found,
    parse_event,
    require_user,
    response,
)

from . import internal, router
from .routes import Ctx

__all__ = ["handler", "log", "response"]


def _is_internal(event: Any) -> bool:
    return (
        isinstance(event, dict) and event.get("internal") is True and "requestContext" not in event
    )


def handler(event: Any, context: Any) -> dict[str, Any]:
    if _is_internal(event):
        return internal.dispatch(event)
    return _http(event if isinstance(event, dict) else {})


def _http(event: dict[str, Any]) -> dict[str, Any]:
    started = time.monotonic()
    req = parse_event(event)
    rid = req.request_id
    try:
        check_origin(req)
        fn, params = router.match(req.route_key, req.method, req.path)
        if fn is None:
            raise not_found("Unknown route.")
        if params:
            req.path_params = {**params, **req.path_params}
        sub = require_user(req)
        resp = fn(req, Ctx(req, sub))
    except ApiError as err:
        resp = error_response(err, rid)
    except Exception as exc:  # noqa: BLE001
        log("unhandled_error", rid, route=req.route_key, error=repr(exc))
        resp = error_response(ApiError(500, "internal", "Something went wrong."), rid)
    log(
        "request",
        rid,
        route=req.route_key,
        method=req.method,
        path=req.path,
        status=resp["statusCode"],
        latency_ms=round((time.monotonic() - started) * 1000, 1),
    )
    return resp
