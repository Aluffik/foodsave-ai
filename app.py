"""FoodSave AI — Almaty Edition.

Three-sided B2B/B2C platform (Streamlit) for rescuing food in Almaty:
partners sell discounted items and Magic Boxes, buyers book them for evening pickup by code,
and the platform admin monitors ESG impact across the city. Prices are in tenge (₸).
"""

from __future__ import annotations

import math
import os
from datetime import date, datetime, timedelta

import secrets

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from ai_agent import MODEL_NAME, generate_recipes, run_agent_turn
from database import (
    BOOKING_ACTIVE,
    BOOKING_CANCELLED,
    BOOKING_COMPLETED,
    BOOKING_NO_SHOW,
    ROLE_ADMIN,
    ROLE_BUYER,
    ROLE_CHARITY,
    ROLE_SHOP,
    add_new_product,
    apply_smart_auto_discounts,
    authenticate_user,
    cancel_booking,
    complete_booking_by_code,
    create_booking,
    submit_review,
    get_buyer_reviews,
    get_shop_ratings,
    get_shop_reviews,
    list_reviews_df,
    set_review_hidden,
    join_waitlist,
    leave_waitlist,
    get_buyer_waitlist,
    get_sold_out_box_shops,
    get_shop_waitlist_summary,
    WAITLIST_HOLD_MINUTES,
    create_surprise_box,
    create_user,
    get_all_products_df,
    get_bookings_df,
    get_buyer_eco_stats,
    get_marketplace_df,
    get_platform_metrics,
    get_sales_history_df,
    get_shops,
    get_user,
    get_user_by_username,
    get_waste_summary_metrics,
    import_csv_data,
    init_db,
    list_users_df,
    record_sale_or_supply,
    set_product_discount,
    set_product_dietary,
    set_product_photo,
    remove_product_photo,
    get_product_photos,
    set_user_active,
    set_user_verified,
    smart_discount_for_days,
    update_product_inventory,
    update_shop_profile,
)
from geo_utils import (
    ALMATY_CENTER,
    ALMATY_DEFAULT_ZOOM,
    ALMATY_DISTRICTS,
    calculate_distance_km,
    circle_polygon,
    get_nearby_shops,
    google_maps_route_url,
)
from ml_model import build_inventory_forecast_df, clear_forecast_cache
from seed_data import SHOPS, ensure_demo_charities, seed_database, seed_if_empty
from dietary import ALLERGEN_CODES, ALLERGENS, parse_allergens
from vision import analyze_product_photo, empty_draft, prepare_image
from last_call import DEMO_TIME, HOT_MINUTES, almaty_now, build_feed, demo_now, fmt_duration
from esg import PERIODS as ESG_PERIOD_LABELS, certificate_pdf, parse_certificate, partner_url, public_base_url, qr_png, sticker_pdf
from esg import report_for as esg_report_for, shop_esg as esg_shop
from heatmap import GAP_KM as HEAT_GAP_KM, TARGET_PER_100K as HEAT_TARGET, summary as heat_summary
from antifraud import (METHOD_MD as FRAUD_METHOD_MD, SEVERITY_LABELS as FRAUD_SEVERITY_LABELS, block_users as fraud_block,
                       cancel_active_bookings as fraud_cancel_bookings, decide as fraud_decide, detect as fraud_detect,
                       reopen as fraud_reopen, reset_discount as fraud_reset_discount, risk_scores as fraud_risk_scores)
from reliability import (all_buyers as reliability_all_buyers, buyer_reliability, can_mark_no_show,
                         forgive as reliability_forgive, mark_no_show, process_no_shows)
from donations import (CHARITY_KINDS as DONATION_CHARITY_KINDS, HOLD_HOURS as DONATION_HOLD_HOURS,
                       OFFER_HOURS as DONATION_OFFER_HOURS, PICKUP_RADIUS_KM as DONATION_RADIUS_KM,
                       STATUS_LABELS as DONATION_STATUS_LABELS, accept_donation, act_pdf as donation_act_pdf,
                       available_for_charity, cancel_donation, complete_donation_by_code, donation_summary,
                       donations_df, offer_donation, process_donations, release_donation,
                       report_csv as donation_report_csv)
from forecast_context import days_to_ramadan, next_ramadan, overall_factor, sunset, week_context
from eco_league import (DISTRICTS, assign_district, buyer_contribution, greenest, league_table, month_bounds,
                        personal_challenges, rescues, season_bounds, season_challenge)
from i18n import get_lang, language_picker, t, t_action, t_msg, tl
from about import about_html
from styles import (
    mini_card,
    role_skin,
    stat_strip,
    AMBER,
    BLUE,
    PRIMARY,
    RED,
    award_badge,
    badge,
    brand_html,
    countdown,
    review_html,
    stars_svg,
    deadline_strip,
    count_up,
    eco_counter,
    empty_state,
    loading,
    mascot,
    esc,
    expiry_badge,
    fmt_kzt,
    fmt_num,
    hero,
    inject_css,
    kpi_row,
    pickup_until,
    product_card,
    render_html,
    risk_badge,
    role_badge,
    section,
    shop_card,
    style_fig,
    ticket,
)

load_dotenv()

st.set_page_config(
    page_title="FoodSave AI — Almaty Edition",
    page_icon=":material/eco:",
    layout="wide",
    initial_sidebar_state="auto",  # open on desktop, collapsed on phones (buyers get the bottom tab bar)
)
inject_css()

PLOTLY_CONFIG = {"displayModeBar": False}
CUSTOM_COORDS = "Ввести координаты вручную"

SHOP_PAGES = [
    "Дашборд",
    "Запасы и ML-прогноз",
    "Витрина и Magic Box",
    "Бронирования",
    "FoodSave Assistant",
    "Ввод данных",
    "Профиль заведения",
    "ESG и наклейка",
    "Пожертвования",
]
CHARITY_PAGES = [
    "Доступные пожертвования",
    "Мои получения",
    "Профиль организации",
]
BUYER_PAGES = [
    "Витрина скидок",
    "Последний звонок",
    "Карта и точки рядом",
    "Мои бронирования",
    "Эко-профиль",
    "Эко-лиги",
    "ИИ-Шеф",
]
ADMIN_PAGES = [
    "Аналитика Алматы",
    "Партнёры и пользователи",
    "Бронирования и транзакции",
    "ML и отчёты",
    "Антифрод",
    "Тепловая карта",
]
CATEGORIES = [
    "Выпечка",
    "Десерты",
    "Молочка",
    "Овощи и фрукты",
    "Мясо",
    "Готовые блюда",
    "Фермерское",
    "Напитки",
    "Прочее",
]


# ======================================================================================
# Session & auth helpers
# ======================================================================================
@st.cache_resource(show_spinner="FoodSave AI…")
def _bootstrap() -> bool:
    init_db()
    seeded = seed_if_empty()
    ensure_demo_charities()
    return seeded


def _reset_user_state() -> None:
    for key in list(st.session_state.keys()):
        if key.startswith(("chat_", "nav_", "f_", "cart", "seen_", "notified_", "last_booking", "chef_", "ml_")):
            del st.session_state[key]


def login_as(user: dict) -> None:
    _reset_user_state()
    st.session_state.user_id = user["id"]


def logout() -> None:
    _reset_user_state()
    st.session_state.pop("user_id", None)


def demo_login(username: str) -> None:
    user = get_user_by_username(username)
    if not user:
        st.session_state.auth_error = t('Демо-аккаунт не найден. Сбросьте демо-данные.')
        return
    if not user["is_active"]:
        st.session_state.auth_error = t('Этот демо-аккаунт заблокирован администратором.')
        return
    login_as(user)


def current_user() -> dict | None:
    uid = st.session_state.get("user_id")
    if not uid:
        return None
    user = get_user(uid)
    if not user or not user["is_active"]:
        logout()
        st.session_state.auth_error = t('Сеанс завершён: аккаунт недоступен.')
        return None
    return user


def get_api_key() -> str:
    return st.session_state.get("gemini_key", "")


def _ts(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)) or pd.isna(value):
        return "—"
    return pd.to_datetime(value).strftime("%d.%m.%Y %H:%M")


# ======================================================================================
# Map
# ======================================================================================
def almaty_map(
    shops: list[dict],
    user_lat: float | None = None,
    user_lon: float | None = None,
    radius_km: float | None = None,
    height: int = 470,
    center: tuple[float, float] = ALMATY_CENTER,
    zoom: float = ALMATY_DEFAULT_ZOOM,
) -> go.Figure:
    """OpenStreetMap of Almaty: blue — buyer, green — partners, grey — outside the radius."""
    fig = go.Figure()
    if user_lat is not None and radius_km:
        lats, lons = circle_polygon(user_lat, user_lon, radius_km)
        fig.add_trace(
            go.Scattermap(
                lat=lats,
                lon=lons,
                mode="lines",
                fill="toself",
                fillcolor="rgba(58,110,165,0.08)",
                line=dict(color="rgba(58,110,165,0.55)", width=1.2),
                hoverinfo="skip",
                name=t('Радиус {0:g} км', radius_km),
            )
        )

    def _shop_trace(items: list[dict], color: str, name: str, size: int) -> None:
        if not items:
            return
        fig.add_trace(
            go.Scattermap(
                lat=[s["latitude"] for s in items],
                lon=[s["longitude"] for s in items],
                mode="markers",
                marker=dict(size=size, color=color, opacity=0.95),
                name=name,
                customdata=[
                    [
                        s.get("display_name"),
                        s.get("address") or "",
                        s.get("working_hours") or "—",
                        s.get("deals_count", 0),
                        t('{0:.1f} км · ~{1} мин', s['distance_km'], s['walk_minutes']) if "distance_km" in s else "",
                    ]
                    for s in items
                ],
                hovertemplate=(
                    t('<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Выдача %{customdata[2]}<br>Предложений: %{customdata[3]}<br>%{customdata[4]}<extra></extra>')
                ),
            )
        )

    in_radius = [s for s in shops if s.get("in_radius", True)]
    outside = [s for s in shops if not s.get("in_radius", True)]
    _shop_trace(outside, "#A1A1AA", t('Вне радиуса'), 11)
    _shop_trace(in_radius, PRIMARY, t('Заведения-партнёры'), 15)

    if user_lat is not None:
        fig.add_trace(
            go.Scattermap(
                lat=[user_lat],
                lon=[user_lon],
                mode="markers",
                marker=dict(size=16, color=RED),
                name=t('Вы здесь'),
                hovertemplate=t('<b>Вы здесь</b><extra></extra>'),
            )
        )
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=center[0], lon=center[1]), zoom=zoom),
        height=height,
        margin=dict(l=0, r=0, t=0, b=0),
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#E4E4E7",
                        font=dict(family="Plus Jakarta Sans, sans-serif", color="#18181B")),
    )
    return fig


# ======================================================================================
# Sidebar
# ======================================================================================
def render_sidebar(user: dict | None) -> str | None:
    page = None
    with st.sidebar:
        render_html(brand_html())
        language_picker()
        st.button(t('О нас'), icon=":material/info:", key="nav_about", width="stretch", on_click=_open_about,
                  type="primary" if st.session_state.get("about") else "secondary")

        if user:
            meta = ""
            if user["role"] == ROLE_SHOP:
                meta = t('Верифицировано') if user["is_verified"] else t('Ожидает верификации')
            elif user["role"] == ROLE_BUYER:
                meta = t('{0} эко-баллов', user['eco_points'])
            elif user["role"] == ROLE_CHARITY:
                meta = t('Верифицировано') if user["is_verified"] else t('Ожидает верификации')
            else:
                meta = t('Доступ ко всему городу')
            render_html(
                f'<div class="fs-user"><div class="fs-user-name">{esc(user["display_name"])}</div>'
                f'<div class="fs-user-meta">{role_badge(user["role"])}&nbsp; {esc(meta)}</div></div>'
                f'<div class="fs-nav-label">{esc(t("Разделы"))}</div>'
            )
            pages = {ROLE_SHOP: SHOP_PAGES, ROLE_BUYER: BUYER_PAGES, ROLE_ADMIN: ADMIN_PAGES,
                     ROLE_CHARITY: CHARITY_PAGES}[user["role"]]
            nav_key = f"nav_{user['role']}"
            if st.session_state.get(nav_key) not in pages:
                st.session_state[nav_key] = pages[0]
            page = st.radio(t('Навигация'), pages, key=nav_key, label_visibility="collapsed", format_func=tl,
                            on_change=_close_about)

            if user["role"] == ROLE_BUYER:
                cart = st.session_state.get("cart", {})
                if cart:
                    st.caption(t('В корзине: {0} шт.', sum(cart.values())))
            st.button(t('Выйти'), on_click=logout, width="stretch")

        st.divider()
        with st.expander(t('Быстрый демо-вход'), expanded=user is None):
            st.caption(t('Вход в 1 клик под любой ролью:'))
            shop_names = {s["organization_name"]: s["username"] for s in SHOPS}
            chosen = st.selectbox(t('Заведение для демо'), list(shop_names), key="demo_shop_pick")
            st.button(
                t('Партнёр (магазин)'),
                on_click=demo_login,
                args=(shop_names[chosen],),
                width="stretch",
                key="demo_shop_btn",
            )
            st.button(t('Покупатель «Диана»'), on_click=demo_login, args=("diana",), width="stretch", key="demo_buyer_btn")
            st.button(t('Фонд «Мейірім»'), on_click=demo_login, args=("meyirim",), width="stretch", key="demo_charity_btn")
            st.button(t('Администратор'), on_click=demo_login, args=("admin",), width="stretch", key="demo_admin_btn")

        if user and user["role"] in (ROLE_SHOP, ROLE_BUYER):
            with st.expander(t('Настройки ИИ (Gemini)')):
                load_dotenv(override=True)
                env_key = os.getenv("GEMINI_API_KEY", "")
                if "gemini_key" not in st.session_state:
                    st.session_state.gemini_key = "" if env_key == "your_gemini_api_key_here" else env_key
                st.text_input(
                    "Gemini API Key",
                    type="password",
                    key="gemini_key",
                    help=t('Модель {0}. Можно задать в .env (GEMINI_API_KEY).', MODEL_NAME),
                )
        st.caption(t('Тёмная тема: меню ⋮ справа сверху → System / Light / Dark. По умолчанию — как в системе.'))
        st.caption(t('FoodSave AI · Алматы · цены в тенге'))
    return page


# ======================================================================================
# «О нас» (about.py): landing page for everyone, signed in or not
# ======================================================================================
def _open_about() -> None:
    st.session_state.about = True


def _close_about() -> None:
    st.session_state.about = False


def _about_action(act: str) -> None:
    """Buttons inside the landing: «Найти бокс» / «Стать партнёром» lead to the matching app screen."""
    st.session_state.about = False
    role = (current_user() or {}).get("role")
    if act == "find" and role == ROLE_BUYER:
        st.session_state.nav_buyer = BUYER_PAGES[0]
    elif act == "partner" and role is None:
        st.session_state.reg_role = "Заведение-партнёр"
    elif act == "partner" and role == ROLE_SHOP:
        st.session_state.nav_shop = SHOP_PAGES[0]


def about_metrics() -> dict[str, float]:
    pm = get_platform_metrics()
    users = list_users_df()
    bookings = get_bookings_df()
    done = bookings[bookings["status"] == BOOKING_COMPLETED] if not bookings.empty else bookings
    return {
        "kg": pm["rescued_kg"], "saved": pm["saved_kzt"], "co2": pm["co2_kg"], "partners": pm["shops"],
        "participants": int((users["role"] != ROLE_ADMIN).sum()) if not users.empty else 0,
        "boxes": int(done.loc[done["is_surprise_box"], "quantity"].sum()) if not done.empty else 0,
    }


def render_about(user: dict | None) -> None:

    with st.container(key="fs-about-top"):
        st.button(t('Назад'), icon=":material/arrow_back:", key="about_back", type="tertiary", on_click=_close_about)
    # hidden targets for the landing's buttons (clicked from the iframe by the .st-key-about_* class)
    with st.container(key="fs-about-actions"):
        st.button("find", key="about_find", on_click=_about_action, args=("find",))
        st.button("partner", key="about_partner", on_click=_about_action, args=("partner",))
    from styles import photo_url
    photos = [photo_url("Выпечка", "круассан"), photo_url("Готовые блюда", "салат"), photo_url("Овощи и фрукты"),
              photo_url("", "", is_box=True)]  # stock placeholders (Unsplash) — replace with your own
    # our own static template (no user input inside), so a same-origin iframe is safe here
    st.iframe(about_html(get_lang(), user["role"] if user else None, about_metrics(), photos), height="content")


# ======================================================================================
# Auth screen
# ======================================================================================
def render_auth_screen() -> None:
    hero(
        t('Спасаем еду в Алматы вместе'),
        t('Пекарни, кофейни и магазины продают остатки дня со скидкой до 70% — вы забираете вечером по коду.'),
        chips=[t('Партнёрам — меньше списаний'), t('Покупателям — скидки 30–70%'), t('1 кг еды ≈ 2.5 кг CO₂')],
        eyebrow=t('FoodSave AI · Алматы'),
    )
    st.button(t('О нас — как работает FoodSave'), icon=":material/info:", key="auth_about", type="tertiary",
              on_click=_open_about)
    mascot(t('Сәлем! Я Апорт — яблочко из Алматы. Помогу найти вкусное со скидкой и не дать еде пропасть. Самое интересное начинается <b>после 18:00</b>, когда заведения выставляют боксы.'))
    if err := st.session_state.pop("auth_error", None):
        st.error(err)

    left, right = st.columns([1.1, 1], gap="large")
    with left:
        tab_login, tab_register = st.tabs([t('Вход'), t('Регистрация')])
        with tab_login:
            with st.form("login_form"):
                login = st.text_input(t('Логин или e-mail'), placeholder="diana")
                password = st.text_input(t('Пароль'), type="password")
                if st.form_submit_button(t('Войти'), type="primary", width="stretch"):
                    user, error = authenticate_user(login, password)
                    if error:
                        st.error(t_msg(error))
                    else:
                        login_as(user)
                        st.rerun()
        with tab_register:
            role_label = st.radio(
                t('Кто вы?'), ["Покупатель", "Заведение-партнёр", "Фонд / фудбанк"], horizontal=True, key="reg_role",
                format_func=tl,
            )
            is_charity = role_label == "Фонд / фудбанк"
            is_shop = role_label == "Заведение-партнёр"
            preset = None
            if is_shop or is_charity:
                preset = st.selectbox(
                    t('Район Алматы (для координат на карте)'), list(ALMATY_DISTRICTS), key="reg_district",
                    format_func=tl,
                )
            with st.form("register_form"):
                c1, c2 = st.columns(2)
                username = c1.text_input(t('Логин'))
                email = c2.text_input("E-mail")
                c3, c4 = st.columns(2)
                pwd = c3.text_input(t('Пароль (мин. 6 символов)'), type="password")
                pwd2 = c4.text_input(t('Повторите пароль'), type="password")
                org = address = hours = phone = kind = None
                lat = lon = None
                if is_charity:
                    kind = st.selectbox(t('Тип организации'), DONATION_CHARITY_KINDS, format_func=tl)
                if is_shop or is_charity:
                    org = st.text_input(t('Название заведения') if is_shop else t('Название организации'),
                                        placeholder=t('Например: Coffee Boom Абая') if is_shop else t('Например: фонд «Мейірім»'))
                    address = st.text_input(t('Адрес в Алматы'), placeholder=t('пр. Абая, 10'))
                    d_lat, d_lon = ALMATY_DISTRICTS[preset]
                    c5, c6 = st.columns(2)
                    lat = c5.number_input(t('Широта'), value=d_lat, format="%.4f", min_value=43.0, max_value=43.5)
                    lon = c6.number_input(t('Долгота'), value=d_lon, format="%.4f", min_value=76.6, max_value=77.2)
                    c7, c8 = st.columns(2)
                    hours = c7.text_input(t('Часы вечерней выдачи') if is_shop else t('Часы приёма'),
                                          value="19:00–21:00" if is_shop else "09:00–21:00")
                    phone = c8.text_input(t('Телефон'), placeholder="+7 7xx xxx xx xx")
                    st.caption(t('После регистрации заведение появится на витрине после верификации администратором.') if is_shop
                               else t('Пожертвования станут доступны после проверки организации администратором.'))
                if st.form_submit_button(t('Создать аккаунт'), type="primary", width="stretch"):
                    if pwd != pwd2:
                        st.error(t('Пароли не совпадают.'))
                    else:
                        try:
                            user = create_user(
                                username=username,
                                email=email,
                                password=pwd,
                                role=ROLE_SHOP if is_shop else (ROLE_CHARITY if is_charity else ROLE_BUYER),
                                charity_kind=kind,
                                organization_name=org,
                                address=address,
                                latitude=lat,
                                longitude=lon,
                                working_hours=hours,
                                phone=phone,
                            )
                            login_as(user)
                            st.rerun()
                        except ValueError as exc:
                            st.error(t_msg(str(exc)))

    with right:
        section(t('Демо-доступ в 1 клик'), t('Посмотрите платформу глазами каждой стороны'))
        demos = [
            ("", t('Партнёр'), t('FreshBakery Dostyk: запасы, ML-прогноз, Magic Box, выдача по коду'), "freshbakery"),
            ("", t('Покупатель'), t('Диана: витрина скидок, карта Алматы, талоны брони, ИИ-Шеф'), "diana"),
            ("", t('Фонд'), t('Столовая «Мейірім»: бесплатные остатки рядом, код получения, акты передачи'), "meyirim"),
            ("", t('Администратор'), t('Аналитика города, верификация заведений, отчёты CSV'), "admin"),
        ]
        for _, title, text, username in demos:
            c_card, c_btn = st.columns([3, 1.1], vertical_alignment="center")
            with c_card:
                render_html(
                    f'<div class="fs-card fs-demo"><div class="fs-demo-title">{esc(title)}</div>'
                    f'<div class="fs-demo-text">{esc(text)}</div></div>'
                )
            with c_btn:
                st.button(
                    t('Войти'), key=f"auth_demo_{username}", on_click=demo_login, args=(username,),
                    width="stretch",
                )
        pm = get_platform_metrics()
        render_html("<div style='height:8px'></div>")
        kpi_row(
            [
                ("", t('Спасено еды'), t('{0} кг', fmt_num(pm['rescued_kg'], 1)), t('через платформу'), "success"),
                ("", t('CO₂ предотвращено'), t('{0} кг', fmt_num(pm['co2_kg'], 1)), t('1 кг еды ≈ 2.5 кг CO₂'), "info"),
            ]
        )


