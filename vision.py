"""Gemini Vision: a partner photographs products → draft product cards to review and save.

The model only drafts: name, category, description, price, weight, visible quantity, shelf-life
estimate and likely allergens. The partner confirms every field before anything is saved, and the
halal mark is never suggested (it is the venue's declaration, see dietary.py).
"""

from __future__ import annotations

import base64
import io
from typing import Any, Literal

from google.genai import types
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

from ai_agent import (
    LANG_DIRECTIVES,
    _candidate_models,
    _friendly_error,
    _lang,
    _make_client,
    _msg,
    _resolve_api_key,
    _should_try_next,
)
from dietary import ALLERGEN_CODES, parse_allergens

CATEGORIES = ["Выпечка", "Десерты", "Молочка", "Овощи и фрукты", "Мясо", "Готовые блюда", "Фермерское", "Напитки", "Прочее"]
MAX_UPLOAD_BYTES = 12 * 1024 * 1024
MODEL_SIDE_PX = 1280  # image sent to Gemini
THUMB_SIDE_PX = 480  # photo stored for the product card
THUMB_MAX_BYTES = 70_000

AllergenCode = Literal["gluten", "milk", "eggs", "nuts", "soy", "fish", "sesame"]
CategoryName = Literal["Выпечка", "Десерты", "Молочка", "Овощи и фрукты", "Мясо", "Готовые блюда", "Фермерское",
                       "Напитки", "Прочее"]


class VisionItem(BaseModel):
    """One product recognised on the photo."""

    name: str = Field(description="Короткое название товара для витрины, с весом/объёмом, если он виден на упаковке")
    category: CategoryName = Field(description="Одна категория из списка")
    description: str = Field(description="1 короткое предложение для покупателя: из чего / какой товар")
    estimated_price_kzt: int = Field(description="Обычная розничная цена одной единицы в Алматы, тенге")
    unit_weight_kg: float = Field(description="Примерный вес одной единицы, кг")
    quantity_visible: int = Field(description="Сколько единиц этого товара видно на фото")
    shelf_life_days: int = Field(description="Примерный остаток срока годности в днях по виду товара (0 — сегодня)")
    allergens: list[AllergenCode] = Field(description="Вероятные аллергены из списка")
    confidence: float = Field(description="Уверенность распознавания 0–1")


class VisionResult(BaseModel):
    items: list[VisionItem]
    notes: str = Field(description="Короткое замечание: что не удалось распознать, или пустая строка")


def _open_image(data: bytes) -> Image.Image:
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("Фото больше 12 МБ — уменьшите его и попробуйте снова.")
    try:
        img = Image.open(io.BytesIO(data))
        img = ImageOps.exif_transpose(img)  # phone photos: respect orientation
        return img.convert("RGB")
    except Exception as exc:  # noqa: BLE001 — any decoding problem means "not an image we can read"
        raise ValueError("Не удалось открыть изображение. Загрузите JPG, PNG или WebP.") from exc


def _jpeg(img: Image.Image, side: int, quality: int) -> bytes:
    copy = img.copy()
    copy.thumbnail((side, side))
    buf = io.BytesIO()
    copy.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def prepare_image(data: bytes) -> tuple[bytes, str]:
    """Upload → (JPEG for the model, small data-URI thumbnail for the product card)."""
    img = _open_image(data)
    model_jpeg = _jpeg(img, MODEL_SIDE_PX, 85)
    thumb = b""
    for side, quality in ((THUMB_SIDE_PX, 78), (THUMB_SIDE_PX, 66), (THUMB_SIDE_PX, 54), (400, 50), (320, 45), (240, 40)):
        thumb = _jpeg(img, side, quality)
        if len(thumb) <= THUMB_MAX_BYTES:
            break
    return model_jpeg, "data:image/jpeg;base64," + base64.b64encode(thumb).decode("ascii")


