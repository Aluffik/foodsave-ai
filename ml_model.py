"""Demand forecasting and waste-risk analytics using Scikit-learn and Pandas."""

from __future__ import annotations

from datetime import date, timedelta
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor

from database import get_all_products_df, get_sales_history_df
from forecast_context import factor_for, week_context

FEATURE_COLUMNS = [
    "day_of_week",
    "is_weekend",
    "is_friday",
    "trend_idx",
    "rolling_mean_7",
    "rolling_mean_14",
    "lag_1",
    "lag_7",
]


def _prepare_daily_series(history_df: pd.DataFrame) -> pd.DataFrame:
    """Aggregate product history to a continuous daily time series."""
    if history_df.empty:
        return pd.DataFrame(columns=["date", "quantity_sold"])

    daily = (
        history_df.groupby(history_df["date"].dt.date)["quantity_sold"]
        .sum()
        .reset_index()
        .rename(columns={"date": "date"})
    )
    daily["date"] = pd.to_datetime(daily["date"])
    daily = daily.sort_values("date")

    full_idx = pd.date_range(daily["date"].min(), daily["date"].max(), freq="D")
    daily = (
        daily.set_index("date")
        .reindex(full_idx, fill_value=0.0)
        .rename_axis("date")
        .reset_index()
    )
    return daily


