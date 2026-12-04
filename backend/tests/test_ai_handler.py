import json
import uuid

import boto3
import pytest
from moto import mock_aws

from ai_core import fetch, llm, tags, weather
from functions.ai import handler as h

SUB = "user-a"
BUCKET = "closet-photos-test"
WEATHER = {
    "location": "San Francisco",
    "temp_c": 4.0,
    "feels_like_c": 2.0,
    "precip_probability": 10,
    "wind_kph": 5.0,
    "summary": "4°C (feels 2°C), dry",
}


def event(route_key, body=None, query=None, path_params=None, sub=SUB, headers=None):
    method, path = route_key.split(" ", 1)
    return {
        "routeKey": route_key,
        "rawPath": path,
        "headers": {"x-origin-verify": "origin-secret", **(headers or {})},
        "queryStringParameters": query,
        "pathParameters": path_params,
        "body": json.dumps(body) if body is not None else None,
        "requestContext": {
            "requestId": "req-1",
            "http": {"method": method, "path": path, "sourceIp": "203.0.113.9"},
            "authorizer": {"jwt": {"claims": {"sub": sub}}} if sub else {},
        },
    }


def body_of(resp):
    return json.loads(resp["body"]) if resp.get("body") else None


@pytest.fixture(autouse=True)
def env(monkeypatch):
    monkeypatch.setenv("ORIGIN_VERIFY_SECRET", "origin-secret")
    monkeypatch.setenv("PHOTO_BUCKET", BUCKET)
    monkeypatch.setenv("API_FUNCTION_NAME", "closet-api")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "ts")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.delenv("AI_DISABLED", raising=False)
    monkeypatch.setattr(h, "_s3_client", None)


@pytest.fixture
def s3():
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket=BUCKET)
        yield client


@pytest.fixture
def turnstile_ok(monkeypatch):
    seen = []

    def fake_verify(token, ip):
        seen.append((token, ip))
        return token == "good"

    monkeypatch.setattr(h.turnstile, "verify", fake_verify)
    return seen


def fake_tags(monkeypatch, fields=None, exc=None):
    calls = []

    def fake_tag_item(title, brand, color, image_bytes, ctype, **kw):
        calls.append((title, brand, color, image_bytes, ctype))
        if exc:
            raise exc
        return tags.TagResult(
            fields=fields
            or {
                "name": "Grey sweater",
                "category": "top",
                "colors": ["#8a8d91"],
                "warmth": 4,
                "formality": 2,
                "brand": None,
            },
            model="m",
            prompt_version="tag_item.v1",
            cost_usd=0.0,
            latency_ms=3,
        )

    monkeypatch.setattr(h.tags, "tag_item", fake_tag_item)
    return calls


# --- plumbing ---------------------------------------------------------------------


def test_origin_required():
    resp = h.handler(event("GET /weather", headers={"x-origin-verify": "wrong"}), None)
    assert resp["statusCode"] == 403


def test_user_required():
    resp = h.handler(event("GET /weather", sub=None), None)
    assert resp["statusCode"] == 401


def test_unknown_route():
    resp = h.handler(event("GET /nope"), None)
    assert resp["statusCode"] == 404
    assert body_of(resp)["error"]["request_id"] == "req-1"


def test_unexpected_error_is_internal(monkeypatch):
    def boom(**kw):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(h.weather, "get_weather", boom)
    resp = h.handler(event("GET /weather", query={"city": "SF"}), None)
    assert resp["statusCode"] == 500
    assert "secret detail" not in resp["body"]


# --- GET /weather -------------------------------------------------------------------


def test_weather_by_coords(monkeypatch):
    seen = {}

    def fake(**kw):
        seen.update(kw)
        return WEATHER

    monkeypatch.setattr(h.weather, "get_weather", fake)
    resp = h.handler(event("GET /weather", query={"lat": "37.77", "lon": "-122.42"}), None)
    assert resp["statusCode"] == 200 and body_of(resp) == WEATHER
    assert seen == {"lat": 37.77, "lon": -122.42, "city": None}


