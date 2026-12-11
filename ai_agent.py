"""FoodSave AI agents powered by Google Gemini (google-genai SDK) with Function Calling.

- «FoodSave Assistant» for partner venues: expiring items, ML forecasts, discounts,
  Smart Auto-Discount, waste analytics and supplier orders — strictly scoped to the
  venue that is signed in.
- «ИИ-Шеф» for buyers: nearest deals in Almaty and recipes from booked products.

NB: no ``from __future__ import annotations`` here — google-genai inspects tool annotations at
runtime (``isinstance`` checks), and string annotations make every tool call fail.
"""

import os
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from database import (
    ROLE_BUYER,
    ROLE_SHOP,
    apply_product_discount,
    apply_smart_auto_discounts as db_apply_smart_auto_discounts,
    get_bookings_df,
    get_marketplace_df,
    get_waste_summary_metrics,
)
from dietary import parse_allergens
from last_call import almaty_now, window_status
from geo_utils import ALMATY_CENTER, get_nearby_shops, resolve_location
from ml_model import build_inventory_forecast_df
from esg import report_for as esg_report_for
from reliability import buyer_reliability
from donations import donation_summary, donations_df
from forecast_context import days_to_ramadan, factor_for, next_ramadan, sunset, week_context

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-3.5-flash").strip() or "gemini-3.5-flash"
FALLBACK_MODELS = [
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
]
_UNAVAILABLE_MODELS: set[str] = set()

SHOP_SYSTEM_INSTRUCTION = """Ты — FoodSave Assistant, ИИ-ассистент заведения-партнёра платформы FoodSave AI в Алматы (Казахстан).
Помогаешь управлять запасами, скидками и сокращать пищевые отходы.

Правила:
- Пиши чётко и структурированно (язык ответа задан в конце инструкции). Все суммы — в казахстанских тенге (₸), без рублей.
- Опирайся ТОЛЬКО на данные из инструментов. Не выдумывай цены и товары. Если инструмент вернул ошибку — сообщи о ней.
- Истекающие товары → `get_expiring_products`. Прогноз по товару → `get_demand_forecast`.
- Ручная скидка → `apply_discount`. Автоматическая уценка по сроку годности (2 дня → 30%, 1 день → 50%) → `apply_smart_auto_discounts`.
- Статистика потерь и выручки → `get_waste_analytics`. Заказ поставщикам → `get_supplier_order_plan`.
- Пожертвования фондам и фудбанкам (сколько передано, кому, открытые предложения) → `get_donation_report`. Предложить остатки и подтвердить передачу по коду партнёр может в разделе «Пожертвования».
- ESG-отчёт заведения (спасённые кг, CO₂, уровень партнёра, номер сертификата) → `get_esg_report`. PDF-сертификат и наклейку партнёр скачивает в разделе «ESG и наклейка».
- Праздники, Рамадан (ифтар, ифтар-боксы), погода и как они меняют спрос на неделе → `get_demand_context`. Прогнозы уже включают эти поправки (`context_effect_pct`, `context_reasons`); объясняй их причины.
- После действий кратко резюмируй: что изменилось (старые/новые цены в ₸, скидки) и что рекомендуешь."""

BUYER_SYSTEM_INSTRUCTION = """Ты — ИИ-Шеф платформы FoodSave AI в Алматы. Помогаешь покупателю находить уценённые продукты и сюрприз-боксы рядом и готовить из них.

Правила:
- Пиши дружелюбно и кратко (язык ответа задан в конце инструкции). Цены — в тенге (₸).
- Поиск ближайших предложений → `find_nearest_deals` (район Алматы, ориентир или координаты "lat, lon").
- Халал или «без глютена / молока / орехов…» → `find_nearest_deals` с `halal_only` и `exclude_allergens` (коды: gluten, milk, eggs, nuts, soy, fish, sesame). Напоминай, что метки ставит заведение, а при сильной аллергии состав стоит уточнить на кассе.
- «Что ещё успею забрать?» → `find_nearest_deals`: у каждого заведения есть `pickup_status` (open/soon/later/closed по времени Алматы) и минуты до закрытия выдачи `pickup_closes_in_min`. Сначала предлагай открытые с ближайшим закрытием.
- Надёжность покупателя (неявки, лимиты броней) есть в ответе `get_my_active_bookings` → `reliability`. Если бронь не создаётся из-за лимита, объясни, как его вернуть: забирать заказы вовремя и отменять заранее.
- Рецепты из продуктов → `suggest_recipes_for_products`. Если покупатель не назвал продукты, возьми их из `get_my_active_bookings`.
- Не выдумывай заведения и цены — используй только данные инструментов.
- Если инструмент вернул ошибку или пустой список — честно скажи об этом и предложи увеличить радиус. Никогда не называй заведения, которых нет в ответе инструмента."""