# ======================================================================================
# Shared: AI chat
# ======================================================================================
def render_chat(user: dict, state_key: str, greeting: str, quick_prompts: list[str], placeholder: str) -> None:
    if state_key not in st.session_state:
        st.session_state[state_key] = [{"role": "assistant", "content": greeting, "tool_calls": []}]
    messages = st.session_state[state_key]

    top_l, top_r = st.columns([4, 1])
    top_l.caption(t('Модель: `{0}` · агент сам вызывает инструменты платформы', MODEL_NAME))
    if top_r.button(t('Очистить чат'), key=f"{state_key}_clear", type="tertiary", icon=":material/delete_sweep:"):
        st.session_state[state_key] = messages[:1]
        st.rerun()

    q_cols = st.columns(len(quick_prompts))
    triggered = None
    for idx, q_text in enumerate(quick_prompts):
        if q_cols[idx].button(q_text, key=f"{state_key}_q{idx}", width="stretch"):
            triggered = q_text

    def _tool_expander(calls: list[dict]) -> None:
        with st.expander(t('Вызванные инструменты ({0})', len(calls))):
            for tc in calls:
                st.markdown(t('**`{0}`** — аргументы: `{1}`', tc['tool'], tc['args']))
                st.json(tc["result"], expanded=False)

    for msg in messages:
        with st.chat_message(msg["role"], avatar=":material/eco:" if msg["role"] == "assistant" else None):
            st.markdown(msg["content"])
            if msg.get("tool_calls"):
                _tool_expander(msg["tool_calls"])

    prompt = triggered or st.chat_input(placeholder, key=f"{state_key}_input")
    if not prompt:
        return
    messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
    with st.chat_message("assistant", avatar=":material/eco:"):
        with loading("lines", 3, t('Апорт смотрит в данные…')):
            result = run_agent_turn(
                user_message=prompt,
                chat_history=messages[:-1],
                api_key=get_api_key(),
                user_id=user["id"],
                role=user["role"],
                lang=get_lang(),
            )
        st.markdown(result["reply"])
        if result.get("tool_calls"):
            _tool_expander(result["tool_calls"])
    messages.append({"role": "assistant", "content": result["reply"], "tool_calls": result.get("tool_calls", [])})
    if any(tc["tool"] in ("apply_discount", "apply_smart_auto_discounts") for tc in result.get("tool_calls", [])):
        st.toast(t('Цены обновлены ИИ-агентом'))


# ======================================================================================
# SHOP
# ======================================================================================
def _risk_style(val: str) -> str:
    # Translucent fills read on both light and dark themes.
    if val == "Высокий":
        return "background-color:rgba(192,40,58,.14);color:#C0283A;font-weight:700;"
    if val == "Средний":
        return "background-color:rgba(201,132,32,.16);color:#B8770F;font-weight:700;"
    return "background-color:rgba(62,142,76,.14);color:#3E8E4C;font-weight:700;"


def shop_alerts(user: dict, forecast_df: pd.DataFrame) -> None:
    """Toasts: critical shelf life (once per session) and newly received bookings."""
    if not st.session_state.get("notified_expiry") and not forecast_df.empty:
        critical = forecast_df[(forecast_df["expiry_days_left"] <= 1) & (forecast_df["current_stock"] > 0)]
        if not critical.empty:
            st.toast(
                t('{0} товар(ов) истекает сегодня/завтра: {1}', len(critical), ', '.join(critical['name'].head(3))),
            )
        st.session_state.notified_expiry = True

    active = get_bookings_df(shop_id=user["id"], status=BOOKING_ACTIVE)
    ids = set(active["id"].tolist()) if not active.empty else set()
    seen = st.session_state.get("seen_shop_bookings")
    if seen is not None:
        for _, row in active[active["id"].isin(ids - seen)].iterrows():
            st.toast(t('Новая бронь {0}: {1} × {2}', row['display_code'], row['quantity'], row['product_name']))
    st.session_state.seen_shop_bookings = ids


def shop_dashboard(user: dict, forecast_df: pd.DataFrame) -> None:
    hero(
        t('Добрый вечер, {0}!', user['display_name']),
        t('Продажи, списания и спасённая еда вашего заведения в тенге.'),
        "",
        chips=[user.get('address') or t('Адрес не указан'), t('Выдача {0}', user.get('working_hours') or '—')],
    )
    days = st.segmented_control(
        t('Период аналитики'), [14, 30, 60, 90], default=30, format_func=lambda d: t('{0} дней', d), key="shop_days"
    ) or 30
    sales = get_sales_history_df(days=days, owner_id=user["id"])
    summary = get_waste_summary_metrics(owner_id=user["id"])
    bookings = get_bookings_df(shop_id=user["id"])
    done = bookings[bookings["status"] == BOOKING_COMPLETED] if not bookings.empty else bookings

    rev = float(sales["revenue"].sum()) if not sales.empty else 0.0
    sold = float(sales["quantity_sold"].sum()) if not sales.empty else 0.0
    waste_units = float(sales["waste_quantity"].sum()) if not sales.empty else 0.0
    waste_cost = float(sales["waste_cost"].sum()) if not sales.empty else 0.0
    waste_pct = waste_units / (sold + waste_units) * 100 if (sold + waste_units) else 0.0
    risk_cost = float(forecast_df["potential_waste_cost"].sum()) if not forecast_df.empty else 0.0
    high_risk = int((forecast_df["waste_risk_level"] == "Высокий").sum()) if not forecast_df.empty else 0
    rescued_kg = float(done["weight_kg"].sum()) if not done.empty else 0.0

    kpi_row(
        [
            ("", t('Выручка · {0} дн.', days), fmt_kzt(rev), t('{0} шт. продано', fmt_num(sold)), "success"),
            ("", t('Списания'), fmt_kzt(waste_cost), t('{0:.1f}% потерь · {1} шт.', waste_pct, fmt_num(waste_units)), "danger"),
            ("", t('Предотвращено потерь'), fmt_kzt(summary["prevented_losses_cost"]),
             t('Активных скидок: {0}', summary['active_discounts_count']), "info"),
            ("", t('Риск списания сейчас'), fmt_kzt(risk_cost), t('{0} товар(ов) в зоне риска', high_risk), "warning"),
        ]
    )
    render_html("<div style='height:12px'></div>")
    kpi_row(
        [
            ("", t('Активные брони'), str(int((bookings["status"] == BOOKING_ACTIVE).sum()) if not bookings.empty else 0),
             t('ожидают выдачи сегодня'), "warning"),
            ("", t('Выдано через FoodSave'), str(len(done)), fmt_kzt(done["total_price"].sum() if not done.empty else 0),
             "success"),
            ("", t('Спасено еды'), t('{0} кг', fmt_num(rescued_kg, 1)), t('≈ {0} кг CO₂', fmt_num(rescued_kg * 2.5, 1)), "success"),
        ]
    )

    render_html("<div style='height:12px'></div>")
    if waste_pct >= 8:
        mascot(t('Эх, за {0} дн. списано <b>{1} шт.</b> — это {2:.1f}% товара. Включите Smart Auto-Discount на витрине, и я помогу пристроить остатки до закрытия.', days, fmt_num(waste_units), waste_pct), "sad")
    elif rescued_kg > 0:
        mascot(t('Отличная работа! Через FoodSave вы уже спасли <b>{0} кг</b> еды — это минус {1} кг CO₂ для Алматы.', fmt_num(rescued_kg, 1), fmt_num(rescued_kg * 2.5, 1)), "happy")

    if sales.empty:
        empty_state("hint", t('Пока продаж не видно'),
                    t('Внесите первую продажу во вкладке «Ввод данных» или загрузите CSV — и здесь появятся графики.'))
        return

    daily = sales.groupby("date", as_index=False)[["quantity_sold", "waste_quantity", "revenue"]].sum()
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=daily["date"], y=daily["waste_quantity"], name=t('Списания, шт.'), marker_color="rgba(192,40,58,0.35)",
            yaxis="y2", hovertemplate=t('%{y:.0f} шт.'),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=daily["date"], y=daily["revenue"], name=t('Выручка, ₸'), mode="lines",
            line=dict(color=PRIMARY, width=3), hovertemplate="%{y:,.0f} ₸",
        )
    )
    fig.update_layout(
        yaxis=dict(title=t('Выручка, ₸'), tickformat=",.0f", side="left", overlaying="y2", rangemode="tozero",
                   tickmode="auto", nticks=6),
        yaxis2=dict(title=t('Списания, шт.'), side="right", showgrid=False, tickformat=",.0f", rangemode="tozero",
                    range=[0, max(1.0, float(daily["waste_quantity"].max())) * 2.2]),
        hovermode="x unified",
    )
    st.plotly_chart(
        style_fig(fig, 360, t('Выручка и списания за {0} дней', days)), width="stretch", config=PLOTLY_CONFIG,
        key="shop_trend",
    )

    c1, c2 = st.columns(2)
    with c1:
        cat = sales.groupby("category", as_index=False)[["revenue", "waste_cost"]].sum()
        cat = cat.melt(id_vars="category", var_name="metric", value_name="value")
        cat["category"] = cat["category"].map(tl)
        cat["metric"] = cat["metric"].map({"revenue": t('Выручка'), "waste_cost": t('Потери от списаний')})
        fig_cat = px.bar(
            cat, x="category", y="value", color="metric", barmode="group",
            color_discrete_map={t("Выручка"): PRIMARY, t("Потери от списаний"): RED},
            labels={"value": t('Сумма, ₸'), "category": ""},
        )
        fig_cat.update_traces(hovertemplate="%{x}: %{y:,.0f} ₸<extra></extra>")
        st.plotly_chart(
            style_fig(fig_cat, 340, t('Выручка и потери по категориям'), legend_bottom=True),
            width="stretch", config=PLOTLY_CONFIG, key="shop_cat",
        )
    with c2:
        top = forecast_df[forecast_df["potential_waste_cost"] > 0].sort_values("potential_waste_cost").tail(8) \
            if not forecast_df.empty else pd.DataFrame()
        if top.empty:
            empty_state("happy", t('Списаний не предвидится'), t('Модель не видит товаров, которые могут пропасть. Так держать!'))
        else:
            top = top.assign(waste_risk_level=top["waste_risk_level"].map(tl))
            fig_risk = px.bar(
                top, x="potential_waste_cost", y="name", color="waste_risk_level", orientation="h",
                color_discrete_map={t("Высокий"): RED, t("Средний"): AMBER, t("Низкий"): PRIMARY},
                labels={"potential_waste_cost": t('Потенциальные потери, ₸'), "name": "", "waste_risk_level": t('Риск')},
            )
            fig_risk.update_traces(hovertemplate="%{y}: %{x:,.0f} ₸<extra></extra>")
            st.plotly_chart(
                style_fig(fig_risk, 340, t('Топ товаров по риску списания'), legend_bottom=True),
                width="stretch", config=PLOTLY_CONFIG, key="shop_risk",
            )


def _smart_discount_button(user: dict, key: str) -> None:
    if st.button("Smart Auto-Discount", key=key, type="primary", width="stretch",
                 help=t('2 дня до конца срока → скидка 30%, 1 день → 50%')):
        res = apply_smart_auto_discounts(user["id"])
        if res["updated"]:
            st.session_state.smart_result = res
            st.toast(t('Уценено товаров: {0}', res['updated']))
        else:
            st.session_state.smart_result = res
        st.rerun()


def _show_smart_result() -> None:
    res = st.session_state.pop("smart_result", None)
    if res is None:
        return
    if not res["updated"]:
        st.info(t('Smart Auto-Discount: все истекающие товары уже уценены по правилу 30% / 50%.'))
        return
    lines = [
        t('• **{0}** ({1} дн.): −{2}% → **−{3}%**, {4} → **{5}**', c['product_name'], c['expiry_days_left'], c['old_discount'], c['new_discount'], fmt_kzt(c['original_price_kzt']), fmt_kzt(c['new_price_kzt']))
        for c in res["changes"]
    ]
    st.success(t('Smart Auto-Discount применён:\n\n') + "  \n".join(lines))



