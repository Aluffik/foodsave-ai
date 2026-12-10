"""FoodSave AI — Almaty Edition.

Three-sided B2B/B2C platform (Streamlit) for rescuing food in Almaty:
partners sell discounted items and Magic Boxes, buyers book them for evening pickup by code,
and the platform admin monitors ESG impact across the city. Prices are in tenge (₸).
"""

from __future__ import annotations

import os
from datetime import date, datetime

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
    ROLE_ADMIN,
    ROLE_BUYER,
    ROLE_SHOP,
    add_new_product,
    apply_smart_auto_discounts,
    authenticate_user,
    cancel_booking,
    complete_booking_by_code,
    create_booking,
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
from seed_data import SHOPS, seed_database, seed_if_empty
from styles import (
    AMBER,
    BLUE,
    PRIMARY,
    RED,
    badge,
    empty_state,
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
    initial_sidebar_state="expanded",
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
]
BUYER_PAGES = [
    "Витрина скидок",
    "Карта и точки рядом",
    "Мои бронирования",
    "Эко-профиль",
    "ИИ-Шеф",
]
ADMIN_PAGES = [
    "Аналитика Алматы",
    "Партнёры и пользователи",
    "Бронирования и транзакции",
    "ML и отчёты",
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
@st.cache_resource(show_spinner="Готовим базу данных Алматы…")
def _bootstrap() -> bool:
    init_db()
    return seed_if_empty()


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
        st.session_state.auth_error = "Демо-аккаунт не найден. Сбросьте демо-данные."
        return
    if not user["is_active"]:
        st.session_state.auth_error = "Этот демо-аккаунт заблокирован администратором."
        return
    login_as(user)


def current_user() -> dict | None:
    uid = st.session_state.get("user_id")
    if not uid:
        return None
    user = get_user(uid)
    if not user or not user["is_active"]:
        logout()
        st.session_state.auth_error = "Сеанс завершён: аккаунт недоступен."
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
                fillcolor="rgba(27,67,50,0.06)",
                line=dict(color="rgba(27,67,50,0.45)", width=1.2),
                hoverinfo="skip",
                name=f"Радиус {radius_km:g} км",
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
                        f"{s['distance_km']:.1f} км · ~{s['walk_minutes']} мин" if "distance_km" in s else "",
                    ]
                    for s in items
                ],
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>%{customdata[1]}<br>Выдача %{customdata[2]}"
                    "<br>Предложений: %{customdata[3]}<br>%{customdata[4]}<extra></extra>"
                ),
            )
        )

    in_radius = [s for s in shops if s.get("in_radius", True)]
    outside = [s for s in shops if not s.get("in_radius", True)]
    _shop_trace(outside, "#A1A1AA", "Вне радиуса", 11)
    _shop_trace(in_radius, PRIMARY, "Заведения-партнёры", 15)

    if user_lat is not None:
        fig.add_trace(
            go.Scattermap(
                lat=[user_lat],
                lon=[user_lon],
                mode="markers",
                marker=dict(size=16, color=RED),
                name="Вы здесь",
                hovertemplate="<b>Вы здесь</b><extra></extra>",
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
        render_html(
            '<div class="fs-brand"><div class="fs-brand-name">FoodSave<span>.</span>AI</div>'
            '<div class="fs-brand-sub">Almaty Edition</div></div>'
        )

        if user:
            meta = ""
            if user["role"] == ROLE_SHOP:
                meta = "Верифицировано" if user["is_verified"] else "Ожидает верификации"
            elif user["role"] == ROLE_BUYER:
                meta = f"{user['eco_points']} эко-баллов"
            else:
                meta = "Доступ ко всему городу"
            render_html(
                f'<div class="fs-user"><div class="fs-user-name">{esc(user["display_name"])}</div>'
                f'<div class="fs-user-meta">{role_badge(user["role"])}&nbsp; {esc(meta)}</div></div>'
                '<div class="fs-nav-label">Разделы</div>'
            )
            pages = {ROLE_SHOP: SHOP_PAGES, ROLE_BUYER: BUYER_PAGES, ROLE_ADMIN: ADMIN_PAGES}[user["role"]]
            nav_key = f"nav_{user['role']}"
            if st.session_state.get(nav_key) not in pages:
                st.session_state[nav_key] = pages[0]
            page = st.radio("Навигация", pages, key=nav_key, label_visibility="collapsed")

            if user["role"] == ROLE_BUYER:
                cart = st.session_state.get("cart", {})
                if cart:
                    st.caption(f"В корзине: {sum(cart.values())} шт.")
            st.button("Выйти", on_click=logout, width="stretch")

        st.divider()
        with st.expander("Быстрый демо-вход", expanded=user is None):
            st.caption("Вход в 1 клик под любой ролью:")
            shop_names = {s["organization_name"]: s["username"] for s in SHOPS}
            chosen = st.selectbox("Заведение для демо", list(shop_names), key="demo_shop_pick")
            st.button(
                "Партнёр (магазин)",
                on_click=demo_login,
                args=(shop_names[chosen],),
                width="stretch",
                key="demo_shop_btn",
            )
            st.button("Покупатель «Айда»", on_click=demo_login, args=("aida",), width="stretch", key="demo_buyer_btn")
            st.button("Администратор", on_click=demo_login, args=("admin",), width="stretch", key="demo_admin_btn")

        if user and user["role"] in (ROLE_SHOP, ROLE_BUYER):
            with st.expander("Настройки ИИ (Gemini)"):
                load_dotenv(override=True)
                env_key = os.getenv("GEMINI_API_KEY", "")
                if "gemini_key" not in st.session_state:
                    st.session_state.gemini_key = "" if env_key == "your_gemini_api_key_here" else env_key
                st.text_input(
                    "Gemini API Key",
                    type="password",
                    key="gemini_key",
                    help=f"Модель {MODEL_NAME}. Можно задать в .env (GEMINI_API_KEY).",
                )
        st.caption("FoodSave AI · Алматы · цены в тенге")
    return page


# ======================================================================================
# Auth screen
# ======================================================================================
def render_auth_screen() -> None:
    hero(
        "Спасаем еду в Алматы вместе",
        "Пекарни, кофейни и магазины продают остатки дня со скидкой до 70% — вы забираете вечером по коду.",
        chips=["Партнёрам — меньше списаний", "Покупателям — скидки 30–70%", "1 кг еды ≈ 2.5 кг CO₂"],
        eyebrow="FoodSave AI · Алматы",
    )
    if err := st.session_state.pop("auth_error", None):
        st.error(err)

    left, right = st.columns([1.1, 1], gap="large")
    with left:
        tab_login, tab_register = st.tabs(["Вход", "Регистрация"])
        with tab_login:
            with st.form("login_form"):
                login = st.text_input("Логин или e-mail", placeholder="aida")
                password = st.text_input("Пароль", type="password")
                if st.form_submit_button("Войти", type="primary", width="stretch"):
                    user, error = authenticate_user(login, password)
                    if error:
                        st.error(error)
                    else:
                        login_as(user)
                        st.rerun()
        with tab_register:
            role_label = st.radio(
                "Кто вы?", ["Покупатель", "Заведение-партнёр"], horizontal=True, key="reg_role"
            )
            is_shop = role_label == "Заведение-партнёр"
            preset = None
            if is_shop:
                preset = st.selectbox(
                    "Район Алматы (для координат на карте)", list(ALMATY_DISTRICTS), key="reg_district"
                )
            with st.form("register_form"):
                c1, c2 = st.columns(2)
                username = c1.text_input("Логин")
                email = c2.text_input("E-mail")
                c3, c4 = st.columns(2)
                pwd = c3.text_input("Пароль (мин. 6 символов)", type="password")
                pwd2 = c4.text_input("Повторите пароль", type="password")
                org = address = hours = phone = None
                lat = lon = None
                if is_shop:
                    org = st.text_input("Название заведения", placeholder="Например: Coffee Boom Абая")
                    address = st.text_input("Адрес в Алматы", placeholder="пр. Абая, 10")
                    d_lat, d_lon = ALMATY_DISTRICTS[preset]
                    c5, c6 = st.columns(2)
                    lat = c5.number_input("Широта", value=d_lat, format="%.4f", min_value=43.0, max_value=43.5)
                    lon = c6.number_input("Долгота", value=d_lon, format="%.4f", min_value=76.6, max_value=77.2)
                    c7, c8 = st.columns(2)
                    hours = c7.text_input("Часы вечерней выдачи", value="19:00–21:00")
                    phone = c8.text_input("Телефон", placeholder="+7 7xx xxx xx xx")
                    st.caption("После регистрации заведение появится на витрине после верификации администратором.")
                if st.form_submit_button("Создать аккаунт", type="primary", width="stretch"):
                    if pwd != pwd2:
                        st.error("Пароли не совпадают.")
                    else:
                        try:
                            user = create_user(
                                username=username,
                                email=email,
                                password=pwd,
                                role=ROLE_SHOP if is_shop else ROLE_BUYER,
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
                            st.error(str(exc))

    with right:
        section("Демо-доступ в 1 клик", "Посмотрите платформу глазами каждой стороны")
        demos = [
            ("", "Партнёр", "FreshBakery Dostyk: запасы, ML-прогноз, Magic Box, выдача по коду", "freshbakery"),
            ("", "Покупатель", "Айда: витрина скидок, карта Алматы, талоны брони, ИИ-Шеф", "aida"),
            ("", "Администратор", "Аналитика города, верификация заведений, отчёты CSV", "admin"),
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
                    "Войти", key=f"auth_demo_{username}", on_click=demo_login, args=(username,),
                    width="stretch",
                )
        pm = get_platform_metrics()
        render_html("<div style='height:8px'></div>")
        kpi_row(
            [
                ("", "Спасено еды", f"{fmt_num(pm['rescued_kg'], 1)} кг", "через платформу", "success"),
                ("", "CO₂ предотвращено", f"{fmt_num(pm['co2_kg'], 1)} кг", "1 кг еды ≈ 2.5 кг CO₂", "info"),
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
    top_l.caption(f"Модель: `{MODEL_NAME}` · агент сам вызывает инструменты платформы")
    if top_r.button("Очистить чат", key=f"{state_key}_clear", width="stretch"):
        st.session_state[state_key] = messages[:1]
        st.rerun()

    q_cols = st.columns(len(quick_prompts))
    triggered = None
    for idx, q_text in enumerate(quick_prompts):
        if q_cols[idx].button(q_text, key=f"{state_key}_q{idx}", width="stretch"):
            triggered = q_text

    def _tool_expander(calls: list[dict]) -> None:
        with st.expander(f"Вызванные инструменты ({len(calls)})"):
            for tc in calls:
                st.markdown(f"**`{tc['tool']}`** — аргументы: `{tc['args']}`")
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
        with st.spinner("Анализирую данные…"):
            result = run_agent_turn(
                user_message=prompt,
                chat_history=messages[:-1],
                api_key=get_api_key(),
                user_id=user["id"],
                role=user["role"],
            )
        st.markdown(result["reply"])
        if result.get("tool_calls"):
            _tool_expander(result["tool_calls"])
    messages.append({"role": "assistant", "content": result["reply"], "tool_calls": result.get("tool_calls", [])})
    if any(tc["tool"] in ("apply_discount", "apply_smart_auto_discounts") for tc in result.get("tool_calls", [])):
        st.toast("Цены обновлены ИИ-агентом")


# ======================================================================================
# SHOP
# ======================================================================================
def _risk_style(val: str) -> str:
    if val == "Высокий":
        return "background-color:#FEE2E2;color:#DC2626;font-weight:600;"
    if val == "Средний":
        return "background-color:#FEF3C7;color:#D97706;font-weight:600;"
    return "background-color:#D1FAE5;color:#059669;font-weight:600;"


def shop_alerts(user: dict, forecast_df: pd.DataFrame) -> None:
    """Toasts: critical shelf life (once per session) and newly received bookings."""
    if not st.session_state.get("notified_expiry") and not forecast_df.empty:
        critical = forecast_df[(forecast_df["expiry_days_left"] <= 1) & (forecast_df["current_stock"] > 0)]
        if not critical.empty:
            st.toast(
                f"{len(critical)} товар(ов) истекает сегодня/завтра: {', '.join(critical['name'].head(3))}",
            )
        st.session_state.notified_expiry = True

    active = get_bookings_df(shop_id=user["id"], status=BOOKING_ACTIVE)
    ids = set(active["id"].tolist()) if not active.empty else set()
    seen = st.session_state.get("seen_shop_bookings")
    if seen is not None:
        for _, row in active[active["id"].isin(ids - seen)].iterrows():
            st.toast(f"Новая бронь {row['display_code']}: {row['quantity']} × {row['product_name']}")
    st.session_state.seen_shop_bookings = ids


def shop_dashboard(user: dict, forecast_df: pd.DataFrame) -> None:
    hero(
        f"Добрый вечер, {user['display_name']}!",
        "Продажи, списания и спасённая еда вашего заведения в тенге.",
        "",
        chips=[f"{user.get('address') or 'Адрес не указан'}", f"Выдача {user.get('working_hours') or '—'}"],
    )
    days = st.segmented_control(
        "Период аналитики", [14, 30, 60, 90], default=30, format_func=lambda d: f"{d} дней", key="shop_days"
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
            ("", f"Выручка · {days} дн.", fmt_kzt(rev), f"{fmt_num(sold)} шт. продано", "success"),
            ("", "Списания", fmt_kzt(waste_cost), f"{waste_pct:.1f}% потерь · {fmt_num(waste_units)} шт.", "danger"),
            ("", "Предотвращено потерь", fmt_kzt(summary["prevented_losses_cost"]),
             f"Активных скидок: {summary['active_discounts_count']}", "info"),
            ("", "Риск списания сейчас", fmt_kzt(risk_cost), f"{high_risk} товар(ов) в зоне риска", "warning"),
        ]
    )
    render_html("<div style='height:12px'></div>")
    kpi_row(
        [
            ("", "Активные брони", str(int((bookings["status"] == BOOKING_ACTIVE).sum()) if not bookings.empty else 0),
             "ожидают выдачи сегодня", "warning"),
            ("", "Выдано через FoodSave", str(len(done)), fmt_kzt(done["total_price"].sum() if not done.empty else 0),
             "success"),
            ("", "Спасено еды", f"{fmt_num(rescued_kg, 1)} кг", f"≈ {fmt_num(rescued_kg * 2.5, 1)} кг CO₂", "success"),
        ]
    )

    if sales.empty:
        empty_state("", "Нет данных о продажах", "Добавьте продажи во вкладке «Ввод данных» или загрузите CSV.")
        return

    daily = sales.groupby("date", as_index=False)[["quantity_sold", "waste_quantity", "revenue"]].sum()
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            x=daily["date"], y=daily["waste_quantity"], name="Списания, шт.", marker_color="rgba(185,28,28,0.35)",
            yaxis="y2", hovertemplate="%{y:.0f} шт.",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=daily["date"], y=daily["revenue"], name="Выручка, ₸", mode="lines",
            line=dict(color=PRIMARY, width=3), hovertemplate="%{y:,.0f} ₸",
        )
    )
    fig.update_layout(
        yaxis=dict(title="Выручка, ₸", tickformat=",.0f", side="left", overlaying="y2", rangemode="tozero",
                   tickmode="auto", nticks=6),
        yaxis2=dict(title="Списания, шт.", side="right", showgrid=False, tickformat=",.0f", rangemode="tozero",
                    range=[0, max(1.0, float(daily["waste_quantity"].max())) * 2.2]),
        hovermode="x unified",
    )
    st.plotly_chart(
        style_fig(fig, 360, f"Выручка и списания за {days} дней"), width="stretch", config=PLOTLY_CONFIG,
        key="shop_trend",
    )

    c1, c2 = st.columns(2)
    with c1:
        cat = sales.groupby("category", as_index=False)[["revenue", "waste_cost"]].sum()
        cat = cat.melt(id_vars="category", var_name="metric", value_name="value")
        cat["metric"] = cat["metric"].map({"revenue": "Выручка", "waste_cost": "Потери от списаний"})
        fig_cat = px.bar(
            cat, x="category", y="value", color="metric", barmode="group",
            color_discrete_map={"Выручка": PRIMARY, "Потери от списаний": RED},
            labels={"value": "Сумма, ₸", "category": ""},
        )
        fig_cat.update_traces(hovertemplate="%{x}: %{y:,.0f} ₸<extra></extra>")
        st.plotly_chart(
            style_fig(fig_cat, 340, "Выручка и потери по категориям", legend_bottom=True),
            width="stretch", config=PLOTLY_CONFIG, key="shop_cat",
        )
    with c2:
        top = forecast_df[forecast_df["potential_waste_cost"] > 0].sort_values("potential_waste_cost").tail(8) \
            if not forecast_df.empty else pd.DataFrame()
        if top.empty:
            empty_state("", "Риска списания нет", "ML-модель не видит товаров, которые могут пропасть.")
        else:
            fig_risk = px.bar(
                top, x="potential_waste_cost", y="name", color="waste_risk_level", orientation="h",
                color_discrete_map={"Высокий": RED, "Средний": AMBER, "Низкий": PRIMARY},
                labels={"potential_waste_cost": "Потенциальные потери, ₸", "name": "", "waste_risk_level": "Риск"},
            )
            fig_risk.update_traces(hovertemplate="%{y}: %{x:,.0f} ₸<extra></extra>")
            st.plotly_chart(
                style_fig(fig_risk, 340, "Топ товаров по риску списания", legend_bottom=True),
                width="stretch", config=PLOTLY_CONFIG, key="shop_risk",
            )


def _smart_discount_button(user: dict, key: str) -> None:
    if st.button("Smart Auto-Discount", key=key, type="primary", width="stretch",
                 help="2 дня до конца срока → скидка 30%, 1 день → 50%"):
        res = apply_smart_auto_discounts(user["id"])
        if res["updated"]:
            st.session_state.smart_result = res
            st.toast(f"Уценено товаров: {res['updated']}")
        else:
            st.session_state.smart_result = res
        st.rerun()


def _show_smart_result() -> None:
    res = st.session_state.pop("smart_result", None)
    if res is None:
        return
    if not res["updated"]:
        st.info("Smart Auto-Discount: все истекающие товары уже уценены по правилу 30% / 50%.")
        return
    lines = [
        f"• **{c['product_name']}** ({c['expiry_days_left']} дн.): −{c['old_discount']}% → **−{c['new_discount']}%**, "
        f"{fmt_kzt(c['original_price_kzt'])} → **{fmt_kzt(c['new_price_kzt'])}**"
        for c in res["changes"]
    ]
    st.success("Smart Auto-Discount применён:\n\n" + "  \n".join(lines))


def shop_inventory(user: dict, forecast_df: pd.DataFrame, curves: dict) -> None:
    section("Запасы и ML-прогноз спроса на 7 дней", "RandomForest по 90 дням продаж + календарные признаки")
    _show_smart_result()
    if forecast_df.empty:
        empty_state("", "Каталог пуст", "Добавьте товары во вкладке «Ввод данных».")
        return

    c1, c2, c3 = st.columns([2.2, 1, 1], vertical_alignment="bottom")
    risk_filter = c1.segmented_control(
        "Риск списания", ["Все", "Высокий", "Средний", "Низкий"], default="Все", key="inv_risk"
    ) or "Все"
    with c2:
        _smart_discount_button(user, "smart_inv")
    high = forecast_df[forecast_df["waste_risk_level"] == "Высокий"]
    if c3.button(f"−30% на High-Risk ({len(high)})", disabled=high.empty, width="stretch"):
        for pid in high["id"]:
            row = forecast_df[forecast_df["id"] == pid].iloc[0]
            if int(row["discount_percent"]) < 30:
                set_product_discount(int(pid), 30, owner_id=user["id"])
        st.toast("Скидка 30% применена к товарам высокого риска")
        st.rerun()

    filtered = forecast_df if risk_filter == "Все" else forecast_df[forecast_df["waste_risk_level"] == risk_filter]
    table = filtered[
        ["name", "category", "original_price", "discount_percent", "unit_price", "current_stock", "expiry_days_left",
         "predicted_7d_demand", "potential_waste_units", "waste_risk_level", "recommended_action"]
    ].rename(
        columns={
            "name": "Товар", "category": "Категория", "original_price": "Цена, ₸", "discount_percent": "Скидка, %",
            "unit_price": "Цена со скидкой, ₸", "current_stock": "Остаток", "expiry_days_left": "Срок, дн.",
            "predicted_7d_demand": "Прогноз 7 дн.", "potential_waste_units": "Риск, шт.",
            "waste_risk_level": "Уровень риска", "recommended_action": "Рекомендация ML",
        }
    )
    styled = table.style.map(_risk_style, subset=["Уровень риска"]).format(
        {"Цена, ₸": fmt_num, "Цена со скидкой, ₸": fmt_num, "Остаток": "{:.0f}", "Прогноз 7 дн.": "{:.1f}",
         "Риск, шт.": "{:.1f}"}
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=min(420, 40 + 36 * len(table)))

    col_chart, col_edit = st.columns([3, 2], gap="large")
    names = forecast_df["name"].tolist()
    with col_chart:
        selected = st.selectbox("Товар для анализа", names, key="inv_product")
        hist = get_sales_history_df(days=21, owner_id=user["id"])
        hist = hist[hist["product_name"] == selected] if not hist.empty else hist
        curve = pd.DataFrame(curves.get(selected, []))
        fig = go.Figure()
        if not hist.empty:
            fig.add_trace(go.Scatter(x=hist["date"], y=hist["quantity_sold"], name="Факт продаж",
                                     mode="lines+markers", line=dict(color=BLUE, width=2)))
        if not curve.empty:
            curve["date"] = pd.to_datetime(curve["date"])
            fig.add_trace(go.Scatter(x=curve["date"], y=curve["predicted_demand"], name="ML-прогноз (7 дней)",
                                     mode="lines+markers", line=dict(color=PRIMARY, width=2.5, dash="dash")))
        fig.update_layout(hovermode="x unified", yaxis_title="Спрос, шт.")
        st.plotly_chart(style_fig(fig, 330, "21 день факта + 7 дней прогноза"), width="stretch",
                        config=PLOTLY_CONFIG, key="inv_curve")
    with col_edit:
        row = forecast_df[forecast_df["name"] == selected].iloc[0]
        render_html(
            "<div style='margin:28px 0 8px 0'>"
            + expiry_badge(int(row["expiry_days_left"]))
            + " "
            + risk_badge(row["waste_risk_level"])
            + "</div>"
        )
        with st.form("manual_adjust_form"):
            st.markdown("**Корректировка остатка и цены**")
            new_stock = st.number_input("Остаток, шт.", min_value=0.0, value=float(row["current_stock"]), step=1.0)
            new_expiry = st.number_input("Осталось дней годности", min_value=0, max_value=365,
                                         value=int(row["expiry_days_left"]))
            new_discount = st.slider("Скидка, %", 0, 70, int(row["discount_percent"]), step=5)
            st.caption(f"Новая цена: {fmt_kzt(row['original_price'] * (1 - new_discount / 100))} "
                       f"(базовая {fmt_kzt(row['original_price'])})")
            if st.form_submit_button("Сохранить", type="primary", width="stretch"):
                update_product_inventory(int(row["id"]), new_stock, int(new_expiry), int(new_discount),
                                         owner_id=user["id"])
                st.toast(f"«{selected}» обновлён")
                st.rerun()


def shop_storefront(user: dict) -> None:
    section("Витрина распродажи", "Выставляйте товары со скидкой 30–70% — они сразу появятся у покупателей Алматы")
    if not user["is_verified"]:
        st.warning("Заведение ожидает верификации администратором — до этого витрина не видна покупателям.")
    _show_smart_result()

    products = get_all_products_df(owner_id=user["id"])
    regular = products[~products["is_surprise_box"]] if not products.empty else products
    boxes = products[products["is_surprise_box"]] if not products.empty else products

    if regular.empty:
        empty_state("", "Нет товаров", "Добавьте товары во вкладке «Ввод данных».")
    else:
        c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
        c1.caption("Измените скидку в таблице и нажмите «Сохранить скидки». Подсказка Smart-правила — в колонке «Авто».")
        with c2:
            _smart_discount_button(user, "smart_store")
        editor_df = regular[["id", "name", "current_stock", "expiry_days_left", "original_price", "discount_percent",
                             "unit_price"]].copy()
        editor_df["smart"] = editor_df["expiry_days_left"].apply(lambda d: f"−{smart_discount_for_days(d)}%"
                                                                 if smart_discount_for_days(d) else "—")
        edited = st.data_editor(
            editor_df,
            hide_index=True,
            width="stretch",
            key="storefront_editor",
            disabled=["id", "name", "current_stock", "expiry_days_left", "original_price", "unit_price", "smart"],
            column_config={
                "id": None,
                "name": st.column_config.TextColumn("Товар", width="large"),
                "current_stock": st.column_config.NumberColumn("Остаток", format="%d"),
                "expiry_days_left": st.column_config.NumberColumn("Срок, дн.", format="%d"),
                "original_price": st.column_config.NumberColumn("Цена, ₸", format="localized"),
                "discount_percent": st.column_config.NumberColumn("Скидка, %", min_value=0, max_value=70, step=5),
                "unit_price": st.column_config.NumberColumn("Цена со скидкой, ₸", format="localized"),
                "smart": st.column_config.TextColumn("Авто"),
            },
        )
        if st.button("Сохранить скидки", type="primary"):
            changed = edited[edited["discount_percent"] != editor_df["discount_percent"]]
            for _, r in changed.iterrows():
                set_product_discount(int(r["id"]), int(r["discount_percent"]), owner_id=user["id"])
            st.toast(f"Обновлено скидок: {len(changed)}")
            st.rerun()

    st.divider()
    section("Сюрприз-боксы (Magic Box)", "Соберите остатки дня в бокс по фиксированной цене со скидкой")
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        expiring = regular[regular["expiry_days_left"] <= 2]["name"].tolist() if not regular.empty else []
        picked = st.multiselect(
            "Что может попасть в бокс", regular["name"].tolist() if not regular.empty else [],
            default=expiring, key="box_items", help="По умолчанию — товары со сроком ≤ 2 дней",
        )
        estimate = int(regular[regular["name"].isin(picked)]["original_price"].sum()) if picked else 3000
        with st.form("box_form"):
            title = st.text_input("Название бокса", value="Остатки дня")
            c1, c2 = st.columns(2)
            value = c1.number_input("Стоимость содержимого, ₸", min_value=500, value=max(500, estimate), step=100)
            qty = c2.number_input("Количество боксов", min_value=1, max_value=50, value=3)
            pct = st.slider("Скидка, %", 30, 70, 50, step=5)
            desc_default = ("В составе может быть: " + ", ".join(picked)) if picked else "Ассорти продуктов дня"
            desc = st.text_area("Описание для покупателя", value=desc_default, max_chars=400)
            st.caption(f"Покупатель заплатит **{fmt_kzt(value * (1 - pct / 100))}** вместо {fmt_kzt(value)}")
            if st.form_submit_button("Выставить сюрприз-бокс", type="primary", width="stretch"):
                try:
                    created = create_surprise_box(user["id"], title, value, pct, int(qty), desc)
                    st.toast(f"{created['name']} на витрине!")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    with right:
        if boxes.empty:
            empty_state("", "Боксов пока нет", "Соберите первый Magic Box из остатков дня.")
        for _, b in boxes.iterrows():
            row = {**b.to_dict(), "shop_name": user["display_name"], "shop_hours": user.get("working_hours")}
            with st.container(border=True, key=f"pcard_box_{b['id']}"):
                render_html(product_card(row))
            c_a, c_b = st.columns(2)
            new_qty = c_a.number_input("Остаток", min_value=0, value=int(b["current_stock"]), key=f"box_qty_{b['id']}",
                                       label_visibility="collapsed")
            if c_b.button("Обновить остаток", key=f"box_upd_{b['id']}", width="stretch"):
                update_product_inventory(int(b["id"]), new_qty, int(b["expiry_days_left"]), owner_id=user["id"])
                st.rerun()

    st.divider()
    section("Как вас видят покупатели")
    market = get_marketplace_df()
    mine = market[market["shop_id"] == user["id"]] if not market.empty else market
    if mine.empty:
        empty_state("", "На витрине пусто", "Установите скидку на товары или создайте сюрприз-бокс.")
    else:
        cols = st.columns(3)
        for i, (_, r) in enumerate(mine.sort_values("discount_percent", ascending=False).head(6).iterrows()):
            with cols[i % 3], st.container(border=True, key=f"pcard_preview_{r['id']}"):
                render_html(product_card(r.to_dict()))


def shop_bookings(user: dict) -> None:
    section("Выдача заказов по коду", "Покупатель называет код из талона — подтвердите выдачу")
    if res := st.session_state.pop("pickup_result", None):
        st.success(
            f"Заказ {res['display_code']} выдан: {res['quantity']} × {res['product_name']} · "
            f"{fmt_kzt(res['total_price'])} · покупатель **{res['buyer_name']}** получил +{res['eco_points_awarded']} эко-баллов"
        )
    c_form, c_info = st.columns([1.2, 1], gap="large")
    with c_form:
        with st.form("pickup_form", clear_on_submit=True):
            code = st.text_input("Код бронирования", placeholder="#FS-4829 или 4829", max_chars=12)
            if st.form_submit_button("Подтвердить выдачу", type="primary", width="stretch"):
                try:
                    st.session_state.pickup_result = complete_booking_by_code(user["id"], code)
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    bookings = get_bookings_df(shop_id=user["id"])
    active = bookings[bookings["status"] == BOOKING_ACTIVE] if not bookings.empty else bookings
    with c_info:
        today_done = bookings[(bookings["status"] == BOOKING_COMPLETED) &
                              (pd.to_datetime(bookings["completed_at"]).dt.date == date.today())] \
            if not bookings.empty else bookings
        kpi_row(
            [
                ("", "Ожидают выдачи", str(len(active)), fmt_kzt(active["total_price"].sum() if not active.empty else 0),
                 "warning"),
                ("", "Выдано сегодня", str(len(today_done)), f"Выдача {user.get('working_hours') or '—'}", "success"),
            ]
        )

    section("Входящие бронирования")
    if active.empty:
        empty_state("", "Активных броней нет", "Как только покупатель забронирует товар, он появится здесь.")
    for _, b in active.iterrows():
        c1, c2, c3, c4, c5 = st.columns([1.1, 2.6, 1.3, 1, 1], vertical_alignment="center")
        c1.markdown(f"### {b['display_code']}")
        c2.markdown(f"**{b['quantity']} × {b['product_name']}**  \n{b['buyer_name']} · {_ts(b['created_at'])}")
        c3.markdown(f"**{fmt_kzt(b['total_price'])}**")
        if c4.button("Выдать", key=f"give_{b['id']}", type="primary", width="stretch"):
            st.session_state.pickup_result = complete_booking_by_code(user["id"], b["pickup_code"])
            st.rerun()
        if c5.button("Отменить", key=f"cancel_{b['id']}", width="stretch"):
            cancel_booking(int(b["id"]), shop_id=user["id"])
            st.toast(f"Бронь {b['display_code']} отменена, товар возвращён на витрину")
            st.rerun()

    history = bookings[bookings["status"] != BOOKING_ACTIVE] if not bookings.empty else bookings
    if not history.empty:
        with st.expander(f"История выдачи ({len(history)})"):
            view = history[["display_code", "product_name", "quantity", "total_price", "buyer_name", "status",
                            "created_at"]].copy()
            view["status"] = view["status"].map({BOOKING_COMPLETED: "Выдан", BOOKING_CANCELLED: "Отменён"})
            st.dataframe(
                view, hide_index=True, width="stretch",
                column_config={
                    "display_code": "Код", "product_name": "Товар", "quantity": "Кол-во",
                    "total_price": st.column_config.NumberColumn("Сумма, ₸", format="localized"),
                    "buyer_name": "Покупатель", "status": "Статус",
                    "created_at": st.column_config.DatetimeColumn("Создана", format="DD.MM.YYYY HH:mm"),
                },
            )


def shop_assistant(user: dict) -> None:
    section("FoodSave Assistant", "Управление скидками, анализ списаний и заказы поставщикам — на естественном языке")
    render_chat(
        user,
        "chat_shop",
        f"Сәлеметсіз бе! Я **FoodSave Assistant** заведения «{user['display_name']}». Могу найти истекающие товары, "
        "показать ML-прогноз, включить Smart Auto-Discount, посчитать потери в ₸ и сформировать заказ поставщикам.",
        [
            "Какие товары скоро испортятся?",
            "Включи умные авто-скидки",
            "Сформируй заказ поставщикам на неделю",
            "Статистика потерь и экономии в тенге",
        ],
        "Например: сделай скидку 40% на эклеры",
    )


def shop_data_input(user: dict) -> None:
    section("Ввод данных", "Продажи, списания, поставки и новые позиции")
    products = get_all_products_df(owner_id=user["id"])
    names = products[~products["is_surprise_box"]]["name"].tolist() if not products.empty else []
    c_left, c_right = st.columns(2, gap="large")
    with c_left:
        if names:
            with st.form("sale_form"):
                st.markdown("**Продажи / списания / поставка**")
                p_name = st.selectbox("Товар", names)
                entry_date = st.date_input("Дата операции", value=date.today(), format="DD.MM.YYYY")
                c1, c2, c3 = st.columns(3)
                sold = c1.number_input("Продано", min_value=0.0, value=5.0, step=1.0)
                waste = c2.number_input("Списано", min_value=0.0, value=0.0, step=1.0)
                supply = c3.number_input("Поставка (+)", min_value=0.0, value=0.0, step=1.0)
                upd = st.checkbox("Обновить срок годности после поставки")
                new_exp = st.number_input("Новый срок годности, дн.", min_value=1, max_value=365, value=5)
                if st.form_submit_button("Записать операцию", type="primary", width="stretch"):
                    res = record_sale_or_supply(p_name, entry_date, sold, waste, supply,
                                                int(new_exp) if upd else None, owner_id=user["id"])
                    st.toast(f"«{res['product_name']}»: остаток {res['new_stock']:.0f}")
                    st.rerun()
        with st.form("new_product_form", clear_on_submit=True):
            st.markdown("**Новый товар**")
            name = st.text_input("Название", placeholder="Например: Баурсаки, 10 шт")
            c1, c2 = st.columns(2)
            cat = c1.selectbox("Категория", CATEGORIES)
            price = c2.number_input("Цена, ₸", min_value=50, value=900, step=50)
            c3, c4, c5 = st.columns(3)
            stock = c3.number_input("Остаток", min_value=0.0, value=20.0, step=1.0)
            exp = c4.number_input("Срок, дн.", min_value=0, value=3)
            weight = c5.number_input("Вес ед., кг", min_value=0.05, value=0.3, step=0.05)
            desc = st.text_input("Описание", placeholder="Коротко о товаре")
            if st.form_submit_button("Добавить", type="primary", width="stretch"):
                try:
                    created = add_new_product(user["id"], name, cat, price, stock, int(exp), desc, weight)
                    st.toast(f"«{created['name']}» добавлен")
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))
    with c_right:
        st.markdown("**Импорт истории продаж из CSV**")
        st.caption("Колонки: `product_name`, `date`, `quantity_sold`, `waste_quantity` "
                   "(опц. `category`, `unit_price` в ₸, `current_stock`, `expiry_days_left`).")
        sample = pd.DataFrame(
            [{"product_name": n, "date": date.today().isoformat(), "quantity_sold": 12, "waste_quantity": 1}
             for n in (names[:2] or ["Круассан сливочный"])]
        )
        st.download_button("Шаблон CSV", sample.to_csv(index=False).encode("utf-8-sig"),
                           "foodsave_template.csv", "text/csv", width="stretch")
        uploaded = st.file_uploader("CSV-файл", type=["csv"])
        if uploaded is not None:
            try:
                csv_df = pd.read_csv(uploaded)
                st.dataframe(csv_df.head(10), hide_index=True, width="stretch")
                if st.button("Импортировать", type="primary", width="stretch"):
                    stats = import_csv_data(csv_df, owner_id=user["id"])
                    st.success(f"Добавлено строк: {stats['inserted_rows']}, обновлено: {stats['updated_rows']}, "
                               f"новых товаров: {stats['created_products']}.")
            except Exception as exc:  # noqa: BLE001 — show any parsing error to the user
                st.error(f"Ошибка при чтении или импорте CSV: {exc}")


