"""User-scoped data access. Footgun 2: every query here filters by the caller's sub.

All SQL is written as fixed string literals (no f-strings or formatting), and
tests/test_api_db.py scans this file to check that each query touching a user
table contains `user_sub = :sub` (or inserts user_sub = :sub).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pg8000.native

from .db import transaction

ITEM_FIELDS = (
    "id",
    "name",
    "category",
    "colors",
    "warmth",
    "formality",
    "brand",
    "source_url",
    "image_key",
    "availability",
    "tag_source",
    "created_at",
    "updated_at",
)
OUTFIT_FIELDS = ("id", "request_id", "position", "item_ids", "reason", "saved", "created_at")
WRITABLE_ITEM_FIELDS = ITEM_FIELDS[1:11]

ENSURE_USER_SQL = (
    "INSERT INTO users (sub, email) VALUES (:sub, CAST(:email AS text)) "
    "ON CONFLICT (sub) DO UPDATE SET email = EXCLUDED.email "
    "WHERE EXCLUDED.email IS NOT NULL AND users.email IS DISTINCT FROM EXCLUDED.email"
)

LIST_ITEMS_SQL = (
    "SELECT id, name, category, colors, warmth, formality, brand, source_url, image_key, "
    "availability, tag_source, created_at, updated_at FROM items "
    "WHERE user_sub = :sub "
    "AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text)) "
    "AND (CAST(:availability AS text) IS NULL OR availability = CAST(:availability AS text)) "
    "ORDER BY created_at DESC, id DESC LIMIT :limit"
)

GET_ITEM_SQL = (
    "SELECT id, name, category, colors, warmth, formality, brand, source_url, image_key, "
    "availability, tag_source, created_at, updated_at FROM items "
    "WHERE user_sub = :sub AND id = CAST(:id AS uuid)"
)

ITEMS_BY_IDS_SQL = (
    "SELECT id, name, category, colors, warmth, formality, brand, source_url, image_key, "
    "availability, tag_source, created_at, updated_at FROM items "
    "WHERE user_sub = :sub AND id = ANY(CAST(:ids AS uuid[]))"
)

COUNT_AVAILABLE_OWNED_SQL = (
    "SELECT count(*) FROM items WHERE user_sub = :sub AND availability = 'available' "
    "AND id = ANY(CAST(:ids AS uuid[]))"
)

CREATE_ITEM_SQL = (
    "INSERT INTO items (user_sub, name, category, colors, warmth, formality, brand, "
    "source_url, image_key, availability, tag_source) VALUES (:sub, CAST(:name AS text), "
    "CAST(:category AS text), CAST(:colors AS text[]), CAST(:warmth AS smallint), "
    "CAST(:formality AS smallint), CAST(:brand AS text), CAST(:source_url AS text), "
    "CAST(:image_key AS text), COALESCE(CAST(:availability AS text), 'available'), "
    "COALESCE(CAST(:tag_source AS text), 'manual')) "
    "RETURNING id, name, category, colors, warmth, formality, brand, source_url, image_key, "
    "availability, tag_source, created_at, updated_at"
)

UPDATE_ITEM_SQL = (
    "UPDATE items SET "
    "name = CASE WHEN :set_name THEN CAST(:name AS text) ELSE name END, "
    "category = CASE WHEN :set_category THEN CAST(:category AS text) ELSE category END, "
    "colors = CASE WHEN :set_colors THEN CAST(:colors AS text[]) ELSE colors END, "
    "warmth = CASE WHEN :set_warmth THEN CAST(:warmth AS smallint) ELSE warmth END, "
    "formality = CASE WHEN :set_formality THEN CAST(:formality AS smallint) "
    "ELSE formality END, "
    "brand = CASE WHEN :set_brand THEN CAST(:brand AS text) ELSE brand END, "
    "source_url = CASE WHEN :set_source_url THEN CAST(:source_url AS text) "
    "ELSE source_url END, "
    "image_key = CASE WHEN :set_image_key THEN CAST(:image_key AS text) ELSE image_key END, "
    "availability = CASE WHEN :set_availability THEN CAST(:availability AS text) "
    "ELSE availability END, "
    "tag_source = CASE WHEN :set_tag_source THEN CAST(:tag_source AS text) "
    "ELSE tag_source END, "
    "updated_at = now() "
    "WHERE user_sub = :sub AND id = CAST(:id AS uuid) "
    "RETURNING id, name, category, colors, warmth, formality, brand, source_url, image_key, "
    "availability, tag_source, created_at, updated_at"
)

DELETE_ITEM_SQL = (
    "DELETE FROM items WHERE user_sub = :sub AND id = CAST(:id AS uuid) RETURNING image_key"
)

AVAILABLE_ITEMS_SQL = (
    "SELECT id, name, category, colors, warmth, formality, brand, source_url, image_key, "
    "availability, tag_source, created_at, updated_at FROM items "
    "WHERE user_sub = :sub AND availability = 'available' "
    "ORDER BY created_at DESC, id DESC LIMIT :limit"
)

LIST_OUTFITS_SQL = (
    "SELECT id, request_id, position, item_ids, reason, saved, created_at FROM outfits "
    "WHERE user_sub = :sub "
    "AND (CAST(:saved AS boolean) IS NULL OR saved = CAST(:saved AS boolean)) "
    "ORDER BY created_at DESC, position ASC LIMIT :limit"
)

GET_OUTFIT_SQL = (
    "SELECT id, request_id, position, item_ids, reason, saved, created_at FROM outfits "
    "WHERE user_sub = :sub AND id = CAST(:id AS uuid)"
)

SET_OUTFIT_SAVED_SQL = (
    "UPDATE outfits SET saved = CAST(:saved AS boolean) "
    "WHERE user_sub = :sub AND id = CAST(:id AS uuid) "
    "RETURNING id, request_id, position, item_ids, reason, saved, created_at"
)

INSERT_EVENT_SQL = (
    "INSERT INTO events (user_sub, client_event_id, type, outfit_id, reason) "
    "VALUES (:sub, CAST(:client_event_id AS uuid), CAST(:type AS text), "
    "CAST(:outfit_id AS uuid), CAST(:reason AS text)) "
    "ON CONFLICT (client_event_id) DO NOTHING RETURNING id"
)

FIND_EVENT_SQL = (
    "SELECT id FROM events "
    "WHERE user_sub = :sub AND client_event_id = CAST(:client_event_id AS uuid)"
)

INSERT_REQUEST_SQL = (
    "INSERT INTO outfit_requests (user_sub, weather, occasion, note, model, prompt_version, "
    "latency_ms, cost_usd, fallback_used) VALUES (:sub, CAST(:weather AS jsonb), "
    "CAST(:occasion AS text), CAST(:note AS text), CAST(:model AS text), "
    "CAST(:prompt_version AS text), CAST(:latency_ms AS integer), "
    "CAST(:cost_usd AS numeric), CAST(:fallback_used AS boolean)) RETURNING id"
)

INSERT_OUTFIT_SQL = (
    "INSERT INTO outfits (request_id, user_sub, position, item_ids, reason) "
    "VALUES (CAST(:request_id AS uuid), :sub, CAST(:position AS smallint), "
    "CAST(:item_ids AS uuid[]), CAST(:reason AS text)) "
    "RETURNING id, request_id, position, item_ids, reason, saved, created_at"
)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _clean(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return _iso(value)
    if isinstance(value, list):
        return [_clean(v) for v in value]
    return value


def _row(fields: tuple[str, ...], row: list) -> dict[str, Any]:
    return {k: _clean(v) for k, v in zip(fields, row, strict=True)}


class UserRepo:
    """Every method is scoped to one user. Construct it only from a verified sub."""

    def __init__(self, conn: pg8000.native.Connection, user_sub: str):
        if not isinstance(user_sub, str) or not user_sub.strip():
            raise ValueError("UserRepo needs a non-empty user_sub")
        self.conn = conn
        self.sub = user_sub

    def _run(self, sql: str, **params: Any) -> list[list]:
        return self.conn.run(sql, sub=self.sub, **params)

    # --- users ---------------------------------------------------------------

    def ensure_user(self, email: str | None = None) -> None:
        self._run(ENSURE_USER_SQL, email=email or None)

    # --- items ---------------------------------------------------------------

    def list_items(
        self, category: str | None = None, availability: str | None = None, limit: int = 500
    ) -> list[dict]:
        rows = self._run(LIST_ITEMS_SQL, category=category, availability=availability, limit=limit)
        return [_row(ITEM_FIELDS, r) for r in rows]

    def list_available_items(self, limit: int = 150) -> list[dict]:
        return [_row(ITEM_FIELDS, r) for r in self._run(AVAILABLE_ITEMS_SQL, limit=limit)]

    def get_item(self, item_id: str) -> dict | None:
        rows = self._run(GET_ITEM_SQL, id=item_id)
        return _row(ITEM_FIELDS, rows[0]) if rows else None

    def items_by_ids(self, ids: list[str]) -> dict[str, dict]:
        if not ids:
            return {}
        rows = self._run(ITEMS_BY_IDS_SQL, ids=list(ids))
        items = [_row(ITEM_FIELDS, r) for r in rows]
        return {i["id"]: i for i in items}

    def count_available_owned(self, ids: list[str]) -> int:
        if not ids:
            return 0
        return self._run(COUNT_AVAILABLE_OWNED_SQL, ids=list(ids))[0][0]

    def create_item(self, fields: dict[str, Any]) -> dict:
        params = {k: fields.get(k) for k in WRITABLE_ITEM_FIELDS}
        return _row(ITEM_FIELDS, self._run(CREATE_ITEM_SQL, **params)[0])

    def update_item(self, item_id: str, fields: dict[str, Any]) -> dict | None:
        params: dict[str, Any] = {"id": item_id}
        for k in WRITABLE_ITEM_FIELDS:
            params["set_" + k] = k in fields
            params[k] = fields.get(k)
        rows = self._run(UPDATE_ITEM_SQL, **params)
        return _row(ITEM_FIELDS, rows[0]) if rows else None

    def delete_item(self, item_id: str) -> dict | None:
        """Delete and return {"image_key"}; None if no such item for this user."""
        rows = self._run(DELETE_ITEM_SQL, id=item_id)
        return {"image_key": rows[0][0]} if rows else None

    # --- outfits -------------------------------------------------------------

    def list_outfits(self, saved: bool | None = None, limit: int = 100) -> list[dict]:
        rows = self._run(LIST_OUTFITS_SQL, saved=saved, limit=limit)
        return [_row(OUTFIT_FIELDS, r) for r in rows]

    def get_outfit(self, outfit_id: str) -> dict | None:
        rows = self._run(GET_OUTFIT_SQL, id=outfit_id)
        return _row(OUTFIT_FIELDS, rows[0]) if rows else None

    def set_outfit_saved(self, outfit_id: str, saved: bool) -> dict | None:
        rows = self._run(SET_OUTFIT_SAVED_SQL, id=outfit_id, saved=saved)
        return _row(OUTFIT_FIELDS, rows[0]) if rows else None

    def expand_outfits(self, outfits: list[dict]) -> list[dict]:
        """Attach this user's items to each outfit, in item_ids order."""
        ids = sorted({i for o in outfits for i in o["item_ids"]})
        by_id = self.items_by_ids(ids)
        return [{**o, "items": [by_id[i] for i in o["item_ids"] if i in by_id]} for o in outfits]

    # --- events --------------------------------------------------------------

    def record_event(
        self, client_event_id: str, type_: str, outfit_id: str, reason: str | None
    ) -> tuple[int, bool] | None:
        """Store a feedback event once. Returns (id, duplicate), or None if the
        outfit or the existing event belongs to someone else."""
        with transaction(self.conn):
            if not self._run(GET_OUTFIT_SQL, id=outfit_id):
                return None
            rows = self._run(
                INSERT_EVENT_SQL,
                client_event_id=client_event_id,
                type=type_,
                outfit_id=outfit_id,
                reason=reason,
            )
            if not rows:
                existing = self._run(FIND_EVENT_SQL, client_event_id=client_event_id)
                return (existing[0][0], True) if existing else None
            if type_ in ("save", "unsave"):
                self._run(SET_OUTFIT_SAVED_SQL, id=outfit_id, saved=type_ == "save")
            return rows[0][0], False

    # --- outfit requests (internal) -------------------------------------------

    def save_outfit_request(self, request: dict[str, Any], outfits: list[dict]) -> dict:
        """Ensure the user, check items, store the request and its outfits atomically.

        Raises LookupError if any item is missing, not this user's, or unavailable.
        """
        with transaction(self.conn):
            self.ensure_user(None)
            ids = sorted({i for o in outfits for i in o["item_ids"]})
            if ids and self.count_available_owned(ids) != len(ids):
                raise LookupError("Some items are missing, not yours, or unavailable.")
            weather = request.get("weather")
            req_id = self._run(
                INSERT_REQUEST_SQL,
                weather=None if weather is None else json.dumps(weather),
                occasion=request.get("occasion"),
                note=request.get("note"),
                model=request.get("model"),
                prompt_version=request.get("prompt_version"),
                latency_ms=request.get("latency_ms"),
                cost_usd=request.get("cost_usd"),
                fallback_used=bool(request.get("fallback_used", False)),
            )[0][0]
            saved = [
                _row(
                    OUTFIT_FIELDS,
                    self._run(
                        INSERT_OUTFIT_SQL,
                        request_id=str(req_id),
                        position=o["position"],
                        item_ids=list(o["item_ids"]),
                        reason=o.get("reason"),
                    )[0],
                )
                for o in outfits
            ]
            return {"request_id": str(req_id), "outfits": self.expand_outfits(saved)}