WEEKDAYS_SHORT = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
MONTHS_SHORT = ["янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]
IFTAR_SOON_DAYS = 30


def _ctx_date(iso: str) -> str:
    d = date.fromisoformat(iso)
    return f"{t(WEEKDAYS_SHORT[d.weekday()])} {d.day} {t(MONTHS_SHORT[d.month - 1])}"


def _pct(factor: float) -> str:
    pct = int(round((factor - 1) * 100))
    return t('обычно') if pct == 0 else f"{pct:+d}%"


def _context_week(user: dict, forecast_df: pd.DataFrame) -> None:
    """Seven day tiles: weather, holidays, Ramadan and the venue-wide demand effect."""
    ctx = week_context()
    cats = sorted(set(forecast_df["category"])) if not forecast_df.empty else []
    tiles = []
    for c in ctx:
        w = c["weather"]
        factor = overall_factor(c, cats)
        tone = "up" if factor > 1.005 else ("down" if factor < 0.995 else "")
        deg = lambda v: f"{v:+d}" if v else "0"
        weather = (f"{deg(w['tmax'])}° / {deg(w['tmin'])}° · {t(w['kind'])}" if w["source"] != "climate"
                   else t('норма {0}°…{1}°', deg(w['tmin']), deg(w['tmax'])))
        tags = []
        if c["holiday"]:
            tags.append(t(c["holiday"]))
        if c["ramadan"]:
            tags.append(t('ифтар {0}', c["iftar"]))
        if c["is_weekend"] and not c["holiday"]:
            tags.append(t('выходной'))
        tiles.append(
            f"<div class='fs-ctx-day {tone}{' wknd' if c['is_weekend'] else ''}'>"
            f"<div class='fs-ctx-date'>{esc(_ctx_date(c['date']))}</div>"
            f"<div class='fs-ctx-weather'>{esc(weather)}</div>"
            f"<div class='fs-ctx-tags'>{''.join(f'<span>{esc(x)}</span>' for x in tags)}</div>"
            f"<div class='fs-ctx-factor'>{esc(_pct(factor))}</div></div>"
        )
    live = any(c["weather"]["source"] != "climate" for c in ctx)
    render_html(f"<div class='fs-ctx-week'>{''.join(tiles)}</div>")
    st.caption(t('Процент — поправка к спросу по вашим категориям из-за праздников, Рамадана и погоды. Будни и выходные модель уже учла по истории продаж.')
               + " " + (t('Погода: Open-Meteo, обновляется раз в 3 часа.') if live
                        else t('Прогноз погоды недоступен — показана климатическая норма, погодная поправка не применяется.')))
    _iftar_panel(user)


def _iftar_panel(user: dict) -> None:
    """Ramadan within a month (or now): iftar time and a one-click iftar box."""
    today = almaty_now().date()
    left = days_to_ramadan(today)
    if left is None or left > IFTAR_SOON_DAYS:
        return
    start, end = next_ramadan(today)
    on = start <= today <= end
    iftar = sunset(today if on else start)
    title = t('Рамадан: ифтар сегодня в {0}', iftar) if on else t('До Рамадана {0} дн. — ифтар в первый день около {1}', left, iftar)
    sub = t('Ифтар-боксы — готовые блюда, выпечка и финики к закату. Выдавайте их за час до ифтара.')
    c1, c2 = st.columns([3, 1], vertical_alignment="center")
    with c1:
        render_html(f"<div class='fs-card fs-iftar'><div class='fs-kpi-label'>{esc(t('Рамадан {0}–{1}', f'{start.day} {t(MONTHS_SHORT[start.month - 1])}', f'{end.day} {t(MONTHS_SHORT[end.month - 1])}'))}</div>"
                    f"<div class='fs-kpi-value' style='font-size:1.15rem'>{esc(title)}</div>"
                    f"<div style='color:var(--muted);font-size:.85rem;margin-top:4px'>{esc(sub)}</div></div>")
    with c2:
        st.checkbox(t('Всё в боксе халяль'), key="iftar_halal", disabled=not on)
        if st.button(t('Создать ифтар-бокс'), key="iftar_box", width="stretch", disabled=not on,
                     help=None if on else t('Кнопка заработает в первый день Рамадана')):
            try:
                create_surprise_box(user["id"], t('К ифтару'), 4000, 50, 5,
                                    t('Готовые блюда, выпечка и сладкое к ифтару. Выдача за час до заката, ифтар в {0}.', iftar),
                                    unit_weight_kg=1.2, is_halal=bool(st.session_state.get("iftar_halal")))
                st.toast(t('Ифтар-бокс выставлен на витрину'))
            except ValueError as exc:
                st.error(t_msg(str(exc)))


def _context_reasons_html(curve: list[dict]) -> str:
    days = [d for d in curve if d.get("reasons")]
    if not days:
        return f"<div class='fs-ctx-why'>{esc(t('На этой неделе праздников и погодных аномалий для этой категории нет — прогноз без поправок.'))}</div>"
    items = "".join(
        f"<li><b>{esc(_ctx_date(d['date']))}</b> — {esc(', '.join(t(r) for r in d['reasons']))}: "
        f"{esc(fmt_num(d['base_demand'], 1))} → {esc(fmt_num(d['predicted_demand'], 1))} {esc(t('шт.'))} ({esc(_pct(d['context_factor']))})</li>"
        for d in days)
    return f"<div class='fs-ctx-why'><div class='fs-kpi-label'>{esc(t('Почему прогноз изменён'))}</div><ul>{items}</ul></div>"


def shop_inventory(user: dict, forecast_df: pd.DataFrame, curves: dict) -> None:
    section(t('Запасы и ML-прогноз спроса на 7 дней'), t('RandomForest по 90 дням продаж + праздники, Рамадан и погода Алматы'))
    _show_smart_result()
    _context_week(user, forecast_df)
    if forecast_df.empty:
        empty_state("hint", t('Каталог пока пустой'), t('Добавьте первые товары во вкладке «Ввод данных» — дальше я подскажу, что уценить.'))
        return

    c1, c2, c3 = st.columns([2.2, 1, 1], vertical_alignment="bottom")
    risk_filter = c1.segmented_control(
        t('Риск списания'), ["Все", "Высокий", "Средний", "Низкий"], default="Все", key="inv_risk",
        format_func=tl,
    ) or "Все"
    with c2:
        _smart_discount_button(user, "smart_inv")
    high = forecast_df[forecast_df["waste_risk_level"] == "Высокий"]
    if c3.button(t('−30% на High-Risk ({0})', len(high)), disabled=high.empty, width="stretch"):
        for pid in high["id"]:
            row = forecast_df[forecast_df["id"] == pid].iloc[0]
            if int(row["discount_percent"]) < 30:
                set_product_discount(int(pid), 30, owner_id=user["id"])
        st.toast(t('Скидка 30% применена к товарам высокого риска'))
        st.rerun()

    filtered = forecast_df if risk_filter == "Все" else forecast_df[forecast_df["waste_risk_level"] == risk_filter]
    filtered = filtered.assign(
        waste_risk_level=filtered["waste_risk_level"].map(tl),
        recommended_action=filtered["recommended_action"].map(t_action),
        category=filtered["category"].map(tl),
        context_effect_pct=filtered["context_effect_pct"].map(lambda p: "—" if not p else f"{int(p):+d}%"),
    )
    table = filtered[
        ["name", "category", "original_price", "discount_percent", "unit_price", "current_stock", "expiry_days_left",
         "predicted_7d_demand", "context_effect_pct", "potential_waste_units", "waste_risk_level", "recommended_action"]
    ].rename(
        columns={
            "name": t('Товар'), "category": t('Категория'), "original_price": t('Цена, ₸'), "discount_percent": t('Скидка, %'),
            "unit_price": t('Цена со скидкой, ₸'), "current_stock": t('Остаток'), "expiry_days_left": t('Срок, дн.'),
            "predicted_7d_demand": t('Прогноз 7 дн.'), "context_effect_pct": t('Контекст'),
            "potential_waste_units": t('Риск, шт.'),
            "waste_risk_level": t('Уровень риска'), "recommended_action": t('Рекомендация ML'),
        }
    )
    styled = table.style.map(_risk_style, subset=[t('Уровень риска')]).format(
        {t('Цена, ₸'): fmt_num, t('Цена со скидкой, ₸'): fmt_num, t('Остаток'): "{:.0f}", t('Прогноз 7 дн.'): "{:.1f}",
         t('Риск, шт.'): "{:.1f}"}
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=min(420, 40 + 36 * len(table)))

    col_chart, col_edit = st.columns([3, 2], gap="large")
    names = forecast_df["name"].tolist()
    with col_chart:
        selected = st.selectbox(t('Товар для анализа'), names, key="inv_product")
        hist = get_sales_history_df(days=21, owner_id=user["id"])
        hist = hist[hist["product_name"] == selected] if not hist.empty else hist
        curve = pd.DataFrame(curves.get(selected, []))
        fig = go.Figure()
        if not hist.empty:
            fig.add_trace(go.Scatter(x=hist["date"], y=hist["quantity_sold"], name=t('Факт продаж'),
                                     mode="lines+markers", line=dict(color=BLUE, width=2)))
        if not curve.empty:
            curve["date"] = pd.to_datetime(curve["date"])
            if "base_demand" in curve and (curve["base_demand"] - curve["predicted_demand"]).abs().max() > 0.01:
                fig.add_trace(go.Scatter(x=curve["date"], y=curve["base_demand"], name=t('Без учёта контекста'),
                                         mode="lines", line=dict(color="#A1A1AA", width=1.5, dash="dot")))
            fig.add_trace(go.Scatter(x=curve["date"], y=curve["predicted_demand"], name=t('ML-прогноз (7 дней)'),
                                     mode="lines+markers", line=dict(color=PRIMARY, width=2.5, dash="dash")))
        fig.update_layout(hovermode="x unified", yaxis_title=t('Спрос, шт.'))
        st.plotly_chart(style_fig(fig, 330, t('21 день факта + 7 дней прогноза'), legend_bottom=True), width="stretch",
                        config=PLOTLY_CONFIG, key="inv_curve")
        render_html(_context_reasons_html(curves.get(selected, [])))
    with col_edit:
        row = forecast_df[forecast_df["name"] == selected].iloc[0]
        all_products = get_all_products_df(owner_id=user["id"])
        products_by_id = {int(p["id"]): p for p in all_products.to_dict("records")} if not all_products.empty else {}
        own_photos = get_product_photos(owner_id=user["id"])
        render_html(
            "<div style='margin:28px 0 8px 0'>"
            + expiry_badge(int(row["expiry_days_left"]))
            + " "
            + risk_badge(row["waste_risk_level"])
            + "</div>"
        )
        with st.form("manual_adjust_form"):
            st.markdown(t('**Корректировка остатка и цены**'))
            new_stock = st.number_input(t('Остаток, шт.'), min_value=0.0, value=float(row["current_stock"]), step=1.0)
            new_expiry = st.number_input(t('Осталось дней годности'), min_value=0, max_value=365,
                                         value=int(row["expiry_days_left"]))
            new_discount = st.slider(t('Скидка, %'), 0, 70, int(row["discount_percent"]), step=5)
            st.caption(t('Новая цена: {0} (базовая {1})', fmt_kzt(row['original_price'] * (1 - new_discount / 100)), fmt_kzt(row['original_price'])))
            prod = products_by_id.get(int(row["id"]), {})
            new_halal = st.checkbox(t('Халал'), value=bool(prod.get("is_halal")), help=t('Отмечайте, только если продукт и кухня соответствуют халал'))
            new_allergens = st.multiselect(t('Аллергены'), ALLERGEN_CODES, default=parse_allergens(prod.get("allergens")),
                                           format_func=allergen_label, placeholder=t('Нет основных аллергенов'))
            has_photo = int(row["id"]) in own_photos
            new_photo = st.file_uploader(t('Фото для карточки'), type=["jpg", "jpeg", "png", "webp"],
                                         key=f"adj_photo_{int(row['id'])}",
                                         help=t('Своё фото вместо стандартной картинки категории'))
            drop_photo = st.checkbox(t('Убрать своё фото'), value=False) if has_photo else False
            if st.form_submit_button(t('Сохранить'), type="primary", width="stretch"):
                update_product_inventory(int(row["id"]), new_stock, int(new_expiry), int(new_discount),
                                         owner_id=user["id"])
                set_product_dietary(int(row["id"]), new_halal, new_allergens, owner_id=user["id"])
                try:
                    if new_photo is not None:
                        set_product_photo(int(row["id"]), prepare_image(new_photo.getvalue())[1], owner_id=user["id"])
                    elif drop_photo:
                        remove_product_photo(int(row["id"]), owner_id=user["id"])
                except ValueError as exc:
                    st.error(t_msg(str(exc)))
                    st.stop()
                st.toast(t('«{0}» обновлён', selected))
                st.rerun()


def shop_storefront(user: dict) -> None:
    section(t('Витрина распродажи'), t('Выставляйте товары со скидкой 30–70% — они сразу появятся у покупателей Алматы'))
    if not user["is_verified"]:
        st.warning(t('Заведение ожидает верификации администратором — до этого витрина не видна покупателям.'))
    _show_smart_result()

    products = get_all_products_df(owner_id=user["id"])
    regular = products[~products["is_surprise_box"]] if not products.empty else products
    boxes = products[products["is_surprise_box"]] if not products.empty else products

    if regular.empty:
        empty_state("hint", t('Нечего выставить'), t('Сначала добавьте товары во вкладке «Ввод данных».'))
    else:
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        c1.caption(t('Измените скидку в таблице и нажмите «Сохранить скидки». Подсказка Smart-правила — в колонке «Авто».'))
        with c2:
            _smart_discount_button(user, "smart_store")
        editor_df = regular[["id", "name", "current_stock", "expiry_days_left", "original_price", "discount_percent",
                             "unit_price"]].copy()
        editor_df["smart"] = editor_df["expiry_days_left"].apply(lambda d: f"−{smart_discount_for_days(d)}%"
                                                                 if smart_discount_for_days(d) else "—")
        editor_df["is_halal"] = regular["is_halal"].values
        editor_df["allergens"] = regular["allergens"].apply(allergens_text).values
        edited = st.data_editor(
            editor_df,
            hide_index=True,
            width="stretch",
            key="storefront_editor",
            disabled=["id", "name", "current_stock", "expiry_days_left", "original_price", "unit_price", "smart",
                      "is_halal", "allergens"],
            column_config={
                "id": None,
                "name": st.column_config.TextColumn(t('Товар'), width="large"),
                "current_stock": st.column_config.NumberColumn(t('Остаток'), format="%d"),
                "expiry_days_left": st.column_config.NumberColumn(t('Срок, дн.'), format="%d"),
                "original_price": st.column_config.NumberColumn(t('Цена, ₸'), format="localized"),
                "discount_percent": st.column_config.NumberColumn(t('Скидка, %'), min_value=0, max_value=70, step=5),
                "unit_price": st.column_config.NumberColumn(t('Цена со скидкой, ₸'), format="localized"),
                "smart": st.column_config.TextColumn(t('Авто')),
                "is_halal": st.column_config.CheckboxColumn(t('Халал')),
                "allergens": st.column_config.TextColumn(t('Аллергены')),
            },
        )
        st.caption(t('Халал и аллергены меняются на странице «Запасы и ML-прогноз» → «Корректировка остатка и цены».'))
        if st.button(t('Сохранить скидки'), type="primary"):
            changed = edited[edited["discount_percent"] != editor_df["discount_percent"]]
            for _, r in changed.iterrows():
                set_product_discount(int(r["id"]), int(r["discount_percent"]), owner_id=user["id"])
            st.toast(t('Обновлено скидок: {0}', len(changed)))
            st.rerun()

    st.divider()
    section(t('Сюрприз-боксы (Magic Box)'), t('Соберите остатки дня в бокс по фиксированной цене со скидкой'))
    wl = get_shop_waitlist_summary(user["id"])
    if wl["waiting"] or wl["offered"]:
        st.info(t('Лист ожидания: {0} покупателей ждут бокс, за {1} уже закреплены боксы. Новый бокс сразу уйдёт первым в очереди — каждому на {2} минут.', wl['waiting'], wl['offered'], WAITLIST_HOLD_MINUTES))
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        expiring = regular[regular["expiry_days_left"] <= 2]["name"].tolist() if not regular.empty else []
        picked = st.multiselect(
            t('Что может попасть в бокс'), regular["name"].tolist() if not regular.empty else [],
            default=expiring, key="box_items", help=t('По умолчанию — товары со сроком ≤ 2 дней'),
        )
        estimate = int(regular[regular["name"].isin(picked)]["original_price"].sum()) if picked else 3000
        with st.form("box_form"):
            title = st.text_input(t('Название бокса'), value=t("Остатки дня"))
            c1, c2 = st.columns(2)
            value = c1.number_input(t('Стоимость содержимого, ₸'), min_value=500, value=max(500, estimate), step=100)
            qty = c2.number_input(t('Количество боксов'), min_value=1, max_value=50, value=3)
            pct = st.slider(t('Скидка, %'), 30, 70, 50, step=5)
            desc_default = (t('В составе может быть: ') + ", ".join(picked)) if picked else t('Ассорти продуктов дня')
            desc = st.text_area(t('Описание для покупателя'), value=desc_default, max_chars=400)
            picked_rows = regular[regular["name"].isin(picked)] if picked else regular.iloc[0:0]
            box_allergens = sorted({a for lst in picked_rows["allergens"] for a in lst}, key=ALLERGEN_CODES.index) \
                if not picked_rows.empty else []
            box_halal_default = bool(not picked_rows.empty and picked_rows["is_halal"].all())
            c3, c4 = st.columns([1, 2.4])
            box_halal = c3.checkbox(t('Халал'), value=box_halal_default, key=f"box_halal_{box_halal_default}",
                                    help=t('По умолчанию — если все выбранные товары халал'))
            box_alg = c4.multiselect(t('Может содержать'), ALLERGEN_CODES, default=box_allergens,
                                     format_func=allergen_label, key=f"box_alg_{'-'.join(box_allergens)}")
            st.caption(t('Покупатель заплатит **{0}** вместо {1}', fmt_kzt(value * (1 - pct / 100)), fmt_kzt(value)))
            if st.form_submit_button(t('Выставить сюрприз-бокс'), type="primary", width="stretch"):
                try:
                    created = create_surprise_box(user["id"], title, value, pct, int(qty), desc,
                                                  is_halal=box_halal, allergens=box_alg)
                    st.toast(t('{0} на витрине!', created['name']))
                    if created.get("waitlist_offered"):
                        st.toast(t('Из листа ожидания закреплено боксов: {0}', created['waitlist_offered']))
                    st.rerun()
                except ValueError as exc:
                    st.error(t_msg(str(exc)))
    with right:
        if boxes.empty:
            empty_state("hint", t('Боксов пока нет'), t('Соберите первый Magic Box из остатков дня — покупатели их любят.'))
        box_photos = get_product_photos(owner_id=user["id"]) if not boxes.empty else {}
        for _, b in boxes.iterrows():
            row = {**b.to_dict(), "shop_name": user["display_name"], "shop_hours": user.get("working_hours"),
                   "photo": box_photos.get(int(b["id"]), "")}
            with st.container(border=True, key=f"pcard_box_{b['id']}"):
                render_html(product_card(row))
            c_a, c_b = st.columns(2)
            new_qty = c_a.number_input(t('Остаток'), min_value=0, value=int(b["current_stock"]), key=f"box_qty_{b['id']}",
                                       label_visibility="collapsed")
            if c_b.button(t('Обновить остаток'), key=f"box_upd_{b['id']}", width="stretch"):
                res = update_product_inventory(int(b["id"]), new_qty, int(b["expiry_days_left"]), owner_id=user["id"])
                if res.get("waitlist_offered"):
                    st.toast(t('Из листа ожидания закреплено боксов: {0}', res['waitlist_offered']))
                st.rerun()

    st.divider()
    section(t('Как вас видят покупатели'))
    market = get_marketplace_df()
    mine = market[market["shop_id"] == user["id"]] if not market.empty else market
    if mine.empty:
        empty_state("hint", t('Витрина пока пустая'), t('Поставьте скидку на пару позиций или соберите сюрприз-бокс — и покупатели вас увидят.'))
    else:
        cols = st.columns(3)
        for i, (_, r) in enumerate(mine.sort_values("discount_percent", ascending=False).head(6).iterrows()):
            with cols[i % 3], st.container(border=True, key=f"pcard_preview_{r['id']}"):
                render_html(product_card(r.to_dict()))


def shop_bookings(user: dict) -> None:
    section(t('Выдача заказов по коду'), t('Покупатель называет код из талона — подтвердите выдачу'))
    if res := st.session_state.pop("pickup_result", None):
        st.success(
            t('Заказ {0} выдан: {1} × {2} · {3} · покупатель **{4}** получил +{5} эко-баллов', res['display_code'], res['quantity'], res['product_name'], fmt_kzt(res['total_price']), res['buyer_name'], res['eco_points_awarded'])
        )
    c_form, c_info = st.columns([1.2, 1], gap="large")
    with c_form:
        with st.form("pickup_form", clear_on_submit=True):
            code = st.text_input(t('Код бронирования'), placeholder=t('#FS-4829 или 4829'), max_chars=12)
            if st.form_submit_button(t('Подтвердить выдачу'), type="primary", width="stretch"):
                try:
                    st.session_state.pickup_result = complete_booking_by_code(user["id"], code)
                    st.rerun()
                except ValueError as exc:
                    st.error(t_msg(str(exc)))
    bookings = get_bookings_df(shop_id=user["id"])
    active = bookings[bookings["status"] == BOOKING_ACTIVE] if not bookings.empty else bookings
    with c_info:
        today_done = bookings[(bookings["status"] == BOOKING_COMPLETED) &
                              (pd.to_datetime(bookings["completed_at"]).dt.date == date.today())] \
            if not bookings.empty else bookings
        kpi_row(
            [
                ("", t('Ожидают выдачи'), str(len(active)), fmt_kzt(active["total_price"].sum() if not active.empty else 0),
                 "warning"),
                ("", t('Выдано сегодня'), str(len(today_done)), t('Выдача {0}', user.get('working_hours') or '—'), "success"),
            ]
        )

    section(t('Входящие бронирования'))
    if active.empty:
        empty_state("hint", t('Броней пока нет'), t('Как только кто-то забронирует товар, он появится здесь. Обычно это ближе к вечеру.'))
    for _, b in active.iterrows():
        c1, c2, c3, c4, c5, c6 = st.columns([1.1, 2.6, 1.1, 1, 1, 1.1], vertical_alignment="center")
        c1.markdown(f"### {b['display_code']}")
        rel = buyer_reliability(int(b["buyer_id"]))
        c2.markdown(f"**{b['quantity']} × {b['product_name']}**  \n{b['buyer_name']} · {_ts(b['created_at'])}")
        c2.markdown(badge(t('надёжность {0}', rel["score"]), REL_TONES[rel["level"]]), unsafe_allow_html=True)
        if can_mark_no_show(b["created_at"], user.get("working_hours")) and c6.button(
                t('Не пришёл'), key=f"noshow_{b['id']}", width="stretch",
                help=t('Закрыть бронь как неявку: товар вернётся на витрину, надёжность покупателя снизится')):
            try:
                mark_no_show(int(b["id"]), user["id"])
                st.toast(t('Бронь {0} закрыта как неявка', b['display_code']))
                st.rerun()
            except ValueError as exc:
                st.error(t_msg(str(exc)))
        c3.markdown(f"**{fmt_kzt(b['total_price'])}**")
        if c4.button(t('Выдать'), key=f"give_{b['id']}", type="primary", width="stretch"):
            st.session_state.pickup_result = complete_booking_by_code(user["id"], b["pickup_code"])
            st.rerun()
        if c5.button(t('Отменить'), key=f"cancel_{b['id']}", width="stretch"):
            cancel_booking(int(b["id"]), shop_id=user["id"])
            st.toast(t('Бронь {0} отменена, товар возвращён на витрину', b['display_code']))
            st.rerun()

    history = bookings[bookings["status"] != BOOKING_ACTIVE] if not bookings.empty else bookings
    if not history.empty:
        with st.expander(t('История выдачи ({0})', len(history))):
            view = history[["display_code", "product_name", "quantity", "total_price", "buyer_name", "status",
                            "created_at"]].copy()
            view["status"] = view["status"].map({BOOKING_COMPLETED: t('Выдан'), BOOKING_CANCELLED: t('Отменён'),
                                                 BOOKING_NO_SHOW: t('Не забран')})
            st.dataframe(
                view, hide_index=True, width="stretch",
                column_config={
                    "display_code": t('Код'), "product_name": t('Товар'), "quantity": t('Кол-во'),
                    "total_price": st.column_config.NumberColumn(t('Сумма, ₸'), format="localized"),
                    "buyer_name": t('Покупатель'), "status": t('Статус'),
                    "created_at": st.column_config.DatetimeColumn(t('Создана'), format="DD.MM.YYYY HH:mm"),
                },
            )


def shop_assistant(user: dict) -> None:
    section("FoodSave Assistant", t('Управление скидками, анализ списаний и заказы поставщикам — на естественном языке'))
    render_chat(
        user,
        "chat_shop",
        t('Сәлеметсіз бе! Я **FoodSave Assistant** заведения «{0}». Могу найти истекающие товары, показать ML-прогноз, включить Smart Auto-Discount, посчитать потери в ₸ и сформировать заказ поставщикам.', user['display_name']),
        [
            t('Какие товары скоро испортятся?'),
            t('Включи умные авто-скидки'),
            t('Сформируй заказ поставщикам на неделю'),
            t('Статистика потерь и экономии в тенге'),
        ],
        t('Например: сделай скидку 40% на эклеры'),
    )


def _vision_reset() -> None:
    st.session_state.pop("vision", None)
    st.session_state.vision_upload_n = st.session_state.get("vision_upload_n", 0) + 1  # fresh uploader


def shop_photo_to_card(user: dict) -> None:
    """Gemini Vision: photo of products → editable draft cards → catalogue."""
    with st.container(border=True, key="vision_box"):
        st.markdown(t('**Фото → карточка товара (Gemini Vision)**'))
        st.caption(t('Сфотографируйте остатки дня — ИИ заполнит название, категорию, цену и аллергены. Вы проверяете и сохраняете.'))
        n = st.session_state.get("vision_upload_n", 0)
        mode = st.segmented_control(t('Источник фото'), ["Загрузить фото", "Камера"], default="Загрузить фото",
                                    key="vision_src", format_func=tl, label_visibility="collapsed") or "Загрузить фото"
        if mode == "Камера":
            shot = st.camera_input(t('Сделайте снимок'), key=f"vision_cam_{n}")
        else:
            shot = st.file_uploader(t('Фото товаров (JPG, PNG, WebP)'), type=["jpg", "jpeg", "png", "webp"],
                                    key=f"vision_file_{n}")
        c1, c2 = st.columns(2)
        recognize = c1.button(t('Распознать'), type="primary", disabled=shot is None, width="stretch", key="vision_go")
        manual = c2.button(t('Заполнить вручную'), disabled=shot is None, width="stretch", key="vision_manual")
        if (recognize or manual) and shot is not None:
            try:
                model_jpeg, thumb = prepare_image(shot.getvalue())
            except ValueError as exc:
                st.error(t_msg(str(exc)))
                return
            if recognize:
                with loading("lines", 3, t('Апорт рассматривает фото…')):
                    res = analyze_product_photo(model_jpeg, api_key=get_api_key(), lang=get_lang())
            else:
                res = {"status": "manual", "items": []}
            st.session_state.vision = {
                "thumb": thumb,
                "items": res.get("items") or [empty_draft()],
                "status": res["status"],
                "recognized": len(res.get("items") or []),
                "message": res.get("message", ""),
                "notes": res.get("notes", ""),
                "model": res.get("model") or "",
                "token": secrets.token_hex(3),
            }

        v = st.session_state.get("vision")
        if not v:
            return
        if v["status"] == "error":
            st.warning(v["message"])
            st.caption(t('Карточку можно заполнить вручную — фото сохранится.'))
        elif v["status"] == "success" and not v["recognized"]:
            st.info(t('На фото не нашлось товаров. Заполните карточку вручную или сделайте снимок поближе.'))
        elif v["status"] == "success":
            st.caption(t('Распознано позиций: {0} · модель {1}. Проверьте поля — ИИ может ошибаться.', v['recognized'], v['model']))
        if v["notes"]:
            st.caption(v["notes"])

        tok = v["token"]
        col_img, col_form = st.columns([1, 2.6], gap="medium")
        with col_img:
            render_html(f"<img src='{esc(v['thumb'])}' alt='' style='width:100%;border-radius:12px;"
                        "border:1px solid var(--line)'>")
        with col_form, st.form(f"vision_form_{tok}"):
            drafts = []
            for i, it in enumerate(v["items"]):
                with st.container(border=True):
                    k = f"{tok}_{i}"
                    a1, a2 = st.columns([1, 3.2], vertical_alignment="bottom")
                    take = a1.checkbox(t('Добавить'), value=True, key=f"vf_take_{k}")
                    name = a2.text_input(t('Название'), value=it["name"], key=f"vf_name_{k}")
                    b1, b2, b3, b4 = st.columns(4)
                    cat = b1.selectbox(t('Категория'), CATEGORIES, format_func=tl, key=f"vf_cat_{k}",
                                       index=CATEGORIES.index(it["category"]) if it["category"] in CATEGORIES else len(CATEGORIES) - 1)
                    price = b2.number_input(t('Цена, ₸'), min_value=50, max_value=100_000, value=int(it["price"]), step=50,
                                            key=f"vf_price_{k}")
                    qty = b3.number_input(t('Остаток'), min_value=0.0, value=float(it["quantity"]), step=1.0, key=f"vf_qty_{k}")
                    exp = b4.number_input(t('Срок, дн.'), min_value=0, max_value=365, value=int(it["expiry_days"]),
                                          key=f"vf_exp_{k}")
                    d1, d2, d3 = st.columns([1, 1, 2.2])
                    weight = d1.number_input(t('Вес ед., кг'), min_value=0.05, max_value=20.0, value=float(it["unit_weight_kg"]),
                                             step=0.05, key=f"vf_w_{k}")
                    disc = d2.number_input(t('Скидка, %'), min_value=0, max_value=70, value=0, step=5, key=f"vf_disc_{k}")
                    alg = d3.multiselect(t('Аллергены'), ALLERGEN_CODES, default=it["allergens"], format_func=allergen_label,
                                         placeholder=t('Нет основных аллергенов'), key=f"vf_alg_{k}")
                    desc = st.text_input(t('Описание'), value=it["description"], key=f"vf_desc_{k}")
                    halal = st.checkbox(t('Халал'), value=False, key=f"vf_halal_{k}",
                                        help=t('Отмечайте, только если продукт и кухня соответствуют халал'))
                    if v["status"] == "success" and v["recognized"] and float(it.get("confidence") or 0) < 0.6:
                        st.caption(t('ИИ не уверен в этой позиции — проверьте внимательно.'))
                    drafts.append(dict(take=take, name=name, cat=cat, price=price, qty=qty, exp=exp, weight=weight,
                                       disc=disc, alg=alg, desc=desc, halal=halal))
            use_photo = st.checkbox(t('Поставить это фото на карточки'), value=len(v["items"]) == 1, key=f"vf_photo_{tok}",
                                    help=t('Для снимка полки с разными товарами лучше оставить стандартные картинки'))
            st.caption(t('Со скидкой больше 0% товар сразу появится на витрине у покупателей.'))
            submitted = st.form_submit_button(t('Сохранить в каталог'), type="primary", width="stretch")
        st.button(t('Отменить'), key=f"vision_cancel_{tok}", on_click=_vision_reset)

        if submitted:
            created, errors = [], []
            for d in drafts:
                if not d["take"]:
                    continue
                try:
                    res = add_new_product(user["id"], d["name"], d["cat"], d["price"], d["qty"], int(d["exp"]), d["desc"],
                                          d["weight"], discount_percent=int(d["disc"]), is_halal=d["halal"],
                                          allergens=d["alg"])
                    if use_photo:
                        set_product_photo(res["id"], v["thumb"], owner_id=user["id"])
                    created.append(res["name"])
                except ValueError as exc:
                    errors.append(t_msg(str(exc)))
            for e in errors:
                st.error(e)
            if created:
                _vision_reset()
                st.toast(t('Добавлено в каталог: {0}', ", ".join(created)))
                st.rerun()


def shop_data_input(user: dict) -> None:
    section(t('Ввод данных'), t('Продажи, списания, поставки и новые позиции'))
    shop_photo_to_card(user)
    products = get_all_products_df(owner_id=user["id"])
    names = products[~products["is_surprise_box"]]["name"].tolist() if not products.empty else []
    c_left, c_right = st.columns(2, gap="large")
    with c_left:
        if names:
            with st.form("sale_form"):
                st.markdown(t('**Продажи / списания / поставка**'))
                p_name = st.selectbox(t('Товар'), names)
                entry_date = st.date_input(t('Дата операции'), value=date.today(), format="DD.MM.YYYY")
                c1, c2, c3 = st.columns(3)
                sold = c1.number_input(t('Продано'), min_value=0.0, value=5.0, step=1.0)
                waste = c2.number_input(t('Списано'), min_value=0.0, value=0.0, step=1.0)
                supply = c3.number_input(t('Поставка (+)'), min_value=0.0, value=0.0, step=1.0)
                upd = st.checkbox(t('Обновить срок годности после поставки'))
                new_exp = st.number_input(t('Новый срок годности, дн.'), min_value=1, max_value=365, value=5)
                if st.form_submit_button(t('Записать операцию'), type="primary", width="stretch"):
                    res = record_sale_or_supply(p_name, entry_date, sold, waste, supply,
                                                int(new_exp) if upd else None, owner_id=user["id"])
                    st.toast(t('«{0}»: остаток {1:.0f}', res['product_name'], res['new_stock']))
                    st.rerun()
        with st.form("new_product_form", clear_on_submit=True):
            st.markdown(t('**Новый товар**'))
            name = st.text_input(t('Название'), placeholder=t('Например: Баурсаки, 10 шт'))
            c1, c2 = st.columns(2)
            cat = c1.selectbox(t('Категория'), CATEGORIES, format_func=tl)
            price = c2.number_input(t('Цена, ₸'), min_value=50, value=900, step=50)
            c3, c4, c5 = st.columns(3)
            stock = c3.number_input(t('Остаток'), min_value=0.0, value=20.0, step=1.0)
            exp = c4.number_input(t('Срок, дн.'), min_value=0, value=3)
            weight = c5.number_input(t('Вес ед., кг'), min_value=0.05, value=0.3, step=0.05)
            desc = st.text_input(t('Описание'), placeholder=t('Коротко о товаре'))
            c6, c7 = st.columns([1, 2.4])
            halal = c6.checkbox(t('Халал'), help=t('Отмечайте, только если продукт и кухня соответствуют халал'))
            allergens = c7.multiselect(t('Аллергены'), ALLERGEN_CODES, format_func=allergen_label,
                                       placeholder=t('Нет основных аллергенов'))
            if st.form_submit_button(t('Добавить'), type="primary", width="stretch"):
                try:
                    created = add_new_product(user["id"], name, cat, price, stock, int(exp), desc, weight,
                                              is_halal=halal, allergens=allergens)
                    st.toast(t('«{0}» добавлен', created['name']))
                    st.rerun()
                except ValueError as exc:
                    st.error(t_msg(str(exc)))
    with c_right:
        st.markdown(t('**Импорт истории продаж из CSV**'))
        st.caption(t('Колонки: `product_name`, `date`, `quantity_sold`, `waste_quantity` (опц. `category`, `unit_price` в ₸, `current_stock`, `expiry_days_left`, `is_halal`, `allergens` — например `gluten,milk`).'))
        sample = pd.DataFrame(
            [{"product_name": n, "date": date.today().isoformat(), "quantity_sold": 12, "waste_quantity": 1}
             for n in (names[:2] or ["Круассан сливочный"])]
        )
        st.download_button(t('Шаблон CSV'), sample.to_csv(index=False).encode("utf-8-sig"),
                           "foodsave_template.csv", "text/csv", width="stretch")
        uploaded = st.file_uploader(t('CSV-файл'), type=["csv"])
        if uploaded is not None:
            try:
                csv_df = pd.read_csv(uploaded)
                st.dataframe(csv_df.head(10), hide_index=True, width="stretch")
                if st.button(t('Импортировать'), type="primary", width="stretch"):
                    stats = import_csv_data(csv_df, owner_id=user["id"])
                    st.success(t('Добавлено строк: {0}, обновлено: {1}, новых товаров: {2}.', stats['inserted_rows'], stats['updated_rows'], stats['created_products']))
            except Exception as exc:  # noqa: BLE001 — show any parsing error to the user
                st.error(t('Ошибка при чтении или импорте CSV: {0}', exc))


def shop_profile(user: dict) -> None:
    section(t('Профиль заведения'), t('Адрес и координаты видят покупатели на карте Алматы'))
    left, right = st.columns([1, 1.1], gap="large")
    with left:
        preset = st.selectbox(t('Подставить координаты района'), ["—"] + list(ALMATY_DISTRICTS), key="profile_district",
                              format_func=tl)
        base_lat = user.get("latitude") or ALMATY_CENTER[0]
        base_lon = user.get("longitude") or ALMATY_CENTER[1]
        if preset != "—":
            base_lat, base_lon = ALMATY_DISTRICTS[preset]
        with st.form("profile_form"):
            org = st.text_input(t('Название'), value=user.get("organization_name") or "")
            address = st.text_input(t('Адрес в Алматы'), value=user.get("address") or "")
            c1, c2 = st.columns(2)
            lat = c1.number_input(t('Широта (latitude)'), value=float(base_lat), format="%.4f", min_value=43.0,
                                  max_value=43.5)
            lon = c2.number_input(t('Долгота (longitude)'), value=float(base_lon), format="%.4f", min_value=76.6,
                                  max_value=77.2)
            c3, c4 = st.columns(2)
            hours = c3.text_input(t('Часы вечерней выдачи'), value=user.get("working_hours") or "19:00–21:00")
            phone = c4.text_input(t('Телефон'), value=user.get("phone") or "")
            districts = list(DISTRICTS)
            current = user.get("district") or assign_district(base_lat, base_lon)
            district = st.selectbox(t('Район (эко-лига)'), districts, format_func=tl,
                                    index=districts.index(current) if current in districts else 0,
                                    help=t('Спасённая у вас еда приносит очки этому району в эко-лиге'))
            if st.form_submit_button(t('Сохранить профиль'), type="primary", width="stretch"):
                update_shop_profile(user["id"], organization_name=org.strip() or user["organization_name"],
                                    address=address.strip(), latitude=lat, longitude=lon,
                                    working_hours=hours.strip(), phone=phone.strip(), district=district)
                st.toast(t('Профиль обновлён'))
                st.rerun()
        verified = user["is_verified"]
        render_html(
            "<div style='margin-top:8px'>"
            + badge(t('Верифицировано') if verified else t('Ожидает верификации'), "success" if verified else "warning")
            + " "
            + badge(t('Город: ') + t(user.get("city") or 'Алматы'), "neutral")
            + "</div>"
        )
    with right:
        point = [{"display_name": user["display_name"], "address": user.get("address"), "latitude": base_lat,
                  "longitude": base_lon, "working_hours": user.get("working_hours"), "deals_count": 0}]
        st.plotly_chart(almaty_map(point, height=420, center=(base_lat, base_lon), zoom=13), width="stretch",
                        config=PLOTLY_CONFIG, key="profile_map")

    st.divider()
    section(t('Отзывы покупателей'), t('Оценки видят покупатели на витрине и карте. «Честность боксов» — совпадает ли бокс с описанием.'))
    s = _rating_summary(user["id"])
    k1, k2, k3 = st.columns(3)
    k1.metric(t('Рейтинг'), f"{s['rating']:.1f} / 5" if s["count"] else "—")
    k2.metric(t('Отзывов'), s["count"])
    k3.metric(t('Честность боксов'), f"{s['honesty']:.1f} / 5" if s["honesty"] else "—")
    _reviews_block(user["id"], limit=50)



ESG_PERIODS = ["Y", "T", "C"]


def _esg_kpis(rep: dict) -> None:
    kpi_row([
        ("", t('Спасено еды'), t('{0} кг', fmt_num(rep["kg_total"], 1)),
         t('в т. ч. фондам {0} кг', fmt_num(rep["donated_kg"], 1)) if rep["donated_kg"] else t('≈ {0} порций', rep["meals"]), "success"),
        ("", t('CO₂ предотвращено'), t('{0} кг', fmt_num(rep["co2"], 1)), t('2,5 кг CO₂-экв. на 1 кг'), "info"),
        ("", t('Заказов выдано'), str(rep["orders"]), t('{0} покупателей · {1} боксов', rep["buyers"], rep["boxes"]), "neutral"),
        ("", t('Выручка со спасённого'), fmt_kzt(rep["revenue_kzt"]), t('экономия покупателей {0}', fmt_kzt(rep["buyer_savings_kzt"])), "neutral"),
    ])


def _esg_level(rep: dict) -> str:
    if rep["next_level"]:
        done = rep["kg"] / (rep["kg"] + rep["next_need_kg"]) * 100 if rep["kg"] + rep["next_need_kg"] else 0
        nxt = t('До уровня «{0}» — ещё {1} кг', t(rep["next_level"]), fmt_num(rep["next_need_kg"], 1))
    else:
        done, nxt = 100, t('Высший уровень программы')
    return (f"<div class='fs-card' style='padding:16px 18px'><div class='fs-kpi-label'>{esc(t('Уровень партнёра'))}</div>"
            f"<div class='fs-kpi-value'>{esc(t(rep['level']))}</div>"
            f"<div class='fs-level'><div style='width:{int(done)}%'></div></div>"
            f"<div style='color:var(--muted);font-size:.82rem;margin-top:6px'>{esc(nxt)}</div></div>")


def shop_esg_page(user: dict) -> None:
    section(t('ESG-отчёт и наклейка Eco Partner'),
            t('Сертификат для отчётности, сайта и инвесторов, наклейка с QR-кодом — на дверь заведения'))
    kind = st.segmented_control(t('Период'), ESG_PERIODS, default="Y", key="esg_period",
                                format_func=lambda k: t(ESG_PERIOD_LABELS[k])) or "Y"
    rep, cert = esg_report_for(user["id"], kind, almaty_now().date())
    _esg_kpis(rep)
    c1, c2 = st.columns([1.2, 1], gap="large")
    with c1:
        render_html(_esg_level(rep))
        facts = []
        if rep["waste_rate_pct"] is not None:
            facts.append(t('Доля списаний: {0}%', fmt_num(rep["waste_rate_pct"], 1)))
        if rep["reviews"]:
            facts.append(t('Рейтинг: {0} из 5, отзывов: {1}', fmt_num(rep["rating"], 1), rep["reviews"]))
        if rep["district_rank"]:
            facts.append(t('{0}: {1} место в эко-лиге', tl(rep["district"]), rep["district_rank"]))
        if facts:
            st.caption(" · ".join(facts))
        st.caption(t('Методика: вес — по весу единицы товара, который вы указали, для выданных заказов FoodSave. CO₂ — оценка FAO (2,5 кг CO₂-экв. на 1 кг пищевых отходов), порция — 0,42 кг.'))
    with c2:
        st.markdown(t('**Скачать**'))
        if not user.get("is_verified"):
            st.info(t('Сертификат и наклейка доступны после проверки заведения администратором.'))
        else:
            try:
                st.download_button(t('ESG-сертификат (PDF, A4)'), certificate_pdf(rep, cert, t, almaty_now().date()),
                                   f"FoodSave_ESG_{cert}.pdf", "application/pdf", type="primary", width="stretch",
                                   key="dl_cert")
                st.download_button(t('Наклейка на дверь (PDF, A6)'), sticker_pdf(rep, t),
                                   f"FoodSave_Eco_Partner_{user['id']}.pdf", "application/pdf", width="stretch",
                                   key="dl_sticker")
            except RuntimeError as exc:
                st.error(t_msg(str(exc)))
            st.download_button(t('QR-код (PNG)'), qr_png(partner_url(user["id"])), f"FoodSave_QR_{user['id']}.png",
                               "image/png", width="stretch", key="dl_qr")
            st.caption(t('Номер сертификата: {0}', cert))
    st.divider()
    q1, q2 = st.columns([1, 3], gap="large", vertical_alignment="center")
    with q1:
        st.image(qr_png(partner_url(user["id"]), scale=6), width=150)
    with q2:
        st.markdown(t('**QR-код ведёт на публичную страницу заведения**'))
        st.code(partner_url(user["id"]), language=None)
        if "localhost" in public_base_url() or "127.0.0.1" in public_base_url():
            st.caption(t('Сейчас адрес локальный — телефон покупателя его не откроет. Перед печатью укажите публичный адрес приложения в FOODSAVE_PUBLIC_URL (переменная окружения или st.secrets).'))
        else:
            st.caption(t('Покупатель увидит рейтинг, спасённые килограммы и сегодняшние предложения, а по QR сертификата — проверит его подлинность.'))


def public_partner_page(user: dict | None) -> None:
    """Public venue page opened from a QR code: ?partner=<id>[&cert=<number>]."""
    try:
        shop_id = int(str(st.query_params.get("partner", "")).strip())
    except ValueError:
        shop_id = -1
    cert_id = str(st.query_params.get("cert", "") or "").strip()
    shop = next((s for s in get_shops(verified_only=False) if int(s["id"]) == shop_id), None)

    def back_button(label: str) -> None:
        if st.button(label, type="primary", key="public_back"):
            for k in ("partner", "cert"):
                if k in st.query_params:
                    del st.query_params[k]
            st.rerun()

    if not shop:
        empty_state("hint", t('Заведение не найдено'), t('Возможно, ссылка устарела или заведение больше не работает с FoodSave.'))
        back_button(t('Открыть FoodSave'))
        return
    today = almaty_now().date()
    info = parse_certificate(cert_id) if cert_id else None
    if info and info["valid"] and info["shop_id"] == shop_id:
        rep = esg_shop(shop_id, info["start"], info["end"])
    else:
        rep, _ = esg_report_for(shop_id, "Y", today)
    chips = [x for x in (shop.get("address"), t('Выдача {0}', shop.get("working_hours")) if shop.get("working_hours") else "",
                         t(rep["level"])) if x]
    hero(shop.get("organization_name") or shop["display_name"],
         t('Партнёр FoodSave AI: продаёт остатки дня со скидкой, чтобы еда не попала в мусор.'),
         "", chips=chips, eyebrow="ECO PARTNER · FOODSAVE" if shop.get("is_verified") else "FOODSAVE")
    if cert_id:
        if info and info["valid"] and info["shop_id"] == shop_id:
            st.success(t('Сертификат № {0} подлинный. Ниже — данные платформы за период {1} — {2}; сверьте их с документом.',
                         cert_id, info["start"].strftime("%d.%m.%Y"), info["end"].strftime("%d.%m.%Y")))
        else:
            st.error(t('Сертификат № {0} не найден или изменён — данные в документе не подтверждены платформой.', cert_id))
    _esg_kpis(rep)
    if shop.get("reviews_count"):
        st.caption(t('Рейтинг: {0} из 5, отзывов: {1}', fmt_num(shop["rating"], 1), shop["reviews_count"]))
    section(t('Сегодня со скидкой'))
    market = get_marketplace_df()
    mine = market[market["shop_id"] == shop_id] if not market.empty else market
    if mine.empty:
        empty_state("hint", t('Сейчас предложений нет'), t('Загляните вечером — после 18:00 появляются боксы и скидки.'))
    else:
        cols = st.columns(3)
        for i, (_, r) in enumerate(mine.sort_values("discount_percent", ascending=False).head(6).iterrows()):
            with cols[i % 3], st.container(border=True, key=f"pub_card_{r['id']}"):
                render_html(product_card(r.to_dict()))
    back_button(t('Перейти в приложение') if user else t('Войти и забронировать'))



DONATION_CATEGORIES = CATEGORIES + ["Сюрприз-бокс"]


def _donation_status(status: str) -> str:
    tone = {"offered": "warning", "accepted": "info", "handed": "success"}.get(status, "neutral")
    return badge(t(DONATION_STATUS_LABELS.get(status, status)), tone)


def _donation_tags(r: dict) -> str:
    tags = [t('Халал')] if r.get("is_halal") else []
    if r.get("allergens"):
        tags.append(t('Аллергены: {0}', ", ".join(allergen_label(a) for a in r["allergens"])))
    return " · ".join(tags)


def _act_download(row: dict, key: str) -> None:
    try:
        st.download_button(t('Акт {0} (PDF)', row["act_number"]), donation_act_pdf(row, t),
                           f"FoodSave_act_{row['act_number']}.pdf", "application/pdf", key=key, width="stretch")
    except (ValueError, RuntimeError) as exc:
        st.error(t_msg(str(exc)))


def _donation_kpis(summ: dict, who: str) -> None:
    kpi_row([
        ("", t('Передано еды'), t('{0} кг', fmt_num(summ["kg"], 1)), t('≈ {0} порций', summ["meals"]), "success"),
        ("", t('Стоимость для учёта'), fmt_kzt(summ["value_kzt"]), t('по базовой цене без скидки'), "neutral"),
        ("", t('CO₂ предотвращено'), t('{0} кг', fmt_num(summ["co2"], 1)), t('2,5 кг CO₂-экв. на 1 кг'), "info"),
        ("", t('Актов передачи'), str(summ["count"]), who, "neutral"),
    ])


def _donation_history(df: pd.DataFrame, key: str, partner_col: str) -> None:
    handed = df[df["status"] == "handed"] if not df.empty else df
    if handed.empty:
        empty_state("hint", t('Передач пока не было'), t('Здесь появятся акты, когда еду заберут по коду.'))
        return
    view = handed.assign(category=handed["category"].map(tl))
    st.dataframe(
        view[["act_number", "handed_at", partner_col, "product_name", "category", "quantity", "weight_kg", "value_kzt"]],
        hide_index=True, width="stretch",
        column_config={
            "act_number": t('Акт'), "handed_at": st.column_config.DatetimeColumn(t('Передано'), format="DD.MM.YYYY HH:mm"),
            partner_col: t('Организация') if partner_col == "charity_name" else t('Заведение'),
            "product_name": t('Товар'), "category": t('Категория'), "quantity": t('Кол-во'),
            "weight_kg": st.column_config.NumberColumn(t('Вес, кг'), format="%.2f"),
            "value_kzt": st.column_config.NumberColumn(t('Стоимость, ₸'), format="localized"),
        },
    )
    c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
    rows = handed.to_dict("records")
    pick = c1.selectbox(t('Акт приёма-передачи'), range(len(rows)), key=f"{key}_act_pick",
                        format_func=lambda i: f"{rows[i]['act_number']} · {rows[i]['product_name']} · {rows[i]['handed_at']:%d.%m.%Y}")
    with c2:
        _act_download(rows[pick], f"{key}_act_dl")
    st.download_button(t('Отчёт для бухгалтерии (CSV)'), donation_report_csv(df, t), f"FoodSave_donations_{key}.csv",
                       "text/csv", key=f"{key}_csv")


def shop_donations(user: dict) -> None:
    section(t('Пожертвования фондам'), t('Непроданное — фондам, фудбанкам и социальным столовым Алматы, бесплатно и с актом'))
    if res := st.session_state.pop("donation_handed", None):
        st.success(t('Передано {0}: {1} × {2} — акт {3} готов', res["charity_name"], fmt_num(res["quantity"]), res["product_name"], res["act_number"]))
    if not user.get("is_verified"):
        st.info(t('Пожертвования доступны после верификации заведения.'))
        return
    auto = st.toggle(t('Автоматически предлагать остатки фондам'), value=bool(user.get("auto_donate")), key="auto_donate_toggle",
                     help=t('После окончания вечерней выдачи товары с последним днём срока годности уходят фондам поблизости'))
    if auto != bool(user.get("auto_donate")):
        update_shop_profile(user["id"], auto_donate=auto)
        st.toast(t('Автопожертвование включено') if auto else t('Автопожертвование выключено'))
        st.rerun()
    st.caption(t('Передавайте только продукты в пределах срока годности. Предложение видят проверенные организации в радиусе {0} км; если его не заберут за {1} ч, товар вернётся в остаток.', int(DONATION_RADIUS_KM), DONATION_OFFER_HOURS))

    df = donations_df(shop_id=user["id"])
    _donation_kpis(donation_summary(shop_id=user["id"]), t('за всё время'))

    c1, c2 = st.columns(2, gap="large")
    with c1:
        products = get_all_products_df(owner_id=user["id"])
        products = products[(products["current_stock"] >= 1) & (products["expiry_days_left"] >= 0)] if not products.empty else products
        with st.form("donate_form", clear_on_submit=True):
            st.markdown(t('**Предложить фондам**'))
            if products.empty:
                st.caption(t('Нет товаров в остатке.'))
            options = products.to_dict("records")
            idx = st.selectbox(t('Товар'), range(len(options)), format_func=lambda i: t('{0} · остаток {1} · срок {2} дн.', options[i]["name"], fmt_num(options[i]["current_stock"]), options[i]["expiry_days_left"])) if options else None
            qty = st.number_input(t('Количество'), min_value=1, value=1, step=1)
            if st.form_submit_button(t('Предложить'), type="primary", width="stretch", disabled=not options):
                try:
                    off = offer_donation(user["id"], int(options[idx]["id"]), qty)
                    st.toast(t('«{0}» предложен фондам', off["product_name"]))
                    st.rerun()
                except ValueError as exc:
                    st.error(t_msg(str(exc)))
    with c2:
        with st.form("donation_code_form", clear_on_submit=True):
            st.markdown(t('**Передача по коду**'))
            code = st.text_input(t('Код организации'), placeholder=t('#FS-4829 или 4829'), max_chars=12)
            if st.form_submit_button(t('Подтвердить передачу'), type="primary", width="stretch"):
                try:
                    st.session_state.donation_handed = complete_donation_by_code(user["id"], code)
                    st.rerun()
                except ValueError as exc:
                    st.error(t_msg(str(exc)))

    section(t('Текущие предложения'))
    live = df[df["status"].isin(["offered", "accepted"])] if not df.empty else df
    if live.empty:
        empty_state("hint", t('Открытых предложений нет'), t('Предложите остатки вручную или включите автопожертвование.'))
    for r in live.to_dict("records"):
        a, b, c = st.columns([2.6, 2, 1], vertical_alignment="center")
        a.markdown(f"**{fmt_num(r['quantity'])} × {r['product_name']}**  \n"
                   + t('{0} кг · {1} · до {2}', fmt_num(r["weight_kg"], 1), fmt_kzt(r["value_kzt"]), f"{r['expires_at']:%d.%m %H:%M}")
                   + (" · " + t('авто') if r["source"] == "auto" else ""))
        with b:
            render_html(_donation_status(r["status"]))
            if r["status"] == "accepted":
                st.caption(t('{0} · {1} · назовут код при получении', r["charity_name"], r["charity_phone"] or "—"))
        if r["status"] == "offered" and c.button(t('Отменить'), key=f"don_cancel_{r['id']}", width="stretch"):
            try:
                cancel_donation(r["id"], user["id"])
                st.rerun()
            except ValueError as exc:
                st.error(t_msg(str(exc)))
    section(t('История и акты'))
    _donation_history(df, f"shop{user['id']}", "charity_name")


def charity_offers(user: dict) -> None:
    hero(t('Пожертвования рядом'), t('Заведения Алматы отдают непроданную еду бесплатно. Кто первым нажмёт «Заберём», тот и получает код.'),
         chips=[t(user.get("charity_kind") or "Организация"), t('радиус {0} км', int(DONATION_RADIUS_KM))])
    if not user.get("is_verified"):
        st.info(t('Принимать пожертвования можно после проверки организации администратором.'))
        return
    if err := st.session_state.pop("donation_error", None):
        st.warning(err)
    if res := st.session_state.pop("donation_accepted", None):
        st.success(t('Забронировано: {0} × {1} в {2}. Код {3} — назовите его при получении.', fmt_num(res["quantity"]), res["product_name"], res["shop_name"], res["display_code"]))
    offers = available_for_charity(user["id"])
    if not offers:
        empty_state("hint", t('Сейчас предложений нет'), t('Загляните вечером — после 18:00 появляются боксы и скидки.'))
        return
    cols = st.columns(3)
    now = datetime.now()
    for i, r in enumerate(offers):
        with cols[i % 3], st.container(border=True, key=f"don_offer_{r['id']}"):
            left = max(0, int((r["expires_at"] - now).total_seconds() // 60))
            dist = t('{0} км', fmt_num(r["distance_km"], 1)) if r["distance_km"] is not None else ""
            render_html(
                f"<div class='fs-kpi-label'>{esc(r['shop_name'])}{(' · ' + esc(dist)) if dist else ''}</div>"
                f"<div class='fs-kpi-value' style='font-size:1.05rem;white-space:normal;overflow-wrap:anywhere;line-height:1.25'>{esc(fmt_num(r['quantity']))} × {esc(r['product_name'])}</div>"
                f"<div style='color:var(--muted);font-size:.85rem;margin:4px 0'>{esc(tl(r['category']))} · {esc(t('{0} кг', fmt_num(r['weight_kg'], 1)))} · {esc(fmt_kzt(r['value_kzt']))}</div>"
                f"<div style='font-size:.85rem'>{esc(r['shop_address'] or '')}</div>"
                f"<div style='color:var(--muted);font-size:.8rem;margin-top:4px'>{esc(t('Предложение ещё {0} мин', left))}"
                f"{(' · ' + esc(_donation_tags(r))) if _donation_tags(r) else ''}</div>"
            )
            if st.button(t('Заберём'), key=f"don_accept_{r['id']}", type="primary", width="stretch"):
                try:
                    st.session_state.donation_accepted = accept_donation(r["id"], user["id"])
                except ValueError as exc:
                    st.session_state.donation_error = t_msg(str(exc))
                st.rerun()


def charity_pickups(user: dict) -> None:
    section(t('Мои получения'), t('Назовите код в заведении — оно подтвердит передачу, и появится акт'))
    df = donations_df(charity_id=user["id"])
    live = df[df["status"] == "accepted"] if not df.empty else df
    if live.empty:
        empty_state("hint", t('Нечего забирать'), t('Выберите пожертвование в разделе «Доступные пожертвования».'))
    for r in live.to_dict("records"):
        c1, c2 = st.columns([3, 1], vertical_alignment="center")
        with c1:
            render_html(ticket({**r, "status": "active", "free": True}))
        with c2:
            st.caption(t('Забрать до {0}', f"{(r['accepted_at'] + timedelta(hours=DONATION_HOLD_HOURS)):%d.%m %H:%M}"))
            if st.button(t('Не сможем забрать'), key=f"don_release_{r['id']}", width="stretch"):
                release_donation(r["id"], user["id"])
                st.rerun()
    st.divider()
    _donation_kpis(donation_summary(charity_id=user["id"]), t('получено всего'))
    section(t('История и акты'))
    _donation_history(df, f"charity{user['id']}", "shop_name")


def charity_profile(user: dict) -> None:
    section(t('Профиль организации'), t('Адрес и категории определяют, какие пожертвования вы видите'))
    with st.form("charity_profile_form"):
        org = st.text_input(t('Название'), value=user.get("organization_name") or "")
        kinds = DONATION_CHARITY_KINDS
        kind = st.selectbox(t('Тип организации'), kinds, format_func=tl,
                            index=kinds.index(user["charity_kind"]) if user.get("charity_kind") in kinds else 0)
        address = st.text_input(t('Адрес в Алматы'), value=user.get("address") or "")
        c1, c2 = st.columns(2)
        lat = c1.number_input(t('Широта'), value=float(user.get("latitude") or ALMATY_CENTER[0]), format="%.4f", min_value=43.0, max_value=43.5)
        lon = c2.number_input(t('Долгота'), value=float(user.get("longitude") or ALMATY_CENTER[1]), format="%.4f", min_value=76.6, max_value=77.2)
        c3, c4 = st.columns(2)
        hours = c3.text_input(t('Часы приёма'), value=user.get("working_hours") or "09:00–21:00")
        phone = c4.text_input(t('Телефон'), value=user.get("phone") or "")
        accepts = st.multiselect(t('Принимаем категории'), DONATION_CATEGORIES, default=[c for c in user.get("accepts", []) if c in DONATION_CATEGORIES],
                                 format_func=tl, placeholder=t('Все категории'))
        if st.form_submit_button(t('Сохранить профиль'), type="primary", width="stretch"):
            update_shop_profile(user["id"], organization_name=org.strip() or user["organization_name"], charity_kind=kind,
                                address=address.strip(), latitude=lat, longitude=lon, working_hours=hours.strip(),
                                phone=phone.strip(), accepts=accepts)
            st.toast(t('Профиль сохранён'))
            st.rerun()


def render_charity(user: dict, page: str) -> None:
    {"Доступные пожертвования": charity_offers, "Мои получения": charity_pickups}.get(page, charity_profile)(user)


def admin_donations() -> None:
    section(t('Пожертвования фондам'), t('Все передачи по городу — для отчётности платформы'))
    df = donations_df()
    _donation_kpis(donation_summary(), t('по всем заведениям'))
    if df.empty:
        return
    by_shop = df[df["status"] == "handed"].groupby("shop_name").agg(acts=("id", "count"), kg=("weight_kg", "sum"),
                                                                     value=("value_kzt", "sum")).reset_index()
    st.dataframe(by_shop.sort_values("kg", ascending=False), hide_index=True, width="stretch",
                 column_config={"shop_name": t('Заведение'), "acts": t('Актов'),
                                "kg": st.column_config.NumberColumn(t('Передано, кг'), format="%.1f"),
                                "value": st.column_config.NumberColumn(t('Стоимость, ₸'), format="localized")})
    st.download_button(t('Отчёт по пожертвованиям (CSV)'), donation_report_csv(df, t), "FoodSave_donations_all.csv",
                       "text/csv", key="adm_don_csv")


def render_shop(user: dict, page: str) -> None:
    with loading("kpis", 4, t('Пересчитываем прогноз спроса…')):
        forecast_df, curves = build_inventory_forecast_df(owner_id=user["id"])
    shop_alerts(user, forecast_df)
    if page == SHOP_PAGES[0]:
        shop_dashboard(user, forecast_df)
    elif page == SHOP_PAGES[1]:
        shop_inventory(user, forecast_df, curves)
    elif page == SHOP_PAGES[2]:
        shop_storefront(user)
    elif page == SHOP_PAGES[3]:
        shop_bookings(user)
    elif page == SHOP_PAGES[4]:
        shop_assistant(user)
    elif page == SHOP_PAGES[5]:
        shop_data_input(user)
    elif page == "ESG и наклейка":
        shop_esg_page(user)
    elif page == "Пожертвования":
        shop_donations(user)
    else:
        shop_profile(user)


# ======================================================================================
# BUYER
# ======================================================================================
def buyer_location() -> dict:
    loc = st.session_state.setdefault(
        "buyer_loc",
        {"preset": list(ALMATY_DISTRICTS)[1], "lat": ALMATY_DISTRICTS[list(ALMATY_DISTRICTS)[1]][0],
         "lon": ALMATY_DISTRICTS[list(ALMATY_DISTRICTS)[1]][1], "radius": 5},
    )
    return loc


FILTER_DEFAULTS = {
    "f_search": "",
    "f_cats": [],
    "f_shop": "Все заведения",
    "f_min_disc": 0,
    "f_max_exp": 7,
    "f_only_boxes": False,
    "f_sort": "Скидка ↓",
    "f_halal": False,
    "f_free": [],
    "f_near": False,
    "f_quick": [],
}
# Quick chips above the grid; they drive the older filter flags, which the filtering below reads.
QUICK_FILTERS = ["Сюрприз-боксы", "Халал", "Скидка от 50%", "До 3 км"]
NEAR_KM = 3.0


EXPIRY_LABELS = {7: "Любой", 3: "До 3 дней", 1: "До завтра", 0: "Сегодня"}


def _expiry_label(days: int) -> str:
    return t(EXPIRY_LABELS.get(days, str(days)))


def _sync_quick() -> None:
    q = set(st.session_state.get("f_quick") or [])
    st.session_state.f_only_boxes = "Сюрприз-боксы" in q
    st.session_state.f_halal = "Халал" in q
    st.session_state.f_min_disc = 50 if "Скидка от 50%" in q else 0
    st.session_state.f_near = "До 3 км" in q


def allergen_label(code: str) -> str:
    """Translated allergen name for widgets (format_func)."""
    return t(ALLERGENS.get(code, code))


def allergens_text(codes) -> str:
    """«глютен, молоко» or «—» for tables."""
    names = [allergen_label(c).lower() for c in parse_allergens(codes)]
    return ", ".join(names) if names else "—"


def reset_filters() -> None:
    for k, v in FILTER_DEFAULTS.items():
        st.session_state[k] = list(v) if isinstance(v, list) else v


def show_shop_offers(shop_name: str) -> None:
    reset_filters()
    st.session_state.f_shop = shop_name
    st.session_state.nav_buyer = BUYER_PAGES[0]


def add_to_cart(product_id: int) -> None:
    cart = st.session_state.setdefault("cart", {})
    cart[product_id] = cart.get(product_id, 0) + 1
    st.toast(t('Добавлено в корзину'))


@st.dialog(t('Бронирование'), width="small")
def booking_dialog(product_id: int, buyer_id: int) -> None:
    market = get_marketplace_df(buyer_id=buyer_id)
    rows = market[market["id"] == product_id] if not market.empty else market
    if rows.empty:
        st.error(t('Этот товар уже разобрали.'))
        return
    p = rows.iloc[0].to_dict()
    render_html(mini_card(p))
    rel = buyer_reliability(buyer_id)
    if rel["level"] != "reliable":
        st.warning(t('Надёжность {0}/100 · {1}. Лимит: {2} активн. брони, сюрприз-боксов — {3}.', rel["score"], t(rel["title"]),
                     rel["max_active"], rel["max_boxes"]))
    qty = st.number_input(t('Количество'), min_value=1, max_value=int(p["current_stock"]), value=1)
    total, old_total = p["unit_price"] * qty, p["original_price"] * qty
    render_html(
        "<div class='fs-card' style='padding:10px 14px'>"
        f"<div class='fs-list-row'><span>{esc(t('К оплате при получении'))}</span><b class='num'>{fmt_kzt(total)}</b></div>"
        f"<div class='fs-list-row'><span>{esc(t('Экономия'))}</span><span class='num'>{fmt_kzt(old_total - total)}</span></div>"
        f"<div class='fs-list-row'><span>{esc(t('Выдача'))}</span><span>{esc(p['shop_hours'])}</span></div></div>"
    )
    st.caption(t('{0}, Алматы', p['shop_address']))
    if int(p.get("shop_reviews") or 0):
        with st.expander(t('Отзывы о заведении · {0}', f"{float(p['shop_rating']):.1f}")):
            _reviews_block(int(p["shop_id"]), limit=3)
    with st.container(key="fs-dialog-actions"):  # pinned to the bottom of the dialog on phones
        if st.button(t('Подтвердить бронь · {0}', fmt_kzt(total)), type="primary", width="stretch", key="confirm_booking"):
            try:
                booking = create_booking(buyer_id, product_id, int(qty))
                st.session_state.last_bookings = [booking]
                st.session_state.get("cart", {}).pop(product_id, None)
                st.rerun()
            except ValueError as exc:
                st.error(t_msg(str(exc)))
        if st.button(t('Добавить в корзину'), width="stretch", key="add_to_cart_dialog"):
            cart = st.session_state.setdefault("cart", {})
            cart[product_id] = cart.get(product_id, 0) + int(qty)
            st.rerun()



@st.dialog(t('Отзыв о заказе'), width="small")
def review_dialog(booking: dict, buyer_id: int, existing: dict | None = None) -> None:
    """Rate a picked-up order: venue 1–5, box honesty 1–5 (boxes), comment, optional photo of the box."""
    bid = int(booking["id"])
    st.markdown(f"**{esc(booking['shop_name'])}**  \n{esc(booking['product_name'])}")
    existing = existing or {}
    st.caption(t('Как вам заказ и заведение?'))
    rating = st.feedback("stars", key=f"rv_rating_{bid}",
                         default=(existing["rating"] - 1) if existing.get("rating") else None)
    honesty = None
    if booking.get("is_surprise_box"):
        st.caption(t('Честность бокса: содержимое совпало с описанием и стоило своих денег?'))
        honesty = st.feedback("stars", key=f"rv_honesty_{bid}",
                              default=(existing["honesty"] - 1) if existing.get("honesty") else None)
    text = st.text_area(t('Комментарий'), value=existing.get("text", ""), max_chars=600, key=f"rv_text_{bid}",
                        placeholder=t('Что понравилось, что можно улучшить'))
    photo = st.file_uploader(t('Фото бокса (необязательно)'), type=["jpg", "jpeg", "png", "webp"], key=f"rv_photo_{bid}")
    if existing.get("has_photo"):
        st.caption(t('Фото уже приложено — новое заменит его.'))
    if st.button(t('Отправить отзыв'), type="primary", width="stretch", key=f"rv_send_{bid}"):
        if rating is None:
            st.error(t('Поставьте оценку от 1 до 5 звёзд.'))
            return
        try:
            thumb = prepare_image(photo.getvalue())[1] if photo is not None else None
            submit_review(buyer_id, bid, rating + 1, text, honesty=(honesty + 1) if honesty is not None else None,
                          photo=thumb)
        except ValueError as exc:
            st.error(t_msg(str(exc)))
            return
        st.session_state.review_saved = True
        st.rerun()


def _rating_summary(shop_id: int) -> dict:
    return get_shop_ratings().get(int(shop_id), {"rating": 0.0, "count": 0, "honesty": None, "honesty_count": 0})


def _reviews_block(shop_id: int, limit: int = 20, include_hidden: bool = False) -> None:
    """Rating summary and the list of a venue's reviews."""
    s = _rating_summary(shop_id)
    if not s["count"] and not include_hidden:
        st.caption(t('Отзывов пока нет — станьте первым после получения заказа.'))
        return
    head = (f'<div class="fs-rating" style="font-size:1rem">{stars_svg(s["rating"], 16)}'
            f'<b>{s["rating"]:.1f}</b><small>{esc(t("отзывов: {0}", s["count"]))}</small></div>')
    if s["honesty"]:
        hon_badge = badge(t("Честность боксов {0}/5", "%.1f" % s["honesty"]), "success")
        head += (f'<div style="margin-top:4px">{hon_badge} '
                 f'<small style="color:var(--muted)">{esc(t("оценок: {0}", s["honesty_count"]))}</small></div>')
    render_html(head)
    items = get_shop_reviews(shop_id, include_hidden=include_hidden, limit=limit)
    render_html("".join(review_html(r) for r in items))


@st.dialog(t('Отзывы о заведении'), width="medium")
def shop_reviews_dialog(shop_id: int, shop_name: str) -> None:
    st.markdown(f"**{esc(shop_name)}**")
    _reviews_block(shop_id)


def _render_new_tickets(buyer_id: int) -> None:
    bookings = st.session_state.get("last_bookings")
    if not bookings:
        return
    new_ids = {int(b["id"]) for b in bookings if b.get("id") is not None}
    mine = get_bookings_df(buyer_id=buyer_id)
    delta_kg = total_kg = 0.0
    if not mine.empty:
        live = mine[mine["status"].isin([BOOKING_ACTIVE, BOOKING_COMPLETED])]
        total_kg = float(live["weight_kg"].sum())
        delta_kg = float(live[live["id"].isin(new_ids)]["weight_kg"].sum())
    # The counter jumps only on the first render after this booking.
    bump_key = f"bumped_{sorted(new_ids)}"
    first_time = not st.session_state.get(bump_key)
    st.session_state[bump_key] = True

    mascot(t('Ура, бронь оформлена! Покажите код на кассе в часы выдачи. Вы только что спасли <b>{0} кг</b> еды.', fmt_num(delta_kg, 1)), "happy")
    render_html(eco_counter(t('Спасаете вместе с FoodSave'), total_kg, delta_kg if first_time else 0.0,
                            t('выкупленные и активные брони')))
    render_html("<div style='height:12px'></div>")
    cols = st.columns(2, gap="medium")
    for i, b in enumerate(bookings):
        with cols[i % 2]:
            render_html(ticket({**b, "status": BOOKING_ACTIVE}))
    if st.button(t('Скрыть талон'), key="close_tickets"):
        st.session_state.pop("last_bookings", None)
        st.rerun()


def buyer_alerts(user: dict) -> None:
    bookings = get_bookings_df(buyer_id=user["id"])
    statuses = dict(zip(bookings["id"], bookings["status"])) if not bookings.empty else {}
    seen = st.session_state.get("seen_buyer_status")
    if seen is None:
        active = bookings[bookings["status"] == BOOKING_ACTIVE] if not bookings.empty else bookings
        if not active.empty:
            r = active.iloc[0]
            st.toast(t('У вас {0} активн. бронь: {1} — забрать до {2}', len(active), r['display_code'], pickup_until(r['shop_hours'])))
    else:
        for bid, status in statuses.items():
            old = seen.get(bid)
            if old == BOOKING_ACTIVE and status == BOOKING_COMPLETED:
                st.toast(t('Заказ выдан, эко-баллы начислены'))
            elif old == BOOKING_ACTIVE and status == BOOKING_CANCELLED:
                st.toast(t('Одна из броней отменена заведением'))
            elif old == BOOKING_ACTIVE and status == BOOKING_NO_SHOW:
                st.toast(t('Бронь не забрали до конца выдачи — она закрыта, надёжность снижена'))
    st.session_state.seen_buyer_status = statuses
    offered = {e["id"] for e in get_buyer_waitlist(user["id"]) if e["status"] == "offered"}
    for _ in offered - st.session_state.get("seen_wl_offers", set()):
        st.toast(t('Появился бокс из листа ожидания — он закреплён за вами на {0} минут', WAITLIST_HOLD_MINUTES))
    st.session_state.seen_wl_offers = offered


def buyer_marketplace(user: dict) -> None:
    rescued = get_buyer_eco_stats(user["id"])["rescued_kg"]
    hero(
        t('Что спасём сегодня?'),
        t('Остатки дня из заведений Алматы со скидкой до 70% — забирайте вечером по коду.'),
        "",
        chips=[t('Вы спасли {0} кг', fmt_num(rescued, 1)), t('Magic Box от 1 800 ₸'), t('Выдача 18:00–22:00')],
        eyebrow=t('Сәлем, {0}!', user["display_name"]),
        compact=True,
    )
    _render_new_tickets(user["id"])
    for k, v in FILTER_DEFAULTS.items():
        st.session_state.setdefault(k, v)
    # Streamlit drops a widget's state when its page is not shown; rebuild the chips from the filter flags
    # so a selected chip and the active filter never disagree after visiting another section.
    st.session_state.f_quick = [q for q, on in zip(QUICK_FILTERS, (
        st.session_state.f_only_boxes, st.session_state.f_halal, st.session_state.f_min_disc >= 50,
        st.session_state.get("f_near", False))) if on]

    _waitlist_offers(user)
    market = get_marketplace_df(buyer_id=user["id"])
    _last_call_banner(market)
    loc = buyer_location()
    if not market.empty:
        market["distance_km"] = market.apply(
            lambda r: calculate_distance_km(loc["lat"], loc["lon"], r["shop_lat"], r["shop_lon"])
            if pd.notna(r["shop_lat"]) else 99.0,
            axis=1,
        )

    cart = st.session_state.setdefault("cart", {})
    if cart and not market.empty:
        in_cart = market[market["id"].isin(cart.keys())]
        with st.expander(t('Корзина · {0} шт. · {1}', sum(cart.values()), fmt_kzt(sum((r['unit_price'] * cart[r['id']] for (_, r) in in_cart.iterrows())))), expanded=True):
            for _, r in in_cart.iterrows():
                c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment="center")
                c1.markdown(f"**{r['name']}** · {r['shop_name']}")
                c2.markdown(f"{cart[r['id']]} × {fmt_kzt(r['unit_price'])}")
                if c3.button(t('Убрать'), key=f"rm_{r['id']}", width="stretch"):
                    cart.pop(r["id"], None)
                    st.rerun()
            b1, b2 = st.columns(2)
            if b1.button(t('Забронировать всё'), type="primary", width="stretch"):
                created, errors = [], []
                for pid, qty in list(cart.items()):
                    try:
                        created.append(create_booking(user["id"], int(pid), int(qty)))
                        cart.pop(pid, None)
                    except ValueError as exc:
                        errors.append(t_msg(str(exc)))
                st.session_state.last_bookings = created
                for e in errors:
                    st.toast(e)
                st.rerun()
            if b2.button(t('Очистить корзину'), width="stretch"):
                st.session_state.cart = {}
                st.rerun()

    # Filters
    shop_names = ["Все заведения"] + sorted(market["shop_name"].unique().tolist()) if not market.empty else ["Все заведения"]
    cats = sorted(market["category"].unique().tolist()) if not market.empty else []
    if st.session_state.f_shop not in shop_names:
        st.session_state.f_shop = "Все заведения"
    st.session_state.f_cats = [c for c in st.session_state.f_cats if c in cats]
    # Toolbar: search, sort and a «Фильтры» panel; quick chips below. Everything else lives in the panel.
    extra = sum([bool(st.session_state.f_cats), st.session_state.f_shop != "Все заведения",
                 (st.session_state.f_max_exp if st.session_state.f_max_exp is not None else 7) < 7,
                 bool(st.session_state.f_free)])
    with st.container(key="fs-toolbar"):
        st.text_input(t('Поиск'), key="f_search", placeholder=t('Найти: круассан, плов, молоко…'),
                      label_visibility="collapsed", icon=":material/search:")
        c1, c2 = st.columns([1.4, 1], vertical_alignment="center")
        c1.selectbox(t('Сортировка'), ["Скидка ↓", "Цена ↑", "Срок годности ↑", "Ближе ко мне"], key="f_sort",
                     format_func=tl, label_visibility="collapsed")
        with c2.popover(t('Фильтры · {0}', extra) if extra else t('Фильтры'), icon=":material/tune:", width="stretch",
                        key="f_panel"):
            st.multiselect(t('Категория'), cats, key="f_cats", placeholder=t('Все категории'), format_func=tl)
            st.selectbox(t('Заведение'), shop_names, key="f_shop", format_func=tl)
            st.segmented_control(t('Срок годности'), [7, 3, 1, 0], key="f_max_exp", format_func=_expiry_label)
            st.pills(t('Без аллергенов'), ALLERGEN_CODES, selection_mode="multi", key="f_free",
                     format_func=allergen_label)
            st.button(t('Сбросить фильтры'), on_click=reset_filters, width="stretch", key="f_reset")
        st.pills(t('Быстрые фильтры'), QUICK_FILTERS, selection_mode="multi", key="f_quick", on_change=_sync_quick,
                 format_func=tl, label_visibility="collapsed")

    df = market.copy()
    if not df.empty:
        if q := st.session_state.f_search.strip().casefold():
            df = df[df["name"].str.casefold().str.contains(q, regex=False)
                    | df["description"].str.casefold().str.contains(q, regex=False)
                    | df["shop_name"].str.casefold().str.contains(q, regex=False)]
        if st.session_state.f_cats:
            df = df[df["category"].isin(st.session_state.f_cats)]
        if st.session_state.f_shop != "Все заведения":
            df = df[df["shop_name"] == st.session_state.f_shop]
        max_exp = st.session_state.f_max_exp if st.session_state.f_max_exp is not None else 7  # chip deselected = any
        df = df[(df["discount_percent"] >= st.session_state.f_min_disc) & (df["expiry_days_left"] <= max_exp)]
        if st.session_state.f_only_boxes:
            df = df[df["is_surprise_box"]]
        if st.session_state.f_halal:
            df = df[df["is_halal"]]
        if st.session_state.get("f_near"):
            df = df[df["distance_km"] <= NEAR_KM]
        if free := set(st.session_state.f_free or []):
            # A box's contents change daily, so it cannot be promised free of an allergen.
            df = df[~df["is_surprise_box"] & df["allergens"].apply(lambda a: not (set(a) & free))]
        sort_map = {
            "Скидка ↓": ("discount_percent", False),
            "Цена ↑": ("unit_price", True),
            "Срок годности ↑": ("expiry_days_left", True),
            "Ближе ко мне": ("distance_km", True),
        }
        col, asc = sort_map[st.session_state.f_sort]
        df = df.sort_values([col, "discount_percent"], ascending=[asc, False])

    st.caption(t('**{0}** предложений · расстояние от: {1}', len(df), t(loc['preset'])))
    if st.session_state.f_free:
        st.caption(t('Сюрприз-боксы скрыты: их состав меняется каждый день. Аллергены указывает заведение — при сильной аллергии уточните на кассе.'))
    if df.empty:
        empty_state("sad", t('Ничего не нашлось'), t('Попробуйте ослабить фильтры. А самые вкусные боксы появляются после 18:00.'))
        st.button(t('Сбросить фильтры'), on_click=reset_filters, type="primary", key="reset_empty")
        _sold_out_boxes(user)
        return

    rows = list(df.iterrows())
    for start in range(0, len(rows), 3):
        cols = st.columns(3, gap="medium")
        for col, (_, r) in zip(cols, rows[start:start + 3]):
            with col, st.container(border=True, key=f"pcard_{r['id']}"):
                render_html(product_card(r.to_dict(), distance_km=r["distance_km"]))
                if st.button(t('Забронировать'), key=f"book_{r['id']}", type="primary", width="stretch"):
                    booking_dialog(int(r["id"]), user["id"])
    if not st.session_state.f_free:  # box contents vary, so they are hidden under allergen filters
        _sold_out_boxes(user)



def _open_last_call() -> None:
    st.session_state.nav_buyer = "Последний звонок"


def _last_call_banner(market) -> None:
    """Storefront strip shown while some venues' evening pickup is open (real Almaty time)."""
    if market.empty:
        return
    live = build_feed(market, almaty_now())
    live = live[live["lc_state"] == "open"] if not live.empty else live
    if live.empty:
        return
    soonest = int(live["lc_to_close"].min())
    with st.container(key="lc_banner"):
        c1, c2 = st.columns([4, 1.3], vertical_alignment="center")
        c1.markdown(
            f'<div class="fs-lc-banner"><div><div class="t">{esc(t("Последний звонок"))}</div>'
            f'<div class="s">{esc(t("Выдача идёт в {0} заведениях · {1} предложений · ближайшее закрытие через {2}", live["shop_id"].nunique(), len(live), fmt_duration(soonest)))}</div></div></div>',
            unsafe_allow_html=True)
        c2.button(t('Смотреть'), on_click=_open_last_call, type="primary", width="stretch", key="lc_banner_go")


def buyer_last_call(user: dict) -> None:
    hero(t('Последний звонок'), t('Вечерняя выдача уже идёт или вот-вот начнётся. Таймер — до закрытия выдачи.'),
         compact=True, eyebrow=t('Успейте забрать'))
    market = get_marketplace_df(buyer_id=user["id"])
    real_now = almaty_now()
    real_feed = build_feed(market, real_now)
    st.session_state.setdefault("lc_demo", real_feed is None or real_feed.empty)
    c1, c2 = st.columns([1.4, 3], vertical_alignment="center")
    demo = c1.toggle(t('Демо: вечер, {0}', DEMO_TIME.strftime('%H:%M')), key="lc_demo",
                     help=t('Показывает ленту так, как она выглядит вечером, — удобно для демонстрации днём'))
    now = demo_now(real_now) if demo else real_now
    feed = build_feed(market, now) if demo else real_feed
    c2.caption(t('Время Алматы: {0}', real_now.strftime('%H:%M'))
               + (" · " + t('лента показана на {0}', now.strftime('%H:%M')) if demo else ""))

    if feed is None or feed.empty:
        empty_state("hint", t('Вечерняя выдача ещё не началась'),
                    t('Обычно заведения отдают остатки дня с 18:00 до 22:00. Включите демо-режим, чтобы посмотреть ленту вечером.'))
        return

    loc = buyer_location()
    feed = feed.assign(distance_km=feed.apply(
        lambda r: calculate_distance_km(loc["lat"], loc["lon"], r["shop_lat"], r["shop_lon"])
        if pd.notna(r["shop_lat"]) else 99.0, axis=1))
    open_now = feed[feed["lc_state"] == "open"]
    soon = feed[feed["lc_state"] == "soon"]
    render_html(stat_strip([
        (str(open_now["shop_id"].nunique()), t('заведений выдают сейчас'), "leaf"),
        (str(int(open_now["lc_hot"].sum())), t('меньше {0} мин до закрытия', HOT_MINUTES), "apple"),
        (str(soon["shop_id"].nunique()), t('скоро откроются'), "sky"),
    ]))

    for title, part in ((t('Выдача идёт сейчас'), open_now), (t('Скоро откроется'), soon)):
        if part.empty:
            continue
        st.markdown(f"#### {esc(title)}")
        rows = list(part.iterrows())
        for start in range(0, len(rows), 3):
            cols = st.columns(3, gap="medium")
            for col, (_, r) in zip(cols, rows[start:start + 3]):
                with col, st.container(border=True, key=f"lc_card_{r['id']}"):
                    row = r.to_dict()
                    render_html(countdown(row, HOT_MINUTES) + product_card(row, distance_km=r["distance_km"]))
                    if st.button(t('Забронировать'), key=f"lc_book_{r['id']}", type="primary", width="stretch"):
                        booking_dialog(int(r["id"]), user["id"])



def _waitlist_offers(user: dict) -> None:
    """A box held for this buyer from the waitlist: countdown and a booking button."""
    for e in get_buyer_waitlist(user["id"]):
        if e["status"] != "offered" or not e["product_id"]:
            continue
        with st.container(border=True, key=f"wl_offer_{e['id']}"):
            c1, c2 = st.columns([3, 1.2], vertical_alignment="center")
            c1.markdown(t('**Ваш бокс из листа ожидания** · {0}, {1}', e['shop_name'], e['product_name']))
            c1.markdown(deadline_strip(t('Бокс закреплён за вами'), t('забронируйте, осталось'), e["seconds_left"],
                                       t('Время вышло'), tone="hot"), unsafe_allow_html=True)
            if c2.button(t('Забронировать'), key=f"wl_book_{e['id']}", type="primary", width="stretch"):
                booking_dialog(int(e["product_id"]), user["id"])
            if c2.button(t('Отказаться'), key=f"wl_skip_{e['id']}", width="stretch"):
                leave_waitlist(user["id"], int(e["shop_id"]))
                st.rerun()


def _join_waitlist(buyer_id: int, shop_id: int) -> None:
    try:
        join_waitlist(buyer_id, shop_id)
        st.toast(t('Вы в листе ожидания. Как только появится бокс, он будет закреплён за вами на {0} минут.', WAITLIST_HOLD_MINUTES))
    except ValueError as exc:
        st.toast(t_msg(str(exc)))


def _leave_waitlist(buyer_id: int, shop_id: int) -> None:
    leave_waitlist(buyer_id, shop_id)
    st.toast(t('Вы вышли из листа ожидания'))


def _sold_out_boxes(user: dict) -> None:
    """Venues whose surprise boxes are sold out: join the queue for the next one."""
    shops = get_sold_out_box_shops()
    if not shops:
        return
    mine = {e["shop_id"]: e for e in get_buyer_waitlist(user["id"])}
    st.markdown(f"#### {esc(t('Боксы закончились'))}")
    st.caption(t('Встаньте в лист ожидания: следующий бокс заведения закрепим за вами на {0} минут — по очереди, кто раньше встал.', WAITLIST_HOLD_MINUTES))
    for start in range(0, len(shops), 3):
        cols = st.columns(3, gap="medium")
        for col, s in zip(cols, shops[start:start + 3]):
            e = mine.get(s["shop_id"])
            with col, st.container(border=True, key=f"wl_shop_{s['shop_id']}"):
                if e and e["status"] == "waiting":
                    pos = t('Вы в очереди · №{0}', e['position'])
                elif e:
                    pos = t('Бокс закреплён за вами')
                else:
                    pos = t('В очереди: {0}', s['waiting'])
                render_html(f'<div class="fs-wl"><div class="fs-wl-name">{esc(s["shop_name"])}</div>'
                            f'<div class="fs-wl-meta">{esc(s["shop_address"])} · {esc(t("Выдача {0}", s["shop_hours"] or "—"))}</div>'
                            f'<span class="fs-wl-pos">{esc(pos)}</span></div>')
                if e:
                    st.button(t('Выйти из очереди'), key=f"wl_leave_{s['shop_id']}", width="stretch",
                              on_click=_leave_waitlist, args=(user["id"], s["shop_id"]))
                else:
                    st.button(t('Встать в очередь'), key=f"wl_join_{s['shop_id']}", type="primary", width="stretch",
                              on_click=_join_waitlist, args=(user["id"], s["shop_id"]))


def _my_waitlist(user: dict) -> None:
    """«Мои бронирования»: the buyer's queues."""
    entries = get_buyer_waitlist(user["id"])
    if not entries:
        return
    st.markdown(f"#### {esc(t('Лист ожидания'))}")
    cols = st.columns(2, gap="medium")
    for i, e in enumerate(entries):
        with cols[i % 2], st.container(border=True, key=f"wl_my_{e['id']}"):
            if e["status"] == "offered":
                render_html(f'<div class="fs-wl-name">{esc(e["shop_name"])}</div>'
                            + deadline_strip(t('Бокс закреплён за вами'), e["product_name"], e["seconds_left"],
                                             t('Время вышло'), tone="hot"))
                if st.button(t('Забронировать'), key=f"wl_mybook_{e['id']}", type="primary", width="stretch"):
                    booking_dialog(int(e["product_id"]), user["id"])
            else:
                render_html(f'<div class="fs-wl"><div class="fs-wl-name">{esc(e["shop_name"])}</div>'
                            f'<div class="fs-wl-meta">{esc(t("В очереди с {0}", _ts(e["joined_at"])))}</div>'
                            f'<span class="fs-wl-pos">{esc(t("Вы в очереди · №{0}", e["position"]))}</span></div>')
            st.button(t('Выйти из очереди'), key=f"wl_myleave_{e['id']}", width="stretch",
                      on_click=_leave_waitlist, args=(user["id"], e["shop_id"]))
    st.divider()


def buyer_map(user: dict) -> None:
    hero(t('Рядом с вами'), t('Выберите район — покажем заведения со скидками, расстояние и маршрут.'),
         compact=True, eyebrow=t('Карта Алматы'))
    loc = buyer_location()
    options = list(ALMATY_DISTRICTS) + [CUSTOM_COORDS]
    c1, c2 = st.columns([2, 1.2], vertical_alignment="bottom")
    preset = c1.selectbox(t('Где вы?'), options, index=options.index(loc["preset"]) if loc["preset"] in options else 0,
                          format_func=tl)
    radius = c2.slider(t('Радиус поиска, км'), 1, 15, int(loc["radius"]))
    if preset == CUSTOM_COORDS:
        c3, c4 = st.columns(2)
        lat = c3.number_input(t('Широта'), value=float(loc["lat"]), format="%.4f", min_value=43.0, max_value=43.5)
        lon = c4.number_input(t('Долгота'), value=float(loc["lon"]), format="%.4f", min_value=76.6, max_value=77.2)
    else:
        lat, lon = ALMATY_DISTRICTS[preset]
    loc.update({"preset": preset, "lat": lat, "lon": lon, "radius": radius})

    shops_all = get_nearby_shops(lat, lon, radius, include_far=True)
    nearby = [s for s in shops_all if s["in_radius"]]
    m_col, l_col = st.columns([1.55, 1], gap="large")
    with m_col:
        st.plotly_chart(almaty_map(shops_all, lat, lon, radius), width="stretch", config=PLOTLY_CONFIG,
                        key="buyer_map")
    with l_col:
        st.markdown(t('**{0} заведений** в радиусе {1} км', len(nearby), radius))
        if not nearby:
            empty_state("sad", t('Рядом пока никого'), t('Увеличьте радиус или выберите другой район — партнёры есть по всему городу.'))
            if shops_all:
                st.caption(t('Ближайшее: {0} — {1:.1f} км', shops_all[0]['display_name'], shops_all[0]['distance_km']))
        for s in nearby:  # one card per venue: main action + a compact row of secondary actions
            with st.container(key=f"shopcard_{s['id']}"):
                render_html(shop_card(s))
                st.button(t('Предложения ({0})', s['deals_count']), key=f"offers_{s['id']}", icon=":material/storefront:",
                          on_click=show_shop_offers, args=(s["display_name"],), width="stretch", type="primary")
                with st.container(key=f"shopacts_{s['id']}"):
                    b1, b2, b3 = st.columns(3, gap="small")
                    b1.link_button(t('Маршрут'), s["route_url"], icon=":material/directions:", width="stretch")
                    b2.link_button(t('2ГИС'), s["two_gis_url"], icon=":material/map:", width="stretch")
                    if s.get("reviews_count") and b3.button(t('Отзывы'), key=f"rev_{s['id']}", icon=":material/star:",
                                                            width="stretch"):
                        shop_reviews_dialog(int(s["id"]), s["display_name"])



REL_TONES = {"reliable": "success", "warned": "warning", "limited": "danger", "suspended": "danger"}
REL_COLORS = {"reliable": "var(--leaf)", "warned": "var(--amber)", "limited": "var(--apple)", "suspended": "var(--apple)"}


def reliability_card(r: dict) -> str:
    """Score bar, level and limits of a buyer."""
    if r["level"] == "suspended":
        limits = t('Бронирование снова станет доступно {0}', f"{r['suspended_until']:%d.%m.%Y}")
    elif r["max_boxes"]:
        limits = t('Можно держать до {0} броней, из них сюрприз-боксов — до {1}', r["max_active"], r["max_boxes"])
    else:
        limits = t('Можно держать {0} бронь, сюрприз-боксы недоступны', r["max_active"])
    facts = t('За {0} дней: неявок {1}, поздних отмен {2}, забрано вовремя {3}', r["window_days"], r["no_shows"],
              r["late_cancels"], r["pickups"])
    return (f"<div class='fs-card' style='padding:16px 18px'>"
            f"<div class='fs-kpi-label'>{esc(t('Надёжность'))} · {badge(t(r['title']), REL_TONES[r['level']])}</div>"
            f"<div class='fs-kpi-value'>{r['score']} <span style='font-size:.9rem;color:var(--muted)'>/ 100</span></div>"
            f"<div class='fs-level'><div style='width:{r['score']}%;background:{REL_COLORS[r['level']]}'></div></div>"
            f"<div style='font-size:.85rem;margin-top:8px'>{esc(limits)}</div>"
            f"<div style='color:var(--muted);font-size:.8rem;margin-top:4px'>{esc(facts)}</div>"
            f"<div style='color:var(--muted);font-size:.8rem;margin-top:4px'>{esc(t(r['tip']))}</div></div>")


def admin_reliability() -> None:
    section(t('Надёжность покупателей'), t('Неявки и поздние отмены за 60 дней. «Простить» обнуляет историю покупателя.'))
    rows = reliability_all_buyers()
    if not rows:
        return
    df = pd.DataFrame(rows)
    df["title"] = df["title"].map(tl)
    st.dataframe(df[["name", "score", "title", "no_shows", "late_cancels", "pickups", "active"]], hide_index=True,
                 width="stretch",
                 column_config={"name": t('Покупатель'),
                                "score": st.column_config.ProgressColumn(t('Надёжность'), min_value=0, max_value=100, format="%d"),
                                "title": t('Уровень'), "no_shows": t('Неявки'), "late_cancels": t('Поздние отмены'),
                                "pickups": t('Забрано вовремя'), "active": t('Активные брони')})
    risky = [r for r in rows if r["level"] != "reliable"]
    if risky:
        c1, c2 = st.columns([2, 1], vertical_alignment="bottom")
        pick = c1.selectbox(t('Покупатель'), range(len(risky)), key="rel_pick",
                            format_func=lambda i: f"{risky[i]['name']} · {risky[i]['score']}")
        if c2.button(t('Простить неявки'), key="rel_forgive", width="stretch"):
            reliability_forgive(risky[pick]["id"])
            st.toast(t('История надёжности обнулена: {0}', risky[pick]["name"]))
            st.rerun()


def buyer_bookings(user: dict) -> None:
    hero(t('Мои бронирования'), t('Покажите код на кассе в часы вечерней выдачи.'), compact=True, eyebrow=t('Ваши талоны'))
    st.session_state.pop("last_bookings", None)
    _my_waitlist(user)
    bookings = get_bookings_df(buyer_id=user["id"])
    if bookings.empty:
        empty_state("hint", t('Пока тут пусто'), t('Загляните после 18:00, когда появляются боксы. Круассаны и сюрприз-боксы — со скидкой до 70%.'))
        st.button(t('Перейти на витрину'), type="primary",
                  on_click=lambda: st.session_state.update(nav_buyer=BUYER_PAGES[0]))
        return

    rel = buyer_reliability(user["id"])
    if rel["level"] != "reliable":
        render_html(reliability_card(rel))
    status_filter = st.segmented_control(
        t('Статус'), ["Активные", "Выданные", "Отменённые", "Неявки", "Все"], default="Активные", key="bk_status",
        format_func=tl,
    ) or "Активные"
    mapping = {"Активные": [BOOKING_ACTIVE], "Выданные": [BOOKING_COMPLETED], "Отменённые": [BOOKING_CANCELLED],
               "Неявки": [BOOKING_NO_SHOW],
               "Все": [BOOKING_ACTIVE, BOOKING_COMPLETED, BOOKING_CANCELLED, BOOKING_NO_SHOW]}
    view = bookings[bookings["status"].isin(mapping[status_filter])]
    reviews = get_buyer_reviews(user["id"])
    if st.session_state.pop("review_saved", False):
        st.toast(t('Спасибо за отзыв! Он поможет другим покупателям.'))
    if view.empty:
        empty_state("hint", t('Здесь пока пусто'), t('В этом разделе ещё нет бронирований.'))
        return
    cols = st.columns(2, gap="medium")
    for i, (_, b) in enumerate(view.iterrows()):
        with cols[i % 2]:
            render_html(ticket(b.to_dict()))
            c1, c2 = st.columns([1.6, 1], vertical_alignment="center")
            c1.caption(t('Создана {0}', _ts(b['created_at'])) +
                       (t(' · выдана {0}', _ts(b['completed_at'])) if b["status"] == BOOKING_COMPLETED else ""))
            if b["status"] == BOOKING_NO_SHOW:
                c1.caption(t('Не забран до конца выдачи — надёжность снижена'))
            if b["late_cancel"]:
                c1.caption(t('Поздняя отмена — надёжность снижена'))
            if b["status"] == BOOKING_ACTIVE and c2.button(t('Отменить'), key=f"bcancel_{b['id']}",
                                                            width="stretch",
                                                            help=t('Отменяйте заранее: отмена меньше чем за час до выдачи снижает надёжность')):
                cancel_booking(int(b["id"]), buyer_id=user["id"])
                st.toast(t('Бронь {0} отменена', b['display_code']))
                st.rerun()
            if b["status"] == BOOKING_COMPLETED:
                mine = reviews.get(int(b["id"]))
                if mine:
                    c1.markdown(f'<span class="fs-rating">{esc(t("Ваш отзыв"))} {stars_svg(mine["rating"])}</span>',
                                unsafe_allow_html=True)
                if c2.button(t('Изменить отзыв') if mine else t('Оставить отзыв'), key=f"brev_{b['id']}",
                             type="secondary" if mine else "primary", width="stretch"):
                    review_dialog(b.to_dict(), user["id"], mine)
            render_html("<div style='height:10px'></div>")


ECO_LEVELS = [(0, "Росток"), (50, "Саженец"), (150, "Дерево"), (300, "Лес"), (600, "Алатау")]


def buyer_eco(user: dict) -> None:
    stats = get_buyer_eco_stats(user["id"])
    points = stats["eco_points"]
    level_idx = max(i for i, (threshold, _) in enumerate(ECO_LEVELS) if points >= threshold)
    level_name = t(ECO_LEVELS[level_idx][1])
    nxt = ECO_LEVELS[level_idx + 1] if level_idx + 1 < len(ECO_LEVELS) else None
    progress = 100 if not nxt else int((points - ECO_LEVELS[level_idx][0]) / (nxt[0] - ECO_LEVELS[level_idx][0]) * 100)

    hero(t('Эко-профиль · {0}', level_name), t('Каждый выкупленный заказ — минус отходы и выбросы для Алматы.'), "",
         chips=[t('{0} эко-баллов', points), t('{0} заказов выкуплено', stats['orders_completed'])])
    # the profile is the phone entry point to the sections that are not in the bottom tab bar
    with st.container(key="fs-quicklinks"):
        q1, q2, q4, q3 = st.columns(4, gap="small")
        q1.button(t('Эко-лиги'), icon=":material/emoji_events:", key="eco_to_leagues", width="stretch",
                  on_click=_go_buyer, args=("Эко-лиги",))
        q2.button(t('ИИ-Шеф'), icon=":material/restaurant:", key="eco_to_chef", width="stretch",
                  on_click=_go_buyer, args=("ИИ-Шеф",))
        q4.button(t('О нас'), icon=":material/info:", key="eco_to_about", width="stretch", on_click=_open_about)
        q3.button(t('Выйти'), icon=":material/logout:", key="eco_logout", width="stretch", on_click=logout)
    kpi_row(
        [
            ("", t('Спасено еды'), t('{0} кг', fmt_num(stats['rescued_kg'], 1)), t('выкупленные заказы'), "success"),
            ("", t('Сэкономлено'), fmt_kzt(stats["saved_kzt"]), t('потрачено {0}', fmt_kzt(stats['spent_kzt'])), "warning"),
            ("", t('CO₂ предотвращено'), t('{0} кг', fmt_num(stats['co2_kg'], 1)), t('1 кг еды ≈ 2.5 кг CO₂'), "info"),
            ("", t('Эко-баллы'), str(points), t('+10 за заказ, +5 за кг'), "success"),
        ]
    )
    render_html("<div style='height:14px'></div>" + reliability_card(buyer_reliability(user["id"])))
    render_html(
        f"<div class='fs-card' style='padding:18px 20px;margin-top:14px'>"
        f"<div style='display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap'>"
        f"<div><div class='fs-kpi-label'>{esc(t('Уровень'))}</div><div class='fs-kpi-value'>{esc(level_name)} · "
        f"{count_up(points)} <span style='font-size:.9rem;font-family:var(--font-ui);color:var(--muted)'>{esc(t('баллов'))}</span></div></div>"
        f"<span style='color:var(--muted);font-size:.88rem'>"
        f"{esc(t('до «{0}» осталось {1} баллов', t(nxt[1]), nxt[0] - points) if nxt else t('Выше только горы Алатау!'))}</span></div>"
        f"<div class='fs-level'><div style='width:{progress}%'></div></div></div>"
    )
    if stats["orders_completed"]:
        mascot(t('Вы спасли <b>{0} кг</b> еды — это как {1} яблок апорт. Алматы говорит спасибо!', fmt_num(stats['rescued_kg'], 1), max(1, round(stats['rescued_kg'] / 0.25))), "happy")

    c1, c2 = st.columns([1.4, 1], gap="large")
    bookings = get_bookings_df(buyer_id=user["id"])
    done = bookings[bookings["status"] == BOOKING_COMPLETED].copy() if not bookings.empty else bookings
    with c1:
        if done.empty:
            empty_state("hint", t('Здесь вырастет ваш эко-след'), t('Заберите первую бронь — и график начнёт расти.'))
        else:
            done["day"] = pd.to_datetime(done["completed_at"]).dt.normalize()
            daily = done.groupby("day", as_index=False)["weight_kg"].sum().sort_values("day")
            daily["cum_kg"] = daily["weight_kg"].cumsum()
            daily["cum_co2"] = daily["cum_kg"] * 2.5
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=daily["day"], y=daily["cum_kg"], name=t('Спасено, кг'), mode="lines+markers",
                                     fill="tozeroy", line=dict(color=BLUE, width=3, shape="spline"),
                                     fillcolor="rgba(62,142,76,0.10)"))
            fig.add_trace(go.Scatter(x=daily["day"], y=daily["cum_co2"], name=t('CO₂, кг'), mode="lines+markers",
                                     line=dict(color=PRIMARY, width=2, dash="dot", shape="spline")))
            fig.update_layout(hovermode="x unified")
            st.plotly_chart(style_fig(fig, 320, t('Накопленный эко-эффект')), width="stretch", config=PLOTLY_CONFIG,
                            key="eco_chart")
    with c2:
        section(t('Достижения'))
        boxes = int(done["is_surprise_box"].sum()) if not done.empty else 0
        achievements = [
            ("", t('Первый спасённый заказ'), stats["orders_completed"] >= 1),
            ("", t('Охотник за Magic Box'), boxes >= 1),
            ("", t('5 кг спасённой еды'), stats["rescued_kg"] >= 5),
            ("", t('10 кг CO₂ предотвращено'), stats["co2_kg"] >= 10),
            ("", t('Сэкономлено 10 000 ₸'), stats["saved_kzt"] >= 10_000),
            ("", t('10 заказов'), stats["orders_completed"] >= 10),
        ]
        render_html(
            "<div class='fs-card' style='padding:6px 16px'>"
            + "".join(
                f"<div class='fs-list-row'>{award_badge(title, ok)}"
                f"<span class='{'' if ok else 'off'}' style='font-size:.8rem'>{esc(t('Получено') if ok else t('Впереди'))}</span></div>"
                for _, title, ok in achievements
            )
            + "</div>"
        )



