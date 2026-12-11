"""Context for the demand forecast: Kazakhstan holidays, Ramadan (with iftar time) and Almaty weather.

The RandomForest in ml_model.py already learns weekday patterns from sales history. This module adds
what history cannot show: holidays, Ramadan and the weather of the coming days. Every adjustment is
an explicit, explainable rule (``CONTEXT_RULES``) with a reason the partner sees in the UI.

Weather comes from Open-Meteo (free, no API key). Only Almaty's fixed coordinates are sent. Set
``FOODSAVE_WEATHER=off`` to disable network calls; then the monthly climate norm is used.
"""

from __future__ import annotations

import json
import math
import os
import time
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any

ALMATY_LAT, ALMATY_LON, ALMATY_UTC_OFFSET = 43.238, 76.945, 5

# Public holidays of Kazakhstan with fixed dates (month, day): title.
FIXED_HOLIDAYS: dict[tuple[int, int], str] = {
    (1, 1): "Новый год", (1, 2): "Новый год", (1, 7): "Рождество",
    (3, 8): "8 Марта",
    (3, 21): "Наурыз", (3, 22): "Наурыз", (3, 23): "Наурыз",
    (5, 1): "День единства народа", (5, 7): "День защитника Отечества", (5, 9): "День Победы",
    (7, 6): "День столицы", (8, 30): "День Конституции", (10, 25): "День Республики",
    (12, 16): "День Независимости",
}

# Ramadan and Kurban ait follow the lunar calendar; dates are approximate (the Spiritual
# Administration of Muslims of Kazakhstan announces them each year).
RAMADAN: dict[int, tuple[date, date]] = {
    2025: (date(2025, 3, 1), date(2025, 3, 29)),
    2026: (date(2026, 2, 18), date(2026, 3, 19)),
    2027: (date(2027, 2, 8), date(2027, 3, 9)),
    2028: (date(2028, 1, 28), date(2028, 2, 25)),
}
KURBAN_AIT: dict[int, date] = {2025: date(2025, 6, 6), 2026: date(2026, 5, 27), 2027: date(2027, 5, 16),
                               2028: date(2028, 5, 5)}

# Monthly climate norm for Almaty (mean daily max / min, °C) — used when weather is unavailable.
CLIMATE = {1: (0, -9), 2: (2, -7), 3: (10, 0), 4: (18, 6), 5: (23, 11), 6: (28, 15), 7: (31, 18), 8: (30, 17),
           9: (25, 12), 10: (16, 5), 11: (8, -2), 12: (2, -7)}

ALL = "*"
# Rule title → {category: multiplier}; ALL applies to categories not listed.
CONTEXT_RULES: dict[str, dict[str, float]] = {
    "Канун Нового года": {"Десерты": 1.6, "Выпечка": 1.3, "Готовые блюда": 1.4, "Мясо": 1.3, "Напитки": 1.4, ALL: 1.15},
    "Новогодние выходные": {ALL: 0.75},
    "Наурыз": {"Мясо": 1.3, "Молочка": 1.25, "Выпечка": 1.2, "Готовые блюда": 1.2, ALL: 1.05},
    "8 Марта": {"Десерты": 1.5, "Выпечка": 1.15, ALL: 1.0},
    "Курбан айт": {"Мясо": 1.35, "Выпечка": 1.15, ALL: 1.0},
    "Праздничный день": {"Готовые блюда": 1.1, ALL: 0.9},
    "Рамадан: ифтар": {"Готовые блюда": 1.25, "Выпечка": 1.15, "Десерты": 1.15, "Молочка": 1.1, ALL: 1.0},
    "Жара": {"Напитки": 1.35, "Молочка": 0.9, "Готовые блюда": 0.9, "Овощи и фрукты": 1.1, ALL: 1.0},
    "Мороз": {"Готовые блюда": 1.15, "Выпечка": 1.1, "Напитки": 0.85, ALL: 1.0},
    "Сильный снег или дождь": {ALL: 0.85},
}
FACTOR_MIN, FACTOR_MAX = 0.6, 1.8


