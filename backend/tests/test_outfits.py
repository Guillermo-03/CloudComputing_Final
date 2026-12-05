import pytest

from ai_core import llm, outfits


def item(id_, category, warmth=3, formality=2, name=None, colors=None):
    return {
        "id": id_,
        "name": name or id_,
        "category": category,
        "colors": colors or ["#000000"],
        "warmth": warmth,
        "formality": formality,
        "brand": "x",
        "image_url": "https://img/" + id_,
        "availability": "available",
    }


CLOSET = [
    item("tank", "top", 1, name="Tank top"),
    item("tee", "top", 2, name="T-shirt"),
    item("hoodie", "top", 4, name="Hoodie"),
    item("shorts", "bottom", 1, name="Shorts"),
    item("jeans", "bottom", 3, name="Jeans"),
    item("sandals", "shoes", 1, name="Sandals"),
    item("boots", "shoes", 4, name="Boots"),
    item("parka", "outerwear", 5, name="Parka"),
    item("windbreaker", "outerwear", 2, name="Windbreaker"),
    item("sundress", "dress", 1, name="Sundress"),
    item("scarf", "accessory", 4),
    item("cap", "accessory", 1),
    item("watch", "accessory", 2),
]

COLD = {"feels_like_c": 2.0, "temp_c": 4.0, "summary": "4°C (feels 2°C), dry"}
HOT = {"feels_like_c": 30.0, "temp_c": 31.0, "summary": "31°C (feels 30°C), dry"}


def fake_llm(monkeypatch, data=None, exc=None):
    calls = []

    def fake_complete(**kw):
        calls.append(kw)
        if exc:
            raise exc
        return llm.LLMResult(
            data=data,
            model="m",
            prompt_version="pick_outfits.v1",
            prompt_tokens=10,
            completion_tokens=5,
            cost_usd=0.001,
            latency_ms=42,
        )

    monkeypatch.setattr(outfits.llm, "complete_json", fake_complete)
    return calls


# --- validation -------------------------------------------------------------------


def test_invented_ids_are_dropped():
    by_id = {i["id"]: i for i in CLOSET}
    raw = [{"item_ids": ["hoodie", "jeans", "boots", "made-up-id"], "reason": "warm"}]
    out = outfits.validate_outfits(raw, by_id)
    assert out == [{"item_ids": ["hoodie", "jeans", "boots"], "reason": "warm"}]


def test_missing_slots_dropped():
    by_id = {i["id"]: i for i in CLOSET}
    raw = [
        {"item_ids": ["hoodie", "jeans"], "reason": "no shoes"},
        {"item_ids": ["hoodie", "boots"], "reason": "no bottom"},
        {"item_ids": ["sundress"], "reason": "no shoes"},
        {"item_ids": ["sundress", "jeans", "boots"], "reason": "dress plus bottom"},
        {"item_ids": ["hoodie", "jeans", "boots", "parka", "windbreaker"], "reason": "2 coats"},
        {"item_ids": ["tee", "jeans", "boots", "scarf", "cap", "watch"], "reason": "3 acc"},
        {"item_ids": ["tee", "tank", "jeans", "boots"], "reason": "2 tops"},
        {"item_ids": ["sundress", "sandals", "cap"], "reason": "ok dress"},
    ]
    out = outfits.validate_outfits(raw, by_id)
    assert [o["reason"] for o in out] == ["ok dress"]


def test_duplicate_items_and_outfits_deduped():
    by_id = {i["id"]: i for i in CLOSET}
    raw = [
        {"item_ids": ["tee", "tee", "jeans", "boots"], "reason": "a"},
        {"item_ids": ["jeans", "boots", "tee"], "reason": "same set"},
        {"item_ids": ["hoodie", "jeans", "boots", "parka", "scarf", "cap"], "reason": "b"},
    ]
    out = outfits.validate_outfits(raw, by_id)
    assert out == [
        {"item_ids": ["tee", "jeans", "boots"], "reason": "a"},
        {"item_ids": ["hoodie", "jeans", "boots", "parka", "scarf", "cap"], "reason": "b"},
    ]


def test_compact_closet_caps_at_150_and_keeps_only_needed_fields():
    many = [item(f"i{n}", "top") for n in range(200)]
    out = outfits.compact_closet(many)
    assert len(out) == 150
    assert set(out[0]) == {"id", "name", "category", "colors", "warmth", "formality"}