def shop_profile(user: dict) -> None:
    section("Профиль заведения", "Адрес и координаты видят покупатели на карте Алматы")
    left, right = st.columns([1, 1.1], gap="large")
    with left:
        preset = st.selectbox("Подставить координаты района", ["—"] + list(ALMATY_DISTRICTS), key="profile_district")
        base_lat = user.get("latitude") or ALMATY_CENTER[0]
        base_lon = user.get("longitude") or ALMATY_CENTER[1]
        if preset != "—":
            base_lat, base_lon = ALMATY_DISTRICTS[preset]
        with st.form("profile_form"):
            org = st.text_input("Название", value=user.get("organization_name") or "")
            address = st.text_input("Адрес в Алматы", value=user.get("address") or "")
            c1, c2 = st.columns(2)
            lat = c1.number_input("Широта (latitude)", value=float(base_lat), format="%.4f", min_value=43.0,
                                  max_value=43.5)
            lon = c2.number_input("Долгота (longitude)", value=float(base_lon), format="%.4f", min_value=76.6,
                                  max_value=77.2)
            c3, c4 = st.columns(2)
            hours = c3.text_input("Часы вечерней выдачи", value=user.get("working_hours") or "19:00–21:00")
            phone = c4.text_input("Телефон", value=user.get("phone") or "")
            if st.form_submit_button("Сохранить профиль", type="primary", width="stretch"):
                update_shop_profile(user["id"], organization_name=org.strip() or user["organization_name"],
                                    address=address.strip(), latitude=lat, longitude=lon,
                                    working_hours=hours.strip(), phone=phone.strip())
                st.toast("Профиль обновлён")
                st.rerun()
        verified = user["is_verified"]
        render_html(
            "<div style='margin-top:8px'>"
            + badge("Верифицировано" if verified else "Ожидает верификации", "success" if verified else "warning")
            + " "
            + badge("Город: " + (user.get("city") or "Алматы"), "neutral")
            + "</div>"
        )
    with right:
        point = [{"display_name": user["display_name"], "address": user.get("address"), "latitude": base_lat,
                  "longitude": base_lon, "working_hours": user.get("working_hours"), "deals_count": 0}]
        st.plotly_chart(almaty_map(point, height=420, center=(base_lat, base_lon), zoom=13), width="stretch",
                        config=PLOTLY_CONFIG, key="profile_map")