# --------------------------------------------------------------------------------------
# Calendar
# --------------------------------------------------------------------------------------
def ramadan_period(day: date) -> tuple[date, date] | None:
    return RAMADAN.get(day.year)


def next_ramadan(day: date) -> tuple[date, date] | None:
    """The current Ramadan, or the next one that has not ended yet."""
    for year in (day.year, day.year + 1):
        p = RAMADAN.get(year)
        if p and day <= p[1]:
            return p
    return None


def is_ramadan(day: date) -> bool:
    p = ramadan_period(day)
    return bool(p and p[0] <= day <= p[1])


def days_to_ramadan(day: date) -> int | None:
    """Days until Ramadan starts (0 during Ramadan), None if not within the known years."""
    for year in (day.year, day.year + 1):
        p = RAMADAN.get(year)
        if p and day <= p[1]:
            return max(0, (p[0] - day).days)
    return None


def sunset(day: date, lat: float = ALMATY_LAT, lon: float = ALMATY_LON, utc_offset: int = ALMATY_UTC_OFFSET) -> str:
    """Approximate local sunset «HH:MM» (NOAA formula, ±2 min) — iftar starts at sunset."""
    gamma = 2 * math.pi / 365 * (day.timetuple().tm_yday - 1)
    eqtime = 229.18 * (0.000075 + 0.001868 * math.cos(gamma) - 0.032077 * math.sin(gamma)
                       - 0.014615 * math.cos(2 * gamma) - 0.040849 * math.sin(2 * gamma))
    decl = (0.006918 - 0.399912 * math.cos(gamma) + 0.070257 * math.sin(gamma) - 0.006758 * math.cos(2 * gamma)
            + 0.000907 * math.sin(2 * gamma) - 0.002697 * math.cos(3 * gamma) + 0.00148 * math.sin(3 * gamma))
    phi = math.radians(lat)
    ha = math.degrees(math.acos(math.cos(math.radians(90.833)) / (math.cos(phi) * math.cos(decl))
                                - math.tan(phi) * math.tan(decl)))
    minutes = 720 - 4 * (lon - ha) - eqtime + utc_offset * 60
    minutes = int(round(minutes)) % 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def holiday_rules(day: date) -> list[str]:
    """Holiday-type rules for a date (titles from CONTEXT_RULES)."""
    rules: list[str] = []
    if (day.month, day.day) in ((12, 30), (12, 31)):
        rules.append("Канун Нового года")
    title = FIXED_HOLIDAYS.get((day.month, day.day))
    if title == "Новый год":
        rules.append("Новогодние выходные")
    elif title in ("Наурыз", "8 Марта"):
        rules.append(title)
    elif title:
        rules.append("Праздничный день")
    if KURBAN_AIT.get(day.year) == day:
        rules.append("Курбан айт")
    if is_ramadan(day):
        rules.append("Рамадан: ифтар")
    return rules


def holiday_title(day: date) -> str | None:
    if KURBAN_AIT.get(day.year) == day:
        return "Курбан айт"
    if (day.month, day.day) in ((12, 30), (12, 31)):
        return "Канун Нового года"
    return FIXED_HOLIDAYS.get((day.month, day.day))


# --------------------------------------------------------------------------------------
# Weather
# --------------------------------------------------------------------------------------
_WEATHER_CACHE: dict[str, Any] = {"at": 0.0, "data": None}
_WEATHER_TTL_S = 3 * 3600


def _weather_kind(code: int | None, precip: float) -> str:
    if code is not None and (71 <= code <= 77 or code in (85, 86)):
        return "снег"
    if code is not None and (51 <= code <= 67 or 80 <= code <= 82 or code >= 95):
        return "дождь"
    if precip >= 1:
        return "осадки"
    if code is not None and code >= 45:
        return "туман" if code in (45, 48) else "облачно"
    return "ясно" if code in (0, 1) else "облачно"


