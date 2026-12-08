"""FoodSave Assistant AI Agent powered by Google Gemini (google-genai SDK) with Function Calling."""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from database import apply_product_discount, get_waste_summary_metrics
from ml_model import build_inventory_forecast_df

load_dotenv()

MODEL_NAME = os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
FALLBACK_MODELS = [
    "gemini-3-flash-preview",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-flash-latest",
]

# Cache models that returned 404 NOT_FOUND for this API key to avoid repeated latency.
_UNAVAILABLE_MODELS: set[str] = set()

SYSTEM_INSTRUCTION = """Ты — FoodSave Assistant, умный ИИ-ассистент по управлению запасами продуктов и сокращению пищевых отходов в розничном магазине.

Твоя задача:
- Отвечать на русском языке четко, структурированно и по делу.
- Опираться ТОЛЬКО на реальные данные из инструментов (tools). Не выдумывай числа, цены или названия товаров.
- Когда пользователь спрашивает про истекающие товары, вызывай `get_expiring_products`.
- Когда спрашивает про прогноз спроса или закупки для конкретного товара, вызывай `get_demand_forecast`.
- Когда просит сделать/установить скидку (в том числе "на товары с высоким риском списания"), сначала проверь список товаров через `get_expiring_products` (или `get_demand_forecast`), а затем вызови `apply_discount` для каждого подходящего товара.
- Когда спрашивает про общую статистику потерь, выручки или сэкономленных средств, вызывай `get_waste_analytics`.
- После выполнения действий кратко резюмируй результат, указав измененные цены, скидки и рекомендации."""

# Per-turn tool execution log so the UI can display called tools transparently.
_TOOL_TRACE: list[dict[str, Any]] = []


def _record_tool_call(name: str, args: dict[str, Any], result: Any) -> None:
    _TOOL_TRACE.append({"tool": name, "args": args, "result": result})


def get_expiring_products(max_days: int = 3) -> dict[str, Any]:
    """Возвращает список товаров, у которых заканчивается срок годности (в пределах max_days дней), вместе с риском списания и прогнозом спроса.

    Args:
        max_days: Максимальное количество оставшихся дней годности (по умолчанию 3).
    """
    days_limit = max(0, int(max_days))
    forecast_df, _ = build_inventory_forecast_df()
    if forecast_df.empty:
        res = {"max_days": days_limit, "count": 0, "products": []}
        _record_tool_call("get_expiring_products", {"max_days": days_limit}, res)
        return res

    expiring = forecast_df[forecast_df["expiry_days_left"] <= days_limit]
    items = [
        {
            "name": row["name"],
            "category": row["category"],
            "unit_price": float(row["unit_price"]),
            "discount_percent": int(row["discount_percent"]),
            "current_stock": float(row["current_stock"]),
            "expiry_days_left": int(row["expiry_days_left"]),
            "predicted_expiry_demand": float(row["predicted_expiry_demand"]),
            "potential_waste_units": float(row["potential_waste_units"]),
            "potential_waste_cost": float(row["potential_waste_cost"]),
            "waste_risk_level": row["waste_risk_level"],
            "recommended_action": row["recommended_action"],
        }
        for _, row in expiring.iterrows()
    ]
    res = {"max_days": days_limit, "count": len(items), "products": items}
    _record_tool_call("get_expiring_products", {"max_days": days_limit}, res)
    return res


def get_demand_forecast(product_name: str) -> dict[str, Any]:
    """Возвращает 7-дневный прогноз спроса, риск списания и рекомендацию по закупке для указанного товара.

    Args:
        product_name: Полное или частичное название товара (например, 'Молоко' или 'Багет французский').
    """
    query = product_name.strip().casefold()
    forecast_df, daily_curves = build_inventory_forecast_df()
    if forecast_df.empty or not query:
        res = {"status": "error", "message": "Товар не найден."}
        _record_tool_call("get_demand_forecast", {"product_name": product_name}, res)
        return res

    exact = forecast_df[forecast_df["name"].str.casefold() == query]
    matches = (
        exact
        if not exact.empty
        else forecast_df[forecast_df["name"].str.casefold().str.contains(query, regex=False)]
    )

    if matches.empty:
        res = {
            "status": "error",
            "message": f"Товар '{product_name}' не найден. Доступные товары: {', '.join(forecast_df['name'].tolist())}",
        }
        _record_tool_call("get_demand_forecast", {"product_name": product_name}, res)
        return res

    results = []
    for _, row in matches.iterrows():
        results.append(
            {
                "name": row["name"],
                "category": row["category"],
                "unit_price": float(row["unit_price"]),
                "discount_percent": int(row["discount_percent"]),
                "current_stock": float(row["current_stock"]),
                "expiry_days_left": int(row["expiry_days_left"]),
                "predicted_7d_demand": float(row["predicted_7d_demand"]),
                "avg_daily_demand": float(row["avg_daily_demand"]),
                "predicted_expiry_demand": float(row["predicted_expiry_demand"]),
                "potential_waste_units": float(row["potential_waste_units"]),
                "waste_risk_level": row["waste_risk_level"],
                "recommended_order": float(row["recommended_order"]),
                "recommended_action": row["recommended_action"],
                "daily_forecast": daily_curves.get(row["name"], []),
            }
        )

    res = {"status": "success", "matches": results}
    _record_tool_call("get_demand_forecast", {"product_name": product_name}, res)
    return res


