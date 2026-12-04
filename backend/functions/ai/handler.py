"""ai Lambda: link imports, photo tags, weather and outfit picks.

Runs outside the VPC. Never touches the database: reads and writes go through the
api Lambda (functions/ai/internal.py). Routes and errors follow docs/api.md.
"""

from __future__ import annotations

import os
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from ai_core import fetch, llm, outfits, parse, tags, turnstile, weather
from ai_core.httpkit import (
    ApiError,
    Request,
    bad_request,
    check_origin,
    error_response,
    log,
    not_found,
    parse_event,
    require_user,
    response,
)
from functions.ai import internal

PRESIGN_SECONDS = 3600
MAX_PHOTO_BYTES = 5 * 1024 * 1024
BUDGET_S = 27.0  # API Gateway cuts integrations at 30 s
OUTFIT_LLM_MAX_S = 18.0  # /outfits: LLM must finish by this many seconds after start
SAVE_RESERVE_S = 8.0  # ...and leave at least this much for save_outfit_request
MIN_SAVE_S = 3.0  # skip the save (return unsaved outfits) with less time than this
EXT_BY_TYPE = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
TYPE_BY_EXT = {v: k for k, v in EXT_BY_TYPE.items()} | {"jpeg": "image/jpeg"}
_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
)

_s3_client = None


def _s3():
    global _s3_client
    if _s3_client is None:
        import boto3
        from botocore.config import Config

        _s3_client = boto3.client("s3", config=Config(signature_version="s3v4"))
    return _s3_client


def _bucket() -> str:
    bucket = os.environ.get("PHOTO_BUCKET", "")
    if not bucket:
        raise RuntimeError("PHOTO_BUCKET is not set")
    return bucket


def _presign(key: str) -> str:
    return _s3().generate_presigned_url(
        "get_object", Params={"Bucket": _bucket(), "Key": key}, ExpiresIn=PRESIGN_SECONDS
    )


@dataclass
class Budget:
    """One request-wide time budget (time.monotonic() based)."""

    started: float
    end: float

    def left(self) -> float:
        return self.end - time.monotonic()

    @classmethod
    def for_request(cls, context: Any, started: float) -> Budget:
        budget = BUDGET_S
        get_ms = getattr(context, "get_remaining_time_in_millis", None)
        if callable(get_ms):
            budget = min(budget, get_ms() / 1000 - 1.5)
        return cls(started=started, end=started + budget)


def _require_turnstile(req: Request, body: dict) -> None:
    # Traffic arrives through Cloudflare, so source_ip is an edge IP: use the client IP
    # Cloudflare forwards, or send none.
    client_ip = (req.headers.get("cf-connecting-ip") or "").strip() or None
    if not turnstile.verify(body.get("turnstile_token"), client_ip):
        raise ApiError(400, "turnstile_failed", "Please complete the human check and try again.")


def _location(src: dict) -> dict:
    """Read lat/lon or city from a query or body. Returns kwargs for get_weather."""

    def num(name: str, lo: float, hi: float) -> float | None:
        v = src.get(name)
        if v is None or v == "":
            return None
        if isinstance(v, bool):
            raise bad_request("Invalid location.", {name: f"Must be a number from {lo} to {hi}."})
        try:
            f = float(v)
        except (TypeError, ValueError):
            raise bad_request(
                "Invalid location.", {name: f"Must be a number from {lo} to {hi}."}
            ) from None
        if not lo <= f <= hi:
            raise bad_request("Invalid location.", {name: f"Must be a number from {lo} to {hi}."})
        return f

    lat, lon = num("lat", -90, 90), num("lon", -180, 180)
    city = src.get("city")
    if city is not None and not isinstance(city, str):
        raise bad_request("Invalid location.", {"city": "Must be a string."})
    city = (city or "").strip()
    if len(city) > 100:
        raise bad_request("Invalid location.", {"city": "Must be at most 100 characters."})
    if lat is not None and lon is not None:
        return {"lat": lat, "lon": lon, "city": None}
    if city:
        return {"lat": None, "lon": None, "city": city}
    raise bad_request("Give lat and lon, or city.", {"lat": "Required with lon, or give city."})


def _get_weather(loc: dict) -> dict:
    try:
        return weather.get_weather(**loc)
    except weather.CityNotFound as exc:
        raise not_found("City not found.") from exc
    except weather.WeatherError as exc:
        raise ApiError(502, "upstream_failed", "The weather service is unavailable.") from exc