LEAF, SKY = "#2F7D3E", "#2F5D8A"  # design tokens --leaf / --sky


def league_map(table: pd.DataFrame, height: int = 420) -> go.Figure:
    """Districts as circles sized by rescued kg; the leader in green, districts without rescues in grey."""
    top = float(table["kg"].max() or 0)
    leader = greenest(table)
    fig = go.Figure()
    for active in (False, True):
        part = table[(table["kg"] > 0) == active]
        if part.empty:
            continue
        fig.add_trace(go.Scattermap(
            lat=[DISTRICTS[d][0] for d in part["district"]],
            lon=[DISTRICTS[d][1] for d in part["district"]],
            mode="markers+text",
            text=[f"{r} · {tl(d)}" for r, d in zip(part["rank"], part["district"])],
            textposition="bottom center",
            textfont=dict(size=12, color="#1F1A17"),
            marker=dict(
                size=[16 + 44 * math.sqrt(kg / top) if top and kg > 0 else 14 for kg in part["kg"]],
                color=[LEAF if d == leader else (SKY if kg > 0 else "#A1A1AA") for d, kg in zip(part["district"], part["kg"])],
                opacity=0.78,
            ),
            customdata=[[tl(d), kg, co2, o, b] for d, kg, co2, o, b in
                        zip(part["district"], part["kg"], part["co2"], part["orders"], part["buyers"])],
            hovertemplate=t('<b>%{customdata[0]}</b><br>Спасено: %{customdata[1]} кг<br>CO₂: %{customdata[2]} кг<br>Заказов: %{customdata[3]} · участников: %{customdata[4]}<extra></extra>'),
        ))
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=43.262, lon=76.895), zoom=10.3),
        height=height, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)", showlegend=False,
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#E4E4E7", font=dict(color="#18181B")),
    )
    return fig