def apply_discount(product_name: str, discount_percent: int) -> dict[str, Any]:
    """Применяет процентную скидку на товар в базе данных для ускорения распродажи и снижения риска списания.

    Args:
        product_name: Название товара (полное или частичное).
        discount_percent: Размер скидки в процентах (от 0 до 90).
    """
    res = apply_product_discount(product_name=product_name, discount_percent=discount_percent)
    _record_tool_call(
        "apply_discount",
        {"product_name": product_name, "discount_percent": int(discount_percent)},
        res,
    )
    return res


def get_waste_analytics() -> dict[str, Any]:
    """Возвращает общую статистику выручки, объема и стоимости списаний, процента потерь и предотвращенных убытков."""
    summary = get_waste_summary_metrics()
    forecast_df, _ = build_inventory_forecast_df()
    high_risk_count = (
        int((forecast_df["waste_risk_level"] == "Высокий").sum())
        if not forecast_df.empty
        else 0
    )
    potential_waste_cost = (
        round(float(forecast_df["potential_waste_cost"].sum()), 2)
        if not forecast_df.empty
        else 0.0
    )
    res = {
        **summary,
        "high_risk_products_count": high_risk_count,
        "current_potential_waste_cost": potential_waste_cost,
    }
    _record_tool_call("get_waste_analytics", {}, res)
    return res


AGENT_TOOLS = [
    get_expiring_products,
    get_demand_forecast,
    apply_discount,
    get_waste_analytics,
]


def _build_chat_history(chat_history: list[dict[str, str]]) -> list[types.Content]:
    """Convert UI chat messages into google-genai Content history."""
    contents: list[types.Content] = []
    for msg in chat_history[-10:]:
        role = "user" if msg.get("role") == "user" else "model"
        text = str(msg.get("content", "")).strip()
        if text:
            contents.append(
                types.Content(role=role, parts=[types.Part.from_text(text=text)])
            )
    return contents


def run_agent_turn(
    user_message: str,
    chat_history: list[dict[str, str]] | None = None,
    api_key: str | None = None,
) -> dict[str, Any]:
    """Execute one conversational turn with Gemini and automatic function calling."""
    global _TOOL_TRACE
    _TOOL_TRACE = []

    load_dotenv(override=True)
    resolved_key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    if not resolved_key or resolved_key == "your_gemini_api_key_here":
        return {
            "reply": (
                "⚠️ Не найден действительный `GEMINI_API_KEY`. "
                "Укажите ключ в файле `.env` или введите его в боковом меню, "
                f"чтобы активировать ИИ-агента на базе `{MODEL_NAME}`."
            ),
            "tool_calls": [],
            "model_used": None,
            "error": "missing_api_key",
        }

    client = genai.Client(
        api_key=resolved_key,
        http_options=types.HttpOptions(
            timeout=35_000,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    history = _build_chat_history(chat_history or [])
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        tools=AGENT_TOOLS,
        temperature=0.2,
    )

    candidates = [
        m for m in ([MODEL_NAME] + [f for f in FALLBACK_MODELS if f != MODEL_NAME])
        if m not in _UNAVAILABLE_MODELS
    ] or FALLBACK_MODELS
    last_exc: Exception | None = None

    for candidate_model in candidates:
        _TOOL_TRACE = []
        try:
            chat = client.chats.create(
                model=candidate_model,
                config=config,
                history=history,
            )
            response = chat.send_message(user_message)
            reply_text = (response.text or "").strip()
            if not reply_text:
                reply_text = "Запрос выполнен. Проверьте обновленные данные в таблице запасов."

            return {
                "reply": reply_text,
                "tool_calls": list(_TOOL_TRACE),
                "model_used": candidate_model,
                "error": None,
            }
        except Exception as exc:
            last_exc = exc
            err_str = str(exc)
            if "404" in err_str or "NOT_FOUND" in err_str:
                _UNAVAILABLE_MODELS.add(candidate_model)
                continue
            if any(code in err_str for code in ("504", "503", "DEADLINE_EXCEEDED", "UNAVAILABLE")):
                continue
            break

    return {
        "reply": f"Ошибка при обращении к Gemini API (`{MODEL_NAME}`): {last_exc}",
        "tool_calls": list(_TOOL_TRACE),
        "model_used": None,
        "error": str(last_exc),
    }