def render_shop(user: dict, page: str) -> None:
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
}


def reset_filters() -> None:
    for k, v in FILTER_DEFAULTS.items():
        st.session_state[k] = v


def show_shop_offers(shop_name: str) -> None:
    reset_filters()
    st.session_state.f_shop = shop_name
    st.session_state.nav_buyer = BUYER_PAGES[0]


def add_to_cart(product_id: int) -> None:
    cart = st.session_state.setdefault("cart", {})
    cart[product_id] = cart.get(product_id, 0) + 1
    st.toast("Добавлено в корзину")


@st.dialog("Бронирование", width="small")
def booking_dialog(product_id: int, buyer_id: int) -> None:
    market = get_marketplace_df()
    rows = market[market["id"] == product_id] if not market.empty else market
    if rows.empty:
        st.error("Этот товар уже разобрали.")
        return
    p = rows.iloc[0].to_dict()
    with st.container(border=True, key=f"pcard_dialog_{product_id}"):
        render_html(product_card(p))
    qty = st.number_input("Количество", min_value=1, max_value=int(p["current_stock"]), value=1)
    total, old_total = p["unit_price"] * qty, p["original_price"] * qty
    render_html(
        "<div class='fs-card' style='padding:10px 14px'>"
        f"<div class='fs-list-row'><span>К оплате при получении</span><b class='num'>{fmt_kzt(total)}</b></div>"
        f"<div class='fs-list-row'><span>Экономия</span><span class='num'>{fmt_kzt(old_total - total)}</span></div>"
        f"<div class='fs-list-row'><span>Выдача</span><span>{esc(p['shop_hours'])}</span></div></div>"
    )
    st.caption(f"{p['shop_address']}, Алматы")
    if st.button("Подтвердить бронь", type="primary", width="stretch"):
        try:
            booking = create_booking(buyer_id, product_id, int(qty))
            st.session_state.last_bookings = [booking]
            st.session_state.get("cart", {}).pop(product_id, None)
            st.rerun()
        except ValueError as exc:
            st.error(str(exc))
    if st.button("Добавить в корзину", width="stretch"):
        cart = st.session_state.setdefault("cart", {})
        cart[product_id] = cart.get(product_id, 0) + int(qty)
        st.rerun()