def _add_time_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute calendar, trend, lag, and rolling-mean features."""
    feat = df.copy()
    feat["day_of_week"] = feat["date"].dt.dayofweek
    feat["is_weekend"] = (feat["day_of_week"] >= 5).astype(int)
    feat["is_friday"] = (feat["day_of_week"] == 4).astype(int)
    feat["trend_idx"] = np.arange(len(feat), dtype=float)
    feat["rolling_mean_7"] = (
        feat["quantity_sold"].shift(1).rolling(7, min_periods=1).mean()
    )
    feat["rolling_mean_14"] = (
        feat["quantity_sold"].shift(1).rolling(14, min_periods=1).mean()
    )
    feat["lag_1"] = feat["quantity_sold"].shift(1)
    feat["lag_7"] = feat["quantity_sold"].shift(7)
    return feat


@lru_cache(maxsize=1024)
def _ml_base_forecast(
    series: tuple[float, ...],
    start_date_iso: str,
    last_date_iso: str,
    horizon_days: int,
) -> tuple[tuple[str, float], ...]:
    """Train a RandomForest on one product's daily series and forecast N days ahead.

    Pure function of the sales series, cached so re-renders and stock/discount edits
    do not retrain models (only new sales history invalidates the cache).
    """
    daily = pd.DataFrame(
        {
            "date": pd.date_range(start_date_iso, periods=len(series), freq="D"),
            "quantity_sold": list(series),
        }
    )
    featured = _add_time_features(daily).dropna().reset_index(drop=True)
    model = RandomForestRegressor(
        n_estimators=60,
        max_depth=6,
        min_samples_leaf=2,
        random_state=42,
        n_jobs=1,
    )
    model.fit(featured[FEATURE_COLUMNS], featured["quantity_sold"])

    series_values = list(series)
    last_trend_idx = float(len(series) - 1)
    last_date = pd.Timestamp(last_date_iso)
    out: list[tuple[str, float]] = []
    for step in range(1, horizon_days + 1):
        f_date = last_date + timedelta(days=step)
        dow = f_date.dayofweek
        row_features = pd.DataFrame(
            [
                {
                    "day_of_week": dow,
                    "is_weekend": int(dow >= 5),
                    "is_friday": int(dow == 4),
                    "trend_idx": last_trend_idx + step,
                    "rolling_mean_7": float(np.mean(series_values[-7:])),
                    "rolling_mean_14": float(np.mean(series_values[-14:])),
                    "lag_1": float(series_values[-1]),
                    "lag_7": float(series_values[-7] if len(series_values) >= 7 else series_values[-1]),
                }
            ]
        )
        base_pred = max(0.5, float(model.predict(row_features)[0]))
        series_values.append(base_pred)
        out.append((f_date.date().isoformat(), base_pred))
    return tuple(out)


def clear_forecast_cache() -> None:
    """Drop cached models (used by the admin «global ML recalculation»)."""
    _ml_base_forecast.cache_clear()


def forecast_product_demand(
    product_row: pd.Series | dict[str, Any],
    product_history_df: pd.DataFrame,
    horizon_days: int = 7,
    context: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Forecast next N days of demand and evaluate waste risk for a single product.

    ``context`` (from forecast_context.week_context) adjusts each day by holiday, Ramadan and
    weather rules for the product's category; the unadjusted value is kept as ``base_demand``.
    """
    current_stock = float(product_row["current_stock"])
    expiry_days_left = int(product_row["expiry_days_left"])
    unit_price = float(product_row["unit_price"])
    discount_percent = int(product_row.get("discount_percent", 0) or 0)

    daily = _prepare_daily_series(product_history_df)
    today = pd.Timestamp(date.today())

    # Discount boosts expected daily sell-through rate.
    discount_multiplier = 1.0 + min(0.60, 0.012 * discount_percent)

    daily_forecasts: list[dict[str, Any]] = []

    if len(daily) < 14:
        avg_sales = float(daily["quantity_sold"].mean()) if not daily.empty else 5.0
        avg_sales = max(1.0, avg_sales)
        for step in range(1, horizon_days + 1):
            f_date = today + timedelta(days=step)
            weekend_boost = 1.25 if f_date.dayofweek >= 5 else 1.0
            pred = round(avg_sales * weekend_boost * discount_multiplier, 2)
            daily_forecasts.append(
                {"date": f_date.date().isoformat(), "predicted_demand": pred}
            )
    else:
        last_date = max(daily["date"].max(), today)
        base_curve = _ml_base_forecast(
            tuple(float(v) for v in daily["quantity_sold"].values),
            daily["date"].min().date().isoformat(),
            last_date.date().isoformat(),
            horizon_days,
        )
        for f_date_iso, base_pred in base_curve:
            daily_forecasts.append(
                {
                    "date": f_date_iso,
                    "predicted_demand": round(base_pred * discount_multiplier, 2),
                }
            )

    ctx_by_date = {c["date"]: c for c in (context or [])}
    category = str(product_row.get("category", "") or "")
    reasons: dict[str, float] = {}
    for d in daily_forecasts:
        d["base_demand"] = d["predicted_demand"]
        ctx = ctx_by_date.get(d["date"])
        factor, effects = factor_for(category, ctx["rules"]) if ctx else (1.0, [])
        d["context_factor"] = round(factor, 2)
        d["reasons"] = [rule for rule, _ in effects]
        d["predicted_demand"] = round(d["base_demand"] * factor, 2)
        for rule, m in effects:
            reasons.setdefault(rule, m)
    base_7d = round(sum(d["base_demand"] for d in daily_forecasts), 1)

    predicted_7d = round(sum(d["predicted_demand"] for d in daily_forecasts), 1)
    avg_daily = predicted_7d / max(1, horizon_days)

    if expiry_days_left <= 0:
        predicted_expiry_demand = 0.0
    elif expiry_days_left <= horizon_days:
        predicted_expiry_demand = round(
            sum(d["predicted_demand"] for d in daily_forecasts[:expiry_days_left]), 1
        )
    else:
        extra_days = expiry_days_left - horizon_days
        predicted_expiry_demand = round(predicted_7d + extra_days * avg_daily, 1)

    potential_waste_units = max(0.0, round(current_stock - predicted_expiry_demand, 1))
    potential_waste_cost = round(potential_waste_units * unit_price, 2)

    if potential_waste_units <= 0.0:
        risk_level = "Низкий"
    elif (
        potential_waste_units >= max(3.0, 0.25 * current_stock)
        or expiry_days_left <= 2
    ):
        risk_level = "Высокий"
    else:
        risk_level = "Средний"

    recommended_order = max(0.0, round(predicted_7d - current_stock, 1))

    if risk_level == "Высокий":
        suggested_discount = 30 if discount_percent < 30 else discount_percent
        recommended_action = (
            f"Срочная скидка {suggested_discount}% (риск списания {potential_waste_units:.0f} шт.)"
        )
    elif risk_level == "Средний":
        recommended_action = "Умеренная уценка 15% или промо-выкладка"
    elif recommended_order > 0:
        recommended_action = f"Дозаказать {recommended_order:.0f} шт. на 7 дней"
    else:
        recommended_action = "Запас оптимален, стандартная продажа"

    recent_7d_avg = (
        round(float(daily["quantity_sold"].tail(7).mean()), 1) if not daily.empty else 0.0
    )

    return {
        "predicted_7d_demand": predicted_7d,
        "avg_daily_demand": round(avg_daily, 1),
        "recent_7d_avg": recent_7d_avg,
        "predicted_expiry_demand": predicted_expiry_demand,
        "potential_waste_units": potential_waste_units,
        "potential_waste_cost": potential_waste_cost,
        "waste_risk_level": risk_level,
        "recommended_order": recommended_order,
        "recommended_action": recommended_action,
        "daily_forecast": daily_forecasts,
        "base_7d_demand": base_7d,
        "context_effect_pct": int(round((predicted_7d / base_7d - 1) * 100)) if base_7d else 0,
        "context_reasons": reasons,
    }


