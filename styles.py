"""Visual design system for FoodSave AI — Almaty Edition (CSS, HTML components, Plotly theme)."""

from __future__ import annotations

import html
from datetime import date, datetime
from typing import Any

import streamlit as st

PRIMARY = "#10B981"
PRIMARY_DARK = "#059669"
BLUE = "#3B82F6"
AMBER = "#F59E0B"
RED = "#EF4444"
SLATE = "#0F172A"
MUTED = "#64748B"
BORDER = "#E2E8F0"
CHART_COLORS = [PRIMARY, BLUE, AMBER, RED, "#8B5CF6", "#14B8A6"]

ROLE_LABELS = {
    "admin": ("🛡️ Администратор", "info"),
    "shop": ("🏪 Партнёр", "success"),
    "buyer": ("🛍️ Покупатель", "warning"),
}

STATUS_LABELS = {
    "active": ("Активна", "warning"),
    "completed": ("Выдан", "success"),
    "cancelled": ("Отменена", "neutral"),
}

RISK_TONES = {"Высокий": "danger", "Средний": "warning", "Низкий": "success"}

CATEGORY_VISUALS: dict[str, tuple[str, str]] = {
    "Выпечка": ("🥐", "linear-gradient(135deg,#FDE68A 0%,#F59E0B 100%)"),
    "Десерты": ("🍰", "linear-gradient(135deg,#FBCFE8 0%,#F472B6 100%)"),
    "Молочка": ("🥛", "linear-gradient(135deg,#DBEAFE 0%,#60A5FA 100%)"),
    "Овощи и фрукты": ("🥬", "linear-gradient(135deg,#BBF7D0 0%,#22C55E 100%)"),
    "Овощи": ("🥬", "linear-gradient(135deg,#BBF7D0 0%,#22C55E 100%)"),
    "Мясо": ("🥩", "linear-gradient(135deg,#FECACA 0%,#F87171 100%)"),
    "Готовые блюда": ("🍲", "linear-gradient(135deg,#FED7AA 0%,#FB923C 100%)"),
    "Фермерское": ("🍯", "linear-gradient(135deg,#FEF08A 0%,#EAB308 100%)"),
    "Напитки": ("🥤", "linear-gradient(135deg,#CFFAFE 0%,#22D3EE 100%)"),
    "Сюрприз-бокс": ("🎁", "linear-gradient(135deg,#A7F3D0 0%,#10B981 55%,#047857 100%)"),
}
DEFAULT_VISUAL = ("🛒", "linear-gradient(135deg,#E2E8F0 0%,#94A3B8 100%)")


def esc(value: Any) -> str:
    """HTML-escape any user-provided value before injecting it into markup."""
    return html.escape(str(value if value is not None else ""), quote=True)


def fmt_kzt(value: float | int | None) -> str:
    """Format an amount in tenge: 1800 → «1 800 ₸»."""
    amount = int(round(float(value or 0)))
    return f"{amount:,}".replace(",", " ") + " ₸"


def fmt_num(value: float | int | None, digits: int = 0) -> str:
    """Thousands-separated number with a non-breaking space."""
    return f"{float(value or 0):,.{digits}f}".replace(",", " ")


def pickup_until(working_hours: str | None) -> str:
    """End of the pickup window from «19:00–21:30» → «21:30»."""
    if not working_hours:
        return "конца дня"
    for sep in ("–", "—", "-"):
        if sep in working_hours:
            return working_hours.split(sep)[-1].strip()
    return working_hours.strip()


def category_visual(category: str, is_box: bool = False) -> tuple[str, str]:
    """Emoji and gradient for a product category banner."""
    if is_box:
        return CATEGORY_VISUALS["Сюрприз-бокс"]
    return CATEGORY_VISUALS.get(category, DEFAULT_VISUAL)


# --------------------------------------------------------------------------------------
# Global CSS
# --------------------------------------------------------------------------------------
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap');

