"""Halal flag and allergens of products.

Allergens are stored in ``products.allergens`` as comma-separated codes ("gluten,milk"),
the halal mark in ``products.is_halal``. Halal is a declaration of the venue: the platform never
sets it automatically for products it does not know (only the demo catalogue is pre-labelled).
"""

from __future__ import annotations

from collections.abc import Iterable

# Code → Russian label (the UI translates labels with i18n.t).
ALLERGENS: dict[str, str] = {
    "gluten": "Глютен",
    "milk": "Молоко",
    "eggs": "Яйца",
    "nuts": "Орехи",
    "soy": "Соя",
    "fish": "Рыба",
    "sesame": "Кунжут",
}
ALLERGEN_CODES = tuple(ALLERGENS)

# Keyword (casefolded substring of name / description / category) → allergen code.
_KEYWORDS: dict[str, tuple[str, ...]] = {
    "gluten": ("хлеб", "багет", "круасс", "булоч", "выпеч", "самс", "лагман", "лапш", "пицц", "торт", "пирож",
               "печень", "эклер", "чизкейк", "баурсак", "бауырсақ", "синнабон", "тесто", "мука", "пшени", "ржан"),
    "milk": ("молок", "молоч", "кефир", "творог", "йогурт", "сыр", "сливоч", "сливк", "масл сливоч", "сметан",
             "крем", "курт", "кумыс", "шубат", "пармезан", "чизкейк"),
    "eggs": ("яйц", "яичн", "эклер", "майонез", "омлет"),
    "nuts": ("орех", "миндал", "фундук", "фисташ", "кешью", "пекан"),
    "soy": ("соев", "соя", "тофу"),
    "fish": ("рыб", "лосос", "форел", "тунец", "анчоус", "сельд", "семг"),
    "sesame": ("кунжут", "тахини", "хумус"),
}

# Demo catalogue (seed_data): explicit labels instead of guesses. (allergens, halal)
DEMO_TAGS: dict[str, tuple[tuple[str, ...], bool]] = {
    "Круассан сливочный": (("gluten", "milk", "eggs"), True),
    "Багет французский": (("gluten",), True),
    "Хлеб Бородинский": (("gluten",), True),
    "Булочка с корицей": (("gluten", "milk", "eggs"), True),
    "Эклер ванильный": (("gluten", "milk", "eggs"), True),
    "Чизкейк Нью-Йорк (кусок)": (("gluten", "milk", "eggs"), False),
    "Сюрприз-бокс «Выпечка дня»": (("gluten", "milk", "eggs"), True),
    "Молоко 3.2% 1л": (("milk",), True),
    "Кефир 2.5% 1л": (("milk",), True),
    "Творог 5% 350г": (("milk",), True),
    "Йогурт греческий 150г": (("milk",), True),
    "Томаты черри 250г": ((), True),
    "Огурцы тепличные 1кг": ((), True),
    "Салат Айсберг": ((), True),
    "Сюрприз-бокс «Свежие продукты»": (("milk",), True),
    "Салат Цезарь с курицей": (("gluten", "milk", "eggs", "fish"), True),
    "Плов по-алматински": ((), True),
    "Лагман гуйру": (("gluten",), True),
    "Суп дня": (("milk",), True),
    "Самса с говядиной": (("gluten",), True),
    "Сюрприз-бокс «Ужин от шефа»": (("gluten", "milk", "eggs"), True),
    "Филе куриное 1кг": ((), True),
    "Фарш говяжий 500г": ((), True),
    "Стейк рибай 300г": ((), False),
    "Котлеты домашние 400г": (("gluten", "eggs"), True),
    "Хумус классический 200г": (("sesame",), True),
    "Смузи ягодный 330мл": ((), True),
    "Сюрприз-бокс «Organic Mix»": (("gluten", "milk", "nuts"), False),
    "Яблоки Апорт 1кг": ((), True),
    "Курт солёный 200г": (("milk",), True),
    "Мёд горный 500г": ((), True),
    "Яйца куриные С1, 10 шт": (("eggs",), True),
    "Кумыс 1л": (("milk",), False),
    "Шубат 1л": (("milk",), True),
    "Сюрприз-бокс «Фермерская корзина»": (("milk", "eggs"), True),
}


def parse_allergens(value: str | Iterable[str] | None) -> list[str]:
    """Normalise a stored value / user input to a sorted list of known codes."""
    if value is None:
        return []
    if isinstance(value, str):
        items = value.replace(";", ",").split(",")
    elif isinstance(value, (list, tuple, set, frozenset)) or hasattr(value, "tolist"):
        items = list(value)
    else:  # NaN / unexpected scalar
        return []
    codes = {str(i).strip().lower() for i in items if str(i).strip()}
    # accept Russian labels too (CSV import)
    by_label = {label.casefold(): code for code, label in ALLERGENS.items()}
    codes = {by_label.get(c.casefold(), c) for c in codes}
    return [c for c in ALLERGEN_CODES if c in codes]


def format_allergens(codes: Iterable[str]) -> str:
    """Codes → the stored comma-separated value."""
    return ",".join(parse_allergens(list(codes)))


def infer_allergens(name: str, description: str = "", category: str = "") -> list[str]:
    """Best-effort allergen guess from the product text (used only to backfill old rows)."""
    text = f"{name} {description} {category}".casefold()
    return [code for code, words in _KEYWORDS.items() if any(w in text for w in words)]


def demo_or_inferred(name: str, description: str = "", category: str = "") -> tuple[list[str], bool]:
    """Labels for a product: explicit demo labels, otherwise inferred allergens and halal=False."""
    if name in DEMO_TAGS:
        allergens, halal = DEMO_TAGS[name]
        return list(allergens), halal
    return infer_allergens(name, description, category), False
