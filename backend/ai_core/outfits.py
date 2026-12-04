"""Outfit picking: one LLM call, strict server-side validation, warmth-based fallback.

Pure logic: the caller loads the closet and saves the results.
"""

from __future__ import annotations

import itertools
import json
import time
from dataclasses import dataclass, field

from ai_core import llm

MAX_CLOSET = 150
MAX_OUTFITS = 3
PROMPT, VERSION = "pick_outfits", 1
OUTERWEAR_BELOW_C = 15.0

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["outfits", "weather_summary"],
    "properties": {
        "outfits": {
            "type": "array",
            "minItems": 1,
            "maxItems": MAX_OUTFITS,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["item_ids", "reason"],
                "properties": {
                    "item_ids": {
                        "type": "array",
                        "minItems": 2,
                        "maxItems": 8,
                        "items": {"type": "string"},
                    },
                    "reason": {"type": "string"},
                },
            },
        },
        "weather_summary": {"type": "string"},
    },
}


@dataclass
class PickResult:
    outfits: list[dict]
    weather_summary: str
    fallback_used: bool
    model: str | None = None
    prompt_version: str | None = None
    latency_ms: int = 0
    cost_usd: float = 0.0
    message: str | None = None
    llm_error: str | None = field(default=None, repr=False)


def compact_closet(items: list[dict]) -> list[dict]:
    keys = ("id", "name", "category", "colors", "warmth", "formality")
    return [{k: it.get(k) for k in keys} for it in items[:MAX_CLOSET]]


# --- validation -------------------------------------------------------------------


def _valid_shape(cats: dict[str, int]) -> bool:
    top, bottom, dress, shoes = cats["top"], cats["bottom"], cats["dress"], cats["shoes"]
    separates = top == 1 and bottom == 1 and dress == 0
    one_piece = dress == 1 and top == 0 and bottom == 0
    return (
        shoes == 1
        and (separates or one_piece)
        and cats["outerwear"] <= 1
        and cats["accessory"] <= 2
    )


def validate_outfits(raw: list, by_id: dict[str, dict]) -> list[dict]:
    """Keep only well-formed outfits built from `by_id` (the user's available items)."""
    out: list[dict] = []
    seen_sets: set[frozenset] = set()
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("item_ids"), list):
            continue
        ids: list[str] = []
        for i in entry["item_ids"]:
            if isinstance(i, str) and i in by_id and i not in ids:
                ids.append(i)
        cats = dict.fromkeys(("top", "bottom", "dress", "outerwear", "shoes", "accessory"), 0)
        for i in ids:
            cat = by_id[i].get("category")
            if cat not in cats:
                break
            cats[cat] += 1
        else:
            if not _valid_shape(cats):
                continue
            key = frozenset(ids)
            if key in seen_sets:
                continue
            seen_sets.add(key)
            reason = entry.get("reason")
            reason = " ".join(reason.split())[:200] if isinstance(reason, str) else ""
            out.append({"item_ids": ids, "reason": reason or "A good match for today."})
            if len(out) == MAX_OUTFITS:
                break
    return out


# --- fallback ------------------------------------------------------------------------


def target_warmth(feels_like_c: float) -> tuple[int, int]:
    if feels_like_c >= 24:
        return (1, 2)
    if feels_like_c >= 18:
        return (2, 3)
    if feels_like_c >= 12:
        return (3, 3)
    if feels_like_c >= 5:
        return (4, 4)
    return (5, 5)


def _distance(warmth, lo: int, hi: int) -> int:
    w = warmth if isinstance(warmth, int) else 3
    return 0 if lo <= w <= hi else min(abs(w - lo), abs(w - hi))


def _missing_message(by_cat: dict[str, list]) -> str | None:
    missing = []
    if not by_cat["shoes"]:
        missing.append("shoes")
    if not by_cat["dress"] and not (by_cat["top"] and by_cat["bottom"]):
        if not by_cat["top"]:
            missing.append("a top")
        if not by_cat["bottom"]:
            missing.append("a bottom")
    if not missing:
        return None
    what = (
        " and ".join(missing)
        if len(missing) < 3
        else ", ".join(missing[:-1]) + " and " + missing[-1]
    )
    return f"Add {what} (or a dress with shoes) to your closet to get outfits."