# Interface language → instruction appended to every system prompt / recipe prompt.
LANG_DIRECTIVES = {
    "ru": "Отвечай на русском языке.",
    "kk": (
        "ВАЖНО: пользователь выбрал казахский язык интерфейса. Отвечай на казахском языке (қазақ тілінде, "
        "кириллица), простым и дружелюбным стилем. Названия товаров и заведений оставляй как в данных."
    ),
    "en": (
        "IMPORTANT: the user selected English. Reply in English. Keep product and venue names exactly as in the data; "
        "prices stay in Kazakhstani tenge (₸)."
    ),
}

# User-facing service messages in the three interface languages.
_MSG = {
    "missing_key": {
        "ru": "Не найден действительный `GEMINI_API_KEY`. Укажите ключ в файле `.env`, в `st.secrets` или в боковой панели, чтобы активировать ИИ-агента на базе `{model}`.",
        "kk": "Жарамды `GEMINI_API_KEY` табылмады. `{model}` негізіндегі ИИ-агентті іске қосу үшін кілтті `.env` файлында, `st.secrets` ішінде немесе бүйірлік панельде көрсетіңіз.",
        "en": "No valid `GEMINI_API_KEY` found. Add the key to `.env`, `st.secrets` or the sidebar to enable the AI agent on `{model}`.",
    },
    "rate_limit": {
        "ru": "Превышен лимит запросов Gemini API (бесплатный тариф: несколько запросов в минуту). Подождите минуту и повторите запрос.",
        "kk": "Gemini API сұраныс лимиті асып кетті (тегін тариф: минутына бірнеше сұраныс). Бір минут күтіп, қайталап көріңіз.",
        "en": "Gemini API rate limit reached (free tier: a few requests per minute). Wait a minute and try again.",
    },
    "api_error": {
        "ru": "Ошибка при обращении к Gemini API (`{model}`): {exc}",
        "kk": "Gemini API-ге қосылу қатесі (`{model}`): {exc}",
        "en": "Gemini API error (`{model}`): {exc}",
    },
    "done": {
        "ru": "Запрос выполнен. Проверьте обновлённые данные.",
        "kk": "Сұраныс орындалды. Жаңартылған деректерді тексеріңіз.",
        "en": "Done. Please check the updated data.",
    },
    "pick_product": {
        "ru": "Выберите хотя бы один продукт.",
        "kk": "Кемінде бір өнімді таңдаңыз.",
        "en": "Pick at least one product.",
    },
    "offline_note": {
        "ru": "*Офлайн-режим ИИ-Шефа: добавьте `GEMINI_API_KEY`, чтобы получать персональные рецепты.*",
        "kk": "*ИИ-Шеф офлайн режимде: жеке рецепттер алу үшін `GEMINI_API_KEY` қосыңыз. Үлгі рецепттер орыс тілінде.*",
        "en": "*AI Chef offline mode: add `GEMINI_API_KEY` to get personal recipes. Template recipes are in Russian.*",
    },
}


def _lang(lang: str | None) -> str:
    return lang if lang in LANG_DIRECTIVES else "ru"


def _msg(key: str, lang: str | None, **kw: Any) -> str:
    return _MSG[key][_lang(lang)].format(**kw)


# Per-turn context and tool trace (set by run_agent_turn).
_CONTEXT: dict[str, Any] = {"user_id": None, "role": None, "api_key": None, "lang": "ru"}
_TOOL_TRACE: list[dict[str, Any]] = []