@pytest.mark.parametrize(
    "query",
    [None, {"lat": "100", "lon": "0"}, {"lat": "x", "lon": "1"}, {"lat": "1"}, {"city": "a" * 101}],
)
def test_weather_validation(query):
    resp = h.handler(event("GET /weather", query=query), None)
    assert resp["statusCode"] == 400
    assert body_of(resp)["error"]["code"] == "validation_failed"


def test_weather_errors(monkeypatch):
    def not_found(**kw):
        raise weather.CityNotFound("x")

    def down(**kw):
        raise weather.WeatherError("x")

    monkeypatch.setattr(h.weather, "get_weather", not_found)
    assert h.handler(event("GET /weather", query={"city": "Zz"}), None)["statusCode"] == 404
    monkeypatch.setattr(h.weather, "get_weather", down)
    resp = h.handler(event("GET /weather", query={"city": "Zz"}), None)
    assert resp["statusCode"] == 502 and body_of(resp)["error"]["code"] == "upstream_failed"


# --- POST /imports ------------------------------------------------------------------

PRODUCT_HTML = """
<script type="application/ld+json">
{"@type":"Product","name":"Slim Fit Jeans","brand":"Denim Co","color":"Navy",
 "image":"/img/jeans.jpg"}
</script>
"""


@pytest.fixture
def store(monkeypatch):
    state = {"html": PRODUCT_HTML, "image": (b"\xff\xd8\xff", "image/jpeg"), "seen": []}

    def fake_fetch_html(url, deadline=None):
        state["seen"].append(url)
        state["html_deadline"] = deadline
        if isinstance(state["html"], Exception):
            raise state["html"]
        return fetch.Page(url=url, html=state["html"])

    def fake_fetch_image(url, deadline=None):
        state["seen"].append(url)
        state["image_deadline"] = deadline
        if isinstance(state["image"], Exception):
            raise state["image"]
        return state["image"]

    monkeypatch.setattr(h.fetch, "fetch_html", fake_fetch_html)
    monkeypatch.setattr(h.fetch, "fetch_image", fake_fetch_image)
    return state


def import_event(url="https://store.example/p/1", token="good"):  # noqa: S107
    return event("POST /imports", body={"url": url, "turnstile_token": token})


def test_import_returns_draft_and_stores_image(s3, turnstile_ok, store, monkeypatch):
    calls = fake_tags(monkeypatch)
    resp = h.handler(import_event(), None)
    assert resp["statusCode"] == 200, resp
    d = body_of(resp)
    assert d["tag_source"] == "link"
    assert d["source_url"] == "https://store.example/p/1"
    assert d["name"] == "Grey sweater" and d["category"] == "top"
    assert d["brand"] == "Denim Co"  # parsed brand fills in a null LLM brand
    assert d["image_key"].startswith(f"uploads/{SUB}/") and d["image_key"].endswith(".jpg")
    uuid.UUID(d["image_key"].split("/")[-1].split(".")[0])
    assert d["image_url"].startswith("https://")
    assert set(d) == {
        "name",
        "category",
        "colors",
        "warmth",
        "formality",
        "brand",
        "source_url",
        "image_key",
        "image_url",
        "tag_source",
    }
    obj = s3.get_object(Bucket=BUCKET, Key=d["image_key"])
    assert obj["Body"].read() == b"\xff\xd8\xff" and obj["ContentType"] == "image/jpeg"
    assert store["seen"][1] == "https://store.example/img/jeans.jpg"
    assert calls[0][0] == "Slim Fit Jeans" and calls[0][3] == b"\xff\xd8\xff"
    assert turnstile_ok == [("good", None)]  # no cf-connecting-ip: omit remoteip


def test_import_llm_failure_still_returns_draft(s3, turnstile_ok, store, monkeypatch):
    fake_tags(monkeypatch, exc=llm.LLMError("down"))
    d = body_of(h.handler(import_event(), None))
    assert d["name"] == "Slim Fit Jeans"
    assert d["category"] == "bottom"
    assert d["warmth"] == 3 and d["formality"] == 2
    assert d["colors"] == ["#1f2a44"]
    assert d["brand"] == "Denim Co"