def _league_rows(table: pd.DataFrame, highlight: set[str] | None = None) -> str:
    """Ranking as rows with a bar relative to the leader."""
    top = float(table["kg"].max() or 0) or 1.0
    rows = []
    for _, r in table.iterrows():
        pct = int(float(r["kg"]) / top * 100)
        mine = " mine" if highlight and r["district"] in highlight else ""
        meta = (t('{0} заказов · {1} участников', int(r["orders"]), int(r["buyers"])) if r["kg"] > 0
                else t('ещё не в игре') if not r["venues"] else t('ждёт первых спасений'))
        rows.append(
            f'<div class="fs-league-row{mine}"><span class="fs-league-rank">{int(r["rank"])}</span>'
            f'<div class="fs-league-main"><div class="fs-league-name">{esc(tl(r["district"]))}'
            f'<span>{esc(t("{0} кг", fmt_num(r["kg"], 1)))}</span></div>'
            f'<div class="fs-league-bar"><div style="width:{pct}%"></div></div>'
            f'<div class="fs-league-meta">{esc(meta)}</div></div></div>'
        )
    return f'<div class="fs-card" style="padding:6px 16px">{"".join(rows)}</div>'


def _league_data():
    shops = get_shops(verified_only=False)
    return rescues(get_bookings_df(status=BOOKING_COMPLETED), shops), shops


