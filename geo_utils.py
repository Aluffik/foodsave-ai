"""Geolocation helpers for FoodSave AI — Almaty Edition (no paid external APIs)."""

from __future__ import annotations

import math
import re
from typing import Any

from database import get_shops

ALMATY_CENTER = (43.2567, 76.9286)
ALMATY_DEFAULT_ZOOM = 11.5
EARTH_RADIUS_KM = 6371.0088
WALKING_SPEED_KMH = 4.8
# Straight-line distance understates real street routes; ~1.25 is a typical urban detour factor.
ROUTE_DETOUR_FACTOR = 1.25

ALMATY_DISTRICTS: dict[str, tuple[float, float]] = {
    "Алмалинский р-н (Арбат / Жибек Жолы)": (43.2615, 76.9415),
    "Медеуский р-н (пр. Достык / Площадь Республики)": (43.2385, 76.9455),
    "Бостандыкский р-н (КазНУ / ул. Тимирязева)": (43.2250, 76.9150),
    "Ауэзовский р-н (ТРЦ Москва / мкр. 8)": (43.2275, 76.8630),
    "Алатауский р-н (Алматы Арена)": (43.2640, 76.8150),
    "Турксибский р-н (ЖД вокзал Алматы-1)": (43.3410, 76.9495),
}


def calculate_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance between two points using the haversine formula (km)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def walking_minutes(distance_km: float) -> int:
    """Approximate walking time (minutes) accounting for street detours."""
    return max(1, int(round(distance_km * ROUTE_DETOUR_FACTOR / WALKING_SPEED_KMH * 60)))


def google_maps_route_url(lat: float, lon: float) -> str:
    """Google Maps directions link to a destination."""
    return f"https://www.google.com/maps/dir/?api=1&destination={lat},{lon}"


def two_gis_url(lat: float, lon: float) -> str:
    """2GIS link that opens the point on the Almaty map."""
    return f"https://2gis.kz/almaty/geo/{lon},{lat}"


def resolve_location(district_or_coords: str) -> tuple[float, float, str] | None:
    """Resolve a district name / landmark / "lat, lon" string to coordinates in Almaty."""
    raw = (district_or_coords or "").strip()
    if not raw:
        return None
    nums = re.findall(r"-?\d+(?:[.,]\d+)?", raw)
    if len(nums) >= 2:
        lat, lon = float(nums[0].replace(",", ".")), float(nums[1].replace(",", "."))
        if 40.0 <= lat <= 46.0 and 74.0 <= lon <= 80.0:
            return lat, lon, f"{lat:.4f}, {lon:.4f}"
    query = raw.casefold()
    for name, (lat, lon) in ALMATY_DISTRICTS.items():
        if query in name.casefold():
            return lat, lon, name
    # Keyword match: any significant word of the query inside a preset name.
    words = [w for w in re.split(r"[\s,/()\-]+", query) if len(w) >= 4]
    for name, (lat, lon) in ALMATY_DISTRICTS.items():
        lowered = name.casefold()
        if any(w[:5] in lowered for w in words):
            return lat, lon, name
    return None


def circle_polygon(lat: float, lon: float, radius_km: float, points: int = 72) -> tuple[list[float], list[float]]:
    """Lat/lon vertices of a circle (for drawing the search radius on the map)."""
    lats, lons = [], []
    for i in range(points + 1):
        bearing = 2 * math.pi * i / points
        d_lat = (radius_km / EARTH_RADIUS_KM) * math.cos(bearing)
        d_lon = (radius_km / EARTH_RADIUS_KM) * math.sin(bearing) / math.cos(math.radians(lat))
        lats.append(lat + math.degrees(d_lat))
        lons.append(lon + math.degrees(d_lon))
    return lats, lons


def get_nearby_shops(
    user_lat: float,
    user_lon: float,
    max_distance_km: float = 5.0,
    only_with_deals: bool = True,
    include_far: bool = False,
) -> list[dict[str, Any]]:
    """Almaty venues with active discounts sorted by distance (km) and walking time.

    With ``include_far=True`` venues outside the radius are returned too (flag ``in_radius``),
    which the map uses to draw them in grey.
    """
    result = []
    for shop in get_shops(verified_only=True):
        if shop.get("latitude") is None or shop.get("longitude") is None:
            continue
        if only_with_deals and shop["deals_count"] == 0:
            continue
        dist = calculate_distance_km(user_lat, user_lon, shop["latitude"], shop["longitude"])
        in_radius = dist <= max_distance_km
        if not in_radius and not include_far:
            continue
        result.append(
            {
                **shop,
                "distance_km": round(dist, 2),
                "walk_minutes": walking_minutes(dist),
                "in_radius": in_radius,
                "route_url": google_maps_route_url(shop["latitude"], shop["longitude"]),
                "two_gis_url": two_gis_url(shop["latitude"], shop["longitude"]),
            }
        )
    result.sort(key=lambda s: s["distance_km"])
    return result