def _render_new_tickets() -> None:
    bookings = st.session_state.get("last_bookings")
    if not bookings:
        return
    st.success("Бронь оформлена. Покажите код выдачи на кассе в часы самовывоза.")
    cols = st.columns(2, gap="medium")
    for i, b in enumerate(bookings):
        with cols[i % 2]:
            render_html(ticket({**b, "status": BOOKING_ACTIVE}))
    if st.button("Скрыть талон", key="close_tickets"):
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
            st.toast(f"У вас {len(active)} активн. бронь: {r['display_code']} — забрать до {pickup_until(r['shop_hours'])}")
    else:
        for bid, status in statuses.items():
            old = seen.get(bid)
            if old == BOOKING_ACTIVE and status == BOOKING_COMPLETED:
                st.toast("Заказ выдан, эко-баллы начислены")
            elif old == BOOKING_ACTIVE and status == BOOKING_CANCELLED:
                st.toast("Одна из броней отменена заведением")
    st.session_state.seen_buyer_status = statuses


def buyer_marketplace(user: dict) -> None:
    hero(
        "Вкусно, выгодно, без отходов",
        "Уценённые продукты и сюрприз-боксы от заведений Алматы — забирайте вечером по коду.",
        "",
        chips=["Magic Box от 1 800 ₸", "Выдача 18:00–22:00", "Эко-баллы за каждый заказ"],
    )
    _render_new_tickets()
    for k, v in FILTER_DEFAULTS.items():
        st.session_state.setdefault(k, v)

    market = get_marketplace_df()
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
        with st.expander(f"Корзина · {sum(cart.values())} шт. · "
                         f"{fmt_kzt(sum(r['unit_price'] * cart[r['id']] for _, r in in_cart.iterrows()))}", expanded=True):
            for _, r in in_cart.iterrows():
                c1, c2, c3 = st.columns([4, 1, 1], vertical_alignment="center")
                c1.markdown(f"**{r['name']}** · {r['shop_name']}")
                c2.markdown(f"{cart[r['id']]} × {fmt_kzt(r['unit_price'])}")
                if c3.button("Убрать", key=f"rm_{r['id']}", width="stretch"):
                    cart.pop(r["id"], None)
                    st.rerun()
            b1, b2 = st.columns(2)
            if b1.button("Забронировать всё", type="primary", width="stretch"):
                created, errors = [], []
                for pid, qty in list(cart.items()):
                    try:
                        created.append(create_booking(user["id"], int(pid), int(qty)))
                        cart.pop(pid, None)
                    except ValueError as exc:
                        errors.append(str(exc))
                st.session_state.last_bookings = created
                for e in errors:
                    st.toast(e)
                st.rerun()
            if b2.button("Очистить корзину", width="stretch"):
                st.session_state.cart = {}
                st.rerun()

    # Filters
    shop_names = ["Все заведения"] + sorted(market["shop_name"].unique().tolist()) if not market.empty else ["Все заведения"]
    cats = sorted(market["category"].unique().tolist()) if not market.empty else []
    if st.session_state.f_shop not in shop_names:
        st.session_state.f_shop = "Все заведения"
    st.session_state.f_cats = [c for c in st.session_state.f_cats if c in cats]
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns([1.6, 1.6, 1.4, 1.1])
        c1.text_input("Поиск", key="f_search", placeholder="круассан, плов, молоко…")
        c2.multiselect("Категория", cats, key="f_cats", placeholder="Все категории")
        c3.selectbox("Заведение", shop_names, key="f_shop")
        c4.selectbox("Сортировка", ["Скидка ↓", "Цена ↑", "Срок годности ↑", "Ближе ко мне"], key="f_sort")
        c5, c6, c7, c8 = st.columns([1.6, 1.6, 1.4, 1.1], vertical_alignment="bottom")
        c5.slider("Скидка от, %", 0, 70, step=10, key="f_min_disc")
        c6.slider("Срок годности до, дн.", 0, 7, key="f_max_exp")
        c7.toggle("Только сюрприз-боксы", key="f_only_boxes")
        c8.button("Сбросить", on_click=reset_filters, width="stretch")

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
        df = df[(df["discount_percent"] >= st.session_state.f_min_disc)
                & (df["expiry_days_left"] <= st.session_state.f_max_exp)]
        if st.session_state.f_only_boxes:
            df = df[df["is_surprise_box"]]
        sort_map = {
            "Скидка ↓": ("discount_percent", False),
            "Цена ↑": ("unit_price", True),
            "Срок годности ↑": ("expiry_days_left", True),
            "Ближе ко мне": ("distance_km", True),
        }
        col, asc = sort_map[st.session_state.f_sort]
        df = df.sort_values([col, "discount_percent"], ascending=[asc, False])

    st.caption(f"Найдено предложений: **{len(df)}** · расстояние от: {loc['preset']}")
    if df.empty:
        empty_state("", "Ничего не нашлось", "Попробуйте ослабить фильтры или выбрать другое заведение.")
        st.button("Сбросить фильтры", on_click=reset_filters, type="primary", key="reset_empty")
        return

    rows = list(df.iterrows())
    for start in range(0, len(rows), 3):
        cols = st.columns(3, gap="medium")
        for col, (_, r) in zip(cols, rows[start:start + 3]):
            with col, st.container(border=True, key=f"pcard_{r['id']}"):
                render_html(product_card(r.to_dict(), distance_km=r["distance_km"]))
                if st.button("Забронировать", key=f"book_{r['id']}", type="primary", width="stretch"):
                    booking_dialog(int(r["id"]), user["id"])