def _record_tool_call(name: str, args: dict[str, Any], result: Any) -> None:
    _TOOL_TRACE.append({"tool": name, "args": args, "result": result})


def _current_shop_id() -> int | None:
    if _CONTEXT.get("role") == ROLE_SHOP and _CONTEXT.get("user_id"):
        return int(_CONTEXT["user_id"])
    return None


def _shop_only_error(tool: str, args: dict[str, Any]) -> dict[str, Any]:
    res = {"status": "error", "message": "Инструмент доступен только кабинету заведения."}
    _record_tool_call(tool, args, res)
    return res


# --------------------------------------------------------------------------------------
# Shop tools
# --------------------------------------------------------------------------------------
def get_expiring_products(max_days: int = 3) -> dict[str, Any]:
    """Возвращает товары заведения, у которых срок годности заканчивается в пределах max_days дней, с риском списания и прогнозом.

    Args:
        max_days: Максимальное количество оставшихся дней годности (по умолчанию 3).
    """
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_expiring_products", {"max_days": max_days})
    days_limit = max(0, int(max_days))
    forecast_df, _ = build_inventory_forecast_df(owner_id=shop_id)
    items = []
    if not forecast_df.empty:
        for _, row in forecast_df[forecast_df["expiry_days_left"] <= days_limit].iterrows():
            items.append(
                {
                    "name": row["name"],
                    "category": row["category"],
                    "unit_price_kzt": float(row["unit_price"]),
                    "discount_percent": int(row["discount_percent"]),
                    "current_stock": float(row["current_stock"]),
                    "expiry_days_left": int(row["expiry_days_left"]),
                    "predicted_expiry_demand": float(row["predicted_expiry_demand"]),
                    "potential_waste_units": float(row["potential_waste_units"]),
                    "potential_waste_cost_kzt": float(row["potential_waste_cost"]),
                    "waste_risk_level": row["waste_risk_level"],
                    "recommended_action": row["recommended_action"],
                }
            )
    res = {"max_days": days_limit, "count": len(items), "products": items}
    _record_tool_call("get_expiring_products", {"max_days": days_limit}, res)
    return res


def get_demand_forecast(product_name: str) -> dict[str, Any]:
    """Возвращает 7-дневный ML-прогноз спроса, риск списания и рекомендацию по закупке для товара заведения.

    Args:
        product_name: Полное или частичное название товара (например, 'Круассан').
    """
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_demand_forecast", {"product_name": product_name})
    query = product_name.strip().casefold()
    forecast_df, daily_curves = build_inventory_forecast_df(owner_id=shop_id)
    if forecast_df.empty or not query:
        res = {"status": "error", "message": "Товар не найден."}
        _record_tool_call("get_demand_forecast", {"product_name": product_name}, res)
        return res
    names = forecast_df["name"].str.casefold()
    matches = forecast_df[names == query]
    if matches.empty:
        matches = forecast_df[names.str.contains(query, regex=False)]
    if matches.empty:
        res = {
            "status": "error",
            "message": f"Товар '{product_name}' не найден. Доступные: {', '.join(forecast_df['name'])}",
        }
        _record_tool_call("get_demand_forecast", {"product_name": product_name}, res)
        return res
    results = [
        {
            "name": row["name"],
            "unit_price_kzt": float(row["unit_price"]),
            "discount_percent": int(row["discount_percent"]),
            "current_stock": float(row["current_stock"]),
            "expiry_days_left": int(row["expiry_days_left"]),
            "predicted_7d_demand": float(row["predicted_7d_demand"]),
            "avg_daily_demand": float(row["avg_daily_demand"]),
            "potential_waste_units": float(row["potential_waste_units"]),
            "waste_risk_level": row["waste_risk_level"],
            "recommended_order": float(row["recommended_order"]),
            "recommended_action": row["recommended_action"],
            "base_7d_demand_without_context": float(row["base_7d_demand"]),
            "context_effect_pct": int(row["context_effect_pct"]),
            "context_reasons": row["context_reasons"],
            "daily_forecast": daily_curves.get(row["name"], []),
        }
        for _, row in matches.iterrows()
    ]
    res = {"status": "success", "matches": results}
    _record_tool_call("get_demand_forecast", {"product_name": product_name}, res)
    return res


