"""Request validation per docs/api.md. Raises 400 validation_failed with `fields`."""

from __future__ import annotations

import re
import uuid
from typing import Any

from ai_core.httpkit import bad_request

CATEGORIES = ("top", "bottom", "dress", "outerwear", "shoes", "accessory")
AVAILABILITY = ("available", "laundry", "unavailable")
TAG_SOURCES = ("manual", "link", "photo")
EVENT_TYPES = ("save", "unsave", "reject", "wore")
REQUIRED_ITEM_FIELDS = ("name", "category", "colors", "warmth", "formality")

_HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
_KEY_TAIL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,200}$")


def is_uuid(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        uuid.UUID(value)
    except ValueError:
        return False
    return len(value) == 36


def _int_1_5(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
        raise ValueError("Must be an integer from 1 to 5.")
    return value


def _name(value: Any) -> str:
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 80:
        raise ValueError("Must be 1 to 80 characters.")
    return value.strip()


def _enum(choices: tuple[str, ...]):
    def check(value: Any) -> str:
        if value not in choices:
            raise ValueError("Must be one of: " + ", ".join(choices) + ".")
        return value

    return check


def _colors(value: Any) -> list[str]:
    if not isinstance(value, list) or not 1 <= len(value) <= 5:
        raise ValueError("Must be a list of 1 to 5 colors.")
    if not all(isinstance(c, str) and _HEX.match(c) for c in value):
        raise ValueError("Each color must be #rrggbb.")
    return [c.lower() for c in value]


def _optional_text(limit: int):
    def check(value: Any) -> str | None:
        if value is None:
            return None
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise ValueError(f"Must be a string of up to {limit} characters.")
        return value.strip() or None

    return check


def _source_url(value: Any) -> str | None:
    if value is None or value == "":
        return None
    if not isinstance(value, str) or not value.startswith("https://") or len(value) > 2048:
        raise ValueError("Must be an https:// URL of up to 2048 characters.")
    return value


def _image_key(sub: str):
    prefix = "uploads/" + sub + "/"

    def check(value: Any) -> str | None:
        if value is None:
            return None
        if (
            not isinstance(value, str)
            or not value.startswith(prefix)
            or not _KEY_TAIL.match(value[len(prefix) :])
            or ".." in value
        ):
            raise ValueError("Must be one of your uploads (uploads/<your sub>/...).")
        return value

    return check


def _item_checks(sub: str) -> dict[str, Any]:
    return {
        "name": _name,
        "category": _enum(CATEGORIES),
        "colors": _colors,
        "warmth": _int_1_5,
        "formality": _int_1_5,
        "brand": _optional_text(60),
        "source_url": _source_url,
        "image_key": _image_key(sub),
        "availability": _enum(AVAILABILITY),
        "tag_source": _enum(TAG_SOURCES),
    }


def validate_item(body: dict[str, Any], sub: str, partial: bool = False) -> dict[str, Any]:
    """Return the cleaned writable fields. Read-only and unknown keys are ignored."""
    checks = _item_checks(sub)
    errors: dict[str, str] = {}
    clean: dict[str, Any] = {}
    for field, check in checks.items():
        if field not in body:
            if not partial and field in REQUIRED_ITEM_FIELDS:
                errors[field] = "Required."
            continue
        value = body[field]
        if value is None and field in REQUIRED_ITEM_FIELDS + ("availability", "tag_source"):
            errors[field] = "Cannot be null."
            continue
        try:
            clean[field] = check(value)
        except ValueError as exc:
            errors[field] = str(exc)
    if errors:
        raise bad_request("Some fields are invalid.", errors)
    if partial and not clean:
        raise bad_request("Nothing to update.", {"body": "Send at least one writable field."})
    return clean


def validate_item_filters(query: dict[str, str]) -> dict[str, str | None]:
    errors: dict[str, str] = {}
    out: dict[str, str | None] = {}
    for field, choices in (("category", CATEGORIES), ("availability", AVAILABILITY)):
        value = query.get(field)
        if value is not None and value not in choices:
            errors[field] = "Must be one of: " + ", ".join(choices) + "."
        out[field] = value
    if errors:
        raise bad_request("Some query parameters are invalid.", errors)
    return out


def parse_saved_filter(query: dict[str, str]) -> bool | None:
    value = query.get("saved")
    if value is None:
        return None
    if value not in ("true", "false"):
        raise bad_request("Some query parameters are invalid.", {"saved": "Use true or false."})
    return value == "true"


def validate_saved_body(body: dict[str, Any]) -> bool:
    if not isinstance(body.get("saved"), bool):
        raise bad_request("Some fields are invalid.", {"saved": "Must be true or false."})
    return body["saved"]


def validate_upload(body: dict[str, Any]) -> str:
    from .storage import CONTENT_TYPES

    ct = body.get("content_type")
    if ct not in CONTENT_TYPES:
        raise bad_request(
            "Some fields are invalid.",
            {"content_type": "Must be one of: " + ", ".join(CONTENT_TYPES) + "."},
        )
    return ct


def validate_event(body: dict[str, Any]) -> dict[str, Any]:
    errors: dict[str, str] = {}
    if not is_uuid(body.get("client_event_id")):
        errors["client_event_id"] = "Must be a UUID."
    if body.get("type") not in EVENT_TYPES:
        errors["type"] = "Must be one of: " + ", ".join(EVENT_TYPES) + "."
    if not is_uuid(body.get("outfit_id")):
        errors["outfit_id"] = "Must be a UUID."
    reason = body.get("reason")
    if reason is not None:
        if body.get("type") != "reject":
            errors["reason"] = "Only allowed on reject events."
        elif not isinstance(reason, str) or len(reason) > 200:
            errors["reason"] = "Must be a string of up to 200 characters."
    if errors:
        raise bad_request("Some fields are invalid.", errors)
    return {
        "client_event_id": body["client_event_id"].lower(),
        "type": body["type"],
        "outfit_id": body["outfit_id"].lower(),
        "reason": reason.strip() or None if isinstance(reason, str) else None,
    }