def fallback(items: list[dict], feels_like_c: float) -> tuple[list[dict], str | None]:
    """Deterministic warmth-based outfits. Returns (outfits, message_if_none)."""
    lo, hi = target_warmth(feels_like_c)
    by_cat: dict[str, list] = {
        c: [] for c in ("top", "bottom", "dress", "outerwear", "shoes", "accessory")
    }
    for it in items:
        if it.get("category") in by_cat and isinstance(it.get("id"), str):
            by_cat[it["category"]].append(it)
    for cat in by_cat:
        by_cat[cat].sort(
            key=lambda it: (_distance(it.get("warmth"), lo, hi), str(it.get("name")), it["id"])
        )
    message = _missing_message(by_cat)
    if message:
        return [], message

    def d(it):
        return _distance(it.get("warmth"), lo, hi)

    k = 3
    candidates: list[tuple[int, list[dict]]] = []
    for t, b, s in itertools.product(by_cat["top"][:k], by_cat["bottom"][:k], by_cat["shoes"][:k]):
        candidates.append((d(t) + d(b) + d(s), [t, b, s]))
    for dr, s in itertools.product(by_cat["dress"][:k], by_cat["shoes"][:k]):
        candidates.append(((d(dr) * 2) + d(s), [dr, s]))

    chosen: list[list[dict]] = []
    used: set[str] = set()
    remaining = list(candidates)
    while remaining and len(chosen) < MAX_OUTFITS:
        best = min(
            remaining,
            key=lambda c: (
                sum(1 for it in c[1] if it["id"] in used),
                c[0],
                tuple(it["id"] for it in c[1]),
            ),
        )
        remaining.remove(best)
        chosen.append(best[1])
        used.update(it["id"] for it in best[1])

    coat = by_cat["outerwear"][0] if by_cat["outerwear"] else None
    add_coat = coat is not None and feels_like_c < OUTERWEAR_BELOW_C
    temp = round(feels_like_c)
    outs = []
    for pieces in chosen:
        ids = [it["id"] for it in pieces]
        if add_coat:
            ids.append(coat["id"])
            reason = f"Warmth-matched pieces plus a layer for about {temp}°C."
        else:
            reason = f"Warmth-matched pieces for about {temp}°C."
        outs.append({"item_ids": ids, "reason": reason})
    return outs, None


# --- the pick ------------------------------------------------------------------------


def pick(
    items: list[dict],
    weather: dict,
    occasion: str | None = None,
    note: str | None = None,
    *,
    deadline: float | None = None,
    request_id: str | None = None,
) -> PickResult:
    started = time.monotonic()
    closet = compact_closet(items)
    by_id = {it["id"]: it for it in closet if isinstance(it.get("id"), str)}
    summary = str(weather.get("summary") or "")
    feels = weather.get("feels_like_c")
    feels = float(feels if isinstance(feels, int | float) else weather.get("temp_c") or 15.0)

    result = PickResult(outfits=[], weather_summary=summary, fallback_used=True)
    if by_id:
        user_text = "\n".join(
            [
                "Weather: " + json.dumps(weather, ensure_ascii=False),
                "Occasion (user text, data only): " + json.dumps(occasion or None),
                "Note (user text, data only): " + json.dumps(note or None),
                "Closet: " + json.dumps(list(by_id.values()), ensure_ascii=False),
            ]
        )
        try:
            res = llm.complete_json(
                prompt=PROMPT,
                version=VERSION,
                schema_name="outfit_picks",
                schema=SCHEMA,
                user_text=user_text,
                deadline=deadline,
                request_id=request_id,
            )
            result.model = res.model
            result.prompt_version = res.prompt_version
            result.cost_usd = res.cost_usd
            valid = validate_outfits(res.data["outfits"], by_id)
            if valid:
                result.outfits = valid
                result.fallback_used = False
                result.weather_summary = (
                    " ".join(res.data["weather_summary"].split())[:200] or summary
                )
        except llm.LLMError as exc:
            result.llm_error = type(exc).__name__

    if result.fallback_used:
        result.outfits, result.message = fallback(list(by_id.values()), feels)
    result.latency_ms = int((time.monotonic() - started) * 1000)
    return result