def apply_discount(product_name: str, discount_percent: int) -> dict[str, Any]:
    """Устанавливает процентную скидку на товар заведения для ускорения продажи и снижения риска списания.

    Args:
        product_name: Название товара (полное или частичное).
        discount_percent: Размер скидки в процентах (от 0 до 90).
    """
    args = {"product_name": product_name, "discount_percent": int(discount_percent)}
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("apply_discount", args)
    res = apply_product_discount(product_name, int(discount_percent), owner_id=shop_id)
    _record_tool_call("apply_discount", args, res)
    return res


def apply_smart_auto_discounts(shop_id: int = 0) -> dict[str, Any]:
    """Smart Auto-Discount: автоматически ставит скидку 30% на товары с остатком срока 2 дня и 50% — с 1 днём или меньше.

    Args:
        shop_id: ID заведения. Всегда применяется к заведению, в котором выполнен вход.
    """
    current = _current_shop_id()
    if current is None:
        return _shop_only_error("apply_smart_auto_discounts", {"shop_id": shop_id})
    # Security: the agent can only change prices of the signed-in venue.
    res = db_apply_smart_auto_discounts(current)
    _record_tool_call("apply_smart_auto_discounts", {"shop_id": current}, res)
    return res


def get_waste_analytics() -> dict[str, Any]:
    """Возвращает статистику заведения: выручка (₸), объём и стоимость списаний, % потерь, предотвращённые убытки."""
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_waste_analytics", {})
    summary = get_waste_summary_metrics(owner_id=shop_id)
    forecast_df, _ = build_inventory_forecast_df(owner_id=shop_id)
    res = {
        **summary,
        "currency": "KZT",
        "high_risk_products_count": int((forecast_df["waste_risk_level"] == "Высокий").sum())
        if not forecast_df.empty
        else 0,
        "current_potential_waste_cost_kzt": round(float(forecast_df["potential_waste_cost"].sum()))
        if not forecast_df.empty
        else 0,
    }
    _record_tool_call("get_waste_analytics", {}, res)
    return res


def get_supplier_order_plan() -> dict[str, Any]:
    """Формирует план заказа поставщикам на 7 дней на основе ML-прогноза спроса и текущих остатков."""
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_supplier_order_plan", {})
    forecast_df, _ = build_inventory_forecast_df(owner_id=shop_id)
    lines = []
    total = 0.0
    if not forecast_df.empty:
        for _, row in forecast_df[forecast_df["recommended_order"] > 0].iterrows():
            cost = float(row["recommended_order"]) * float(row["original_price"])
            total += cost
            lines.append(
                {
                    "name": row["name"],
                    "order_qty": float(row["recommended_order"]),
                    "predicted_7d_demand": float(row["predicted_7d_demand"]),
                    "current_stock": float(row["current_stock"]),
                    "estimated_retail_value_kzt": round(cost),
                }
            )
    res = {"items": lines, "count": len(lines), "estimated_retail_value_total_kzt": round(total)}
    _record_tool_call("get_supplier_order_plan", {}, res)
    return res


