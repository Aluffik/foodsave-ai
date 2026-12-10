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
from geo_utils import ALMATY_CENTER, get_nearby_shops, resolve_location
from ml_model import build_inventory_forecast_df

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
- Отвечай на русском языке, чётко и структурированно. Все суммы — в казахстанских тенге (₸), без рублей.
- Опирайся ТОЛЬКО на данные из инструментов. Не выдумывай цены и товары. Если инструмент вернул ошибку — сообщи о ней.
- Истекающие товары → `get_expiring_products`. Прогноз по товару → `get_demand_forecast`.
- Ручная скидка → `apply_discount`. Автоматическая уценка по сроку годности (2 дня → 30%, 1 день → 50%) → `apply_smart_auto_discounts`.
- Статистика потерь и выручки → `get_waste_analytics`. Заказ поставщикам → `get_supplier_order_plan`.
- После действий кратко резюмируй: что изменилось (старые/новые цены в ₸, скидки) и что рекомендуешь."""

BUYER_SYSTEM_INSTRUCTION = """Ты — ИИ-Шеф платформы FoodSave AI в Алматы. Помогаешь покупателю находить уценённые продукты и сюрприз-боксы рядом и готовить из них.

Правила:
- Отвечай на русском языке, дружелюбно и кратко. Цены — в тенге (₸).
- Поиск ближайших предложений → `find_nearest_deals` (район Алматы, ориентир или координаты "lat, lon").
- Рецепты из продуктов → `suggest_recipes_for_products`. Если покупатель не назвал продукты, возьми их из `get_my_active_bookings`.
- Не выдумывай заведения и цены — используй только данные инструментов.
- Если инструмент вернул ошибку или пустой список — честно скажи об этом и предложи увеличить радиус. Никогда не называй заведения, которых нет в ответе инструмента."""

# Per-turn context and tool trace (set by run_agent_turn).
_CONTEXT: dict[str, Any] = {"user_id": None, "role": None, "api_key": None}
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
def find_nearest_deals(district_or_coords: str, max_km: int = 5) -> dict[str, Any]:
    """Ищет ближайшие заведения Алматы с активными скидками и сюрприз-боксами.

    Args:
        district_or_coords: Район/ориентир Алматы (например, 'Арбат', 'Достык', 'КазНУ') или координаты 'lat, lon'.
        max_km: Радиус поиска в целых километрах (1–15).
    """
    # Integer annotation on purpose: the SDK rejects JSON integers (e.g. 3) for a `float` parameter.
    radius = max(1.0, min(15.0, float(max_km)))
    resolved = resolve_location(district_or_coords)
    lat, lon, label = resolved if resolved else (*ALMATY_CENTER, "Центр Алматы")
    shops = get_nearby_shops(lat, lon, radius)
    market = get_marketplace_df()
    items = []
    for s in shops[:8]:
        offers = market[market["shop_id"] == s["id"]] if not market.empty else market
        items.append(
            {
                "shop": s["display_name"],
                "address": s["address"],
                "distance_km": float(s["distance_km"]),
                "walk_minutes": int(s["walk_minutes"]),
                "pickup_hours": s["working_hours"],
                "max_discount": int(s["max_discount"]),
                # Cast pandas/numpy scalars to plain Python types: the SDK JSON-serializes tool results.
                "offers": [
                    {
                        "name": str(r["name"]),
                        "price_kzt": int(r["unit_price"]),
                        "old_price_kzt": int(r["original_price"]),
                        "discount_percent": int(r["discount_percent"]),
                        "is_surprise_box": bool(r["is_surprise_box"]),
                        "left": int(r["current_stock"]),
                    }
                    for _, r in offers.sort_values("discount_percent", ascending=False).head(4).iterrows()
                ],
                "route_url": s["route_url"],
            }
        )
    res = {"location": label, "radius_km": radius, "count": len(items), "shops": items}
    _record_tool_call("find_nearest_deals", {"district_or_coords": district_or_coords, "max_km": radius}, res)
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
    res = {"count": len(items), "bookings": items}
    _record_tool_call("get_my_active_bookings", {}, res)
    return res


def suggest_recipes_for_products(product_names: list[str]) -> dict[str, Any]:
    """ИИ-Шеф: генерирует 2–3 быстрых рецепта из перечисленных продуктов (из корзины или бронирований).

    Args:
        product_names: Список названий продуктов, например ['Круассан сливочный', 'Йогурт греческий 150г'].
    """
    res = generate_recipes(product_names, api_key=_CONTEXT.get("api_key"))
    _record_tool_call("suggest_recipes_for_products", {"product_names": product_names}, res)
    return res


SHOP_TOOLS = [
    get_expiring_products,
    get_demand_forecast,
    apply_discount,
    apply_smart_auto_discounts,
    get_waste_analytics,
    get_supplier_order_plan,
]
BUYER_TOOLS = [find_nearest_deals, get_my_active_bookings, suggest_recipes_for_products]


# --------------------------------------------------------------------------------------
# Gemini plumbing
# --------------------------------------------------------------------------------------
def _resolve_api_key(api_key: str | None) -> str:
    load_dotenv(override=True)
    key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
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


def _friendly_error(exc: Exception | None) -> str:
    err = str(exc or "")
    if "429" in err or "RESOURCE_EXHAUSTED" in err:
        return (
            "⏳ Превышен лимит запросов Gemini API (бесплатный тариф: несколько запросов в минуту). "
            "Подождите минуту и повторите запрос."
        )
    return f"Ошибка при обращении к Gemini API (`{MODEL_NAME}`): {exc}"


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


def _offline_recipes(product_names: list[str]) -> str:
    """Simple template recipes used when Gemini is unavailable (keeps the demo working)."""
    names = [n for n in product_names if n] or ["продукты дня"]
    joined = ", ".join(names)
    kinds = {v for n in names for k, v in _CATEGORY_HINTS.items() if k in n.casefold()}
    recipes = [
        f"### 🥗 Быстрый боул «Спасённый ужин» (15 мин)\n"
        f"**Из:** {joined}.\n"
        "1. Нарежьте всё, что можно есть свежим, крупными кусочками.\n"
        "2. Приготовьте заправку: 2 ст. л. оливкового масла, сок ½ лимона, соль, перец.\n"
        "3. Соберите в миске, сверху — зелень и семечки.",
    ]
    if "выпечка" in kinds:
        recipes.append(
            "### 🍞 Запеканка из вчерашней выпечки (25 мин)\n"
            "1. Нарежьте выпечку кубиками, выложите в форму.\n"
            "2. Залейте смесью 2 яиц, 200 мл молока и щепотки корицы.\n"
            "3. Запекайте 20 минут при 180 °C — получится десерт на завтрак."
        )
    if "мясо" in kinds:
        recipes.append(
            "### 🍳 Мясо по-домашнему на сковороде (20 мин)\n"
            "1. Обжарьте мясо 3–4 минуты с каждой стороны на сильном огне.\n"
            "2. Добавьте лук, чеснок и любые овощи из набора, тушите 10 минут.\n"
            "3. Подавайте с рисом или лепёшкой."
        )
    if "молочка" in kinds:
        recipes.append(
            "### 🥞 Сырники / оладьи на кефире (20 мин)\n"
            "1. Смешайте 300 г творога или 250 мл кефира, 1 яйцо, 3 ст. л. муки и сахар по вкусу.\n"
            "2. Жарьте небольшими порциями по 2–3 минуты с каждой стороны.\n"
            "3. Подавайте со сметаной или мёдом."
        )
    if len(recipes) < 2:
        recipes.append(
            "### 🍲 Суп-ассорти «Ничего не пропадёт» (30 мин)\n"
            "1. Обжарьте лук и морковь, добавьте нарезанные продукты из набора.\n"
            "2. Залейте 1,5 л воды или бульона, варите 20 минут.\n"
            "3. Посолите, добавьте зелень и специи."
        )
    return "\n\n".join(recipes[:3]) + "\n\n*Офлайн-режим ИИ-Шефа: добавьте `GEMINI_API_KEY`, чтобы получать персональные рецепты.*"


def generate_recipes(product_names: list[str], api_key: str | None = None) -> dict[str, Any]:
    """Generate 2–3 quick recipes from products with Gemini (falls back to templates)."""
    clean = [str(n).strip() for n in (product_names or []) if str(n).strip()]
    if not clean:
        return {"status": "error", "text": "Выберите хотя бы один продукт.", "source": None, "model": None}

    key = _resolve_api_key(api_key)
    if not key:
        return {"status": "success", "text": _offline_recipes(clean), "source": "offline", "model": None}

    prompt = (
        "Ты — ИИ-Шеф сервиса спасения еды FoodSave AI в Алматы. "
        f"Придумай 2–3 быстрых домашних рецепта (до 30 минут), используя продукты: {', '.join(clean)}. "
        "Можно добавить базовые продукты из дома (соль, масло, яйца, крупы, специи). "
        "Учитывай казахстанскую кухню, где уместно. Для каждого рецепта: заголовок Markdown (### с эмодзи), "
        "время, ингредиенты списком и 3–5 шагов. В конце — один совет, как не выбрасывать остатки. Пиши по-русски."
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
    fallback = _offline_recipes(clean)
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
) -> dict[str, Any]:
    """Execute one conversational turn with Gemini and automatic function calling."""
    global _TOOL_TRACE
    _TOOL_TRACE = []

    resolved_key = _resolve_api_key(api_key)
    _CONTEXT.update({"user_id": user_id, "role": role, "api_key": resolved_key})
    if not resolved_key:
        return {
            "reply": (
                "⚠️ Не найден действительный `GEMINI_API_KEY`. Укажите ключ в файле `.env` "
                f"или в боковой панели, чтобы активировать ИИ-агента на базе `{MODEL_NAME}`."
            ),
            "tool_calls": [],
            "model_used": None,
            "error": "missing_api_key",
        }

    is_buyer = role == ROLE_BUYER
    config = types.GenerateContentConfig(
        system_instruction=BUYER_SYSTEM_INSTRUCTION if is_buyer else SHOP_SYSTEM_INSTRUCTION,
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
            reply_text = (response.text or "").strip() or "Запрос выполнен. Проверьте обновлённые данные."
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
        "reply": _friendly_error(last_exc),
        "tool_calls": list(_TOOL_TRACE),
        "model_used": None,
        "error": str(last_exc),
    }
