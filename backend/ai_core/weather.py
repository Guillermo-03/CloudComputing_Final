"""Today's weather from Open-Meteo (free, no API key)."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
TIMEOUT = 4.0


class WeatherError(Exception):
    """Open-Meteo failed, timed out or returned something unexpected."""


class CityNotFound(WeatherError):
    """The geocoder found no match for the city name."""


def _get_json(url: str) -> dict:
    req = Request(url, headers={"User-Agent": "ai-closet/1.0"})  # noqa: S310 - fixed https host
    try:
        with urlopen(req, timeout=TIMEOUT) as resp:  # noqa: S310
            data = json.loads(resp.read())
    except Exception as exc:  # noqa: BLE001 - timeouts, HTTP and JSON errors alike
        raise WeatherError(f"Weather service failed ({type(exc).__name__}).") from exc
    if not isinstance(data, dict):
        raise WeatherError("Unexpected weather response.")
    return data


def geocode(city: str) -> tuple[float, float, str]:
    url = GEOCODE_URL + "?" + urlencode({"name": city, "count": 1})
    results = _get_json(url).get("results") or []
    if not results:
        raise CityNotFound(f"City not found: {city}")
    top = results[0]
    try:
        return float(top["latitude"]), float(top["longitude"]), str(top.get("name") or city)
    except (KeyError, TypeError, ValueError) as exc:
        raise WeatherError("Unexpected geocoding response.") from exc


def summarize(temp_c: float, feels_c: float, precip: int, wind_kph: float) -> str:
    parts = [f"{round(temp_c)}°C (feels {round(feels_c)}°C)"]
    if precip >= 50:
        parts.append("rain likely")
    elif precip >= 25:
        parts.append("chance of rain")
    else:
        parts.append("dry")
    if wind_kph >= 35:
        parts.append("windy")
    elif wind_kph >= 15:
        parts.append("breezy")
    return ", ".join(parts)


def get_weather(
    lat: float | None = None, lon: float | None = None, city: str | None = None
) -> dict[str, Any]:
    """Return the Weather shape from docs/api.md for coordinates or a city name."""
    if city:
        lat, lon, location = geocode(city)
    elif lat is not None and lon is not None:
        location = f"{lat:.2f}, {lon:.2f}"
    else:
        raise ValueError("give lat and lon, or city")
    url = (
        FORECAST_URL
        + "?"
        + urlencode(
            {
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,apparent_temperature,wind_speed_10m",
                "daily": "precipitation_probability_max",
                "timezone": "auto",
                "forecast_days": 1,
            },
            safe=",",
        )
    )
    data = _get_json(url)
    try:
        cur = data["current"]
        temp = float(cur["temperature_2m"])
        feels = float(cur["apparent_temperature"])
        wind = float(cur["wind_speed_10m"])
        precip_list = (data.get("daily") or {}).get("precipitation_probability_max") or [None]
        precip = int(precip_list[0] or 0)
    except (KeyError, TypeError, ValueError, IndexError) as exc:
        raise WeatherError("Unexpected forecast response.") from exc
    return {
        "location": location,
        "temp_c": round(temp, 1),
        "feels_like_c": round(feels, 1),
        "precip_probability": precip,
        "wind_kph": round(wind, 1),
        "summary": summarize(temp, feels, precip, wind),
    }
