"""Weather from Open-Meteo (free, no API key) for the Weather face.

Not part of talking to the watch: this only turns a forecast into the day
dicts that ``ollee.firmware.codecs.weather.encode_weather`` takes.
The request sends only the latitude/longitude (rounded to 0.01).
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

DAYS = 5

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"


def wmo_to_condition(code: int) -> str:
    if code in (0, 1):
        return "clear"
    if code == 2:
        return "partly_cloudy"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if 71 <= code <= 77 or code in (85, 86):
        return "snow"
    if code >= 95:
        return "storm"
    return "rain"  # drizzle 51-57, rain 61-67, showers 80-82


def days_from_open_meteo(data: dict[str, Any]) -> list[dict[str, Any]]:
    d = data["daily"]
    out = []
    for i, date in enumerate(d["time"][:DAYS]):
        out.append({
            "date": date,
            "high": d["temperature_2m_max"][i],
            "low": d["temperature_2m_min"][i],
            "feels": d["apparent_temperature_max"][i],
            "condition": wmo_to_condition(int(d["weather_code"][i])),
            "uv": d["uv_index_max"][i] or 0,
            "rain": d["precipitation_probability_max"][i] or 0,
            "humidity": d["relative_humidity_2m_mean"][i] or 0,
        })
    return out


def fetch_open_meteo(lat: float, lon: float, timeout: float = 15.0) -> list[dict[str, Any]]:
    """Five-day forecast for lat/lon from api.open-meteo.com (sends only lat/lon)."""
    q = urllib.parse.urlencode({
        "latitude": f"{lat:.2f}", "longitude": f"{lon:.2f}", "timezone": "auto", "forecast_days": DAYS,
        "daily": "temperature_2m_max,temperature_2m_min,apparent_temperature_max,weather_code,"
                 "uv_index_max,precipitation_probability_max,relative_humidity_2m_mean",
    })
    req = urllib.request.Request(f"{OPEN_METEO}?{q}", headers={"User-Agent": "ollee-toolkit"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 - fixed https URL
        return days_from_open_meteo(json.load(r))