def buyer_leagues(user: dict) -> None:
    events, shops = _league_data()
    today = almaty_now().date()
    month_start, month_end = month_bounds(today)
    prev_table = league_table(events, *month_bounds(today, -1), shops)
    champion = greenest(prev_table)
    month_names = ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь",
                   "ноябрь", "декабрь"]
    prev_month = month_names[month_bounds(today, -1)[0].month - 1]
    hero(t('Эко-лиги районов Алматы'),
         t('Районы соревнуются, кто спасёт больше еды. Каждый выкупленный заказ приносит очки району, где находится заведение.'),
         "", chips=[t('Самый зелёный район за {0}: {1}', t(prev_month), tl(champion)) if champion
                    else t('Первый чемпион определится в конце месяца'),
                    t('1 кг еды ≈ 2.5 кг CO₂')], compact=True)

    period = st.segmented_control(t('Период'), ["Этот месяц", "Прошлый месяц", "Сезон"], default="Этот месяц",
                                  key="lg_period", format_func=tl) or "Этот месяц"
    if period == "Прошлый месяц":
        table = prev_table
    elif period == "Сезон":
        table = league_table(events, *season_bounds(today), shops)
    else:
        table = league_table(events, month_start, month_end, shops)
    contribution = buyer_contribution(events, user["id"], month_start, month_end)
    leader = greenest(table)
    participants = (int(events[(events["completed_at"] >= month_start)]["buyer_id"].nunique())
                    if period == "Этот месяц" else int(table["buyers"].sum()))
    render_html(stat_strip([
        (tl(leader) if leader else "—", t('лидер'), "leaf"),
        (t('{0} кг', fmt_num(table["kg"].sum(), 1)), t('спасено городом'), "ink"),
        (t('{0} кг', fmt_num(table["co2"].sum(), 1)), t('CO₂ предотвращено'), "sky"),
        (str(participants), t('участников'), "ink"),
    ]))

    c1, c2 = st.columns([1.25, 1], gap="large")
    with c1:
        st.plotly_chart(league_map(table), width="stretch", config=PLOTLY_CONFIG, key="league_map")
        st.caption(t('Размер круга — спасённые килограммы. Район заведения определяется по его адресу; партнёр может уточнить его в профиле.'))
    with c2:
        render_html(_league_rows(table, set(contribution)))

    st.divider()
    ch = season_challenge(events, today, user["id"])
    unit = {"kg": t('кг'), "orders": t('заказов'), "boxes": t('боксов')}[ch["kind"]]
    s1, s2 = st.columns([1.3, 1], gap="large")
    with s1:
        render_html(
            f"<div class='fs-card' style='padding:18px 20px'>"
            f"<div class='fs-kpi-label'>{esc(t('Сезонный челлендж · осталось {0} дн.', ch['days_left']))}</div>"
            f"<div class='fs-kpi-value'>{esc(t(ch['title']))}</div>"
            f"<div style='color:var(--muted);margin:4px 0 12px'>{esc(t(ch['text']))}</div>"
            f"<div class='fs-league-name'>{esc(t('Весь город'))}<span>{fmt_num(ch['city'], 1)} / {ch['goal']} {esc(unit)}</span></div>"
            f"<div class='fs-level'><div style='width:{ch['city_pct']}%'></div></div>"
            f"<div class='fs-league-name' style='margin-top:12px'>{esc(t('Ваш вклад'))}<span>{fmt_num(ch['mine'], 1)} / {ch['personal_goal']} {esc(unit)}</span></div>"
            f"<div class='fs-level'><div style='width:{ch['mine_pct']}%'></div></div>"
            + (f"<div style='margin-top:12px'>{award_badge(t('Лидирует: {0}', tl(ch['leader'])))}</div>" if ch["leader"] else "")
            + "</div>"
        )
    with s2:
        section(t('Личные челленджи месяца'))
        items = personal_challenges(events, user["id"], today)
        rows = []
        for p in items:
            status = t('Выполнено') if p["done"] else "%s / %s" % (fmt_num(p["value"], 1), p["target"])
            rows.append(f"<div class='fs-list-row'>{award_badge(t(p['title']), p['done'])}"
                        f"<span class='{'' if p['done'] else 'off'}' style='font-size:.8rem'>{esc(status)}</span></div>")
        render_html("<div class='fs-card' style='padding:6px 16px'>" + "".join(rows) + "</div>")
        if contribution:
            st.caption(t('В этом месяце вы принесли очки: {0}',
                         ", ".join(t('{0} — {1} кг', tl(d), fmt_num(kg, 1)) for d, kg in contribution.items())))
        else:
            st.caption(t('Заберите заказ в этом месяце — и ваш район получит очки.'))