def test_import_ai_disabled_still_returns_draft(s3, turnstile_ok, store, monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "true")
    resp = h.handler(import_event(), None)
    assert resp["statusCode"] == 200
    assert body_of(resp)["category"] == "bottom"


def test_import_image_failure_returns_draft_without_image(s3, turnstile_ok, store, monkeypatch):
    fake_tags(monkeypatch)
    store["image"] = fetch.NotImage("svg")
    d = body_of(h.handler(import_event(), None))
    assert d["image_key"] is None and d["image_url"] is None


def test_import_turnstile_failed(s3, turnstile_ok, store):
    resp = h.handler(import_event(token="bad"), None)
    assert resp["statusCode"] == 400
    assert body_of(resp)["error"]["code"] == "turnstile_failed"
    assert store["seen"] == []


@pytest.mark.parametrize(
    "exc,status,code",
    [
        (fetch.UnsafeURL("x"), 400, "unsafe_url"),
        (fetch.Blocked("x"), 422, "import_blocked"),
        (fetch.NotHTML("x"), 422, "not_a_product"),
        (fetch.TooLarge("x"), 502, "upstream_failed"),
        (fetch.FetchTimeout("x"), 502, "upstream_failed"),
        (fetch.FetchFailed("x"), 502, "upstream_failed"),
    ],
)
def test_import_fetch_errors(s3, turnstile_ok, store, exc, status, code):
    store["html"] = exc
    resp = h.handler(import_event(), None)
    assert resp["statusCode"] == status
    err = body_of(resp)["error"]
    assert err["code"] == code
    if code == "import_blocked":
        assert "photo" in err["message"].lower()


def test_import_not_a_product(s3, turnstile_ok, store):
    store["html"] = "<html><title>Blog</title></html>"
    resp = h.handler(import_event(), None)
    assert resp["statusCode"] == 422
    assert body_of(resp)["error"]["code"] == "not_a_product"


@pytest.mark.parametrize("url", [None, "", 5, "https://x.example/" + "a" * 2100])
def test_import_validation(s3, turnstile_ok, store, url):
    resp = h.handler(import_event(url=url), None)
    assert resp["statusCode"] == 400
    assert body_of(resp)["error"]["code"] == "validation_failed"


def test_import_writes_nothing_to_db(s3, turnstile_ok, store, monkeypatch):
    fake_tags(monkeypatch)
    called = []
    monkeypatch.setattr(h.internal, "call", lambda *a, **k: called.append(a))
    h.handler(import_event(), None)
    assert called == []


# --- POST /uploads/{upload_id}/tags -------------------------------------------------------


def tags_event(upload_id, sub=SUB):
    return event(
        "POST /uploads/{upload_id}/tags",
        body={},
        path_params={"upload_id": upload_id},
        sub=sub,
    )


def test_photo_tags(s3, monkeypatch):
    uid = str(uuid.uuid4())
    key = f"uploads/{SUB}/{uid}.png"
    s3.put_object(Bucket=BUCKET, Key=key, Body=b"\x89PNG", ContentType="image/png")
    calls = fake_tags(monkeypatch)
    resp = h.handler(tags_event(uid), None)
    assert resp["statusCode"] == 200, resp
    d = body_of(resp)
    assert d["tag_source"] == "photo" and d["image_key"] == key
    assert d["source_url"] is None and d["image_url"].startswith("https://")
    assert calls[0][3] == b"\x89PNG" and calls[0][4] == "image/png"


def test_photo_draft_matches_link_draft_shape(s3, turnstile_ok, store, monkeypatch):
    fake_tags(monkeypatch)
    uid = str(uuid.uuid4())
    s3.put_object(Bucket=BUCKET, Key=f"uploads/{SUB}/{uid}.jpg", Body=b"x")
    photo = body_of(h.handler(tags_event(uid), None))
    link = body_of(h.handler(import_event(), None))
    assert set(photo) == set(link)