def _prompt(lang: str) -> str:
    return (
        "Ты помогаешь заведению-партнёру FoodSave AI в Алматы быстро выставить остатки дня. "
        "На фото — продукты, выпечка, готовые блюда или полка. Найди отдельные товары (не больше 8) и заполни "
        "карточку для каждого. Если на фото один товар — верни одну карточку. Не выдумывай товары, которых не видно. "
        f"Категория — строго одна из: {', '.join(CATEGORIES)}. "
        f"Аллергены — только коды из списка: {', '.join(ALLERGEN_CODES)}; если не уверен, укажи вероятные. "
        "Цена — обычная цена без скидки в казахстанских тенге (₸) для Алматы. Никогда не делай выводов о халал. "
        "Название и описание пиши на языке пользователя. " + LANG_DIRECTIVES[lang]
    )


def _clean(item: dict[str, Any]) -> dict[str, Any]:
    """Clamp model output to values the product form accepts."""
    def _int(v: Any, lo: int, hi: int, default: int) -> int:
        try:
            return max(lo, min(hi, int(round(float(v)))))
        except (TypeError, ValueError):
            return default

    try:
        weight = max(0.05, min(20.0, round(float(item.get("unit_weight_kg") or 0.3), 2)))
    except (TypeError, ValueError):
        weight = 0.3
    price = _int(item.get("estimated_price_kzt"), 50, 100_000, 900)
    category = item.get("category") if item.get("category") in CATEGORIES else "Прочее"
    return {
        "name": str(item.get("name") or "").strip()[:150],
        "category": category,
        "description": str(item.get("description") or "").strip()[:500],
        "price": int(round(price / 10.0) * 10),
        "unit_weight_kg": weight,
        "quantity": _int(item.get("quantity_visible"), 1, 200, 1),
        "expiry_days": _int(item.get("shelf_life_days"), 0, 30, 1),
        "allergens": parse_allergens(item.get("allergens") or []),
        "confidence": max(0.0, min(1.0, float(item.get("confidence") or 0))),
    }


def analyze_product_photo(image: bytes, api_key: str | None = None, lang: str | None = None) -> dict[str, Any]:
    """Recognise products on a (prepared JPEG) photo with Gemini.

    Returns {"status": "success", "items": [...], "notes", "model"} or
    {"status": "error", "message", "error"} — never raises for API problems.
    """
    lang = _lang(lang)
    key = _resolve_api_key(api_key)
    if not key:
        return {"status": "error", "message": _msg("missing_key", lang, model="Gemini Vision"), "error": "missing_api_key"}

    client = _make_client(key)
    config = types.GenerateContentConfig(
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=VisionResult,
    )
    contents = [types.Part.from_bytes(data=image, mime_type="image/jpeg"), _prompt(lang)]
    last_exc: Exception | None = None
    for model in _candidate_models():
        try:
            response = client.models.generate_content(model=model, contents=contents, config=config)
            parsed = response.parsed
            if isinstance(parsed, VisionResult):
                raw_items, notes = [i.model_dump() for i in parsed.items], parsed.notes
            else:  # SDK could not parse: fall back to the JSON text
                data = VisionResult.model_validate_json(response.text or "{}")
                raw_items, notes = [i.model_dump() for i in data.items], data.notes
            items = [c for c in (_clean(i) for i in raw_items) if c["name"]][:8]
            return {"status": "success", "items": items, "notes": (notes or "").strip(), "model": model}
        except Exception as exc:  # noqa: BLE001 — try the next model, then report a friendly message
            last_exc = exc
            if _should_try_next(exc, model):
                continue
            break
    return {"status": "error", "message": _friendly_error(last_exc, lang), "error": str(last_exc)}


def empty_draft() -> dict[str, Any]:
    """A blank card for filling in by hand (no key / nothing recognised)."""
    return {"name": "", "category": "Прочее", "description": "", "price": 900, "unit_weight_kg": 0.3,
            "quantity": 5, "expiry_days": 1, "allergens": [], "confidence": 0.0}