def fetch_weather(days: int = 8, timeout: float = 4.0) -> dict[str, dict[str, Any]]:
    """{iso date: weather} from Open-Meteo, cached 3 h; {} when disabled or unreachable."""
    if os.getenv("FOODSAVE_WEATHER", "on").strip().lower() in ("off", "0", "false", "no"):
        return {}
    ttl = _WEATHER_TTL_S if _WEATHER_CACHE["data"] else 600  # retry a failed fetch after 10 min
    if _WEATHER_CACHE["data"] is not None and time.time() - _WEATHER_CACHE["at"] < ttl:
        return _WEATHER_CACHE["data"]
    url = ("https://api.open-meteo.com/v1/forecast?latitude=%s&longitude=%s"
           "&daily=temperature_2m_max,temperature_2m_min,precipitation_sum,weather_code"
           "&timezone=Asia%%2FAlmaty&forecast_days=%d" % (ALMATY_LAT, ALMATY_LON, max(1, min(16, days))))
    out: dict[str, dict[str, Any]] = {}
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "FoodSaveAI/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            daily = json.loads(resp.read().decode("utf-8"))["daily"]
        for i, iso in enumerate(daily["time"]):
            code = daily["weather_code"][i]
            precip = float(daily["precipitation_sum"][i] or 0)
            out[iso] = {"tmax": round(float(daily["temperature_2m_max"][i])),
                        "tmin": round(float(daily["temperature_2m_min"][i])),
                        "precip": round(precip, 1), "kind": _weather_kind(code, precip), "source": "open-meteo"}
    except Exception:  # offline, timeout, unexpected payload → climate norm
        out = {}
    _WEATHER_CACHE.update(at=time.time(), data=out)
    return out


def climate_weather(day: date) -> dict[str, Any]:
    tmax, tmin = CLIMATE[day.month]
    return {"tmax": tmax, "tmin": tmin, "precip": 0.0, "kind": "норма", "source": "climate"}


def weather_rules(w: dict[str, Any]) -> list[str]:
    if w.get("source") == "climate":
        return []  # a monthly norm is not news — no adjustment
    rules = []
    if w["tmax"] >= 30:
        rules.append("Жара")
    elif w["tmax"] <= -10:
        rules.append("Мороз")
    if w["precip"] >= 5 or (w["kind"] == "снег" and w["precip"] >= 3):
        rules.append("Сильный снег или дождь")
    return rules


# --------------------------------------------------------------------------------------
# Day context and factors
# --------------------------------------------------------------------------------------
def day_context(day: date, weather: dict[str, dict[str, Any]] | None = None) -> dict[str, Any]:
    """Everything known about a date: weekend, holiday, Ramadan/iftar, weather and the active rules."""
    w = (weather or {}).get(day.isoformat()) or climate_weather(day)
    rules = holiday_rules(day) + weather_rules(w)
    return {
        "date": day.isoformat(),
        "weekday": day.weekday(),
        "is_weekend": day.weekday() >= 5,
        "holiday": holiday_title(day),
        "ramadan": is_ramadan(day),
        "iftar": sunset(day) if is_ramadan(day) else None,
        "weather": w,
        "rules": rules,
    }


def factor_for(category: str, rules: list[str]) -> tuple[float, list[tuple[str, float]]]:
    """Combined multiplier for a category and the per-rule effects [(rule, multiplier≠1)]."""
    factor, effects = 1.0, []
    for rule in rules:
        table = CONTEXT_RULES[rule]
        m = table.get(category, table.get(ALL, 1.0))
        if abs(m - 1.0) > 1e-9:
            effects.append((rule, m))
            factor *= m
    return max(FACTOR_MIN, min(FACTOR_MAX, factor)), effects


def week_context(start: date | None = None, days: int = 7) -> list[dict[str, Any]]:
    """Context for ``days`` days starting tomorrow (or ``start``), weather fetched once."""
    start = start or (datetime.now().date() + timedelta(days=1))
    weather = fetch_weather(days + 2)
    return [day_context(start + timedelta(days=i), weather) for i in range(days)]


def overall_factor(ctx: dict[str, Any], categories: list[str]) -> float:
    """Average multiplier over a venue's categories — the headline number for a day."""
    if not categories:
        categories = [ALL]
    vals = [factor_for(c, ctx["rules"])[0] for c in categories]
    return round(sum(vals) / len(vals), 2)