def buyer_chef(user: dict) -> None:
    hero(t('Что приготовим?'), t('Рецепты из того, что вы забронировали или положили в корзину — ничего не пропадёт.'),
         compact=True, eyebrow=t('ИИ-Шеф'))
    market = get_marketplace_df(buyer_id=user["id"])
    active = get_bookings_df(buyer_id=user["id"], status=BOOKING_ACTIVE)
    cart = st.session_state.get("cart", {})
    from_bookings = active["product_name"].tolist() if not active.empty else []
    from_cart = market[market["id"].isin(cart.keys())]["name"].tolist() if cart and not market.empty else []
    options = sorted(set(from_bookings + from_cart + (market["name"].tolist() if not market.empty else [])))
    default = list(dict.fromkeys(from_bookings + from_cart))

    # fields first, then the action — the natural order on a phone
    picked = st.multiselect(t('Продукты для рецептов'), options, default=default, key="chef_products",
                            placeholder=t('Выберите продукты'))
    extra = st.text_input(t('Что ещё есть дома? (необязательно)'), placeholder=t('яйца, рис, сметана'), key="chef_extra")
    if st.button(t('Придумать рецепты'), type="primary", width="stretch", disabled=not picked, icon=":material/restaurant:"):
        items = picked + [x.strip() for x in extra.split(",") if x.strip()]
        with loading("lines", 5, t('ИИ-Шеф колдует над рецептами…')):
            st.session_state.chef_result = generate_recipes(items, api_key=get_api_key(), lang=get_lang())
    if not default:
        st.caption(t('Забронируйте товары или добавьте их в корзину — ИИ-Шеф подставит их автоматически.'))

    res = st.session_state.get("chef_result")
    if res:
        with st.container(border=True):
            src = f"Gemini · `{res['model']}`" if res.get("source") == "gemini" else t('офлайн-шаблоны')
            st.caption(t('Источник: {0}', src))
            st.markdown(res["text"])
    else:
        empty_state("hint", t('Начнём с продуктов'), t('Отметьте продукты и нажмите «Придумать рецепты» — ничего не пропадёт.'))

    with st.expander(t('Чат с ИИ-Шефом: найти скидки рядом и спросить совет')):
        render_chat(
            user,
            "chat_buyer",
            t('Привет! Я **ИИ-Шеф FoodSave**. Найду скидки рядом с вами в Алматы и подскажу, что приготовить.'),
            [t('Где скидки рядом с Арбатом в 3 км?'), t('Что приготовить из моих броней?')],
            t('Например: сюрприз-боксы возле КазНУ'),
        )


# Bottom tab bar on phones (< 768 px): five main sections; Эко-лиги and ИИ-Шеф open from the profile.
BUYER_TABS = [
    ("Витрина скидок", ":material/storefront:", "Витрина"),
    ("Последний звонок", ":material/timer:", "Звонок"),
    ("Карта и точки рядом", ":material/map:", "Карта"),
    ("Мои бронирования", ":material/confirmation_number:", "Брони"),
    ("Эко-профиль", ":material/person:", "Профиль"),
]


def _go_buyer(target: str) -> None:
    st.session_state.nav_buyer = target


def buyer_tabbar(page: str) -> None:
    """Fixed bottom navigation for buyers on phones (hidden on wider screens by CSS)."""
    targets = [p for p, _, _ in BUYER_TABS]
    active = page if page in targets else "Эко-профиль"
    with st.container(key="fs-tabbar"):
        cols = st.columns(len(BUYER_TABS), gap="small")
        for col, (target, icon, label) in zip(cols, BUYER_TABS):
            col.button(t(label), icon=icon, key=f"tab_{targets.index(target)}", width="stretch",
                       type="primary" if target == active else "secondary", on_click=_go_buyer, args=(target,))


def render_buyer(user: dict, page: str) -> None:
    buyer_alerts(user)
    {
        "Витрина скидок": buyer_marketplace,
        "Последний звонок": buyer_last_call,
        "Карта и точки рядом": buyer_map,
        "Мои бронирования": buyer_bookings,
        "Эко-профиль": buyer_eco,
        "Эко-лиги": buyer_leagues,
    }.get(page, buyer_chef)(user)
    buyer_tabbar(page)


# ======================================================================================
# ADMIN
# ======================================================================================
def admin_analytics() -> None:
    pm = get_platform_metrics()
    hero(t('Платформа FoodSave · Алматы'), t('Глобальная ESG-аналитика по всем заведениям и покупателям города.'), "",
         chips=[t('{0} заведений', pm['shops']), t('{0} покупателей', pm['buyers']),
                t('{0} ждут верификации', pm['pending_shops'])])
    kpi_row(
        [
            ("", t('Спасено еды'), t('{0} кг', fmt_num(pm['rescued_kg'], 1)), t('{0} выданных заказов', pm['bookings_completed']),
             "success"),
            ("", t('Выручка партнёров'), fmt_kzt(pm["partner_revenue"]), t('GMV платформы {0}', fmt_kzt(pm['platform_gmv'])),
             "info"),
            ("", t('CO₂ предотвращено'), t('{0} кг', fmt_num(pm['co2_kg'], 1)), t('1 кг еды ≈ 2.5 кг CO₂'), "success"),
            ("", t('Бронирования'), str(pm["bookings_total"]), t('активных: {0}', pm['bookings_active']), "warning"),
        ]
    )
    sales = get_sales_history_df(days=30)
    shops = {s["id"]: s for s in get_shops(verified_only=False)}
    c1, c2 = st.columns(2, gap="large")
    with c1:
        if not sales.empty:
            by_shop = sales.groupby("owner_id", as_index=False)[["revenue", "waste_cost"]].sum()
            by_shop["shop"] = by_shop["owner_id"].map(lambda i: shops.get(i, {}).get("display_name", f"#{i}"))
            by_shop = by_shop.sort_values("revenue")
            fig = go.Figure()
            fig.add_trace(go.Bar(y=by_shop["shop"], x=by_shop["revenue"], orientation="h", name=t('Выручка'),
                                 marker_color=PRIMARY, hovertemplate="%{y}: %{x:,.0f} ₸<extra></extra>"))
            fig.add_trace(go.Bar(y=by_shop["shop"], x=by_shop["waste_cost"], orientation="h", name=t('Списания'),
                                 marker_color=RED, hovertemplate="%{y}: %{x:,.0f} ₸<extra></extra>"))
            fig.update_layout(barmode="group", xaxis_tickformat=",.0f")
            st.plotly_chart(style_fig(fig, 360, t('Выручка и списания партнёров · 30 дней, ₸'), legend_bottom=True),
                            width="stretch", config=PLOTLY_CONFIG, key="adm_rev")
    with c2:
        all_shops = [s for s in shops.values() if s.get("latitude")]
        st.plotly_chart(almaty_map(all_shops, height=360, center=(43.2550, 76.9050), zoom=10.9), width="stretch",
                        config=PLOTLY_CONFIG, key="adm_map")

    section(t('Эко-лига районов · этот месяц'), t('Килограммы спасённой еды по районам, где находятся заведения'))
    events, league_shops = _league_data()
    today = almaty_now().date()
    lt = league_table(events, *month_bounds(today), league_shops)
    l1, l2 = st.columns([1.25, 1], gap="large")
    with l1:
        st.plotly_chart(league_map(lt, height=360), width="stretch", config=PLOTLY_CONFIG, key="adm_league_map")
    with l2:
        render_html(_league_rows(lt))

    section(t('ESG-уровни партнёров · 12 месяцев'), t('Скачайте сертификат любого заведения для отчёта или проверки'))
    esg_rows = []
    for s in league_shops:
        r, c = esg_report_for(int(s["id"]), "Y", today)
        esg_rows.append({"id": int(s["id"]), t('Заведение'): r["name"], t('Спасено, кг'): r["kg"], t('CO₂, кг'): r["co2"],
                         t('Заказов'): r["orders"], t('Уровень'): t(r["level"]), "_rep": r, "_cert": c})
    if esg_rows:
        st.dataframe(pd.DataFrame(esg_rows).drop(columns=["id", "_rep", "_cert"]), hide_index=True, width="stretch")
        e1, e2 = st.columns([2, 1], vertical_alignment="bottom")
        pick = e1.selectbox(t('Сертификат заведения'), range(len(esg_rows)), format_func=lambda i: esg_rows[i][t('Заведение')],
                            key="adm_esg_pick")
        row = esg_rows[pick]
        try:
            e2.download_button(t('Скачать PDF'), certificate_pdf(row["_rep"], row["_cert"], t, today),
                               f"FoodSave_ESG_{row['_cert']}.pdf", "application/pdf", width="stretch", key="adm_esg_dl")
        except RuntimeError as exc:
            e2.error(t_msg(str(exc)))

    c3, c4 = st.columns(2, gap="large")
    with c3:
        section(t('Топ заведений'))
        if pm["top_shops"].empty:
            empty_state("hint", t('Рейтинг ещё не сложился'), t('Он появится после первых выданных заказов.'))
        else:
            st.dataframe(pm["top_shops"], hide_index=True, width="stretch", column_config={
                "shop_name": t('Заведение'), "orders": t('Заказов'),
                "revenue": st.column_config.NumberColumn(t('Выручка, ₸'), format="localized"),
                "rescued_kg": st.column_config.NumberColumn(t('Спасено, кг'), format="%.1f"),
            })
    with c4:
        section(t('Топ покупателей'))
        if pm["top_buyers"].empty:
            empty_state("hint", t('Покупатели ещё не отметились'), t('Рейтинг появится после первых выданных заказов.'))
        else:
            st.dataframe(pm["top_buyers"], hide_index=True, width="stretch", column_config={
                "buyer_name": t('Покупатель'), "orders": t('Заказов'),
                "spent": st.column_config.NumberColumn(t('Потрачено, ₸'), format="localized"),
                "rescued_kg": st.column_config.NumberColumn(t('Спасено, кг'), format="%.1f"),
            })


def admin_users(admin: dict) -> None:
    section(t('Верификация заведений'))
    users = list_users_df()
    pending = users[(users["role"].isin([ROLE_SHOP, ROLE_CHARITY])) & (~users["is_verified"])] if not users.empty else users
    if pending.empty:
        st.success(t('Все заведения проверены '))
    for _, u in pending.iterrows():
        c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="center")
        c1.markdown(t('**{0}** · {1} · {2}  \n{3} · зарегистрирован {4}', u['display_name'], u['address'] or t('адрес не указан'), u['phone'] or '—', u['working_hours'] or '—', _ts(u['created_at'])))
        if c2.button(t('Верифицировать'), key=f"ver_{u['id']}", type="primary", width="stretch"):
            set_user_verified(int(u["id"]), True)
            st.toast(t('{0} верифицирован', u['display_name']))
            st.rerun()
        if c3.button(t('Заблокировать'), key=f"blk_{u['id']}", width="stretch"):
            set_user_active(int(u["id"]), False)
            st.rerun()

    section(t('Все пользователи'), t('Отметьте флажки и сохраните — администратора заблокировать нельзя'))
    role_filter = st.segmented_control(t('Роль'), ["Все", "Заведения", "Покупатели", "Фонды", "Админы"], default="Все",
                                       key="adm_role", format_func=tl) or "Все"
    role_map = {"Заведения": ROLE_SHOP, "Покупатели": ROLE_BUYER, "Фонды": ROLE_CHARITY, "Админы": ROLE_ADMIN}
    view = users if role_filter == "Все" else users[users["role"] == role_map[role_filter]]
    cols = ["id", "display_name", "role", "is_verified", "is_active", "username", "email", "phone", "eco_points",
            "address", "created_at"]
    edited = st.data_editor(
        view[cols], hide_index=True, width="stretch", key="users_editor",
        disabled=[c for c in cols if c not in ("is_verified", "is_active")],
        column_config={
            "id": st.column_config.NumberColumn("ID", width="small"), "username": t('Логин'),
            "display_name": t('Имя / заведение'),
            "role": st.column_config.SelectboxColumn(t('Роль'), options=[ROLE_ADMIN, ROLE_SHOP, ROLE_BUYER, ROLE_CHARITY]),
            "email": "E-mail", "phone": t('Телефон'), "address": t('Адрес'), "eco_points": t('Эко-баллы'),
            "is_verified": st.column_config.CheckboxColumn(t('Верифицирован')),
            "is_active": st.column_config.CheckboxColumn(t('Активен')),
            "created_at": st.column_config.DatetimeColumn(t('Создан'), format="DD.MM.YYYY"),
        },
    )
    if st.button(t('Сохранить изменения'), type="primary"):
        base = view[cols].set_index("id")
        changes = 0
        for _, r in edited.iterrows():
            orig = base.loc[r["id"]]
            if bool(r["is_verified"]) != bool(orig["is_verified"]):
                set_user_verified(int(r["id"]), bool(r["is_verified"]))
                changes += 1
            if bool(r["is_active"]) != bool(orig["is_active"]) and int(r["id"]) != admin["id"]:
                set_user_active(int(r["id"]), bool(r["is_active"]))
                changes += 1
        st.toast(t('Изменений сохранено: {0}', changes))
        st.rerun()

    admin_reliability()

    section(t('Модерация отзывов'), t('Скрытый отзыв не показывается покупателям и не влияет на рейтинг, но остаётся в базе'))
    rv = list_reviews_df()
    if rv.empty:
        empty_state("hint", t('Отзывов пока нет'), t('Покупатели оставляют их после получения заказа.'))
        return
    rv_edit = st.data_editor(
        rv, hide_index=True, width="stretch", key="reviews_editor",
        disabled=[c for c in rv.columns if c != "is_hidden"],
        column_config={
            "id": None, "created_at": st.column_config.DatetimeColumn(t('Дата'), format="DD.MM.YYYY"),
            "shop_name": t('Заведение'), "buyer_name": t('Покупатель'), "product_name": t('Товар'),
            "rating": st.column_config.NumberColumn(t('Оценка'), format="%d / 5"),
            "honesty": st.column_config.NumberColumn(t('Честность'), format="%d / 5"),
            "text": st.column_config.TextColumn(t('Текст'), width="large"),
            "has_photo": st.column_config.CheckboxColumn(t('Фото')),
            "is_hidden": st.column_config.CheckboxColumn(t('Скрыт')),
        },
    )
    if st.button(t('Сохранить модерацию'), type="primary"):
        changed = rv_edit[rv_edit["is_hidden"] != rv["is_hidden"]]
        for _, r in changed.iterrows():
            set_review_hidden(int(r["id"]), bool(r["is_hidden"]))
        st.toast(t('Изменений сохранено: {0}', len(changed)))
        st.rerun()