def buyer_map(user: dict) -> None:
    section("Ближайшие точки самовывоза", "Выберите район или введите координаты — покажем заведения со скидками рядом")
    loc = buyer_location()
    options = list(ALMATY_DISTRICTS) + [CUSTOM_COORDS]
    c1, c2 = st.columns([2, 1.2], vertical_alignment="bottom")
    preset = c1.selectbox("Где вы?", options, index=options.index(loc["preset"]) if loc["preset"] in options else 0)
    radius = c2.slider("Радиус поиска, км", 1, 15, int(loc["radius"]))
    if preset == CUSTOM_COORDS:
        c3, c4 = st.columns(2)
        lat = c3.number_input("Широта", value=float(loc["lat"]), format="%.4f", min_value=43.0, max_value=43.5)
        lon = c4.number_input("Долгота", value=float(loc["lon"]), format="%.4f", min_value=76.6, max_value=77.2)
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
        st.markdown(f"**{len(nearby)} заведений** в радиусе {radius} км")
        if not nearby:
            empty_state("", "Рядом пока никого", "Увеличьте радиус поиска или выберите другой район Алматы.")
            if shops_all:
                st.caption(f"Ближайшее: {shops_all[0]['display_name']} — {shops_all[0]['distance_km']:.1f} км")
        with st.container(height=520, border=False):
            for s in nearby:
                render_html(shop_card(s))
                st.button(f"Смотреть предложения ({s['deals_count']})", key=f"offers_{s['id']}",
                          on_click=show_shop_offers, args=(s["display_name"],), width="stretch", type="primary")
                b2, b3 = st.columns(2)
                b2.link_button("Маршрут Google", s["route_url"], width="stretch")
                b3.link_button("2ГИС", s["two_gis_url"], width="stretch")
                render_html("<div style='height:10px'></div>")


