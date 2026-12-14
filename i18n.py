"""Interface languages for FoodSave AI: қазақша, русский, English.

Russian is the source language: every UI string in the code is written in Russian and wrapped
in t(). For kk / en the text is looked up in i18n_strings.TR; anything missing falls back to the
Russian original, so a forgotten translation never breaks a screen.

    t("Выйти")                          -> «Шығу» / «Выйти» / «Log out»
    t("Осталось {0} шт.", stock)        -> placeholders are str.format fields

Data from the database (venue and product names, addresses) is not translated.
"""

from __future__ import annotations

import re

import streamlit as st

from i18n_strings import TR

LANGS = {"kk": "Қазақша", "ru": "Русский", "en": "English"}
LANG_SHORT = {"kk": "ҚАЗ", "ru": "РУС", "en": "ENG"}
DEFAULT_LANG = "ru"
_MISSING: set[str] = set()


def get_lang() -> str:
    """Current interface language (session → ?lang= query param → Russian)."""
    try:
        lang = st.session_state.get("lang")
        if lang in LANGS:
            return lang
        q = st.query_params.get("lang")
        if q in LANGS:
            st.session_state.lang = q
            return q
    except Exception:  # noqa: BLE001 — outside a Streamlit session (tests, import time)
        pass
    return DEFAULT_LANG


def t(text: str, *args, **kwargs) -> str:
    """Translate a Russian source string into the current language and fill placeholders."""
    lang = get_lang()
    out = text
    if lang != "ru":
        entry = TR.get(text)
        if entry and entry.get(lang):
            out = entry[lang]
        else:
            _MISSING.add(text)
    return out.format(*args, **kwargs) if (args or kwargs) else out


def tl(text: str) -> str:
    """format_func for choice widgets: the stored value stays Russian (stable), the label is translated."""
    return t(text)


def missing_translations() -> list[str]:
    """Strings shown in kk/en during this process that have no translation yet (for developers)."""
    return sorted(_MISSING)


# Keyed selectbox/multiselect widgets whose labels come from format_func=tl. The browser keeps the
# formatted label of the current choice, so after a language switch we re-assign the value, which
# makes Streamlit push it to the frontend again with the new label.
REFRESH_KEYS = (
    "nav_shop", "nav_buyer", "nav_admin", "nav_charity",                      # sidebar navigation (radio)
    "f_shop", "f_sort", "f_cats", "f_free", "f_quick", "f_max_exp",                     # marketplace filters
    "reg_role", "reg_district", "profile_district",             # sign-up / venue profile
    "inv_risk", "bk_status", "adm_role", "adm_bk", "vision_src", "lg_period", "heat_period", "heat_layer",  # segmented controls
)


def _on_lang_change() -> None:
    if st.session_state.get("lang") not in LANGS:
        st.session_state.lang = DEFAULT_LANG
    st.query_params["lang"] = st.session_state.lang
    for key in REFRESH_KEYS:
        if key in st.session_state:
            st.session_state[key] = st.session_state[key]


def language_picker() -> None:
    """Compact ҚАЗ · РУС · ENG switch; the choice is kept in the URL (?lang=kk) for sharing and reloads."""
    if st.session_state.get("lang") not in LANGS:
        st.session_state.lang = get_lang()
    st.segmented_control(
        "Тіл · Язык · Language",
        list(LANGS),
        format_func=lambda c: LANG_SHORT[c],
        key="lang",
        on_change=_on_lang_change,
        label_visibility="collapsed",
        width="stretch",
    )
    # segmented_control can be deselected; keep a language
    if st.session_state.get("lang") not in LANGS:
        st.session_state.lang = DEFAULT_LANG


# ML recommendations come from ml_model as Russian sentences with numbers.
_ACTION_PATTERNS = [
    (re.compile(r"^Срочная скидка (\d+)% \(риск списания (\d+) шт\.\)$"), "Срочная скидка {0}% (риск списания {1} шт.)"),
    (re.compile(r"^Дозаказать (\d+) шт\. на 7 дней$"), "Дозаказать {0} шт. на 7 дней"),
]


def t_action(text: str) -> str:
    """Translate an ML recommendation, keeping its numbers."""
    for rx, tmpl in _ACTION_PATTERNS:
        m = rx.match(str(text))
        if m:
            return t(tmpl, *m.groups())
    return t(str(text))


# Error messages raised by database.py (Russian, some with values inside).
_MSG_PATTERNS = [
    (re.compile(r"^Недостаточно товара: осталось (\d+) шт\.$"), "Недостаточно товара: осталось {0} шт."),
    (re.compile(r"^Активная бронь с кодом (.+) не найдена\.$"), "Активная бронь с кодом {0} не найдена."),
    (re.compile(r"^Пожертвование с кодом (.+) не найдено\.$"), "Пожертвование с кодом {0} не найдено."),
    (re.compile(r"^Бронирование приостановлено из-за неявок до (.+)\.$"), "Бронирование приостановлено из-за неявок до {0}."),
    (re.compile(r"^Лимит активных броней для вашего уровня надёжности: (\d+)\. Заберите или отмените текущую бронь\.$"),
     "Лимит активных броней для вашего уровня надёжности: {0}. Заберите или отмените текущую бронь."),
    (re.compile(r"^Лимит сюрприз-боксов для вашего уровня надёжности: (\d+)\.$"), "Лимит сюрприз-боксов для вашего уровня надёжности: {0}."),
    (re.compile(r"^Товар '(.+)' уже существует\.$"), "Товар '{0}' уже существует."),
    (re.compile(r"^Товар '(.+)' не найден\.$"), "Товар '{0}' не найден."),
    (re.compile(r"^В CSV отсутствуют обязательные колонки: (.+)$"), "В CSV отсутствуют обязательные колонки: {0}"),
]


def t_msg(text: str) -> str:
    """Translate a backend message (validation error etc.), keeping embedded values."""
    s = str(text)
    for rx, tmpl in _MSG_PATTERNS:
        m = rx.match(s)
        if m:
            return t(tmpl, *m.groups())
    return t(s)