def admin_transactions() -> None:
    section(t('Все бронирования'))
    bookings = get_bookings_df()
    status = st.segmented_control(t('Статус'), ["Все", "Активные", "Выданные", "Отменённые", "Неявки"], default="Все",
                                  key="adm_bk", format_func=tl) or "Все"
    smap = {"Активные": BOOKING_ACTIVE, "Выданные": BOOKING_COMPLETED, "Отменённые": BOOKING_CANCELLED,
            "Неявки": BOOKING_NO_SHOW}
    view = bookings if status == "Все" or bookings.empty else bookings[bookings["status"] == smap[status]]
    if view.empty:
        empty_state("hint", t('Бронирований пока нет'), t('Здесь будут все брони покупателей Алматы.'))
    else:
        st.dataframe(
            view[["display_code", "status", "buyer_name", "shop_name", "product_name", "quantity", "total_price",
                  "saved_kzt", "weight_kg", "created_at", "completed_at"]],
            hide_index=True, width="stretch",
            column_config={
                "display_code": t('Код'), "status": t('Статус'), "buyer_name": t('Покупатель'), "shop_name": t('Заведение'),
                "product_name": t('Товар'), "quantity": t('Кол-во'),
                "total_price": st.column_config.NumberColumn(t('Сумма, ₸'), format="localized"),
                "saved_kzt": st.column_config.NumberColumn(t('Экономия, ₸'), format="localized"),
                "weight_kg": st.column_config.NumberColumn(t('Вес, кг'), format="%.2f"),
                "created_at": st.column_config.DatetimeColumn(t('Создана'), format="DD.MM.YYYY HH:mm"),
                "completed_at": st.column_config.DatetimeColumn(t('Выдана'), format="DD.MM.YYYY HH:mm"),
            },
        )
    section(t('Транзакции партнёров (продажи и списания, 7 дней)'))
    sales = get_sales_history_df(days=7)
    if not sales.empty:
        shops = {s["id"]: s["display_name"] for s in get_shops(verified_only=False)}
        sales["shop"] = sales["owner_id"].map(shops)
        st.dataframe(
            sales.sort_values("date", ascending=False)[
                ["date", "shop", "product_name", "quantity_sold", "waste_quantity", "revenue", "waste_cost"]
            ],
            hide_index=True, width="stretch", height=360,
            column_config={
                "date": st.column_config.DateColumn(t('Дата'), format="DD.MM.YYYY"), "shop": t('Заведение'),
                "product_name": t('Товар'), "quantity_sold": t('Продано'), "waste_quantity": t('Списано'),
                "revenue": st.column_config.NumberColumn(t('Выручка, ₸'), format="localized"),
                "waste_cost": st.column_config.NumberColumn(t('Потери, ₸'), format="localized"),
            },
        )


def admin_ml_reports() -> None:
    section(t('Глобальный пересчёт ML-прогнозов'), t('Переобучает модели спроса для всех товаров всех заведений'))
    if st.button(t('Пересчитать прогнозы для всего Алматы'), type="primary"):
        clear_forecast_cache()
        with loading("lines", 4, t('Обучаем RandomForest для каждого товара — это займёт около 10 секунд')):
            started = datetime.now()
            fdf, _ = build_inventory_forecast_df()
            st.session_state.ml_global = fdf
            st.session_state.ml_time = (datetime.now() - started).total_seconds()
    fdf = st.session_state.get("ml_global")
    if fdf is not None and not fdf.empty:
        shops = {s["id"]: s["display_name"] for s in get_shops(verified_only=False)}
        fdf = fdf.copy()
        fdf["shop"] = fdf["owner_id"].map(shops)
        summary = fdf.groupby("shop", as_index=False).agg(
            products=("id", "count"),
            high_risk=("waste_risk_level", lambda s: int((s == "Высокий").sum())),
            potential_waste_kzt=("potential_waste_cost", "sum"),
            demand_7d=("predicted_7d_demand", "sum"),
        )
        st.success(t('Готово: {0} товаров за {1:.1f} с.', len(fdf), st.session_state.ml_time))
        kpi_row(
            [
                ("", t('Товаров в прогнозе'), str(len(fdf)), t('{0} заведений', len(summary)), "info"),
                ("", t('Высокий риск'), str(int(summary["high_risk"].sum())), t('товаров по городу'), "danger"),
                ("", t('Потенциальные потери'), fmt_kzt(summary["potential_waste_kzt"].sum()), t('если не уценить'),
                 "warning"),
            ]
        )
        st.dataframe(summary, hide_index=True, width="stretch", column_config={
            "shop": t('Заведение'), "products": t('Товаров'), "high_risk": t('Высокий риск'),
            "potential_waste_kzt": st.column_config.NumberColumn(t('Потенц. потери, ₸'), format="localized"),
            "demand_7d": st.column_config.NumberColumn(t('Спрос 7 дн., шт.'), format="%.0f"),
        })
        st.download_button(t('Прогноз по всем товарам (CSV)'), fdf.to_csv(index=False).encode("utf-8-sig"),
                           "foodsave_forecast_almaty.csv", "text/csv")

    section(t('Экспорт отчётов в CSV'))
    users = list_users_df()
    bookings = get_bookings_df()
    sales = get_sales_history_df()
    pm = get_platform_metrics()
    c1, c2, c3, c4 = st.columns(4)
    c1.download_button(t('Пользователи'), users.to_csv(index=False).encode("utf-8-sig"), "foodsave_users.csv",
                       "text/csv", width="stretch")
    c2.download_button(t('Бронирования'), bookings.to_csv(index=False).encode("utf-8-sig"),
                       "foodsave_bookings.csv", "text/csv", width="stretch")
    c3.download_button(t('Продажи'), sales.to_csv(index=False).encode("utf-8-sig"), "foodsave_sales.csv",
                       "text/csv", width="stretch")
    esg = pd.DataFrame([{k: v for k, v in pm.items() if not isinstance(v, pd.DataFrame)}])
    c4.download_button(t('ESG-сводка'), esg.to_csv(index=False).encode("utf-8-sig"), "foodsave_esg_summary.csv",
                       "text/csv", width="stretch")

    st.divider()
    with st.expander(t('Сброс демо-данных')):
        st.warning(t('Удалит всех пользователей, товары и брони и создаст демо-набор Алматы заново.'))
        if st.button(t('Пересоздать демо-данные')):
            seed_database(days=90, force=True)
            clear_forecast_cache()
            logout()
            st.rerun()



FRAUD_ENTITY_LABELS = {"buyer": "Покупатель", "shop": "Заведение", "product": "Товар"}
FRAUD_VENUE_RULES = {"inflated_base", "fake_urgency", "box_honesty", "instant_pickup"}


def _fraud_evidence(s: dict) -> str:
    args = [tl(a) if isinstance(a, str) and a in CATEGORIES
            else fmt_num(a) if isinstance(a, int) and abs(a) >= 1000 else a for a in s["evidence_args"]]
    return t(s["evidence_tpl"], *args)


def _fraud_signal(s: dict, admin: dict, bookings: pd.DataFrame) -> None:
    tone = {"high": "danger", "medium": "warning", "low": "neutral"}[s["severity"]]
    with st.container(border=True, key=f"fraud_{s['key']}"):
        status = ""
        if s["review"] == "confirmed":
            status = " " + badge(t('Нарушение подтверждено'), "danger")
        elif s["review"] == "dismissed" and not s["open"]:
            status = " " + badge(t('Ложная тревога'), "neutral")
        elif s["review"] == "dismissed":
            status = " " + badge(t('Вернулся: доказательств стало больше'), "warning")
        render_html(f"<div>{badge(t(FRAUD_SEVERITY_LABELS[s['severity']]), tone)} "
                    f"<b>{esc(t(s['title']))}</b> · {esc(s['entity_name'])}{status}</div>"
                    f"<div style='color:var(--ink-2);font-size:.9rem;margin-top:6px'>{esc(_fraud_evidence(s))}</div>")
        related = bookings[bookings["id"].isin(s["booking_ids"])] if s["booking_ids"] and not bookings.empty else pd.DataFrame()
        if not related.empty:
            with st.expander(t('Брони ({0})', len(related))):
                st.dataframe(related[["display_code", "status", "buyer_name", "shop_name", "product_name", "quantity",
                                      "total_price", "created_at", "completed_at"]],
                             hide_index=True, width="stretch",
                             column_config={"display_code": t('Код'), "status": t('Статус'), "buyer_name": t('Покупатель'),
                                            "shop_name": t('Заведение'), "product_name": t('Товар'), "quantity": t('Кол-во'),
                                            "total_price": st.column_config.NumberColumn(t('Сумма, ₸'), format="localized"),
                                            "created_at": st.column_config.DatetimeColumn(t('Создана'), format="DD.MM HH:mm:ss"),
                                            "completed_at": st.column_config.DatetimeColumn(t('Выдана'), format="DD.MM HH:mm:ss")})
        if not s["open"]:
            if st.button(t('Вернуть в работу'), key=f"fr_reopen_{s['key']}"):
                fraud_reopen(s["key"])
                st.rerun()
            return
        cols = st.columns(4)
        if cols[0].button(t('Нарушение'), key=f"fr_ok_{s['key']}", type="primary", width="stretch"):
            fraud_decide(s, "confirmed", admin["id"])
            st.rerun()
        if cols[1].button(t('Ложная тревога'), key=f"fr_no_{s['key']}", width="stretch"):
            fraud_decide(s, "dismissed", admin["id"])
            st.rerun()
        active_ids = (related[related["status"] == BOOKING_ACTIVE]["id"].tolist() if not related.empty else [])
        if s["buyer_ids"] or s["entity_type"] == "buyer":
            buyers = s["buyer_ids"] or [s["entity_id"]]
            if cols[2].button(t('Заблокировать ({0})', len(buyers)), key=f"fr_block_{s['key']}", width="stretch",
                              help=t('Блокирует аккаунты покупателей из сигнала; их активные брони отменяются')):
                fraud_cancel_bookings(active_ids)
                fraud_block(buyers)
                fraud_decide(s, "confirmed", admin["id"], t('Аккаунты заблокированы'))
                st.toast(t('Заблокировано аккаунтов: {0}', len(buyers)))
                st.rerun()
        if active_ids and cols[3].button(t('Отменить брони ({0})', len(active_ids)), key=f"fr_cancel_{s['key']}",
                                         width="stretch"):
            n = fraud_cancel_bookings(active_ids)
            fraud_decide(s, "confirmed", admin["id"], t('Отменено броней: {0}', n))
            st.toast(t('Отменено броней: {0}', n))
            st.rerun()
        if s["product_id"] and cols[2].button(t('Убрать «скидку»'), key=f"fr_reset_{s['key']}", width="stretch",
                                              help=t('Ставит скидку 0%: товар продаётся по базовой цене, пока партнёр её не исправит')):
            fraud_reset_discount(s["product_id"])
            fraud_decide(s, "confirmed", admin["id"], t('Скидка убрана'))
            st.rerun()
        if s["entity_type"] in ("shop", "product") and s["shop_id"] and cols[3].button(
                t('Снять верификацию'), key=f"fr_unver_{s['key']}", width="stretch",
                help=t('Заведение пропадёт с витрины до повторной проверки')):
            set_user_verified(int(s["shop_id"]), False)
            fraud_decide(s, "confirmed", admin["id"], t('Верификация снята'))
            st.rerun()


def admin_antifraud(admin: dict) -> None:
    section(t('Антифрод'), t('Подозрительные брони, аккаунты и «скидки». Система только подсвечивает — решение за вами.'))
    signals = fraud_detect()
    open_ = [s for s in signals if s["open"]]
    kpi_row([
        ("", t('Открытых сигналов'), str(len(open_)), t('ждут решения'), "warning" if open_ else "success"),
        ("", t('Высокий риск'), str(sum(s["severity"] == "high" for s in open_)), t('проверьте в первую очередь'), "danger"),
        ("", t('Под подозрением'), str(len({(s["entity_type"], s["entity_id"]) for s in open_})), t('аккаунтов и товаров'), "neutral"),
        ("", t('Решено'), str(len(signals) - len(open_)), t('нарушения и ложные тревоги'), "neutral"),
    ])
    scores = fraud_risk_scores(signals)
    if not scores.empty:
        st.dataframe(scores.assign(rules=scores["rules"].map(lambda rs: ", ".join(t(r) for r in rs)),
                                   entity_type=scores["entity_type"].map(lambda e: t(FRAUD_ENTITY_LABELS[e]))),
                     hide_index=True, width="stretch", column_order=["name", "entity_type", "score", "rules"],
                     column_config={"name": t('Кто / что'), "entity_type": t('Тип'),
                                    "score": st.column_config.ProgressColumn(t('Риск'), min_value=0, max_value=100, format="%d"),
                                    "rules": t('Сработавшие правила')})
    view = st.segmented_control(t('Показать'), ["Открытые", "Решённые"], default="Открытые", key="fraud_view",
                                format_func=tl) or "Открытые"
    shown = open_ if view == "Открытые" else [s for s in signals if not s["open"]]
    bookings = get_bookings_df()
    tab_b, tab_v = st.tabs([t('Брони и покупатели'), t('Заведения и скидки')])
    for tab, venue in ((tab_b, False), (tab_v, True)):
        with tab:
            part = [s for s in shown if (s["rule"] in FRAUD_VENUE_RULES) == venue]
            if not part:
                empty_state("happy", t('Подозрительного не найдено'), t('Правила проверяют данные при каждом открытии страницы.'))
            for s in part:
                _fraud_signal(s, admin, bookings)
    with st.expander(t('Как работают правила')):
        st.markdown(t(FRAUD_METHOD_MD))



HEAT_PERIODS = {"30 дней": 30, "90 дней": 90}


def heat_map_fig(s: dict, layer: str, height: int = 520) -> go.Figure:
    fig = go.Figure()
    waste, grid = s["waste"], s["grid"]
    if layer == "Белые пятна" and not grid.empty:
        for gap, color, size, name in ((False, LEAF, 7, t('Партнёр ближе {0} км', fmt_num(HEAT_GAP_KM, 1))),
                                       (True, RED, 9, t('Белое пятно: партнёр дальше {0} км', fmt_num(HEAT_GAP_KM, 1)))):
            part = grid[grid["gap"] == gap]
            if part.empty:
                continue
            fig.add_trace(go.Scattermap(
                lat=part["lat"], lon=part["lon"], mode="markers", name=name,
                marker=dict(size=size, color=color, opacity=0.45 if gap else 0.35),
                customdata=[[tl(d), (fmt_num(k, 1) if k is not None else "—"), n] for d, k, n in
                            zip(part["district"], part["nearest_km"], part["nearest"])],
                hovertemplate=t('<b>%{customdata[0]}</b><br>До ближайшего партнёра: %{customdata[1]} км<br>%{customdata[2]}<extra></extra>'),
            ))
    elif not waste.empty and waste["waste_kg"].sum() > 0:
        fig.add_trace(go.Densitymap(
            lat=waste["lat"], lon=waste["lon"], z=waste["waste_kg"], radius=85, opacity=0.9, showscale=False, zmin=0,
            colorscale=[[0, "rgba(242,183,5,0)"], [0.12, "rgba(242,183,5,0.5)"], [0.55, "rgba(230,120,20,0.75)"],
                        [1, "rgba(196,43,43,0.9)"]],
            hoverinfo="skip",
        ))
    if not waste.empty:
        top = float(waste["waste_kg"].max() or 1)
        fig.add_trace(go.Scattermap(
            lat=waste["lat"], lon=waste["lon"], mode="markers+text", name=t('Партнёры'),
            text=waste["name"], textposition="top center", textfont=dict(size=11, color="#1F1A17"),
            marker=dict(size=[7 + 9 * (w / top if top else 0) for w in waste["waste_kg"]], color="#1F1A17", opacity=0.85),
            customdata=[[n, fmt_num(kg, 1), fmt_kzt(kzt), fmt_num(r, 1)] for n, kg, kzt, r in
                        zip(waste["name"], waste["waste_kg"], waste["waste_kzt"], waste["waste_rate"])],
            hovertemplate=t('<b>%{customdata[0]}</b><br>Списано: %{customdata[1]} кг · %{customdata[2]}<br>Доля списаний: %{customdata[3]}%<extra></extra>'),
        ))
    fig.update_layout(
        map=dict(style="open-street-map", center=dict(lat=43.252, lon=76.900), zoom=10.4),
        height=height, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)",
        showlegend=layer == "Белые пятна", legend=dict(orientation="h", y=0.01, x=0.01, bgcolor="rgba(255,255,255,0.8)"),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#E4E4E7", font=dict(color="#18181B")),
    )
    return fig


def admin_heatmap() -> None:
    section(t('Тепловая карта Алматы'), t('Где больше всего списаний и где не хватает партнёров FoodSave'))
    c1, c2 = st.columns(2)
    period = c1.segmented_control(t('Период'), list(HEAT_PERIODS), default="30 дней", key="heat_period", format_func=tl) or "30 дней"
    layer = c2.segmented_control(t('Слой'), ["Списания", "Белые пятна"], default="Списания", key="heat_layer", format_func=tl) or "Списания"
    s = heat_summary(HEAT_PERIODS[period])
    kpi_row([
        ("", t('Списано'), t('{0} кг', fmt_num(s["waste_kg"], 1)), fmt_kzt(s["waste_kzt"]), "danger"),
        ("", t('Доля списаний'), f"{fmt_num(s['waste_rate'], 1)}%", t('от проданного и списанного'), "warning"),
        ("", t('Белые пятна'), f"{s['gap_share']}%", t('территории дальше {0} км от партнёра', fmt_num(HEAT_GAP_KM, 1)), "warning"),
        ("", t('Районов без партнёров'), str(s["empty_districts"]), t('нужно ещё ~{0} заведений', s["need_total"]), "neutral"),
    ])
    st.plotly_chart(heat_map_fig(s, layer), width="stretch", config=PLOTLY_CONFIG, key="heat_map")
    st.caption(t('Списания: размер точки и «тепло» — списанные кг за период. Белые пятна: сетка ~1 км по городу; красные точки дальше {0} км от ближайшего проверенного партнёра.', fmt_num(HEAT_GAP_KM, 1)))

    left, right = st.columns([1.25, 1], gap="large")
    table = s["districts"]
    with left:
        section(t('Где не хватает партнёров'), t('Сначала районы, где больше всего жителей без партнёра рядом и есть очередь за боксами'))
        for r in table.head(3).to_dict("records"):
            render_html(
                f"<div class='fs-card' style='padding:12px 16px;margin-bottom:8px'>"
                f"<div style='display:flex;justify-content:space-between;gap:8px'><b>{esc(tl(r['district']))}</b>"
                f"{badge(t('+{0} партнёров', r['need']) if r['need'] else t('цель выполнена'), 'warning' if r['need'] else 'success')}</div>"
                f"<div style='color:var(--ink-2);font-size:.88rem;margin-top:4px'>"
                f"{esc(t('{0}% территории без партнёра рядом, это ≈ {1} тыс. жителей. Партнёров: {2} ({3} на 100 тыс.)', r['gap_share'], fmt_num(r['uncovered'] / 1000), r['partners'], fmt_num(r['per_100k'], 2)))}"
                f"{esc(' ' + t('В очереди за боксами: {0}.', r['waiting'])) if r['waiting'] else ''}</div></div>")
        st.dataframe(
            table.assign(district=table["district"].map(tl)),
            hide_index=True, width="stretch",
            column_order=["district", "population", "partners", "per_100k", "gap_share", "waste_kg", "rescued_kg", "waiting", "need"],
            column_config={
                "district": t('Район'), "population": st.column_config.NumberColumn(t('Жителей (оценка)'), format="localized"),
                "partners": t('Партнёров'), "per_100k": st.column_config.NumberColumn(t('На 100 тыс.'), format="%.2f"),
                "gap_share": st.column_config.ProgressColumn(t('Белые пятна, %'), min_value=0, max_value=100, format="%d%%"),
                "waste_kg": st.column_config.NumberColumn(t('Списано, кг'), format="%.1f"),
                "rescued_kg": st.column_config.NumberColumn(t('Спасено, кг'), format="%.1f"),
                "waiting": t('Очередь'), "need": t('Нужно ещё'),
            })
    with right:
        section(t('Где больше всего списаний'), t('Заведения по списанным килограммам за период'))
        w = s["waste"]
        if w.empty or w["waste_kg"].sum() == 0:
            empty_state("happy", t('Списаний нет'), t('За выбранный период партнёры ничего не списали.'))
        else:
            st.dataframe(
                w.assign(district=w["district"].map(lambda d: tl(d) if d else "—")), hide_index=True, width="stretch",
                column_order=["name", "district", "waste_kg", "waste_kzt", "waste_rate"],
                column_config={"name": t('Заведение'), "district": t('Район'),
                               "waste_kg": st.column_config.NumberColumn(t('Списано, кг'), format="%.1f"),
                               "waste_kzt": st.column_config.NumberColumn(t('Списано, ₸'), format="localized"),
                               "waste_rate": st.column_config.NumberColumn(t('Доля, %'), format="%.1f")})
            st.caption(t('Высокая доля списаний — повод предложить заведению «Последний звонок», сюрприз-боксы или автопожертвование.'))
    st.caption(t('Жители — приблизительная оценка по районам (~2024), только для сравнения. Цель пилота: {0} партнёра на 100 тыс. жителей.', fmt_num(HEAT_TARGET, 0)))


def render_admin(user: dict, page: str) -> None:
    if page == ADMIN_PAGES[0]:
        admin_analytics()
    elif page == ADMIN_PAGES[1]:
        admin_users(user)
    elif page == ADMIN_PAGES[2]:
        admin_transactions()
        admin_donations()
    elif page == "Антифрод":
        admin_antifraud(user)
    elif page == "Тепловая карта":
        admin_heatmap()
    else:
        admin_ml_reports()


# ======================================================================================
# Entry point
# ======================================================================================
def main() -> None:
    if _bootstrap() and not st.session_state.get("seed_toast"):
        st.toast(t('Создан демо-набор: 5 заведений Алматы, цены в ₸'))
        st.session_state.seed_toast = True

    user = current_user()
    page = render_sidebar(user)
    if st.session_state.get("about"):
        render_about(user)
        return
    if st.query_params.get("partner"):
        public_partner_page(user)
        return
    if not user:
        render_auth_screen()
        return
    process_no_shows()  # close bookings nobody collected before the pickup window ended
    process_donations()  # expire stale offers; auto-offer leftovers of venues whose pickup window closed
    role_skin(user["role"])  # partner / charity / admin: calm, denser skin (design-system pages/partner-admin.md)
    if user["role"] == ROLE_CHARITY:
        render_charity(user, page)
        return
    if user["role"] == ROLE_SHOP:
        render_shop(user, page)
    elif user["role"] == ROLE_BUYER:
        render_buyer(user, page)
    else:
        render_admin(user, page)


main()