def buyer_bookings(user: dict) -> None:
    section("Мои бронирования", "Покажите код на кассе в часы вечерней выдачи")
    st.session_state.pop("last_bookings", None)
    bookings = get_bookings_df(buyer_id=user["id"])
    if bookings.empty:
        empty_state("", "Бронирований пока нет", "Загляните на витрину — там уже ждут круассаны и сюрприз-боксы со скидкой до 70%.")
        st.button("Перейти на витрину", type="primary",
                  on_click=lambda: st.session_state.update(nav_buyer=BUYER_PAGES[0]))
        return

    status_filter = st.segmented_control(
        "Статус", ["Активные", "Выданные", "Отменённые", "Все"], default="Активные", key="bk_status"
    ) or "Активные"
    mapping = {"Активные": [BOOKING_ACTIVE], "Выданные": [BOOKING_COMPLETED], "Отменённые": [BOOKING_CANCELLED],
               "Все": [BOOKING_ACTIVE, BOOKING_COMPLETED, BOOKING_CANCELLED]}
    view = bookings[bookings["status"].isin(mapping[status_filter])]
    if view.empty:
        empty_state("", "Здесь пусто", "В этой категории пока нет бронирований.")
        return
    cols = st.columns(2, gap="medium")
    for i, (_, b) in enumerate(view.iterrows()):
        with cols[i % 2]:
            render_html(ticket(b.to_dict()))
            c1, c2 = st.columns([1.6, 1], vertical_alignment="center")
            c1.caption(f"Создана {_ts(b['created_at'])}" +
                       (f" · выдана {_ts(b['completed_at'])}" if b["status"] == BOOKING_COMPLETED else ""))
            if b["status"] == BOOKING_ACTIVE and c2.button("Отменить", key=f"bcancel_{b['id']}",
                                                            width="stretch"):
                cancel_booking(int(b["id"]), buyer_id=user["id"])
                st.toast(f"Бронь {b['display_code']} отменена")
                st.rerun()
            render_html("<div style='height:10px'></div>")


ECO_LEVELS = [(0, "Росток"), (50, "Саженец"), (150, "Дерево"), (300, "Лес"), (600, "Алатау")]


