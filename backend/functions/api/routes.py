"""HTTP route handlers for the api Lambda. Each takes (req, ctx) and returns a response."""

from __future__ import annotations

from typing import Any

from ai_core.httpkit import Request, log, not_found, response

from . import db, storage
from . import validation as v
from .repo import UserRepo


class Ctx:
    """Per-request context. The repo (and DB connection) is opened on first use, and
    the caller's users row is upserted then (sub plus email from the token)."""

    def __init__(self, req: Request, sub: str):
        self.req = req
        self.sub = sub
        self._repo: UserRepo | None = None

    @property
    def repo(self) -> UserRepo:
        if self._repo is None:
            self._repo = UserRepo(db.get_connection(), self.sub)
            self._repo.ensure_user(self.req.email)
        return self._repo


def with_image_url(item: dict[str, Any]) -> dict[str, Any]:
    return {**item, "image_url": storage.presign_get(item.get("image_key"))}


def outfit_view(outfit: dict[str, Any]) -> dict[str, Any]:
    return {**outfit, "items": [with_image_url(i) for i in outfit.get("items", [])]}


def _path_id(req: Request) -> str:
    """Path IDs that aren't UUIDs can't exist, so they are 404s."""
    value = req.path_params.get("id", "")
    if not v.is_uuid(value):
        raise not_found()
    return value.lower()


# --- items ---------------------------------------------------------------------


def list_items(req: Request, ctx: Ctx) -> dict:
    filters = v.validate_item_filters(req.query)
    items = ctx.repo.list_items(**filters)
    return response(200, {"items": [with_image_url(i) for i in items]}, req.request_id)


def create_item(req: Request, ctx: Ctx) -> dict:
    fields = v.validate_item(req.json(), ctx.sub)
    item = ctx.repo.create_item(fields)
    return response(201, with_image_url(item), req.request_id)


def get_item(req: Request, ctx: Ctx) -> dict:
    item = ctx.repo.get_item(_path_id(req))
    if item is None:
        raise not_found("Item not found.")
    return response(200, with_image_url(item), req.request_id)


def update_item(req: Request, ctx: Ctx) -> dict:
    item_id = _path_id(req)
    fields = v.validate_item(req.json(), ctx.sub, partial=True)
    item = ctx.repo.update_item(item_id, fields)
    if item is None:
        raise not_found("Item not found.")
    return response(200, with_image_url(item), req.request_id)


def delete_item(req: Request, ctx: Ctx) -> dict:
    deleted = ctx.repo.delete_item(_path_id(req))
    if deleted is None:
        raise not_found("Item not found.")
    key = deleted["image_key"]
    if key and key.startswith(storage.user_prefix(ctx.sub)):
        storage.delete_photo(key, req.request_id)
    return response(204, None, req.request_id)


# --- uploads -------------------------------------------------------------------


def create_upload(req: Request, ctx: Ctx) -> dict:
    content_type = v.validate_upload(req.json())
    upload = storage.presign_upload(ctx.sub, content_type)
    log("upload_presigned", req.request_id, key=upload["key"])
    return response(200, upload, req.request_id)


# --- outfits and events ----------------------------------------------------------


def list_outfits(req: Request, ctx: Ctx) -> dict:
    saved = v.parse_saved_filter(req.query)
    outfits = ctx.repo.expand_outfits(ctx.repo.list_outfits(saved=saved))
    return response(200, {"outfits": [outfit_view(o) for o in outfits]}, req.request_id)


def update_outfit(req: Request, ctx: Ctx) -> dict:
    outfit_id = _path_id(req)
    saved = v.validate_saved_body(req.json())
    outfit = ctx.repo.set_outfit_saved(outfit_id, saved)
    if outfit is None:
        raise not_found("Outfit not found.")
    (outfit,) = ctx.repo.expand_outfits([outfit])
    return response(200, outfit_view(outfit), req.request_id)


def create_event(req: Request, ctx: Ctx) -> dict:
    ev = v.validate_event(req.json())
    result = ctx.repo.record_event(ev["client_event_id"], ev["type"], ev["outfit_id"], ev["reason"])
    if result is None:
        raise not_found("Outfit not found.")
    event_id, duplicate = result
    return response(
        200 if duplicate else 201, {"id": event_id, "duplicate": duplicate}, req.request_id
    )