# --- pick with the LLM ---------------------------------------------------------------


def test_pick_uses_valid_llm_outfits(monkeypatch):
    calls = fake_llm(
        monkeypatch,
        {
            "outfits": [
                {"item_ids": ["hoodie", "jeans", "boots", "parka"], "reason": "Warm layers."},
                {"item_ids": ["fake", "jeans"], "reason": "bad"},
            ],
            "weather_summary": "Cold and dry.",
        },
    )
    res = outfits.pick(CLOSET, COLD, occasion="class", note="comfy")
    assert res.fallback_used is False
    assert res.outfits == [
        {"item_ids": ["hoodie", "jeans", "boots", "parka"], "reason": "Warm layers."}
    ]
    assert res.weather_summary == "Cold and dry."
    assert res.model == "m" and res.prompt_version == "pick_outfits.v1"
    assert res.cost_usd == 0.001
    text = calls[0]["user_text"]
    assert "class" in text and "comfy" in text and "hoodie" in text


def test_llm_failure_uses_fallback(monkeypatch):
    fake_llm(monkeypatch, exc=llm.LLMError("boom"))
    res = outfits.pick(CLOSET, COLD)
    assert res.fallback_used is True
    assert 1 <= len(res.outfits) <= 3
    assert res.weather_summary == COLD["summary"]


def test_ai_disabled_uses_fallback(monkeypatch):
    fake_llm(monkeypatch, exc=llm.AIDisabled("off"))
    res = outfits.pick(CLOSET, HOT)
    assert res.fallback_used is True and res.outfits


def test_nothing_valid_from_llm_uses_fallback(monkeypatch):
    fake_llm(
        monkeypatch,
        {"outfits": [{"item_ids": ["x", "y"], "reason": "r"}], "weather_summary": "s"},
    )
    res = outfits.pick(CLOSET, COLD)
    assert res.fallback_used is True and res.outfits


# --- fallback -------------------------------------------------------------------------


@pytest.mark.parametrize(
    "feels,expected",
    [(30, (1, 2)), (24, (1, 2)), (20, (2, 3)), (18, (2, 3)), (15, (3, 3)), (12, (3, 3))]
    + [(8, (4, 4)), (5, (4, 4)), (4.9, (5, 5)), (-10, (5, 5))],
)
def test_target_warmth(feels, expected):
    assert outfits.target_warmth(feels) == expected


def test_cold_weather_picks_warm_pieces():
    outs, message = outfits.fallback(CLOSET, feels_like_c=2.0)
    assert message is None
    first = outs[0]["item_ids"]
    assert {"hoodie", "jeans", "boots"} <= set(first)
    assert "parka" in first  # outerwear below 15°C
    assert "tank" not in first and "sandals" not in first
    assert 1 <= len(outs) <= 3
    assert len({frozenset(o["item_ids"]) for o in outs}) == len(outs)
    by_id = {i["id"]: i for i in CLOSET}
    assert outfits.validate_outfits(outs, by_id) == outs
    assert all(o["reason"] for o in outs)


def test_hot_weather_picks_light_pieces_without_outerwear():
    outs, _ = outfits.fallback(CLOSET, feels_like_c=30.0)
    first = set(outs[0]["item_ids"])
    assert "parka" not in first and "windbreaker" not in first
    assert "hoodie" not in first and "boots" not in first


def test_fallback_is_deterministic():
    assert outfits.fallback(CLOSET, 10.0) == outfits.fallback(list(reversed(CLOSET)), 10.0)


def test_missing_category_message(monkeypatch):
    fake_llm(monkeypatch, exc=llm.LLMError("x"))
    closet = [item("tee", "top"), item("jeans", "bottom")]
    res = outfits.pick(closet, COLD)
    assert res.outfits == []
    assert "shoes" in res.message
    outs, msg = outfits.fallback([item("boots", "shoes"), item("tee", "top")], 10)
    assert outs == [] and "bottom" in msg


def test_empty_closet_skips_llm(monkeypatch):
    calls = fake_llm(monkeypatch, exc=llm.LLMError("x"))
    res = outfits.pick([], COLD)
    assert res.outfits == [] and res.message
    assert calls == []