def buyer_eco(user: dict) -> None:
    stats = get_buyer_eco_stats(user["id"])
    points = stats["eco_points"]
    level_idx = max(i for i, (threshold, _) in enumerate(ECO_LEVELS) if points >= threshold)
    level_name = ECO_LEVELS[level_idx][1]
    nxt = ECO_LEVELS[level_idx + 1] if level_idx + 1 < len(ECO_LEVELS) else None
    progress = 100 if not nxt else int((points - ECO_LEVELS[level_idx][0]) / (nxt[0] - ECO_LEVELS[level_idx][0]) * 100)

    hero(f"Эко-профиль · {level_name}", "Каждый выкупленный заказ — минус отходы и выбросы для Алматы.", "",
         chips=[f"{points} эко-баллов", f"{stats['orders_completed']} заказов выкуплено"])
    kpi_row(
        [
            ("", "Спасено еды", f"{fmt_num(stats['rescued_kg'], 1)} кг", "выкупленные заказы", "success"),
            ("", "Сэкономлено", fmt_kzt(stats["saved_kzt"]), f"потрачено {fmt_kzt(stats['spent_kzt'])}", "warning"),
            ("", "CO₂ предотвращено", f"{fmt_num(stats['co2_kg'], 1)} кг", "1 кг еды ≈ 2.5 кг CO₂", "info"),
            ("", "Эко-баллы", str(points), "+10 за заказ, +5 за кг", "success"),
        ]
    )
    render_html(
        f"<div class='fs-card' style='padding:18px 20px;margin-top:14px'><div style='display:flex;justify-content:space-between'>"
        f"<b>Уровень: {esc(level_name)}</b><span style='color:#71717A'>"
        f"{esc(f'до «{nxt[1]}»: {nxt[0] - points} баллов' if nxt else 'Максимальный уровень!')}</span></div>"
        f"<div class='fs-level'><div style='width:{progress}%'></div></div></div>"
    )

    c1, c2 = st.columns([1.4, 1], gap="large")
    bookings = get_bookings_df(buyer_id=user["id"])
    done = bookings[bookings["status"] == BOOKING_COMPLETED].copy() if not bookings.empty else bookings
    with c1:
        if done.empty:
            empty_state("", "График появится после первого заказа", "Заберите бронь — и здесь вырастет ваш эко-след.")
        else:
            done["day"] = pd.to_datetime(done["completed_at"]).dt.normalize()
            daily = done.groupby("day", as_index=False)["weight_kg"].sum().sort_values("day")
            daily["cum_kg"] = daily["weight_kg"].cumsum()
            daily["cum_co2"] = daily["cum_kg"] * 2.5
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=daily["day"], y=daily["cum_kg"], name="Спасено, кг", mode="lines+markers",
                                     fill="tozeroy", line=dict(color=PRIMARY, width=3, shape="spline"),
                                     fillcolor="rgba(27,67,50,0.08)"))
            fig.add_trace(go.Scatter(x=daily["day"], y=daily["cum_co2"], name="CO₂, кг", mode="lines+markers",
                                     line=dict(color=BLUE, width=2, dash="dot", shape="spline")))
            fig.update_layout(hovermode="x unified")
            st.plotly_chart(style_fig(fig, 320, "Накопленный эко-эффект"), width="stretch", config=PLOTLY_CONFIG,
                            key="eco_chart")
    with c2:
        section("Достижения")
        boxes = int(done["is_surprise_box"].sum()) if not done.empty else 0
        achievements = [
            ("", "Первый спасённый заказ", stats["orders_completed"] >= 1),
            ("", "Охотник за Magic Box", boxes >= 1),
            ("", "5 кг спасённой еды", stats["rescued_kg"] >= 5),
            ("", "10 кг CO₂ предотвращено", stats["co2_kg"] >= 10),
            ("", "Сэкономлено 10 000 ₸", stats["saved_kzt"] >= 10_000),
            ("", "10 заказов", stats["orders_completed"] >= 10),
        ]
        render_html(
            "<div class='fs-card' style='padding:6px 16px'>"
            + "".join(
                f"<div class='fs-list-row'><span class='{'' if ok else 'off'}'>{esc(title)}</span>"
                f"<span class='{'' if ok else 'off'}' style='font-size:.8rem'>{'Получено' if ok else 'Впереди'}</span></div>"
                for _, title, ok in achievements
            )
            + "</div>"
        )


def buyer_chef(user: dict) -> None:
    section("ИИ-Шеф", "Рецепты из того, что вы забронировали или положили в корзину — ничего не пропадёт")
    market = get_marketplace_df()
    active = get_bookings_df(buyer_id=user["id"], status=BOOKING_ACTIVE)
    cart = st.session_state.get("cart", {})
    from_bookings = active["product_name"].tolist() if not active.empty else []
    from_cart = market[market["id"].isin(cart.keys())]["name"].tolist() if cart and not market.empty else []
    options = sorted(set(from_bookings + from_cart + (market["name"].tolist() if not market.empty else [])))
    default = list(dict.fromkeys(from_bookings + from_cart))

    c1, c2 = st.columns([3, 1], vertical_alignment="bottom")
    picked = c1.multiselect("Продукты для рецептов", options, default=default, key="chef_products",
                            placeholder="Выберите продукты")
    extra = st.text_input("Что ещё есть дома? (необязательно)", placeholder="яйца, рис, сметана", key="chef_extra")
    if c2.button("Придумать рецепты", type="primary", width="stretch", disabled=not picked):
        items = picked + [x.strip() for x in extra.split(",") if x.strip()]
        with st.spinner("ИИ-Шеф колдует над рецептами…"):
            st.session_state.chef_result = generate_recipes(items, api_key=get_api_key())
    if not default:
        st.caption("Забронируйте товары или добавьте их в корзину — ИИ-Шеф подставит их автоматически.")

    res = st.session_state.get("chef_result")
    if res:
        with st.container(border=True):
            src = f"Gemini · `{res['model']}`" if res.get("source") == "gemini" else "офлайн-шаблоны"
            st.caption(f"Источник: {src}")
            st.markdown(res["text"])
    else:
        empty_state("", "Рецепты появятся здесь", "Выберите продукты и нажмите «Придумать рецепты».")

    with st.expander("Чат с ИИ-Шефом: найти скидки рядом и спросить совет"):
        render_chat(
            user,
            "chat_buyer",
            "Привет! Я **ИИ-Шеф FoodSave**. Найду скидки рядом с вами в Алматы и подскажу, что приготовить.",
            ["Где скидки рядом с Арбатом в 3 км?", "Что приготовить из моих броней?"],
            "Например: сюрприз-боксы возле КазНУ",
        )


def render_buyer(user: dict, page: str) -> None:
    buyer_alerts(user)
    if page == BUYER_PAGES[0]:
        buyer_marketplace(user)
    elif page == BUYER_PAGES[1]:
        buyer_map(user)
    elif page == BUYER_PAGES[2]:
        buyer_bookings(user)
    elif page == BUYER_PAGES[3]:
        buyer_eco(user)
    else:
        buyer_chef(user)


