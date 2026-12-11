"""Almaty heatmap for the admin: where food is written off, and where FoodSave lacks partners.

Write-offs
    ``sales_history.waste_quantity`` × the product's unit weight (kg) and base price (₸) per venue
    for the chosen period, placed at the venue's coordinates.
Coverage
    A ~1 km grid over the populated city (points within ``CITY_RADIUS_KM`` of a district centre);
    a point is a «white spot» when the nearest verified partner is further than ``GAP_KM`` — about a
    15-minute walk for picking up an evening box.
Districts
    Partners per 100 000 residents against ``TARGET_PER_100K``, plus write-offs, rescued food and
    unmet demand (buyers waiting in surprise-box queues). Population figures are approximate (~2024)
    and only rank districts; update ``POPULATION`` from the Bureau of National Statistics if needed.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from database import (
    BOOKING_COMPLETED,
    WAIT_WAITING,
    WaitlistEntry,
    get_all_products_df,
    get_bookings_df,
    get_sales_history_df,
    get_shops,
    session_scope,
)
from eco_league import DISTRICTS, assign_district, shop_district
from geo_utils import calculate_distance_km

# Approximate residents per district (~2024, rounded). Used only to rank districts by need.
POPULATION = {
    "Алатауский": 330_000, "Алмалинский": 220_000, "Ауэзовский": 300_000, "Бостандыкский": 380_000,
    "Жетысуский": 170_000, "Медеуский": 220_000, "Наурызбайский": 200_000, "Турксибский": 260_000,
}
TARGET_PER_100K = 2.0   # pilot goal: two partner venues per 100 000 residents
GAP_KM = 1.5            # nearest partner further than this → «white spot»
CITY_RADIUS_KM = 4.5    # grid points this close to a district centre count as city
GRID_STEP_KM = 1.0


def waste_by_venue(days: int = 30, now: datetime | None = None) -> pd.DataFrame:
    """Per venue: written-off units, kg and ₸, sold units and waste rate for the last ``days`` days."""
    now = now or datetime.now()
    cols = ["shop_id", "name", "lat", "lon", "district", "waste_units", "waste_kg", "waste_kzt", "sold_units", "waste_rate"]
    shops = [s for s in get_shops(verified_only=False) if s.get("latitude") is not None]
    sales = get_sales_history_df()
    products = get_all_products_df()
    if not shops:
        return pd.DataFrame(columns=cols)
    rows = []
    if not sales.empty and not products.empty:
        sales = sales[pd.to_datetime(sales["date"]) >= pd.Timestamp(now.date() - timedelta(days=days))]
        meta = products.set_index("id")[["owner_id", "unit_weight_kg", "original_price"]]
        sales = sales.join(meta, on="product_id", rsuffix="_p")
        sales["waste_kg"] = sales["waste_quantity"] * sales["unit_weight_kg"].fillna(0.5)
        sales["waste_kzt"] = sales["waste_quantity"] * sales["original_price"].fillna(0)
        agg = sales.groupby("owner_id").agg(waste_units=("waste_quantity", "sum"), waste_kg=("waste_kg", "sum"),
                                            waste_kzt=("waste_kzt", "sum"), sold_units=("quantity_sold", "sum"))
    else:
        agg = pd.DataFrame()
    for s in shops:
        a = agg.loc[s["id"]] if not agg.empty and s["id"] in agg.index else None
        waste, sold = (float(a["waste_units"]), float(a["sold_units"])) if a is not None else (0.0, 0.0)
        rows.append({
            "shop_id": int(s["id"]), "name": s["display_name"], "lat": float(s["latitude"]), "lon": float(s["longitude"]),
            "district": shop_district(s), "waste_units": round(waste, 1),
            "waste_kg": round(float(a["waste_kg"]), 1) if a is not None else 0.0,
            "waste_kzt": round(float(a["waste_kzt"])) if a is not None else 0,
            "sold_units": round(sold, 1), "waste_rate": round(waste / (waste + sold) * 100, 1) if waste + sold else 0.0,
        })
    return pd.DataFrame(rows, columns=cols).sort_values("waste_kg", ascending=False).reset_index(drop=True)


def coverage_grid(step_km: float = GRID_STEP_KM) -> pd.DataFrame:
    """Grid over the populated city with the distance to the nearest verified partner."""
    partners = [s for s in get_shops(verified_only=True) if s.get("latitude") is not None]
    lats = [c[0] for c in DISTRICTS.values()]
    lons = [c[1] for c in DISTRICTS.values()]
    lat0, lat1 = min(lats) - 0.04, max(lats) + 0.04
    lon0, lon1 = min(lons) - 0.05, max(lons) + 0.05
    dlat = step_km / 111.0
    dlon = step_km / (111.0 * math.cos(math.radians((lat0 + lat1) / 2)))
    rows = []
    lat = lat0
    while lat <= lat1:
        lon = lon0
        while lon <= lon1:
            if min(calculate_distance_km(lat, lon, c[0], c[1]) for c in DISTRICTS.values()) <= CITY_RADIUS_KM:
                if partners:
                    near = min(partners, key=lambda s: calculate_distance_km(lat, lon, s["latitude"], s["longitude"]))
                    dist = calculate_distance_km(lat, lon, near["latitude"], near["longitude"])
                    name = near["display_name"]
                else:
                    dist, name = float("inf"), ""
                rows.append({"lat": round(lat, 5), "lon": round(lon, 5), "district": assign_district(lat, lon),
                             "nearest_km": round(dist, 2) if dist != float("inf") else None, "nearest": name,
                             "gap": dist > GAP_KM})
            lon += dlon
        lat += dlat
    return pd.DataFrame(rows)


def _waiting_by_shop() -> dict[int, int]:
    with session_scope() as session:
        rows = session.query(WaitlistEntry.shop_id).filter(WaitlistEntry.status == WAIT_WAITING).all()
    out: dict[int, int] = {}
    for (sid,) in rows:
        out[sid] = out.get(sid, 0) + 1
    return out


def district_table(days: int = 30, now: datetime | None = None, grid: pd.DataFrame | None = None,
                   waste: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per district: residents, partners, partners per 100k, write-offs, rescued kg, unmet demand, gaps, need."""
    now = now or datetime.now()
    grid = coverage_grid() if grid is None else grid
    waste = waste_by_venue(days, now) if waste is None else waste
    partners = [s for s in get_shops(verified_only=True)]
    shop_districts = {int(s["id"]): shop_district(s) for s in get_shops(verified_only=False)}
    bookings = get_bookings_df(status=BOOKING_COMPLETED)
    if not bookings.empty:
        bookings = bookings[pd.to_datetime(bookings["completed_at"]) >= pd.Timestamp(now - timedelta(days=days))]
        bookings = bookings.assign(district=bookings["shop_id"].map(lambda i: shop_districts.get(int(i))))
    waiting = _waiting_by_shop()
    rows = []
    for d, pop in POPULATION.items():
        n = sum(1 for s in partners if shop_district(s) == d)
        g = grid[grid["district"] == d] if not grid.empty else grid
        gap_share = round(float(g["gap"].mean()) * 100) if not g.empty else 100
        w = waste[waste["district"] == d] if not waste.empty else waste
        target = math.ceil(pop / 100_000 * TARGET_PER_100K)
        rows.append({
            "district": d, "population": pop, "partners": n, "per_100k": round(n / pop * 100_000, 2),
            "gap_share": gap_share,
            "waste_kg": round(float(w["waste_kg"].sum()), 1) if not w.empty else 0.0,
            "waste_kzt": round(float(w["waste_kzt"].sum())) if not w.empty else 0,
            "rescued_kg": round(float(bookings[bookings["district"] == d]["weight_kg"].sum()), 1) if not bookings.empty else 0.0,
            "waiting": sum(c for sid, c in waiting.items() if shop_districts.get(sid) == d),
            "target": target, "need": max(0, target - n),
        })
    df = pd.DataFrame(rows)
    # priority: residents left without a partner nearby, plus unmet demand
    df["uncovered"] = (df["population"] * df["gap_share"] / 100).round(-3).astype(int)
    df["priority"] = df["uncovered"] + df["waiting"] * 5_000
    return df.sort_values(["priority", "population"], ascending=False).reset_index(drop=True)


def summary(days: int = 30, now: datetime | None = None) -> dict[str, Any]:
    """Everything the admin page needs in one call."""
    now = now or datetime.now()
    waste = waste_by_venue(days, now)
    grid = coverage_grid()
    table = district_table(days, now, grid, waste)
    total_waste = float(waste["waste_units"].sum()) if not waste.empty else 0.0
    total_sold = float(waste["sold_units"].sum()) if not waste.empty else 0.0
    return {
        "days": days, "waste": waste, "grid": grid, "districts": table,
        "waste_kg": round(float(waste["waste_kg"].sum()), 1) if not waste.empty else 0.0,
        "waste_kzt": round(float(waste["waste_kzt"].sum())) if not waste.empty else 0,
        "waste_rate": round(total_waste / (total_waste + total_sold) * 100, 1) if total_waste + total_sold else 0.0,
        "gap_share": round(float(grid["gap"].mean()) * 100) if not grid.empty else 100,
        "empty_districts": int((table["partners"] == 0).sum()),
        "need_total": int(table["need"].sum()),
    }