def test_other_users_upload_is_not_found(s3, monkeypatch):
    uid = str(uuid.uuid4())
    s3.put_object(Bucket=BUCKET, Key=f"uploads/user-b/{uid}.jpg", Body=b"x")
    fake_tags(monkeypatch)
    resp = h.handler(tags_event(uid, sub=SUB), None)
    assert resp["statusCode"] == 404


def test_upload_id_must_be_uuid(s3):
    for bad in ["../user-b/x", "abc", "*"]:
        resp = h.handler(tags_event(bad), None)
        assert resp["statusCode"] == 400


def test_photo_tags_ai_errors(s3, monkeypatch):
    uid = str(uuid.uuid4())
    s3.put_object(Bucket=BUCKET, Key=f"uploads/{SUB}/{uid}.jpg", Body=b"x")
    fake_tags(monkeypatch, exc=llm.AIDisabled("off"))
    resp = h.handler(tags_event(uid), None)
    assert resp["statusCode"] == 503 and body_of(resp)["error"]["code"] == "ai_disabled"
    fake_tags(monkeypatch, exc=llm.LLMError("x"))
    resp = h.handler(tags_event(uid), None)
    assert resp["statusCode"] == 502 and body_of(resp)["error"]["code"] == "upstream_failed"


# --- POST /outfits --------------------------------------------------------------------


def closet_item(id_, category, warmth, name):
    return {
        "id": id_,
        "name": name,
        "category": category,
        "colors": ["#000000"],
        "warmth": warmth,
        "formality": 2,
        "brand": None,
        "image_url": f"https://img/{id_}",
        "availability": "available",
    }


CLOSET = [
    closet_item("11111111-0000-0000-0000-000000000001", "top", 1, "Tank top"),
    closet_item("11111111-0000-0000-0000-000000000002", "top", 4, "Hoodie"),
    closet_item("11111111-0000-0000-0000-000000000003", "bottom", 3, "Jeans"),
    closet_item("11111111-0000-0000-0000-000000000004", "shoes", 4, "Boots"),
    closet_item("11111111-0000-0000-0000-000000000005", "shoes", 1, "Sandals"),
]


@pytest.fixture
def api(monkeypatch):
    state = {"calls": [], "items": CLOSET, "timeouts": []}

    def fake_call(action, payload, request_id, **kw):
        state["calls"].append((action, payload, request_id))
        state["timeouts"].append(kw.get("timeout"))
        if action == "list_available_items":
            return {"items": state["items"]}
        if action == "save_outfit_request":
            return {
                "request_id": "rq-1",
                "outfits": [
                    {
                        "id": f"o{o['position']}",
                        "request_id": "rq-1",
                        "position": o["position"],
                        "item_ids": o["item_ids"],
                        "reason": o["reason"],
                        "saved": False,
                        "created_at": "2026-12-04T18:00:00Z",
                    }
                    for o in payload["outfits"]
                ],
            }
        raise AssertionError(action)

    monkeypatch.setattr(h.internal, "call", fake_call)
    monkeypatch.setattr(h.weather, "get_weather", lambda **kw: WEATHER)
    return state


def outfits_event(**over):
    body = {"lat": 37.77, "lon": -122.42, "occasion": "class", "note": None}
    body["turnstile_token"] = "good"
    body.update(over)
    return event("POST /outfits", body=body)


