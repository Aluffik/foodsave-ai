"""FoodSave AI — Streamlit MVP for demand forecasting, shelf-life control, and waste reduction."""

from __future__ import annotations

import os
from datetime import date

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from dotenv import load_dotenv

from ai_agent import MODEL_NAME, run_agent_turn
from database import (
    add_new_product,
    apply_product_discount,
    get_all_products_df,
    get_sales_history_df,
    get_waste_summary_metrics,
    import_csv_data,
    init_db,
    record_sale_or_supply,
    update_product_inventory,
)
from ml_model import build_inventory_forecast_df
from seed_data import seed_database, seed_if_empty

load_dotenv()

st.set_page_config(
    page_title="FoodSave AI — Умное управление запасами",
    page_icon="🥬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Inject clean styling for metric cards and badges
st.markdown(
    """
    <style>
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2rem;
    }
    div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 14px 16px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    .hero-banner {
        background: linear-gradient(135deg, #0f766e 0%, #15803d 100%);
        color: white;
        padding: 18px 24px;
        border-radius: 14px;
        margin-bottom: 18px;
    }
    .hero-banner h1 {
        margin: 0;
        font-size: 1.8rem;
        font-weight: 700;
    }
    .hero-banner p {
        margin: 4px 0 0 0;
        opacity: 0.92;
        font-size: 0.96rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _initialize_app() -> None:
    """Initialize database tables, seed demo data if empty, and set session state."""
    init_db()
    if seed_if_empty():
        st.toast("База данных автоматически заполнена демо-данными (90 дней).", icon="✅")

    if "chat_messages" not in st.session_state:
        st.session_state.chat_messages = [
            {
                "role": "assistant",
                "content": (
                    "Привет! Я **FoodSave Assistant** на базе `gemini-2.5-flash`. "
                    "Могу проверить истекающие товары, рассчитать 7-дневный прогноз спроса, "
                    "показать статистику потерь и применить скидки в базе данных. Чем помочь?"
                ),
                "tool_calls": [],
            }
        ]


def _style_risk_badge(val: str) -> str:
    if val == "Высокий":
        return "background-color: #fee2e2; color: #991b1b; font-weight: 600;"
    if val == "Средний":
        return "background-color: #fef3c7; color: #92400e; font-weight: 600;"
    return "background-color: #dcfce7; color: #166534; font-weight: 600;"


def _render_sidebar(forecast_df: pd.DataFrame) -> tuple[list[str], int, str]:
    """Render sidebar navigation/filters, live status, and API key settings."""
    with st.sidebar:
        st.markdown("## 🥬 FoodSave AI")
        st.caption("Прогнозирование спроса • Контроль сроков • Сокращение отходов")
        st.divider()

        all_categories = (
            sorted(forecast_df["category"].unique().tolist())
            if not forecast_df.empty
            else ["Молочка", "Выпечка", "Овощи", "Мясо"]
        )
        selected_categories = st.multiselect(
            "Категории товаров",
            options=all_categories,
            default=all_categories,
        )
        history_days = st.select_slider(
            "Глубина аналитики (дней)",
            options=[14, 30, 60, 90],
            value=90,
        )

        st.divider()
        st.markdown("### ⚡ Оперативная сводка")
        if not forecast_df.empty:
            high_risk = int((forecast_df["waste_risk_level"] == "Высокий").sum())
            expiring_soon = int((forecast_df["expiry_days_left"] <= 2).sum())
            discounted = int((forecast_df["discount_percent"] > 0).sum())
            st.write(f"• Товаров в каталоге: **{len(forecast_df)}**")
            st.write(f"• Высокий риск списания: **{high_risk}**")
            st.write(f"• Истекает ≤ 2 дней: **{expiring_soon}**")
            st.write(f"• Активные скидки: **{discounted}**")

        st.divider()
        st.markdown("### 🤖 Настройки ИИ-агента")
        load_dotenv(override=True)
        env_key = os.getenv("GEMINI_API_KEY", "")
        default_key = "" if env_key == "your_gemini_api_key_here" else env_key
        api_key_input = st.text_input(
            "Gemini API Key",
            value=default_key,
            type="password",
            help=f"Используется модель {MODEL_NAME}. Можно задать в .env или здесь.",
        )

        st.divider()
        if st.button("🔄 Сбросить демо-данные (90 дней)", width="stretch"):
            seed_database(days=90, force=True)
            st.success("Демо-данные перегенерированы.")
            st.rerun()

    return selected_categories, int(history_days), api_key_input


def _render_dashboard_tab(
    forecast_df: pd.DataFrame,
    sales_df: pd.DataFrame,
    selected_categories: list[str],
    history_days: int,
) -> None:
    """Render Tab 1: Analytics Dashboard with KPI cards and interactive Plotly charts."""
    summary = get_waste_summary_metrics()

    filtered_sales = (
        sales_df[sales_df["category"].isin(selected_categories)]
        if not sales_df.empty and selected_categories
        else sales_df
    )
    filtered_forecast = (
        forecast_df[forecast_df["category"].isin(selected_categories)]
        if not forecast_df.empty and selected_categories
        else forecast_df
    )

    if not filtered_sales.empty:
        rev = float(filtered_sales["revenue"].sum())
        sold = float(filtered_sales["quantity_sold"].sum())
        waste_units = float(filtered_sales["waste_quantity"].sum())
        waste_cost = float(filtered_sales["waste_cost"].sum())
        waste_pct = (waste_units / (sold + waste_units) * 100.0) if (sold + waste_units) > 0 else 0.0
    else:
        rev = summary["total_revenue"]
        waste_units = summary["total_waste_units"]
        waste_cost = summary["total_waste_cost"]
        waste_pct = summary["waste_rate_pct"]

    potential_waste_cost = (
        float(filtered_forecast["potential_waste_cost"].sum())
        if not filtered_forecast.empty
        else 0.0
    )
    high_risk_cnt = (
        int((filtered_forecast["waste_risk_level"] == "Высокий").sum())
        if not filtered_forecast.empty
        else 0
    )

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        label=f"Выручка ({history_days} дн.)",
        value=f"{rev:,.0f} ₽".replace(",", " "),
        delta="Активные категории",
    )
    c2.metric(
        label="Объем списаний",
        value=f"{waste_units:,.0f} шт/кг".replace(",", " "),
        delta=f"{waste_pct:.1f}% потерь ({waste_cost:,.0f} ₽)".replace(",", " "),
        delta_color="inverse",
    )
    c3.metric(
        label="Предотвращенные потери",
        value=f"{summary['prevented_losses_cost']:,.0f} ₽".replace(",", " "),
        delta=f"Скидок активно: {summary['active_discounts_count']}",
    )
    c4.metric(
        label="Потенциальный риск сейчас",
        value=f"{potential_waste_cost:,.0f} ₽".replace(",", " "),
        delta=f"{high_risk_cnt} товаров в зоне высокого риска",
        delta_color="inverse" if high_risk_cnt > 0 else "normal",
    )

    st.markdown("")
    if filtered_sales.empty:
        st.info("Нет данных о продажах для выбранных фильтров.")
        return

    daily_agg = (
        filtered_sales.groupby("date", as_index=False)[["quantity_sold", "waste_quantity", "revenue"]]
        .sum()
        .sort_values("date")
    )

    fig_trend = go.Figure()
    fig_trend.add_trace(
        go.Scatter(
            x=daily_agg["date"],
            y=daily_agg["quantity_sold"],
            name="Продажи (шт/кг)",
            mode="lines",
            fill="tozeroy",
            line=dict(color="#0f766e", width=2.5),
            fillcolor="rgba(15, 118, 110, 0.14)",
        )
    )
    fig_trend.add_trace(
        go.Bar(
            x=daily_agg["date"],
            y=daily_agg["waste_quantity"],
            name="Списания (шт/кг)",
            marker_color="rgba(220, 38, 38, 0.72)",
        )
    )
    fig_trend.update_layout(
        title=f"Динамика продаж и списаний за последние {history_days} дней",
        xaxis_title="Дата",
        yaxis_title="Количество (шт/кг)",
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=370,
        margin=dict(l=20, r=20, t=55, b=20),
    )
    st.plotly_chart(fig_trend, width="stretch")

    col_left, col_right = st.columns(2)
    with col_left:
        cat_agg = (
            filtered_sales.groupby("category", as_index=False)[["revenue", "waste_cost"]]
            .sum()
            .sort_values("revenue", ascending=False)
        )
        fig_cat = px.bar(
            cat_agg,
            x="category",
            y=["revenue", "waste_cost"],
            barmode="group",
            title="Выручка и списания по категориям",
            labels={"value": "Сумма (₽)", "category": "Категория", "variable": "Показатель"},
            color_discrete_map={"revenue": "#16a34a", "waste_cost": "#ef4444"},
            height=350,
        )
        fig_cat.for_each_trace(
            lambda t: t.update(
                name="Выручка" if t.name == "revenue" else "Потери от списаний"
            )
        )
        fig_cat.update_layout(
            title_font_size=15,
            legend_title_text="",
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-0.18,
                xanchor="center",
                x=0.5,
            ),
            margin=dict(l=20, r=20, t=50, b=55),
        )
        st.plotly_chart(fig_cat, width="stretch")

    with col_right:
        if not filtered_forecast.empty:
            top_risk = (
                filtered_forecast[filtered_forecast["potential_waste_cost"] > 0]
                .sort_values("potential_waste_cost", ascending=True)
                .tail(8)
            )
            if not top_risk.empty:
                fig_risk = px.bar(
                    top_risk,
                    x="potential_waste_cost",
                    y="name",
                    color="waste_risk_level",
                    orientation="h",
                    title="Топ товаров по риску списания (₽)",
                    labels={
                        "potential_waste_cost": "Потенциальные потери (₽)",
                        "name": "Товар",
                        "waste_risk_level": "Риск",
                    },
                    color_discrete_map={
                        "Высокий": "#dc2626",
                        "Средний": "#f59e0b",
                        "Низкий": "#16a34a",
                    },
                    height=350,
                )
                fig_risk.update_layout(margin=dict(l=20, r=20, t=50, b=20))
                st.plotly_chart(fig_risk, width="stretch")
            else:
                st.success("🎉 Отлично! Нет товаров с прогнозируемым риском списания.")


def _render_forecast_tab(
    forecast_df: pd.DataFrame,
    daily_curves: dict[str, list[dict]],
    sales_df: pd.DataFrame,
    selected_categories: list[str],
) -> None:
    """Render Tab 2: ML Demand Forecast table, curves, and inventory controls."""
    if forecast_df.empty:
        st.info("Каталог товаров пуст.")
        return

    filtered = (
        forecast_df[forecast_df["category"].isin(selected_categories)]
        if selected_categories
        else forecast_df
    )

    col_f1, col_f2 = st.columns([2, 1])
    with col_f1:
        risk_filter = st.radio(
            "Фильтр по уровню риска списания",
            options=["Все", "Высокий", "Средний", "Низкий"],
            horizontal=True,
        )
    with col_f2:
        high_risk_items = filtered[filtered["waste_risk_level"] == "Высокий"]
        if not high_risk_items.empty:
            if st.button(
                f"🏷️ Скидка 30% на все High-Risk ({len(high_risk_items)})",
                type="primary",
                width="stretch",
            ):
                for p_name in high_risk_items["name"].tolist():
                    apply_product_discount(p_name, 30)
                st.success("Скидка 30% применена ко всем товарам высокого риска!")
                st.rerun()

    if risk_filter != "Все":
        filtered = filtered[filtered["waste_risk_level"] == risk_filter]

    display_df = filtered[
        [
            "name",
            "category",
            "unit_price",
            "discount_percent",
            "current_stock",
            "expiry_days_left",
            "predicted_7d_demand",
            "potential_waste_units",
            "waste_risk_level",
            "recommended_action",
        ]
    ].rename(
        columns={
            "name": "Товар",
            "category": "Категория",
            "unit_price": "Цена (₽)",
            "discount_percent": "Скидка (%)",
            "current_stock": "Остаток",
            "expiry_days_left": "Срок (дн.)",
            "predicted_7d_demand": "Прогноз 7 дн.",
            "potential_waste_units": "Риск списания (шт)",
            "waste_risk_level": "Уровень риска",
            "recommended_action": "Рекомендация ML",
        }
    )

    styled = display_df.style.map(_style_risk_badge, subset=["Уровень риска"]).format(
        {
            "Цена (₽)": "{:.2f}",
            "Остаток": "{:.1f}",
            "Прогноз 7 дн.": "{:.1f}",
            "Риск списания (шт)": "{:.1f}",
        }
    )
    st.dataframe(styled, width="stretch", hide_index=True, height=400)

    st.divider()
    col_chart, col_edit = st.columns([3, 2])

    product_names = filtered["name"].tolist() if not filtered.empty else forecast_df["name"].tolist()
    with col_chart:
        st.markdown("#### 📈 Прогноз спроса по товару (21 день факт + 7 дней ML)")
        selected_product = st.selectbox("Выберите товар для анализа", options=product_names)
        p_hist = sales_df[sales_df["product_name"] == selected_product].tail(21)
        p_curve = pd.DataFrame(daily_curves.get(selected_product, []))

        fig_fc = go.Figure()
        if not p_hist.empty:
            fig_fc.add_trace(
                go.Scatter(
                    x=p_hist["date"],
                    y=p_hist["quantity_sold"],
                    name="Факт продаж",
                    mode="lines+markers",
                    line=dict(color="#2563eb", width=2),
                )
            )
        if not p_curve.empty:
            p_curve["date"] = pd.to_datetime(p_curve["date"])
            fig_fc.add_trace(
                go.Scatter(
                    x=p_curve["date"],
                    y=p_curve["predicted_demand"],
                    name="ML-прогноз (7 дней)",
                    mode="lines+markers",
                    line=dict(color="#16a34a", width=2.5, dash="dash"),
                )
            )
        fig_fc.update_layout(
            xaxis_title="Дата",
            yaxis_title="Спрос (шт/кг)",
            hovermode="x unified",
            height=320,
            margin=dict(l=20, r=20, t=25, b=20),
        )
        st.plotly_chart(fig_fc, width="stretch")

    with col_edit:
        st.markdown("#### 🛠️ Ручная корректировка остатка и цены")
        row = forecast_df[forecast_df["name"] == selected_product].iloc[0]
        with st.form("manual_adjust_form"):
            new_stock = st.number_input(
                "Текущий остаток (шт/кг)",
                min_value=0.0,
                max_value=5000.0,
                value=float(row["current_stock"]),
                step=1.0,
            )
            new_expiry = st.number_input(
                "Осталось дней годности",
                min_value=0,
                max_value=365,
                value=int(row["expiry_days_left"]),
                step=1,
            )
            new_discount = st.slider(
                "Скидка (%)",
                min_value=0,
                max_value=80,
                value=int(row["discount_percent"]),
                step=5,
            )
            submitted = st.form_submit_button("💾 Сохранить изменения", width="stretch")
            if submitted:
                update_product_inventory(
                    product_id=int(row["id"]),
                    current_stock=new_stock,
                    expiry_days_left=int(new_expiry),
                    discount_percent=int(new_discount),
                )
                st.success(f"Параметры товара «{selected_product}» обновлены!")
                st.rerun()


def _render_agent_tab(api_key: str) -> None:
    """Render Tab 3: FoodSave Assistant AI Chat with Gemini Function Calling."""
    top_l, top_r = st.columns([4, 1])
    with top_l:
        st.markdown(
            f"Задавайте вопросы на естественном языке — агент (`{MODEL_NAME}`) "
            "самостоятельно вызывает инструменты аналитики и обновляет скидки в базе данных."
        )
    with top_r:
        if st.button("🧹 Очистить чат", width="stretch"):
            st.session_state.chat_messages = st.session_state.chat_messages[:1]
            st.rerun()

    st.caption("Быстрые запросы:")
    q_cols = st.columns(4)
    quick_prompts = [
        "Какие товары скоро испортятся и что с ними делать?",
        "Сделай скидку 30% на товары с высоким риском списания",
        "Покажи прогноз спроса на Багет французский",
        "Какова общая статистика потерь и сэкономленных средств?",
    ]
    triggered_prompt = None
    for idx, q_text in enumerate(quick_prompts):
        if q_cols[idx].button(q_text, key=f"quick_prompt_{idx}", width="stretch"):
            triggered_prompt = q_text

    for msg in st.session_state.chat_messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("tool_calls"):
                with st.expander(f"🔧 Вызванные инструменты ({len(msg['tool_calls'])})"):
                    for tc in msg["tool_calls"]:
                        st.markdown(f"**`{tc['tool']}`** — аргументы: `{tc['args']}`")
                        st.json(tc["result"], expanded=False)

    user_input = st.chat_input("Напишите запрос агенту FoodSave AI...")
    active_prompt = triggered_prompt or user_input

    if active_prompt:
        st.session_state.chat_messages.append({"role": "user", "content": active_prompt})
        with st.chat_message("user"):
            st.markdown(active_prompt)

        with st.chat_message("assistant"):
            with st.spinner("FoodSave Assistant анализирует данные..."):
                result = run_agent_turn(
                    user_message=active_prompt,
                    chat_history=st.session_state.chat_messages[:-1],
                    api_key=api_key,
                )
            st.markdown(result["reply"])
            if result.get("tool_calls"):
                with st.expander(f"🔧 Вызванные инструменты ({len(result['tool_calls'])})"):
                    for tc in result["tool_calls"]:
                        st.markdown(f"**`{tc['tool']}`** — аргументы: `{tc['args']}`")
                        st.json(tc["result"], expanded=False)

        st.session_state.chat_messages.append(
            {
                "role": "assistant",
                "content": result["reply"],
                "tool_calls": result.get("tool_calls", []),
            }
        )
        if any(tc["tool"] == "apply_discount" for tc in result.get("tool_calls", [])):
            st.toast("База данных обновлена ИИ-агентом!", icon="🏷️")


def _render_data_input_tab() -> None:
    """Render Tab 4: Manual entry forms and CSV import."""
    products_df = get_all_products_df()
    product_names = products_df["name"].tolist() if not products_df.empty else []

    col_manual, col_csv = st.columns(2)

    with col_manual:
        st.markdown("### ✍️ Добавить продажи / списания / поставку")
        if product_names:
            with st.form("sale_supply_form"):
                p_name = st.selectbox("Товар", options=product_names)
                entry_date = st.date_input("Дата операции", value=date.today())
                c1, c2, c3 = st.columns(3)
                qty_sold = c1.number_input("Продано", min_value=0.0, value=5.0, step=1.0)
                qty_waste = c2.number_input("Списано", min_value=0.0, value=0.0, step=1.0)
                qty_supply = c3.number_input("Поставка (+)", min_value=0.0, value=0.0, step=1.0)
                update_expiry = st.checkbox("Обновить срок годности после поставки")
                new_expiry = st.number_input(
                    "Новый срок годности (дней)", min_value=1, max_value=180, value=5
                )
                if st.form_submit_button("💾 Записать операцию", width="stretch"):
                    res = record_sale_or_supply(
                        product_name=p_name,
                        entry_date=entry_date,
                        quantity_sold=qty_sold,
                        waste_quantity=qty_waste,
                        supply_quantity=qty_supply,
                        expiry_days_left=int(new_expiry) if update_expiry else None,
                    )
                    st.success(
                        f"Операция сохранена для «{res['product_name']}». Новый остаток: {res['new_stock']}."
                    )
                    st.rerun()

        st.markdown("### ➕ Добавить новый товар в каталог")
        with st.form("new_product_form"):
            new_name = st.text_input("Название товара", placeholder="Например: Сметана 20% 300г")
            nc1, nc2 = st.columns(2)
            new_cat = nc1.selectbox("Категория", ["Молочка", "Выпечка", "Овощи", "Мясо", "Прочее"])
            new_price = nc2.number_input("Цена (₽)", min_value=1.0, value=120.0, step=5.0)
            nc3, nc4 = st.columns(2)
            init_stock = nc3.number_input("Начальный остаток", min_value=0.0, value=20.0, step=1.0)
            init_exp = nc4.number_input("Срок годности (дн.)", min_value=1, value=5, step=1)
            if st.form_submit_button("➕ Создать товар", width="stretch"):
                try:
                    created = add_new_product(
                        name=new_name,
                        category=new_cat,
                        unit_price=new_price,
                        current_stock=init_stock,
                        expiry_days_left=int(init_exp),
                    )
                    st.success(f"Товар «{created['name']}» добавлен в базу данных.")
                    st.rerun()
                except ValueError as err:
                    st.error(str(err))

    with col_csv:
        st.markdown("### 📄 Массовая загрузка данных из CSV")
        st.write(
            "Загрузите CSV-файл с колонками `product_name`, `date`, `quantity_sold`, `waste_quantity` "
            "(опционально `category`, `unit_price`, `current_stock`, `expiry_days_left`)."
        )

        sample_df = pd.DataFrame(
            [
                {
                    "product_name": "Молоко 3.2% 1л",
                    "date": date.today().isoformat(),
                    "quantity_sold": 19,
                    "waste_quantity": 1,
                },
                {
                    "product_name": "Багет французский",
                    "date": date.today().isoformat(),
                    "quantity_sold": 15,
                    "waste_quantity": 2,
                },
            ]
        )
        st.download_button(
            "⬇️ Скачать шаблон CSV",
            data=sample_df.to_csv(index=False).encode("utf-8"),
            file_name="foodsave_template.csv",
            mime="text/csv",
            width="stretch",
        )

        uploaded_file = st.file_uploader("Выберите CSV-файл", type=["csv"])
        if uploaded_file is not None:
            try:
                csv_df = pd.read_csv(uploaded_file)
                st.write("Предпросмотр загруженного файла:")
                st.dataframe(csv_df.head(10), width="stretch", hide_index=True)
                if st.button("🚀 Импортировать в базу данных", type="primary", width="stretch"):
                    stats = import_csv_data(csv_df)
                    st.success(
                        f"Импорт завершен: добавлено строк — {stats['inserted_rows']}, "
                        f"обновлено — {stats['updated_rows']}, создано новых товаров — {stats['created_products']}."
                    )
                    st.rerun()
            except Exception as exc:
                st.error(f"Ошибка при чтении или импорте CSV: {exc}")


def main() -> None:
    """Main Streamlit application entry point."""
    _initialize_app()

    forecast_df, daily_curves = build_inventory_forecast_df()
    selected_categories, history_days, api_key = _render_sidebar(forecast_df)
    sales_df = get_sales_history_df(days=history_days)

    st.markdown(
        """
        <div class="hero-banner">
            <h1>🥬 FoodSave AI</h1>
            <p>Интеллектуальная платформа прогнозирования спроса, контроля сроков годности и сокращения пищевых отходов</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "📊 Дашборд аналитики",
            "📦 Прогноз и управление запасами",
            "🤖 ИИ-Агент FoodSave",
            "📥 Ввод данных / Загрузка CSV",
        ]
    )

    with tab1:
        _render_dashboard_tab(forecast_df, sales_df, selected_categories, history_days)
    with tab2:
        _render_forecast_tab(forecast_df, daily_curves, sales_df, selected_categories)
    with tab3:
        _render_agent_tab(api_key)
    with tab4:
        _render_data_input_tab()


if __name__ == "__main__":
    main()
