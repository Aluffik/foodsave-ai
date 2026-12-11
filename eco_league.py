"""District eco-leagues of Almaty: districts compete on food rescued at their venues.

A rescue counts for the district where the venue is: the venue's own choice (``users.district``)
or, if not set, the nearest district centre to its coordinates. Pure pandas, no Streamlit.
"""

from __future__ import annotations

import math
from datetime import date, datetime
from typing import Any

import pandas as pd

CO2_PER_KG = 2.5

# Eight administrative districts of Almaty with approximate centres (lat, lon).
# Nearest-centre assignment is a fallback; a venue can pick its district in the profile.
DISTRICTS: dict[str, tuple[float, float]] = {
    "Алатауский": (43.285, 76.830),
    "Алмалинский": (43.255, 76.920),
    "Ауэзовский": (43.225, 76.855),
    "Бостандыкский": (43.205, 76.915),
    "Жетысуский": (43.290, 76.950),
    "Медеуский": (43.235, 76.985),
    "Наурызбайский": (43.185, 76.800),
    "Турксибский": (43.345, 76.955),
}

# One challenge per season. kind: what is counted; goal: city-wide target; personal: buyer's target.
SEASONS: dict[str, dict[str, Any]] = {
    "winter": {"months": (12, 1, 2), "title": "Зимний хлеб", "kind": "kg", "categories": ("Выпечка", "Десерты"),
               "goal": 25, "personal": 2,
               "text": "Спасаем выпечку и десерты: вечерний хлеб не должен попасть в мусор."},
    "spring": {"months": (3, 4, 5), "title": "Наурыз без отходов", "kind": "orders", "categories": (),
               "goal": 80, "personal": 5,
               "text": "Весна и Наурыз — время щедрого дастархана без лишних отходов."},
    "summer": {"months": (6, 7, 8), "title": "Летний урожай", "kind": "kg",
               "categories": ("Овощи и фрукты", "Фермерское"), "goal": 40, "personal": 3,
               "text": "Овощи, фрукты и фермерские продукты быстро портятся в жару — забираем вовремя."},
    "autumn": {"months": (9, 10, 11), "title": "Осенний апорт", "kind": "boxes", "categories": (),
               "goal": 40, "personal": 3,
               "text": "Сезон яблок: собираем сюрприз-боксы, пока они свежие."},
}


def assign_district(lat: float | None, lon: float | None) -> str | None:
    """Nearest district centre (rough but good enough for a game); None without coordinates."""
    if lat is None or lon is None or (isinstance(lat, float) and math.isnan(lat)):
        return None
    k = math.cos(math.radians(43.25))  # degrees of longitude are shorter at Almaty's latitude
    return min(DISTRICTS, key=lambda d: (DISTRICTS[d][0] - lat) ** 2 + ((DISTRICTS[d][1] - lon) * k) ** 2)


def shop_district(shop: dict[str, Any]) -> str | None:
    d = shop.get("district")
    return d if d in DISTRICTS else assign_district(shop.get("latitude"), shop.get("longitude"))


def season_of(day: date) -> str:
    return next(k for k, s in SEASONS.items() if day.month in s["months"])


def month_bounds(day: date, shift: int = 0) -> tuple[datetime, datetime]:
    """[start, end) of the month containing ``day``, shifted by ``shift`` months."""
    y, m = day.year, day.month + shift
    while m < 1:
        y, m = y - 1, m + 12
    while m > 12:
        y, m = y + 1, m - 12
    start = datetime(y, m, 1)
    end = datetime(y + (m == 12), 1 if m == 12 else m + 1, 1)
    return start, end


def season_bounds(day: date) -> tuple[datetime, datetime]:
    """[start, end) of the season containing ``day`` (winter spans the new year)."""
    months = SEASONS[season_of(day)]["months"]
    first = months[0]
    year = day.year - (1 if first == 12 and day.month != 12 else 0)
    start = datetime(year, first, 1)
    return start, month_bounds(datetime(year + (first == 12), months[-1], 1).date())[1]


def rescues(bookings: pd.DataFrame, shops: list[dict[str, Any]]) -> pd.DataFrame:
    """Completed bookings with the venue's district attached (one row per rescue)."""
    cols = ["id", "completed_at", "buyer_id", "shop_id", "weight_kg", "category", "is_surprise_box", "district"]
    if bookings is None or bookings.empty:
        return pd.DataFrame(columns=cols)
    districts = {int(s["id"]): shop_district(s) for s in shops}
    df = bookings[bookings["status"] == "completed"].copy()
    df["district"] = df["shop_id"].map(lambda i: districts.get(int(i)))
    df["completed_at"] = pd.to_datetime(df["completed_at"])
    return df.dropna(subset=["district", "completed_at"])[cols]


