import io
import urllib.error
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from ai_core import weather

FIX = Path(__file__).parent / "fixtures" / "weather"


class FakeResp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


@pytest.fixture
def http(monkeypatch):
    """routes: host -> fixture name or exception. Captures requested URLs."""
    routes, seen = {}, []

    def fake_urlopen(req, timeout=None):
        url = req.full_url if hasattr(req, "full_url") else req
        seen.append({"url": url, "timeout": timeout})
        out = routes[urlsplit(url).hostname]
        if isinstance(out, BaseException):
            raise out
        return FakeResp((FIX / out).read_bytes())

    monkeypatch.setattr(weather, "urlopen", fake_urlopen)
    return routes, seen


def test_forecast_by_coordinates(http):
    routes, seen = http
    routes["api.open-meteo.com"] = "forecast_rainy.json"
    w = weather.get_weather(lat=37.77, lon=-122.42)
    assert w == {
        "location": "37.77, -122.42",
        "temp_c": 12.4,
        "feels_like_c": 10.1,
        "precip_probability": 60,
        "wind_kph": 18.0,
        "summary": "12°C (feels 10°C), rain likely, breezy",
    }
    q = parse_qs(urlsplit(seen[0]["url"]).query)
    assert q["latitude"] == ["37.77"] and q["longitude"] == ["-122.42"]
    assert q["current"] == ["temperature_2m,apparent_temperature,wind_speed_10m"]
    assert q["daily"] == ["precipitation_probability_max"]
    assert q["timezone"] == ["auto"] and q["forecast_days"] == ["1"]
    assert seen[0]["timeout"] == 4


def test_hot_and_dry_with_null_precip(http):
    routes, _ = http
    routes["api.open-meteo.com"] = "forecast_hot.json"
    w = weather.get_weather(lat=33.44, lon=-112.07)
    assert w["precip_probability"] == 0
    assert w["summary"] == "39°C (feels 37°C), dry"


def test_city_lookup(http):
    routes, seen = http
    routes["geocoding-api.open-meteo.com"] = "geocode_sf.json"
    routes["api.open-meteo.com"] = "forecast_rainy.json"
    w = weather.get_weather(city="San Francisco")
    assert w["location"] == "San Francisco"
    q = parse_qs(urlsplit(seen[0]["url"]).query)
    assert q["name"] == ["San Francisco"] and q["count"] == ["1"]
    q2 = parse_qs(urlsplit(seen[1]["url"]).query)
    assert q2["latitude"] == ["37.77493"]


def test_city_not_found(http):
    routes, _ = http
    routes["geocoding-api.open-meteo.com"] = "geocode_empty.json"
    with pytest.raises(weather.CityNotFound):
        weather.get_weather(city="Nowhereville")


def test_timeout_raises_weather_error(http):
    routes, _ = http
    routes["api.open-meteo.com"] = TimeoutError("slow")
    with pytest.raises(weather.WeatherError):
        weather.get_weather(lat=1, lon=2)


def test_http_error_raises_weather_error(http):
    routes, _ = http
    routes["api.open-meteo.com"] = urllib.error.HTTPError("u", 500, "x", {}, io.BytesIO())
    with pytest.raises(weather.WeatherError):
        weather.get_weather(lat=1, lon=2)


def test_bad_payload_raises_weather_error(http):
    routes, _ = http
    routes["api.open-meteo.com"] = "geocode_empty.json"
    with pytest.raises(weather.WeatherError):
        weather.get_weather(lat=1, lon=2)


@pytest.mark.parametrize(
    "feels,precip,wind,expected",
    [
        (2.4, 10, 40, "3°C (feels 2°C), dry, windy"),
        (20, 30, 5, "20°C (feels 20°C), chance of rain"),
        (-0.4, 80, 0, "0°C (feels 0°C), rain likely"),
    ],
)
def test_summary_rules(feels, precip, wind, expected):
    temp = 3 if feels == 2.4 else feels
    assert weather.summarize(temp, feels, precip, wind) == expected