def _draft(fields: dict, *, source_url, image_key, tag_source: str) -> dict:
    return {
        "name": fields["name"],
        "category": fields["category"],
        "colors": fields["colors"],
        "warmth": fields["warmth"],
        "formality": fields["formality"],
        "brand": fields.get("brand"),
        "source_url": source_url,
        "image_key": image_key,
        "image_url": _presign(image_key) if image_key else None,
        "tag_source": tag_source,
    }


# --- routes ---------------------------------------------------------------------------


def post_imports(req: Request, sub: str, budget: Budget) -> tuple[int, Any]:
    body = req.json()
    url = body.get("url")
    if not isinstance(url, str) or not url.strip() or len(url.strip()) > 2048:
        raise bad_request("Invalid link.", {"url": "Must be an https URL up to 2048 characters."})
    url = url.strip()
    _require_turnstile(req, body)

    try:
        page = fetch.fetch_html(url, deadline=budget.end)
        info = parse.parse_product(page.html, page.url)
    except fetch.UnsafeURL as exc:
        raise ApiError(400, "unsafe_url", "That link can't be imported.") from exc
    except fetch.Blocked as exc:
        raise ApiError(
            422,
            "import_blocked",
            "This store blocked our request. Try uploading a photo of the item instead.",
        ) from exc
    except (fetch.NotHTML, parse.NotAProduct) as exc:
        raise ApiError(422, "not_a_product", "We couldn't find a product on that page.") from exc
    except fetch.FetchError as exc:
        raise ApiError(502, "upstream_failed", "The store page could not be loaded.") from exc

    image_bytes, ctype, image_key = None, None, None
    if info.image_url:
        try:
            image_bytes, ctype = fetch.fetch_image(info.image_url, deadline=budget.end)
        except fetch.FetchError as exc:
            log("import_image_skipped", req.request_id, error=type(exc).__name__)
    if image_bytes:
        image_key = f"uploads/{sub}/{uuid.uuid4()}.{EXT_BY_TYPE[ctype]}"
        _s3().put_object(Bucket=_bucket(), Key=image_key, Body=image_bytes, ContentType=ctype)

    try:
        fields = tags.tag_item(
            info.name,
            info.brand,
            info.color_text,
            image_bytes,
            ctype,
            deadline=budget.end,
            request_id=req.request_id,
        ).fields
        if not fields.get("brand") and info.brand:
            fields["brand"] = info.brand[:60]
    except llm.LLMError as exc:
        log("import_tag_fallback", req.request_id, error=type(exc).__name__)
        fields = tags.default_fields(info.name, info.brand, info.color_text)

    return 200, _draft(fields, source_url=url, image_key=image_key, tag_source="link")


def post_upload_tags(req: Request, sub: str, budget: Budget) -> tuple[int, Any]:
    upload_id = (req.path_params.get("upload_id") or "").strip()
    if not _UUID_RE.match(upload_id):
        raise bad_request("Invalid upload id.", {"upload_id": "Must be a UUID."})
    prefix = f"uploads/{sub}/{upload_id.lower()}."
    listing = _s3().list_objects_v2(Bucket=_bucket(), Prefix=prefix, MaxKeys=5)
    keys = [o["Key"] for o in listing.get("Contents", []) if o["Key"].startswith(prefix)]
    if not keys:
        raise not_found("Upload not found.")
    key = sorted(keys)[0]
    obj = _s3().get_object(Bucket=_bucket(), Key=key)
    data = obj["Body"].read(MAX_PHOTO_BYTES + 1)
    if len(data) > MAX_PHOTO_BYTES:
        raise bad_request("Photo is too large.", {"upload_id": "Photo must be at most 5 MB."})
    ext = key.rsplit(".", 1)[-1].lower()
    ctype = obj.get("ContentType") if obj.get("ContentType") in EXT_BY_TYPE else None
    ctype = ctype or TYPE_BY_EXT.get(ext, "image/jpeg")

    try:
        res = tags.tag_item(
            None, None, None, data, ctype, deadline=budget.end, request_id=req.request_id
        )
    except llm.AIDisabled as exc:
        raise ApiError(503, "ai_disabled", "Photo tagging is turned off right now.") from exc
    except llm.LLMError as exc:
        raise ApiError(502, "upstream_failed", "Photo tagging failed. Please try again.") from exc
    return 200, _draft(res.fields, source_url=None, image_key=key, tag_source="photo")