def league_table(events: pd.DataFrame, start: datetime, end: datetime, shops: list[dict[str, Any]]) -> pd.DataFrame:
    """All 8 districts ranked by kg rescued in [start, end): kg, CO₂, orders, buyers, venues."""
    period = events[(events["completed_at"] >= start) & (events["completed_at"] < end)]
    agg = period.groupby("district").agg(kg=("weight_kg", "sum"), orders=("id", "count"),
                                         buyers=("buyer_id", "nunique"))
    venues = pd.Series([shop_district(s) for s in shops]).value_counts()
    table = pd.DataFrame(index=list(DISTRICTS))
    table = table.join(agg).fillna({"kg": 0.0, "orders": 0, "buyers": 0})
    table["venues"] = [int(venues.get(d, 0)) for d in table.index]
    table["kg"] = table["kg"].astype(float).round(1)
    table["co2"] = (table["kg"] * CO2_PER_KG).round(1)
    table[["orders", "buyers"]] = table[["orders", "buyers"]].astype(int)
    table = table.sort_values(["kg", "orders", "venues"], ascending=False)
    table["rank"] = range(1, len(table) + 1)
    table.index.name = "district"
    return table.reset_index()


def greenest(table: pd.DataFrame) -> str | None:
    """Winner of a period, or None when nobody rescued anything."""
    return None if table.empty or table.iloc[0]["kg"] <= 0 else str(table.iloc[0]["district"])


def _measure(df: pd.DataFrame, kind: str) -> float:
    if kind == "kg":
        return float(df["weight_kg"].sum())
    if kind == "boxes":
        return float(df["is_surprise_box"].sum())
    return float(len(df))


def season_challenge(events: pd.DataFrame, today: date, buyer_id: int | None = None) -> dict[str, Any]:
    """Progress of this season's challenge for the city, by district and for one buyer."""
    key = season_of(today)
    s = SEASONS[key]
    start, end = season_bounds(today)
    df = events[(events["completed_at"] >= start) & (events["completed_at"] < end)]
    if s["categories"]:
        df = df[df["category"].isin(s["categories"])]
    city = _measure(df, s["kind"])
    by_district = {d: _measure(g, s["kind"]) for d, g in df.groupby("district")}
    mine = _measure(df[df["buyer_id"] == buyer_id], s["kind"]) if buyer_id is not None else 0.0
    return {
        "key": key, "title": s["title"], "text": s["text"], "kind": s["kind"], "start": start, "end": end,
        "goal": s["goal"], "city": round(city, 1), "city_pct": min(100, int(city / s["goal"] * 100)),
        "personal_goal": s["personal"], "mine": round(mine, 1),
        "mine_pct": min(100, int(mine / s["personal"] * 100)),
        "leader": max(by_district, key=by_district.get) if by_district else None,
        "days_left": max(0, (end.date() - today).days),
    }


def personal_challenges(events: pd.DataFrame, buyer_id: int, today: date) -> list[dict[str, Any]]:
    """This month's personal challenges: (title, done, target)."""
    start, end = month_bounds(today)
    mine = events[(events["buyer_id"] == buyer_id) & (events["completed_at"] >= start) & (events["completed_at"] < end)]
    items = [
        ("3 спасения за месяц", len(mine), 3),
        ("Еда спасена в 2 разных районах", mine["district"].nunique(), 2),
        ("Сюрприз-бокс месяца", int(mine["is_surprise_box"].sum()), 1),
        ("5 кг еды за месяц", round(float(mine["weight_kg"].sum()), 1), 5),
    ]
    return [{"title": t, "value": v, "target": g, "done": v >= g} for t, v, g in items]


def buyer_contribution(events: pd.DataFrame, buyer_id: int, start: datetime, end: datetime) -> dict[str, float]:
    """{district: kg} the buyer rescued in [start, end)."""
    mine = events[(events["buyer_id"] == buyer_id) & (events["completed_at"] >= start) & (events["completed_at"] < end)]
    return {d: round(float(g["weight_kg"].sum()), 1) for d, g in mine.groupby("district")}
