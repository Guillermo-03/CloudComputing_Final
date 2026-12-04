import pytest

from ai_core import llm, tags


def fake_result(data):
    return llm.LLMResult(
        data=data,
        model="m",
        prompt_version="tag_item.v1",
        prompt_tokens=1,
        completion_tokens=1,
        cost_usd=0.0,
        latency_ms=5,
    )


def test_tag_item_normalizes_and_sends_image(monkeypatch):
    seen = {}

    def fake_complete(**kw):
        seen.update(kw)
        llm.validate(
            {
                "name": "x",
                "category": "top",
                "colors": ["#ABCDEF"],
                "warmth": 1,
                "formality": 1,
                "brand": None,
            },
            kw["schema"],
        )
        return fake_result(
            {
                "name": "  Grey   sweater ",
                "category": "top",
                "colors": ["#8A8D91", "#8a8d91", "#FFFFFF"],
                "warmth": 4,
                "formality": 2,
                "brand": "  ",
            }
        )

    monkeypatch.setattr(tags.llm, "complete_json", fake_complete)
    out = tags.tag_item("Merino Sweater", "Northfield", "Grey", b"img", "image/jpeg")
    assert out.fields == {
        "name": "Grey sweater",
        "category": "top",
        "colors": ["#8a8d91", "#ffffff"],
        "warmth": 4,
        "formality": 2,
        "brand": None,
    }
    assert out.prompt_version == "tag_item.v1"
    assert seen["image"] == (b"img", "image/jpeg")
    assert seen["prompt"] == "tag_item" and seen["version"] == 1
    assert "Merino Sweater" in seen["user_text"] and "Northfield" in seen["user_text"]


def test_no_image(monkeypatch):
    seen = {}

    def fake_complete(**kw):
        seen.update(kw)
        return fake_result(
            {
                "name": "Belt",
                "category": "accessory",
                "colors": ["#000000"],
                "warmth": 1,
                "formality": 3,
                "brand": "Acme",
            }
        )

    monkeypatch.setattr(tags.llm, "complete_json", fake_complete)
    out = tags.tag_item("Belt", None, None, None, None)
    assert seen["image"] is None
    assert out.fields["brand"] == "Acme"


def test_long_name_truncated_and_empty_name_rejected(monkeypatch):
    data = {
        "name": "x" * 200,
        "category": "top",
        "colors": ["#000000"],
        "warmth": 1,
        "formality": 1,
        "brand": "b" * 100,
    }
    monkeypatch.setattr(tags.llm, "complete_json", lambda **kw: fake_result(dict(data)))
    out = tags.tag_item("t", None, None, None, None)
    assert len(out.fields["name"]) == 80 and len(out.fields["brand"]) == 60
    data["name"] = "   "
    with pytest.raises(llm.LLMError):
        tags.tag_item("t", None, None, None, None)


@pytest.mark.parametrize(
    "title,expected",
    [
        ("Slim Fit Selvedge Jeans", "bottom"),
        ("Trail Runner Sneaker", "shoes"),
        ("Wool Overcoat", "outerwear"),
        ("Floral Midi Dress", "dress"),
        ("Leather Belt", "accessory"),
        ("Merino Crewneck Sweater", "top"),
        ("Mystery Thing", "top"),
    ],
)
def test_guess_category(title, expected):
    assert tags.guess_category(title) == expected


def test_default_fields_from_page():
    out = tags.default_fields("Merino Sweater", "Northfield", "Heather Grey")
    assert out == {
        "name": "Merino Sweater",
        "category": "top",
        "colors": ["#808080"],
        "warmth": 3,
        "formality": 2,
        "brand": "Northfield",
    }
    assert tags.default_fields("Jeans", None, "Navy blue")["colors"] == ["#1f2a44"]