:root {
  --fs-primary: #10B981; --fs-primary-dark: #059669; --fs-text: #0F172A; --fs-muted: #64748B;
  --fs-border: #E2E8F0; --fs-bg: #F8FAFC; --fs-shadow: 0 4px 20px rgba(15, 23, 42, 0.05);
  --fs-shadow-hover: 0 12px 32px rgba(15, 23, 42, 0.10);
}
.stApp, .stApp button, .stApp input, .stApp textarea, .stApp label, .stApp p, .stApp li {
  font-family: 'Inter', 'Plus Jakarta Sans', system-ui, -apple-system, sans-serif;
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .fs-display {
  font-family: 'Plus Jakarta Sans', 'Inter', sans-serif; letter-spacing: -0.02em; color: var(--fs-text);
}

/* Hide Streamlit chrome, keep the sidebar toggle */
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stAppDeployButton"],
[data-testid="stMainMenu"] { display: none !important; visibility: hidden !important; }
header[data-testid="stHeader"] { background: transparent; height: 2.75rem; }
.block-container, [data-testid="stMainBlockContainer"] { padding-top: 1.6rem !important; padding-bottom: 3rem !important; max-width: 1280px; }

/* Sidebar */
section[data-testid="stSidebar"] { background: #FFFFFF; border-right: 1px solid var(--fs-border); }
section[data-testid="stSidebar"] .block-container { padding-top: 1rem; }
.fs-logo { display:flex; align-items:center; gap:12px; padding: 4px 0 6px 0; }
.fs-logo-icon { width:44px; height:44px; border-radius:14px; display:flex; align-items:center; justify-content:center;
  background: linear-gradient(135deg,#34D399,#059669); font-size:24px; box-shadow: 0 6px 16px rgba(16,185,129,.35); }
.fs-logo-title { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.2rem; color:var(--fs-text); line-height:1.1; }
.fs-logo-sub { font-size:.78rem; color:var(--fs-primary-dark); font-weight:600; letter-spacing:.06em; text-transform:uppercase; }
.fs-user { background: var(--fs-bg); border:1px solid var(--fs-border); border-radius:14px; padding:12px 14px; margin: 6px 0 4px 0; }
.fs-user-name { font-weight:700; color:var(--fs-text); font-size:.95rem; margin-bottom:6px; }
.fs-user-meta { color:var(--fs-muted); font-size:.8rem; margin-top:6px; }
section[data-testid="stSidebar"] [role="radiogroup"] label {
  padding: 8px 12px; border-radius: 10px; width: 100%; transition: background .15s ease; margin-bottom: 2px;
}
section[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: #ECFDF5; }
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: #D1FAE5; font-weight: 600; }

/* Buttons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button, .stLinkButton > a {
  border-radius: 10px !important; font-weight: 600 !important; transition: all .18s ease !important;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: #10B981 !important; border: 1px solid #10B981 !important; color: #fff !important;
  box-shadow: 0 4px 14px rgba(16,185,129,.28);
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {
  background: #059669 !important; border-color: #059669 !important; transform: translateY(-1px);
  box-shadow: 0 8px 20px rgba(5,150,105,.32);
}
.stButton > button[kind="secondary"]:hover, .stLinkButton > a:hover { border-color:#10B981 !important; color:#059669 !important; transform: translateY(-1px); }

/* Native metrics → cards */
div[data-testid="stMetric"] { background:#fff; border:1px solid var(--fs-border); border-radius:16px; padding:16px 18px; box-shadow: var(--fs-shadow); }

/* Hero */
.fs-hero { position:relative; overflow:hidden; border-radius:20px; padding:26px 30px; margin-bottom:22px; color:#fff;
  background: radial-gradient(circle at 85% 20%, rgba(255,255,255,.18) 0, transparent 40%), linear-gradient(135deg,#059669 0%,#10B981 55%,#34D399 100%);
  box-shadow: 0 10px 30px rgba(16,185,129,.25); }
.fs-hero h1 { color:#fff !important; margin:0; font-size:1.75rem; font-weight:800; padding:0; }
.fs-hero p { margin:6px 0 0 0; opacity:.92; font-size:.98rem; color:#fff; }
.fs-hero .fs-hero-chip { display:inline-block; margin-top:12px; margin-right:6px; padding:4px 12px; border-radius:999px; background:rgba(255,255,255,.18);
  font-size:.8rem; font-weight:600; backdrop-filter: blur(4px); }
.fs-hero-emoji { position:absolute; right:28px; top:50%; transform:translateY(-50%); font-size:72px; opacity:.9; }

/* Generic card */
.fs-card { background:#fff; border:1px solid var(--fs-border); border-radius:16px; box-shadow: var(--fs-shadow);
  transition: transform .2s ease, box-shadow .2s ease; }
.fs-card:hover { transform: translateY(-3px); box-shadow: var(--fs-shadow-hover); }

/* KPI */
.fs-kpi { padding:18px 20px; height:100%; min-height:122px; }
.fs-kpi-top { display:flex; align-items:center; justify-content:space-between; }
.fs-kpi-label { color:var(--fs-muted); font-size:.82rem; font-weight:600; text-transform:uppercase; letter-spacing:.04em; }
.fs-kpi-icon { width:38px; height:38px; border-radius:12px; display:flex; align-items:center; justify-content:center; font-size:19px; }
.fs-kpi-value { font-family:'Plus Jakarta Sans',sans-serif; font-size:1.65rem; font-weight:800; color:var(--fs-text); margin-top:8px; white-space:nowrap; }
.fs-kpi-sub { font-size:.82rem; margin-top:4px; color:var(--fs-muted); }
.tone-success .fs-kpi-icon { background:#D1FAE5; } .tone-info .fs-kpi-icon { background:#DBEAFE; }
.tone-warning .fs-kpi-icon { background:#FEF3C7; } .tone-danger .fs-kpi-icon { background:#FEE2E2; }
.tone-neutral .fs-kpi-icon { background:#F1F5F9; }

/* Badges */
.fs-badge { display:inline-flex; align-items:center; gap:4px; padding:3px 10px; border-radius:999px; font-size:.76rem; font-weight:700; line-height:1.4; white-space:nowrap; }
.fs-badge.danger { background:#FEE2E2; color:#DC2626; } .fs-badge.warning { background:#FEF3C7; color:#D97706; }
.fs-badge.success { background:#D1FAE5; color:#059669; } .fs-badge.info { background:#DBEAFE; color:#2563EB; }
.fs-badge.neutral { background:#F1F5F9; color:#475569; }

/* Product cards */
.fs-product { overflow:hidden; margin-bottom:10px; }
.fs-banner { position:relative; height:118px; display:flex; align-items:center; justify-content:center; }
.fs-banner-emoji { font-size:56px; filter: drop-shadow(0 6px 10px rgba(15,23,42,.18)); }
.fs-discount { position:absolute; top:12px; right:12px; background:linear-gradient(135deg,#F97316,#EF4444); color:#fff; font-weight:800;
  font-size:.9rem; padding:5px 11px; border-radius:10px; box-shadow:0 4px 12px rgba(239,68,68,.35); }
.fs-ribbon { position:absolute; top:12px; left:12px; background:rgba(15,23,42,.78); color:#fff; font-size:.68rem; font-weight:800;
  letter-spacing:.08em; padding:4px 9px; border-radius:8px; }
.fs-body { padding:14px 16px 16px 16px; }
.fs-shop { color:var(--fs-muted); font-size:.78rem; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.fs-title { font-family:'Plus Jakarta Sans',sans-serif; font-weight:700; font-size:1.02rem; color:var(--fs-text); margin-top:4px;
  min-height:2.6em; line-height:1.3; display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.fs-desc { color:var(--fs-muted); font-size:.8rem; min-height:2.5em; line-height:1.25; margin-top:2px;
  display:-webkit-box; -webkit-line-clamp:2; -webkit-box-orient:vertical; overflow:hidden; }
.fs-price-row { display:flex; align-items:baseline; gap:8px; margin-top:10px; }
.fs-price { font-family:'Plus Jakarta Sans',sans-serif; font-size:1.45rem; font-weight:800; color:var(--fs-primary-dark); }
.fs-old { color:#94A3B8; text-decoration:line-through; font-size:.88rem; }
.fs-meta { display:flex; align-items:center; gap:6px; margin-top:8px; font-size:.8rem; color:#334155; font-weight:500; }
.fs-dot { width:8px; height:8px; border-radius:50%; display:inline-block; flex: none; }
.fs-dot.danger { background:#EF4444; box-shadow:0 0 0 3px #FEE2E2; } .fs-dot.warning { background:#F59E0B; box-shadow:0 0 0 3px #FEF3C7; }
.fs-dot.success { background:#10B981; box-shadow:0 0 0 3px #D1FAE5; }
.fs-tags { display:flex; gap:6px; flex-wrap:wrap; margin-top:10px; }

/* Shop cards (nearby list) */
.fs-shopcard { padding:16px 18px; margin-bottom:8px; }
.fs-shopcard-head { display:flex; justify-content:space-between; align-items:flex-start; gap:10px; }
.fs-shopcard-name { font-family:'Plus Jakarta Sans',sans-serif; font-weight:700; font-size:1.02rem; color:var(--fs-text); }
.fs-shopcard-addr { color:var(--fs-muted); font-size:.82rem; margin-top:2px; }
.fs-dist { text-align:right; white-space:nowrap; }
.fs-dist-km { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.2rem; color:var(--fs-primary-dark); }
.fs-dist-walk { font-size:.76rem; color:var(--fs-muted); }

/* Ticket */
.fs-ticket { position:relative; background:#fff; border:1px solid var(--fs-border); border-radius:18px; box-shadow: var(--fs-shadow); overflow:visible; margin-bottom:10px; }
.fs-ticket-top { padding:18px 20px 14px 20px; background: linear-gradient(135deg,#ECFDF5 0%,#FFFFFF 70%); border-radius:18px 18px 0 0; }
.fs-ticket-label { font-size:.72rem; font-weight:800; color:var(--fs-primary-dark); letter-spacing:.1em; text-transform:uppercase; }
.fs-ticket-shop { font-family:'Plus Jakarta Sans',sans-serif; font-weight:800; font-size:1.1rem; color:var(--fs-text); margin-top:6px; }
.fs-ticket-product { color:#334155; font-size:.9rem; margin-top:2px; }
.fs-ticket-sep { position:relative; height:0; border-top:2px dashed #CBD5E1; margin:0 14px; }
.fs-ticket-sep::before, .fs-ticket-sep::after { content:""; position:absolute; top:-12px; width:22px; height:22px; border-radius:50%;
  background: var(--fs-bg); border:1px solid var(--fs-border); }
.fs-ticket-sep::before { left:-26px; clip-path: inset(0 0 0 50%); } .fs-ticket-sep::after { right:-26px; clip-path: inset(0 50% 0 0); }
.fs-ticket-bottom { padding:14px 20px 18px 20px; text-align:center; }
.fs-code-label { font-size:.74rem; color:var(--fs-muted); font-weight:700; text-transform:uppercase; letter-spacing:.1em; }
.fs-code { font-family:'Plus Jakarta Sans',monospace; font-size:2.3rem; font-weight:800; letter-spacing:.08em; color:var(--fs-text); margin:2px 0 8px 0; }
.fs-ticket.done .fs-code { color:#94A3B8; text-decoration: line-through; }
.fs-ticket-info { font-size:.84rem; color:#334155; line-height:1.6; text-align:left; background:var(--fs-bg); border-radius:12px; padding:10px 12px; }

/* Empty state */
.fs-empty { text-align:center; padding:40px 24px; border:1.5px dashed #CBD5E1; border-radius:18px; background:#fff; margin:10px 0; }
.fs-empty-emoji { font-size:52px; } .fs-empty-title { font-family:'Plus Jakarta Sans',sans-serif; font-weight:700; font-size:1.15rem; margin-top:8px; color:var(--fs-text); }
.fs-empty-text { color:var(--fs-muted); font-size:.9rem; margin-top:4px; }

/* Section heading */
.fs-section { display:flex; align-items:center; gap:10px; margin: 18px 0 10px 0; }
.fs-section h3 { margin:0 !important; padding:0 !important; font-size:1.2rem !important; }
.fs-section-sub { color:var(--fs-muted); font-size:.86rem; margin:-4px 0 12px 0; }

/* Eco profile */
.fs-eco { padding:22px; text-align:center; }
.fs-eco-big { font-family:'Plus Jakarta Sans',sans-serif; font-size:2.1rem; font-weight:800; color:var(--fs-text); }
.fs-eco-label { color:var(--fs-muted); font-size:.85rem; font-weight:600; }
.fs-level { height:10px; background:#E2E8F0; border-radius:999px; overflow:hidden; margin-top:8px; }
.fs-level > div { height:100%; background: linear-gradient(90deg,#34D399,#059669); border-radius:999px; }

/* Plotly / dataframes / forms */
[data-testid="stPlotlyChart"], [data-testid="stDataFrame"] { background:#fff; border:1px solid var(--fs-border); border-radius:16px; padding:8px; box-shadow: var(--fs-shadow); }
[data-testid="stForm"] { background:#fff; border:1px solid var(--fs-border) !important; border-radius:16px; box-shadow: var(--fs-shadow); }
[data-testid="stExpander"] details { background:#fff; border-radius:14px !important; }
.stTabs [data-baseweb="tab-list"] { gap: 6px; }
.stTabs [data-baseweb="tab"] { border-radius:10px 10px 0 0; padding: 8px 14px; font-weight:600; }

/* Auth */
.fs-demo { padding:16px; text-align:left; min-height:128px; }
.fs-demo-emoji { font-size:28px; } .fs-demo-title { font-weight:700; margin-top:6px; color:var(--fs-text); }
.fs-demo-text { color:var(--fs-muted); font-size:.82rem; margin-top:2px; }
</style>
"""


def inject_css() -> None:
    """Inject global fonts and component styles."""
    st.markdown(_CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------------------
# HTML components (markup is built without leading indentation so Markdown keeps it as HTML)
# --------------------------------------------------------------------------------------
def badge(text: str, tone: str = "neutral") -> str:
    return f'<span class="fs-badge {esc(tone)}">{esc(text)}</span>'


def role_badge(role: str) -> str:
    label, tone = ROLE_LABELS.get(role, (role, "neutral"))
    return badge(label, tone)


def status_badge(status: str) -> str:
    label, tone = STATUS_LABELS.get(status, (status, "neutral"))
    return badge(label, tone)


def risk_badge(level: str) -> str:
    return badge(f"Риск: {level}", RISK_TONES.get(level, "neutral"))


def expiry_badge(days_left: int) -> str:
    days = int(days_left)
    if days <= 0:
        return badge("⏳ Истекает сегодня", "danger")
    if days == 1:
        return badge("⏳ Остался 1 день", "danger")
    if days == 2:
        return badge("⏳ 2 дня", "warning")
    return badge(f"✓ {days} дн.", "success")


def render_html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def hero(title: str, subtitle: str, emoji: str = "🌱", chips: list[str] | None = None) -> None:
    chips_html = "".join(f'<span class="fs-hero-chip">{esc(c)}</span>' for c in (chips or []))
    render_html(
        f'<div class="fs-hero"><h1>{esc(title)}</h1><p>{esc(subtitle)}</p>{chips_html}'
        f'<div class="fs-hero-emoji">{emoji}</div></div>'
    )


def section(title: str, subtitle: str | None = None) -> None:
    render_html(f'<div class="fs-section"><h3>{esc(title)}</h3></div>')
    if subtitle:
        render_html(f'<div class="fs-section-sub">{esc(subtitle)}</div>')


def kpi_card(icon: str, label: str, value: str, sub: str = "", tone: str = "success") -> str:
    return (
        f'<div class="fs-card fs-kpi tone-{esc(tone)}"><div class="fs-kpi-top">'
        f'<span class="fs-kpi-label">{esc(label)}</span><span class="fs-kpi-icon">{icon}</span></div>'
        f'<div class="fs-kpi-value">{esc(value)}</div><div class="fs-kpi-sub">{esc(sub)}</div></div>'
    )


def kpi_row(cards: list[tuple[str, str, str, str, str]]) -> None:
    """Render a row of KPI cards: (icon, label, value, sub, tone)."""
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        with col:
            render_html(kpi_card(*card))


def stock_tone(stock: float, days_left: int) -> str:
    if days_left <= 0 or stock <= 2:
        return "danger"
    if days_left <= 1 or stock <= 5:
        return "warning"
    return "success"


def product_card(row: dict[str, Any], distance_km: float | None = None) -> str:
    """Marketplace card: category banner, discount badge, prices in ₸, stock & pickup indicator."""
    is_box = bool(row.get("is_surprise_box"))
    emoji, gradient = category_visual(row.get("category", ""), is_box)
    pct = int(row.get("discount_percent", 0))
    stock = int(float(row.get("current_stock", 0)))
    days = int(row.get("expiry_days_left", 0))
    tone = stock_tone(stock, days)
    dist = f" · {distance_km:.1f} км" if distance_km is not None else ""
    discount_html = f'<span class="fs-discount">-{pct}%</span>' if pct else ""
    ribbon = '<span class="fs-ribbon">MAGIC BOX</span>' if is_box else ""
    old_price = (
        f'<span class="fs-old">{fmt_kzt(row["original_price"])}</span>'
        if pct and row.get("original_price")
        else ""
    )
    tags = expiry_badge(days) if not is_box else badge("🎲 Состав — сюрприз", "info")
    return (
        f'<div class="fs-card fs-product"><div class="fs-banner" style="background:{gradient}">'
        f'<span class="fs-banner-emoji">{emoji}</span>{ribbon}{discount_html}</div>'
        f'<div class="fs-body"><div class="fs-shop">🏪 {esc(row.get("shop_name", ""))}{esc(dist)}</div>'
        f'<div class="fs-title">{esc(row.get("name", ""))}</div>'
        f'<div class="fs-desc">{esc(row.get("description", ""))}</div>'
        f'<div class="fs-price-row"><span class="fs-price">{fmt_kzt(row.get("unit_price"))}</span>{old_price}</div>'
        f'<div class="fs-meta"><span class="fs-dot {tone}"></span>Осталось {stock} шт. • Забрать до '
        f'{esc(pickup_until(row.get("shop_hours")))}</div><div class="fs-tags">{tags}</div></div></div>'
    )


def shop_card(shop: dict[str, Any]) -> str:
    """Nearby pickup point card with distance and walking time."""
    tags = [badge(f"🕒 {shop.get('working_hours') or '—'}", "neutral")]
    if shop.get("deals_count"):
        tags.append(badge(f"🏷️ {shop['deals_count']} предложений", "success"))
    if shop.get("max_discount"):
        tags.append(badge(f"до -{shop['max_discount']}%", "danger"))
    if shop.get("boxes_count"):
        tags.append(badge(f"🎁 {shop['boxes_count']} бокс", "info"))
    return (
        f'<div class="fs-card fs-shopcard"><div class="fs-shopcard-head"><div>'
        f'<div class="fs-shopcard-name">🏪 {esc(shop.get("display_name"))}</div>'
        f'<div class="fs-shopcard-addr">📍 {esc(shop.get("address"))}, Алматы</div></div>'
        f'<div class="fs-dist"><div class="fs-dist-km">{shop["distance_km"]:.1f} км</div>'
        f'<div class="fs-dist-walk">🚶 ~{shop["walk_minutes"]} мин</div></div></div>'
        f'<div class="fs-tags">{"".join(tags)}</div></div>'
    )


def ticket(booking: dict[str, Any]) -> str:
    """Digital pickup ticket with tear-off line and large pickup code."""
    status = booking.get("status", "active")
    done = " done" if status != "active" else ""
    saved = float(booking.get("original_total", 0)) - float(booking.get("total_price", 0))
    saved_html = f" · экономия {fmt_kzt(saved)}" if saved > 0 else ""
    return (
        f'<div class="fs-ticket{done}"><div class="fs-ticket-top">'
        f'<div style="display:flex;justify-content:space-between;align-items:center">'
        f'<span class="fs-ticket-label">🌱 Талон FoodSave</span>{status_badge(status)}</div>'
        f'<div class="fs-ticket-shop">{esc(booking.get("shop_name"))}</div>'
        f'<div class="fs-ticket-product">{int(booking.get("quantity", 1))} × {esc(booking.get("product_name"))}</div>'
        f'</div><div class="fs-ticket-sep"></div><div class="fs-ticket-bottom">'
        f'<div class="fs-code-label">Код выдачи</div>'
        f'<div class="fs-code">{esc(booking.get("display_code"))}</div>'
        f'<div class="fs-ticket-info">📍 {esc(booking.get("shop_address"))}, Алматы<br>'
        f'🕒 Выдача: {esc(booking.get("shop_hours") or "—")}<br>'
        f'💳 К оплате при получении: <b>{fmt_kzt(booking.get("total_price"))}</b>{esc(saved_html)}</div>'
        f'</div></div>'
    )


def empty_state(emoji: str, title: str, text: str) -> None:
    render_html(
        f'<div class="fs-empty"><div class="fs-empty-emoji">{emoji}</div>'
        f'<div class="fs-empty-title">{esc(title)}</div><div class="fs-empty-text">{esc(text)}</div></div>'
    )


# --------------------------------------------------------------------------------------
# Plotly theme
# --------------------------------------------------------------------------------------
def _has_date_x(fig) -> bool:
    """True if the first trace uses dates on the x axis (to switch ticks to «дд.мм»)."""
    for trace in fig.data:
        xs = getattr(trace, "x", None)
        if xs is None or len(xs) == 0:
            continue
        first = xs[0]
        if isinstance(first, (datetime, date)) or "datetime64" in type(first).__name__:
            return True
        if isinstance(first, str) and len(first) >= 10 and first[4] == "-" and first[7] == "-":
            return True
        return False
    return False


def style_fig(fig, height: int | None = None, title: str | None = None, legend_bottom: bool = False):
    """Apply the unified FoodSave chart style: transparent bg, palette, soft grid, tidy hovers."""
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=CHART_COLORS,
        separators=". ",  # decimal point, space as thousands separator: 1 800 ₸
        font=dict(family="Inter, Plus Jakarta Sans, sans-serif", color=SLATE, size=13),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=BORDER, font=dict(color=SLATE, family="Inter")),
        margin=dict(l=16, r=16, t=56 if (title or fig.layout.title.text) else 20, b=16),
        legend=dict(
            orientation="h",
            yanchor="top" if legend_bottom else "bottom",
            y=-0.2 if legend_bottom else 1.02,
            xanchor="center" if legend_bottom else "right",
            x=0.5 if legend_bottom else 1,
            title_text="",
            bgcolor="rgba(0,0,0,0)",
        ),
    )
    title_font = dict(size=16, family="Plus Jakarta Sans, Inter, Segoe UI, sans-serif", color=SLATE)
    if title:
        fig.update_layout(title=dict(text=title, font=title_font))
    elif fig.layout.title.text:
        fig.update_layout(title_font=title_font)
    if height:
        fig.update_layout(height=height)
    if _has_date_x(fig):
        fig.update_xaxes(tickformat="%d.%m", hoverformat="%d.%m.%Y")
    fig.update_xaxes(gridcolor=BORDER, zerolinecolor=BORDER, linecolor=BORDER)
    fig.update_yaxes(gridcolor=BORDER, zerolinecolor=BORDER, linecolor=BORDER)
    return fig