def get_weather(req: Request, sub: str, budget: Budget) -> tuple[int, Any]:
    return 200, _get_weather(_location(req.query))


def post_outfits(req: Request, sub: str, budget: Budget) -> tuple[int, Any]:
    body = req.json()
    loc = _location(body)
    occasion, note = body.get("occasion"), body.get("note")
    for name, value, limit in (("occasion", occasion, 40), ("note", note, 200)):
        if value is not None and (not isinstance(value, str) or len(value) > limit):
            raise bad_request("Invalid request.", {name: f"Must be text up to {limit} chars."})
    occasion = (occasion or "").strip() or None
    note = (note or "").strip() or None
    _require_turnstile(req, body)

    wx = _get_weather(loc)
    data = (
        internal.call(
            "list_available_items",
            {"user_sub": sub},
            req.request_id,
            timeout=max(1.0, budget.left() - 1),
        )
        or {}
    )
    items = [
        it
        for it in data.get("items") or []
        if isinstance(it, dict) and isinstance(it.get("id"), str)
    ]
    closet = {it["id"]: it for it in items}

    llm_deadline = min(budget.started + OUTFIT_LLM_MAX_S, budget.end - SAVE_RESERVE_S)
    result = outfits.pick(
        items, wx, occasion, note, deadline=llm_deadline, request_id=req.request_id
    )
    save_payload = {
        "user_sub": sub,
        "request": {
            "weather": wx,
            "occasion": occasion,
            "note": note,
            "model": result.model,
            "prompt_version": result.prompt_version,
            "latency_ms": result.latency_ms,
            "cost_usd": result.cost_usd,
            "fallback_used": result.fallback_used,
        },
        "outfits": [
            {"position": n, "item_ids": o["item_ids"], "reason": o["reason"]}
            for n, o in enumerate(result.outfits, start=1)
        ],
    }
    left = budget.left()
    if left < MIN_SAVE_S:
        # Answer inside API Gateway's 30 s rather than 504; these outfits are just unsaved.
        log("outfit_save_skipped", req.request_id, seconds_left=round(left, 2))
        saved = {}
    else:
        try:
            saved = (
                internal.call("save_outfit_request", save_payload, req.request_id, timeout=left - 1)
                or {}
            )
        except ApiError:
            if result.outfits:
                raise
            saved = {}  # nothing to show anyway; still answer with the "what's missing" message

    saved_outfits = saved.get("outfits") or []
    out = []
    for n, o in enumerate(result.outfits, start=1):
        row = next((s for s in saved_outfits if s.get("position") == n), None)
        row = dict(row) if isinstance(row, dict) else {"position": n, "saved": False}
        row["item_ids"] = o["item_ids"]
        row["reason"] = o["reason"]
        row["items"] = [closet[i] for i in o["item_ids"] if i in closet]
        out.append(row)

    payload: dict[str, Any] = {
        "request_id": saved.get("request_id"),
        "weather": wx,
        "fallback_used": result.fallback_used,
        "outfits": out,
    }
    if result.message:
        payload["message"] = result.message
    return 200, payload


ROUTES = {
    "POST /imports": post_imports,
    "POST /uploads/{upload_id}/tags": post_upload_tags,
    "GET /weather": get_weather,
    "POST /outfits": post_outfits,
}


def handler(event: dict, context: Any) -> dict:
    started = time.monotonic()
    req = parse_event(event)
    status = 500
    try:
        check_origin(req)
        sub = require_user(req)
        route = ROUTES.get(req.route_key)
        if route is None:
            raise not_found("Unknown route.")
        status, body = route(req, sub, Budget.for_request(context, started))
        return response(status, body, req.request_id)
    except ApiError as err:
        status = err.status
        return error_response(err, req.request_id)
    except Exception as exc:  # noqa: BLE001
        log("unhandled_error", req.request_id, route=req.route_key, error=type(exc).__name__)
        return error_response(ApiError(500, "internal", "Something went wrong."), req.request_id)
    finally:
        log(
            "request",
            req.request_id,
            route=req.route_key,
            status=status,
            latency_ms=int((time.monotonic() - started) * 1000),
            host=urlsplit(_safe_url(req)).hostname if req.route_key == "POST /imports" else None,
        )


def _safe_url(req: Request) -> str:
    try:
        url = req.json().get("url")
        return url if isinstance(url, str) else ""
    except ApiError:
        return ""