# ======================================================================================
# ADMIN
# ======================================================================================
def admin_analytics() -> None:
    pm = get_platform_metrics()
    hero("Платформа FoodSave · Алматы", "Глобальная ESG-аналитика по всем заведениям и покупателям города.", "",
         chips=[f"{pm['shops']} заведений", f"{pm['buyers']} покупателей",
                f"{pm['pending_shops']} ждут верификации"])
    kpi_row(
        [
            ("", "Спасено еды", f"{fmt_num(pm['rescued_kg'], 1)} кг", f"{pm['bookings_completed']} выданных заказов",
             "success"),
            ("", "Выручка партнёров", fmt_kzt(pm["partner_revenue"]), f"GMV платформы {fmt_kzt(pm['platform_gmv'])}",
             "info"),
            ("", "CO₂ предотвращено", f"{fmt_num(pm['co2_kg'], 1)} кг", "1 кг еды ≈ 2.5 кг CO₂", "success"),
            ("", "Бронирования", str(pm["bookings_total"]), f"активных: {pm['bookings_active']}", "warning"),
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
            fig.add_trace(go.Bar(y=by_shop["shop"], x=by_shop["revenue"], orientation="h", name="Выручка",
                                 marker_color=PRIMARY, hovertemplate="%{y}: %{x:,.0f} ₸<extra></extra>"))
            fig.add_trace(go.Bar(y=by_shop["shop"], x=by_shop["waste_cost"], orientation="h", name="Списания",
                                 marker_color=RED, hovertemplate="%{y}: %{x:,.0f} ₸<extra></extra>"))
            fig.update_layout(barmode="group", xaxis_tickformat=",.0f")
            st.plotly_chart(style_fig(fig, 360, "Выручка и списания партнёров · 30 дней, ₸", legend_bottom=True),
                            width="stretch", config=PLOTLY_CONFIG, key="adm_rev")
    with c2:
        all_shops = [s for s in shops.values() if s.get("latitude")]
        st.plotly_chart(almaty_map(all_shops, height=360, center=(43.2550, 76.9050), zoom=10.9), width="stretch",
                        config=PLOTLY_CONFIG, key="adm_map")

    c3, c4 = st.columns(2, gap="large")
    with c3:
        section("Топ заведений")
        if pm["top_shops"].empty:
            empty_state("", "Пока нет выданных заказов", "Рейтинг появится после первых выдач.")
        else:
            st.dataframe(pm["top_shops"], hide_index=True, width="stretch", column_config={
                "shop_name": "Заведение", "orders": "Заказов",
                "revenue": st.column_config.NumberColumn("Выручка, ₸", format="localized"),
                "rescued_kg": st.column_config.NumberColumn("Спасено, кг", format="%.1f"),
            })
    with c4:
        section("Топ покупателей")
        if pm["top_buyers"].empty:
            empty_state("", "Пока нет активных покупателей", "Рейтинг появится после первых выдач.")
        else:
            st.dataframe(pm["top_buyers"], hide_index=True, width="stretch", column_config={
                "buyer_name": "Покупатель", "orders": "Заказов",
                "spent": st.column_config.NumberColumn("Потрачено, ₸", format="localized"),
                "rescued_kg": st.column_config.NumberColumn("Спасено, кг", format="%.1f"),
            })


def admin_users(admin: dict) -> None:
    section("Верификация заведений")
    users = list_users_df()
    pending = users[(users["role"] == ROLE_SHOP) & (~users["is_verified"])] if not users.empty else users
    if pending.empty:
        st.success("Все заведения проверены ")
    for _, u in pending.iterrows():
        c1, c2, c3 = st.columns([3, 1, 1], vertical_alignment="center")
        c1.markdown(f"**{u['display_name']}** · {u['address'] or 'адрес не указан'} · {u['phone'] or '—'}  \n"
                    f"{u['working_hours'] or '—'} · зарегистрирован {_ts(u['created_at'])}")
        if c2.button("Верифицировать", key=f"ver_{u['id']}", type="primary", width="stretch"):
            set_user_verified(int(u["id"]), True)
            st.toast(f"{u['display_name']} верифицирован")
            st.rerun()
        if c3.button("Заблокировать", key=f"blk_{u['id']}", width="stretch"):
            set_user_active(int(u["id"]), False)
            st.rerun()

    section("Все пользователи", "Отметьте флажки и сохраните — администратора заблокировать нельзя")
    role_filter = st.segmented_control("Роль", ["Все", "Заведения", "Покупатели", "Админы"], default="Все",
                                       key="adm_role") or "Все"
    role_map = {"Заведения": ROLE_SHOP, "Покупатели": ROLE_BUYER, "Админы": ROLE_ADMIN}
    view = users if role_filter == "Все" else users[users["role"] == role_map[role_filter]]
    cols = ["id", "display_name", "role", "is_verified", "is_active", "username", "email", "phone", "eco_points",
            "address", "created_at"]
    edited = st.data_editor(
        view[cols], hide_index=True, width="stretch", key="users_editor",
        disabled=[c for c in cols if c not in ("is_verified", "is_active")],
        column_config={
            "id": st.column_config.NumberColumn("ID", width="small"), "username": "Логин",
            "display_name": "Имя / заведение",
            "role": st.column_config.SelectboxColumn("Роль", options=[ROLE_ADMIN, ROLE_SHOP, ROLE_BUYER]),
            "email": "E-mail", "phone": "Телефон", "address": "Адрес", "eco_points": "Эко-баллы",
            "is_verified": st.column_config.CheckboxColumn("Верифицирован"),
            "is_active": st.column_config.CheckboxColumn("Активен"),
            "created_at": st.column_config.DatetimeColumn("Создан", format="DD.MM.YYYY"),
        },
    )
    if st.button("Сохранить изменения", type="primary"):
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
        st.toast(f"Изменений сохранено: {changes}")
        st.rerun()


def admin_transactions() -> None:
    section("Все бронирования")
    bookings = get_bookings_df()
    status = st.segmented_control("Статус", ["Все", "Активные", "Выданные", "Отменённые"], default="Все",
                                  key="adm_bk") or "Все"
    smap = {"Активные": BOOKING_ACTIVE, "Выданные": BOOKING_COMPLETED, "Отменённые": BOOKING_CANCELLED}
    view = bookings if status == "Все" or bookings.empty else bookings[bookings["status"] == smap[status]]
    if view.empty:
        empty_state("", "Бронирований нет", "Здесь появятся все брони покупателей Алматы.")
    else:
        st.dataframe(
            view[["display_code", "status", "buyer_name", "shop_name", "product_name", "quantity", "total_price",
                  "saved_kzt", "weight_kg", "created_at", "completed_at"]],
            hide_index=True, width="stretch",
            column_config={
                "display_code": "Код", "status": "Статус", "buyer_name": "Покупатель", "shop_name": "Заведение",
                "product_name": "Товар", "quantity": "Кол-во",
                "total_price": st.column_config.NumberColumn("Сумма, ₸", format="localized"),
                "saved_kzt": st.column_config.NumberColumn("Экономия, ₸", format="localized"),
                "weight_kg": st.column_config.NumberColumn("Вес, кг", format="%.2f"),
                "created_at": st.column_config.DatetimeColumn("Создана", format="DD.MM.YYYY HH:mm"),
                "completed_at": st.column_config.DatetimeColumn("Выдана", format="DD.MM.YYYY HH:mm"),
            },
        )
    section("Транзакции партнёров (продажи и списания, 7 дней)")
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
                "date": st.column_config.DateColumn("Дата", format="DD.MM.YYYY"), "shop": "Заведение",
                "product_name": "Товар", "quantity_sold": "Продано", "waste_quantity": "Списано",
                "revenue": st.column_config.NumberColumn("Выручка, ₸", format="localized"),
                "waste_cost": st.column_config.NumberColumn("Потери, ₸", format="localized"),
            },
        )


def admin_ml_reports() -> None:
    section("Глобальный пересчёт ML-прогнозов", "Переобучает модели спроса для всех товаров всех заведений")
    if st.button("Пересчитать прогнозы для всего Алматы", type="primary"):
        clear_forecast_cache()
        with st.spinner("Обучаем RandomForest для каждого товара…"):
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
        st.success(f"Готово: {len(fdf)} товаров за {st.session_state.ml_time:.1f} с.")
        kpi_row(
            [
                ("", "Товаров в прогнозе", str(len(fdf)), f"{len(summary)} заведений", "info"),
                ("", "Высокий риск", str(int(summary["high_risk"].sum())), "товаров по городу", "danger"),
                ("", "Потенциальные потери", fmt_kzt(summary["potential_waste_kzt"].sum()), "если не уценить",
                 "warning"),
            ]
        )
        st.dataframe(summary, hide_index=True, width="stretch", column_config={
            "shop": "Заведение", "products": "Товаров", "high_risk": "Высокий риск",
            "potential_waste_kzt": st.column_config.NumberColumn("Потенц. потери, ₸", format="localized"),
            "demand_7d": st.column_config.NumberColumn("Спрос 7 дн., шт.", format="%.0f"),
        })
        st.download_button("Прогноз по всем товарам (CSV)", fdf.to_csv(index=False).encode("utf-8-sig"),
                           "foodsave_forecast_almaty.csv", "text/csv")

    section("Экспорт отчётов в CSV")
    users = list_users_df()
    bookings = get_bookings_df()
    sales = get_sales_history_df()
    pm = get_platform_metrics()
    c1, c2, c3, c4 = st.columns(4)
    c1.download_button("Пользователи", users.to_csv(index=False).encode("utf-8-sig"), "foodsave_users.csv",
                       "text/csv", width="stretch")
    c2.download_button("Бронирования", bookings.to_csv(index=False).encode("utf-8-sig"),
                       "foodsave_bookings.csv", "text/csv", width="stretch")
    c3.download_button("Продажи", sales.to_csv(index=False).encode("utf-8-sig"), "foodsave_sales.csv",
                       "text/csv", width="stretch")
    esg = pd.DataFrame([{k: v for k, v in pm.items() if not isinstance(v, pd.DataFrame)}])
    c4.download_button("ESG-сводка", esg.to_csv(index=False).encode("utf-8-sig"), "foodsave_esg_summary.csv",
                       "text/csv", width="stretch")

    st.divider()
    with st.expander("Сброс демо-данных"):
        st.warning("Удалит всех пользователей, товары и брони и создаст демо-набор Алматы заново.")
        if st.button("Пересоздать демо-данные"):
            seed_database(days=90, force=True)
            clear_forecast_cache()
            logout()
            st.rerun()


def render_admin(user: dict, page: str) -> None:
    if page == ADMIN_PAGES[0]:
        admin_analytics()
    elif page == ADMIN_PAGES[1]:
        admin_users(user)
    elif page == ADMIN_PAGES[2]:
        admin_transactions()
    else:
        admin_ml_reports()


# ======================================================================================
# Entry point
# ======================================================================================
def main() -> None:
    if _bootstrap() and not st.session_state.get("seed_toast"):
        st.toast("Создан демо-набор: 5 заведений Алматы, цены в ₸")
        st.session_state.seed_toast = True

    user = current_user()
    page = render_sidebar(user)
    if not user:
        render_auth_screen()
        return
    if user["role"] == ROLE_SHOP:
        render_shop(user, page)
    elif user["role"] == ROLE_BUYER:
        render_buyer(user, page)
    else:
        render_admin(user, page)


main()