def test_outfits_with_llm(turnstile_ok, api, monkeypatch):
    ids = [CLOSET[1]["id"], CLOSET[2]["id"], CLOSET[3]["id"]]

    def fake_complete(**kw):
        return llm.LLMResult(
            data={
                "outfits": [{"item_ids": ids + ["invented"], "reason": "Warm."}],
                "weather_summary": "Cold.",
            },
            model="m1",
            prompt_version="pick_outfits.v1",
            prompt_tokens=1,
            completion_tokens=1,
            cost_usd=0.002,
            latency_ms=10,
        )

    monkeypatch.setattr(llm, "complete_json", fake_complete)
    resp = h.handler(outfits_event(), None)
    assert resp["statusCode"] == 200, resp
    b = body_of(resp)
    assert b["request_id"] == "rq-1" and b["fallback_used"] is False
    assert b["weather"] == WEATHER
    assert len(b["outfits"]) == 1
    o = b["outfits"][0]
    assert o["item_ids"] == ids and [i["name"] for i in o["items"]] == ["Hoodie", "Jeans", "Boots"]
    assert "invented" not in json.dumps(b)
    action, payload, rid = api["calls"][1]
    assert action == "save_outfit_request" and rid == "req-1"
    assert payload["user_sub"] == SUB
    req = payload["request"]
    assert req["model"] == "m1" and req["prompt_version"] == "pick_outfits.v1"
    assert req["fallback_used"] is False and req["cost_usd"] == 0.002
    assert req["occasion"] == "class" and req["weather"] == WEATHER
    assert isinstance(req["latency_ms"], int)
    assert payload["outfits"] == [{"position": 1, "item_ids": ids, "reason": "Warm."}]
    assert api["calls"][0] == ("list_available_items", {"user_sub": SUB}, "req-1")


def test_outfits_with_ai_disabled_uses_fallback(turnstile_ok, api, monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "true")
    resp = h.handler(outfits_event(), None)
    assert resp["statusCode"] == 200
    b = body_of(resp)
    assert b["fallback_used"] is True and b["outfits"]
    names = [i["name"] for i in b["outfits"][0]["items"]]
    assert names == ["Hoodie", "Jeans", "Boots"]
    assert api["calls"][1][1]["request"]["fallback_used"] is True


def test_outfits_empty_closet_message(turnstile_ok, api, monkeypatch):
    monkeypatch.setenv("AI_DISABLED", "true")
    api["items"] = [CLOSET[0]]
    b = body_of(h.handler(outfits_event(), None))
    assert b["outfits"] == [] and "bottom" in b["message"]


def test_outfits_turnstile_failed(turnstile_ok, api):
    resp = h.handler(outfits_event(turnstile_token="bad"), None)
    assert resp["statusCode"] == 400 and api["calls"] == []


@pytest.mark.parametrize(
    "over",
    [
        {"lat": None, "lon": None, "city": None},
        {"occasion": "x" * 41},
        {"note": "x" * 201},
        {"lat": 91},
        {"lat": True},
    ],
)
def test_outfits_validation(turnstile_ok, api, over):
    resp = h.handler(outfits_event(**over), None)
    assert resp["statusCode"] == 400
    assert body_of(resp)["error"]["code"] == "validation_failed"


def test_outfits_by_city(turnstile_ok, api, monkeypatch):
    seen = {}

    def fake(**kw):
        seen.update(kw)
        return WEATHER

    monkeypatch.setenv("AI_DISABLED", "true")
    monkeypatch.setattr(h.weather, "get_weather", fake)
    resp = h.handler(outfits_event(lat=None, lon=None, city="San Francisco"), None)
    assert resp["statusCode"] == 200
    assert seen["city"] == "San Francisco"


def test_outfits_empty_still_answers_if_save_fails(turnstile_ok, monkeypatch):
    def fake_call(action, payload, request_id, **kw):
        if action == "list_available_items":
            return {"items": []}
        raise h.ApiError(502, "upstream_failed", "x")

    monkeypatch.setenv("AI_DISABLED", "true")
    monkeypatch.setattr(h.internal, "call", fake_call)
    monkeypatch.setattr(h.weather, "get_weather", lambda **kw: WEATHER)
    resp = h.handler(outfits_event(), None)
    assert resp["statusCode"] == 200
    b = body_of(resp)
    assert b["outfits"] == [] and b["request_id"] is None and b["message"]