def build_inventory_forecast_df(
    horizon_days: int = 7,
    owner_id: int | None = None,
    use_context: bool = True,
) -> tuple[pd.DataFrame, dict[str, list[dict[str, Any]]]]:
    """Compute ML demand forecasts and waste-risk metrics for a venue (or all venues).

    Surprise boxes are excluded: they are already a sell-off channel for leftovers.
    """
    products_df = get_all_products_df(owner_id)
    sales_df = get_sales_history_df(owner_id=owner_id)

    if not products_df.empty:
        products_df = products_df[~products_df["is_surprise_box"]]
    if products_df.empty:
        return pd.DataFrame(), {}

    context = week_context(days=horizon_days) if use_context else None
    records: list[dict[str, Any]] = []
    daily_curves: dict[str, list[dict[str, Any]]] = {}

    for _, prod in products_df.iterrows():
        p_hist = (
            sales_df[sales_df["product_id"] == prod["id"]]
            if not sales_df.empty
            else pd.DataFrame()
        )
        res = forecast_product_demand(prod, p_hist, horizon_days=horizon_days, context=context)
        daily_curves[prod["name"]] = res["daily_forecast"]

        records.append(
            {
                "id": int(prod["id"]),
                "owner_id": int(prod["owner_id"]),
                "name": prod["name"],
                "category": prod["category"],
                "unit_price": float(prod["unit_price"]),
                "original_price": float(prod["original_price"]),
                "discount_percent": int(prod["discount_percent"]),
                "current_stock": float(prod["current_stock"]),
                "expiry_days_left": int(prod["expiry_days_left"]),
                "recent_7d_avg": res["recent_7d_avg"],
                "predicted_7d_demand": res["predicted_7d_demand"],
                "avg_daily_demand": res["avg_daily_demand"],
                "predicted_expiry_demand": res["predicted_expiry_demand"],
                "potential_waste_units": res["potential_waste_units"],
                "potential_waste_cost": res["potential_waste_cost"],
                "waste_risk_level": res["waste_risk_level"],
                "recommended_order": res["recommended_order"],
                "recommended_action": res["recommended_action"],
                "base_7d_demand": res["base_7d_demand"],
                "context_effect_pct": res["context_effect_pct"],
                "context_reasons": ", ".join(res["context_reasons"]),
            }
        )

    forecast_df = pd.DataFrame(records)
    risk_order = {"Высокий": 0, "Средний": 1, "Низкий": 2}
    forecast_df["_risk_sort"] = forecast_df["waste_risk_level"].map(risk_order).fillna(3)
    forecast_df = (
        forecast_df.sort_values(
            ["_risk_sort", "potential_waste_cost", "expiry_days_left"],
            ascending=[True, False, True],
        )
        .drop(columns=["_risk_sort"])
        .reset_index(drop=True)
    )
    return forecast_df, daily_curves