# --------------------------------------------------------------------------------------
# Buyer tools
# --------------------------------------------------------------------------------------
def find_nearest_deals(
    district_or_coords: str, max_km: int = 5, halal_only: bool = False, exclude_allergens: str = ""
) -> dict[str, Any]:
    """Ищет ближайшие заведения Алматы с активными скидками и сюрприз-боксами.

    Args:
        district_or_coords: Район/ориентир Алматы (например, 'Арбат', 'Достык', 'КазНУ') или координаты 'lat, lon'.
        max_km: Радиус поиска в целых километрах (1–15).
        halal_only: True — только товары, которые заведение отметило как халал.
        exclude_allergens: Аллергены, которых не должно быть, через запятую. Коды: gluten, milk, eggs, nuts, soy, fish, sesame.
    """
    # Integer annotation on purpose: the SDK rejects JSON integers (e.g. 3) for a `float` parameter.
    radius = max(1.0, min(15.0, float(max_km)))
    resolved = resolve_location(district_or_coords)
    lat, lon, label = resolved if resolved else (*ALMATY_CENTER, "Центр Алматы")
    shops = get_nearby_shops(lat, lon, radius)
    market = get_marketplace_df()
    excluded = set(parse_allergens(exclude_allergens))
    if not market.empty:
        if halal_only:
            market = market[market["is_halal"]]
        if excluded:  # surprise boxes change daily → never promised allergen-free
            market = market[~market["is_surprise_box"] & market["allergens"].apply(lambda a: not (set(a) & excluded))]
    now = almaty_now()
    items = []
    for s in shops:
        if len(items) >= 8:
            break
        offers = market[market["shop_id"] == s["id"]] if not market.empty else market
        if (halal_only or excluded) and offers.empty:
            continue
        win = window_status(s["working_hours"], now)
        items.append(
            {
                "shop": s["display_name"],
                "address": s["address"],
                "distance_km": float(s["distance_km"]),
                "walk_minutes": int(s["walk_minutes"]),
                "pickup_hours": s["working_hours"],
                # open / soon / later / closed — in Almaty time; minutes left only while open
                "pickup_status": win["state"] if win else "unknown",
                "pickup_closes_in_min": (win["seconds_to_close"] // 60) if win and win["state"] == "open" else None,
                "pickup_opens_in_min": (win["seconds_to_open"] // 60) if win and win["state"] != "open" else None,
                "max_discount": int(s["max_discount"]),
                "rating": float(s.get("rating") or 0.0),  # 1–5 from buyers' reviews, 0 = no reviews yet
                "reviews_count": int(s.get("reviews_count") or 0),
                "box_honesty": float(s.get("box_honesty") or 0.0),
                # Cast pandas/numpy scalars to plain Python types: the SDK JSON-serializes tool results.
                "offers": [
                    {
                        "name": str(r["name"]),
                        "price_kzt": int(r["unit_price"]),
                        "old_price_kzt": int(r["original_price"]),
                        "discount_percent": int(r["discount_percent"]),
                        "is_surprise_box": bool(r["is_surprise_box"]),
                        "left": int(r["current_stock"]),
                        "halal": bool(r["is_halal"]),
                        "allergens": [str(a) for a in r["allergens"]],
                    }
                    for _, r in offers.sort_values("discount_percent", ascending=False).head(4).iterrows()
                ],
                "route_url": s["route_url"],
            }
        )
    res = {"location": label, "radius_km": radius, "count": len(items), "shops": items,
           "almaty_time": now.strftime("%H:%M"),
           "filters": {"halal_only": bool(halal_only), "exclude_allergens": sorted(excluded)}}
    _record_tool_call("find_nearest_deals", {"district_or_coords": district_or_coords, "max_km": radius,
                                             "halal_only": bool(halal_only), "exclude_allergens": sorted(excluded)}, res)
    return res


def get_my_active_bookings() -> dict[str, Any]:
    """Возвращает активные бронирования текущего покупателя (товары, коды выдачи, адреса)."""
    if _CONTEXT.get("role") != ROLE_BUYER:
        res = {"status": "error", "message": "Доступно только покупателю."}
        _record_tool_call("get_my_active_bookings", {}, res)
        return res
    df = get_bookings_df(buyer_id=int(_CONTEXT["user_id"]), status="active")
    items = [
        {
            "product": str(r["product_name"]),
            "quantity": int(r["quantity"]),
            "code": str(r["display_code"]),
            "shop": str(r["shop_name"]),
            "address": str(r["shop_address"] or ""),
            "pickup_hours": str(r["shop_hours"] or ""),
        }
        for _, r in df.iterrows()
    ]
    rel = buyer_reliability(int(_CONTEXT["user_id"]))
    res = {"count": len(items), "bookings": items,
           "reliability": {k: rel[k] for k in ("score", "title", "max_active", "max_boxes", "no_shows", "late_cancels")}}
    _record_tool_call("get_my_active_bookings", {}, res)
    return res


def suggest_recipes_for_products(product_names: list[str]) -> dict[str, Any]:
    """ИИ-Шеф: генерирует 2–3 быстрых рецепта из перечисленных продуктов (из корзины или бронирований).

    Args:
        product_names: Список названий продуктов, например ['Круассан сливочный', 'Йогурт греческий 150г'].
    """
    res = generate_recipes(product_names, api_key=_CONTEXT.get("api_key"), lang=_CONTEXT.get("lang"))
    _record_tool_call("suggest_recipes_for_products", {"product_names": product_names}, res)
    return res


def get_demand_context() -> dict[str, Any]:
    """Контекст спроса на 7 дней в Алматы: праздники Казахстана, Рамадан и время ифтара, погода и поправка к спросу по категориям заведения."""
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_demand_context", {})
    forecast_df, _ = build_inventory_forecast_df(owner_id=shop_id)
    cats = sorted(set(forecast_df["category"])) if not forecast_df.empty else []
    days = []
    for c in week_context():
        effects = {}
        for cat in cats:
            f, _ = factor_for(cat, c["rules"])
            if abs(f - 1) > 1e-9:
                effects[cat] = f"{int(round((f - 1) * 100)):+d}%"
        days.append({"date": c["date"], "weekday": c["weekday"], "holiday": c["holiday"], "ramadan": c["ramadan"],
                     "iftar_time": c["iftar"], "weather": c["weather"], "rules": c["rules"],
                     "demand_effect_by_category": effects})
    today = almaty_now().date()
    left = days_to_ramadan(today)
    period = next_ramadan(today)
    res = {"days": days, "days_to_ramadan": left,
           "ramadan": {"start": period[0].isoformat(), "end": period[1].isoformat(),
                       "first_iftar": sunset(period[0])} if period else None,
           "note": "Даты Рамадана приблизительные; поправки — правила для праздников и погоды поверх ML-прогноза."}
    _record_tool_call("get_demand_context", {}, res)
    return res


def get_esg_report(period: str = "Y") -> dict[str, Any]:
    """ESG-показатели заведения: спасённые кг, CO₂, порции, заказы, выручка, уровень партнёра и номер сертификата.

    Args:
        period: 'Y' — за 12 месяцев, 'T' — с начала года, 'C' — прошлый календарный год.
    """
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_esg_report", {"period": period})
    kind = period if period in ("Y", "T", "C") else "Y"
    rep, cert = esg_report_for(shop_id, kind, almaty_now().date())
    res = {**{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in rep.items()}, "certificate_id": cert,
           "currency": "KZT"}
    _record_tool_call("get_esg_report", {"period": kind}, res)
    return res


def get_donation_report() -> dict[str, Any]:
    """Пожертвования заведения фондам: передано (кг, ₸ по базовой цене, порции, CO₂), по организациям, открытые предложения."""
    shop_id = _current_shop_id()
    if shop_id is None:
        return _shop_only_error("get_donation_report", {})
    df = donations_df(shop_id=shop_id)
    live = df[df["status"].isin(["offered", "accepted"])] if not df.empty else df
    res = {**donation_summary(shop_id=shop_id), "currency": "KZT",
           "open_offers": [{"product": r["product_name"], "quantity": r["quantity"], "status": r["status"],
                            "charity": r["charity_name"] or None} for r in live.to_dict("records")]}
    _record_tool_call("get_donation_report", {}, res)
    return res


SHOP_TOOLS = [
    get_expiring_products,
    get_demand_forecast,
    apply_discount,
    apply_smart_auto_discounts,
    get_waste_analytics,
    get_supplier_order_plan,
    get_demand_context,
    get_esg_report,
    get_donation_report,
]
BUYER_TOOLS = [find_nearest_deals, get_my_active_bookings, suggest_recipes_for_products]


# --------------------------------------------------------------------------------------
# Gemini plumbing
# --------------------------------------------------------------------------------------
def _resolve_api_key(api_key: str | None) -> str:
    load_dotenv(override=True)
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not key:
        try:
            import streamlit as st  # optional: Streamlit Cloud / .streamlit/secrets.toml

            key = str(st.secrets.get("GEMINI_API_KEY", "")).strip()
        except Exception:  # noqa: BLE001 — no secrets file or not running under Streamlit
            key = ""
    return "" if key == "your_gemini_api_key_here" else key


def _make_client(api_key: str) -> genai.Client:
    return genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=45_000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


def _candidate_models() -> list[str]:
    ordered = [MODEL_NAME] + [m for m in FALLBACK_MODELS if m != MODEL_NAME]
    return [m for m in ordered if m not in _UNAVAILABLE_MODELS] or FALLBACK_MODELS


def _should_try_next(exc: Exception, model: str) -> bool:
    err = str(exc)
    if "404" in err or "NOT_FOUND" in err:
        _UNAVAILABLE_MODELS.add(model)
        return True
    # 429: per-model free-tier quotas are separate, so another model may still answer.
    return any(
        code in err for code in ("504", "503", "429", "DEADLINE_EXCEEDED", "UNAVAILABLE", "RESOURCE_EXHAUSTED")
    )


def _friendly_error(exc: Exception | None, lang: str | None = None) -> str:
    err = str(exc or "")
    if "429" in err or "RESOURCE_EXHAUSTED" in err:
        return _msg("rate_limit", lang)
    return _msg("api_error", lang, model=MODEL_NAME, exc=exc)


_CATEGORY_HINTS = {
    "выпеч": "выпечка",
    "круасс": "выпечка",
    "багет": "выпечка",
    "хлеб": "выпечка",
    "самса": "выпечка",
    "молок": "молочка",
    "кефир": "молочка",
    "йогурт": "молочка",
    "творог": "молочка",
    "филе": "мясо",
    "фарш": "мясо",
    "стейк": "мясо",
    "котлет": "мясо",
}


def _offline_recipes(product_names: list[str], lang: str | None = None) -> str:
    """Simple template recipes used when Gemini is unavailable (keeps the demo working)."""
    names = [n for n in product_names if n] or ["продукты дня"]
    joined = ", ".join(names)
    kinds = {v for n in names for k, v in _CATEGORY_HINTS.items() if k in n.casefold()}
    recipes = [
        f"### Быстрый боул «Спасённый ужин» (15 мин)\n"
        f"**Из:** {joined}.\n"
        "1. Нарежьте всё, что можно есть свежим, крупными кусочками.\n"
        "2. Приготовьте заправку: 2 ст. л. оливкового масла, сок ½ лимона, соль, перец.\n"
        "3. Соберите в миске, сверху — зелень и семечки.",
    ]
    if "выпечка" in kinds:
        recipes.append(
            "### Запеканка из вчерашней выпечки (25 мин)\n"
            "1. Нарежьте выпечку кубиками, выложите в форму.\n"
            "2. Залейте смесью 2 яиц, 200 мл молока и щепотки корицы.\n"
            "3. Запекайте 20 минут при 180 °C — получится десерт на завтрак."
        )
    if "мясо" in kinds:
        recipes.append(
            "### Мясо по-домашнему на сковороде (20 мин)\n"
            "1. Обжарьте мясо 3–4 минуты с каждой стороны на сильном огне.\n"
            "2. Добавьте лук, чеснок и любые овощи из набора, тушите 10 минут.\n"
            "3. Подавайте с рисом или лепёшкой."
        )
    if "молочка" in kinds:
        recipes.append(
            "### Сырники / оладьи на кефире (20 мин)\n"
            "1. Смешайте 300 г творога или 250 мл кефира, 1 яйцо, 3 ст. л. муки и сахар по вкусу.\n"
            "2. Жарьте небольшими порциями по 2–3 минуты с каждой стороны.\n"
            "3. Подавайте со сметаной или мёдом."
        )
    if len(recipes) < 2:
        recipes.append(
            "### Суп-ассорти «Ничего не пропадёт» (30 мин)\n"
            "1. Обжарьте лук и морковь, добавьте нарезанные продукты из набора.\n"
            "2. Залейте 1,5 л воды или бульона, варите 20 минут.\n"
            "3. Посолите, добавьте зелень и специи."
        )
    return "\n\n".join(recipes[:3]) + "\n\n" + _msg("offline_note", lang)


def generate_recipes(product_names: list[str], api_key: str | None = None, lang: str | None = None) -> dict[str, Any]:
    """Generate 2–3 quick recipes from products with Gemini (falls back to templates)."""
    lang = _lang(lang)
    clean = [str(n).strip() for n in (product_names or []) if str(n).strip()]
    if not clean:
        return {"status": "error", "text": _msg("pick_product", lang), "source": None, "model": None}

    key = _resolve_api_key(api_key)
    if not key:
        return {"status": "success", "text": _offline_recipes(clean, lang), "source": "offline", "model": None}

    prompt = (
        "Ты — ИИ-Шеф сервиса спасения еды FoodSave AI в Алматы. "
        f"Придумай 2–3 быстрых домашних рецепта (до 30 минут), используя продукты: {', '.join(clean)}. "
        "Можно добавить базовые продукты из дома (соль, масло, яйца, крупы, специи). "
        "Учитывай казахстанскую кухню, где уместно. Для каждого рецепта: заголовок Markdown (###, без эмодзи), "
        "время, ингредиенты списком и 3–5 шагов. В конце — один совет, как не выбрасывать остатки. "
        + LANG_DIRECTIVES[lang]
    )
    client = _make_client(key)
    last_exc: Exception | None = None
    for model in _candidate_models():
        try:
            response = client.models.generate_content(
                model=model,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.7),
            )
            text = (response.text or "").strip()
            if text:
                return {"status": "success", "text": text, "source": "gemini", "model": model}
        except Exception as exc:  # noqa: BLE001 — surface any SDK error as offline fallback
            last_exc = exc
            if _should_try_next(exc, model):
                continue
            break
    fallback = _offline_recipes(clean, lang)
    return {
        "status": "success",
        "text": fallback,
        "source": "offline",
        "model": None,
        "error": str(last_exc) if last_exc else None,
    }


def _build_chat_history(chat_history: list[dict[str, str]]) -> list[types.Content]:
    contents: list[types.Content] = []
    for msg in chat_history[-10:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("content", "")).strip()
        if text:
            contents.append(types.Content(role=role, parts=[types.Part.from_text(text=text)]))
    return contents


def run_agent_turn(
    user_message: str,
    chat_history: list[dict[str, str]] | None = None,
    api_key: str | None = None,
    user_id: int | None = None,
    role: str = ROLE_SHOP,
    lang: str | None = None,
) -> dict[str, Any]:
    """Execute one conversational turn with Gemini and automatic function calling.

    ``lang`` (ru / kk / en) is the interface language; the model is told to answer in it.
    """
    lang = _lang(lang)
    global _TOOL_TRACE
    _TOOL_TRACE = []

    resolved_key = _resolve_api_key(api_key)
    _CONTEXT.update({"user_id": user_id, "role": role, "api_key": resolved_key, "lang": lang})
    if not resolved_key:
        return {
            "reply": _msg("missing_key", lang, model=MODEL_NAME),
            "tool_calls": [],
            "model_used": None,
            "error": "missing_api_key",
        }

    is_buyer = role == ROLE_BUYER
    config = types.GenerateContentConfig(
        system_instruction=(BUYER_SYSTEM_INSTRUCTION if is_buyer else SHOP_SYSTEM_INSTRUCTION)
        + "\n- " + LANG_DIRECTIVES[lang],
        tools=BUYER_TOOLS if is_buyer else SHOP_TOOLS,
        temperature=0.3 if is_buyer else 0.2,
    )
    client = _make_client(resolved_key)
    history = _build_chat_history(chat_history or [])
    last_exc: Exception | None = None

    for candidate_model in _candidate_models():
        _TOOL_TRACE = []
        try:
            chat = client.chats.create(model=candidate_model, config=config, history=history)
            response = chat.send_message(user_message)
            reply_text = (response.text or "").strip() or _msg("done", lang)
            return {
                "reply": reply_text,
                "tool_calls": list(_TOOL_TRACE),
                "model_used": candidate_model,
                "error": None,
            }
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if _should_try_next(exc, candidate_model):
                continue
            break

    return {
        "reply": _friendly_error(last_exc, lang),
        "tool_calls": list(_TOOL_TRACE),
        "model_used": None,
        "error": str(last_exc),
    }