def test_outfits_save_failure_with_outfits_is_502(turnstile_ok, monkeypatch):
    def fake_call(action, payload, request_id, **kw):
        if action == "list_available_items":
            return {"items": CLOSET}
        raise h.ApiError(502, "upstream_failed", "x")

    monkeypatch.setenv("AI_DISABLED", "true")
    monkeypatch.setattr(h.internal, "call", fake_call)
    monkeypatch.setattr(h.weather, "get_weather", lambda **kw: WEATHER)
    assert h.handler(outfits_event(), None)["statusCode"] == 502


# --- time budget (API Gateway cuts integrations at 30 s) -------------------------------


class Ctx:
    def __init__(self, remaining_ms):
        self.remaining_ms = remaining_ms

    def get_remaining_time_in_millis(self):
        return self.remaining_ms


@pytest.fixture
def clock(monkeypatch):
    state = {"t": 1000.0}
    monkeypatch.setattr(h.time, "monotonic", lambda: state["t"])
    return state


def fake_pick(monkeypatch, clock, advance):
    seen = {}

    def pick(items, wx, occasion, note, *, deadline=None, request_id=None):
        seen["deadline"] = deadline
        clock["t"] += advance
        return h.outfits.PickResult(
            outfits=[
                {"item_ids": [CLOSET[1]["id"], CLOSET[2]["id"], CLOSET[3]["id"]], "reason": "r"}
            ],
            weather_summary="s",
            fallback_used=False,
            model="m",
            prompt_version="pick_outfits.v1",
        )

    monkeypatch.setattr(h.outfits, "pick", pick)
    return seen


def test_outfits_llm_deadline_capped_at_18s(turnstile_ok, api, clock, monkeypatch):
    seen = fake_pick(monkeypatch, clock, advance=1)
    h.handler(outfits_event(), Ctx(29_000))
    assert seen["deadline"] == pytest.approx(1018.0)


def test_outfits_llm_deadline_reserves_8s_for_save(turnstile_ok, api, clock, monkeypatch):
    seen = fake_pick(monkeypatch, clock, advance=1)
    h.handler(outfits_event(), Ctx(20_000))  # budget ends at 1000 + 18.5
    assert seen["deadline"] == pytest.approx(1010.5)


def test_outfits_save_gets_remaining_budget(turnstile_ok, api, clock, monkeypatch):
    fake_pick(monkeypatch, clock, advance=10)
    resp = h.handler(outfits_event(), Ctx(29_000))
    assert resp["statusCode"] == 200
    assert [c[0] for c in api["calls"]] == ["list_available_items", "save_outfit_request"]
    assert api["timeouts"][0] == pytest.approx(26.0)  # 27 s budget - 1 s
    assert api["timeouts"][1] == pytest.approx(16.0)  # 17 s left - 1 s


def test_outfits_save_skipped_when_under_3s_left(turnstile_ok, api, clock, monkeypatch, capsys):
    fake_pick(monkeypatch, clock, advance=24.5)  # 2.5 s left of 27 s
    resp = h.handler(outfits_event(), Ctx(29_000))
    assert resp["statusCode"] == 200
    b = body_of(resp)
    assert b["request_id"] is None and len(b["outfits"]) == 1
    assert b["outfits"][0]["items"]
    assert [c[0] for c in api["calls"]] == ["list_available_items"]
    assert '"outfit_save_skipped"' in capsys.readouterr().out


def test_imports_pass_request_deadline_to_fetch(s3, turnstile_ok, store, clock, monkeypatch):
    fake_tags(monkeypatch)
    h.handler(import_event(), Ctx(29_000))
    assert store["html_deadline"] == pytest.approx(1027.0)
    assert store["image_deadline"] == pytest.approx(1027.0)


def test_turnstile_uses_cf_connecting_ip(s3, turnstile_ok, store, monkeypatch):
    fake_tags(monkeypatch)
    ev = import_event()
    ev["headers"]["CF-Connecting-IP"] = "198.51.100.7"
    h.handler(ev, None)
    assert turnstile_ok[-1] == ("good", "198.51.100.7")
