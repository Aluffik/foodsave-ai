"""Visual design system for FoodSave AI — Almaty Edition.

Editorial / clean-commerce style: warm paper background, flat white cards with hairline
borders, deep forest-green accent, terracotta for discounts, tabular figures for prices,
real food photography instead of emoji placeholders.
"""

from __future__ import annotations

import html
from datetime import date, datetime
from typing import Any

import streamlit as st

# --------------------------------------------------------------------------------------
# Palette
# --------------------------------------------------------------------------------------
BG = "#F7F6F2"
CARD = "#FFFFFF"
INK = "#18181B"
MUTED = "#71717A"
BORDER = "#E4E4E7"
PRIMARY = "#1B4332"
PRIMARY_HOVER = "#143326"
SAGE = "#52796F"
AMBER = "#D97706"
RED = "#B91C1C"
RED_BG = "#FEF2F2"
CHART_COLORS = [PRIMARY, SAGE, AMBER, RED, "#A1A1AA"]

# Backwards-compatible aliases used across the app.
BLUE = SAGE
SLATE = INK

ROLE_LABELS = {"admin": ("Администратор", "neutral"), "shop": ("Партнёр", "success"), "buyer": ("Покупатель", "neutral")}
STATUS_LABELS = {
    "active": ("Ожидает выдачи", "warning"),
    "completed": ("Выдан", "success"),
    "cancelled": ("Отменён", "neutral"),
}
RISK_TONES = {"Высокий": "danger", "Средний": "warning", "Низкий": "success"}

# --------------------------------------------------------------------------------------
# Food photography (Unsplash, checked direct links)
# --------------------------------------------------------------------------------------
_UNSPLASH = "https://images.unsplash.com/{id}?auto=format&fit=crop&w=640&h=400&q=70"
PHOTOS = {
    "bakery": "photo-1608198093002-ad4e005484ec",  # assorted artisan bread
    "croissant": "photo-1555507036-ab1f4038808a",
    "bread": "photo-1549931319-a545dcf3bc73",
    "dessert": "photo-1488477181946-6428a0291777",
    "milk": "photo-1550583724-b2692b85b150",
    "cheese": "photo-1486297678162-eb2a19b0a32d",
    "vegetables": "photo-1579113800032-c38bd7635818",
    "salad": "photo-1512621776951-a57141f2eefd",
    "bowl": "photo-1546069901-ba9599a7e63c",
    "dish": "photo-1504674900247-0877df9cc836",
    "meat": "photo-1603048297172-c92544798d5a",
    "drinks": "photo-1505252585461-04db1eb84625",
    "farm": "photo-1500651230702-0e2d8a49d4ad",
    "box": "photo-1588964895597-cfccd6e2dbf9",  # kraft grocery bag with bread and fruit
    "box2": "photo-1543168256-418811576931",  # groceries unpacked from a bag
    "box3": "photo-1584473457406-6240486418e9",  # cotton tote with vegetables
    "box4": "photo-1517433670267-08bbd4be890f",  # bakery counter with paper bags
}
CATEGORY_PHOTO = {
    "Выпечка": "bakery",
    "Десерты": "dessert",
    "Молочка": "milk",
    "Овощи и фрукты": "vegetables",
    "Овощи": "vegetables",
    "Мясо": "meat",
    "Готовые блюда": "bowl",
    "Фермерское": "farm",
    "Напитки": "drinks",
    "Сюрприз-бокс": "box",
}
# More specific photo when the product name says what it is.
KEYWORD_PHOTO = [
    ("круассан", "croissant"),
    ("хлеб", "bread"),
    ("багет", "bread"),
    ("сыр", "cheese"),
    ("молоко", "milk"),
    ("салат", "salad"),
    ("суп", "dish"),
    ("плов", "dish"),
    ("лагман", "dish"),
]


BOX_PHOTOS = ["box", "box2", "box3", "box4"]


def photo_url(category: str, name: str = "", is_box: bool = False) -> str:
    """Pick a food photo for a product: box → keyword in name → category → generic dish."""
    if is_box:
        # Stable per-name choice so different boxes do not all share one picture.
        key = BOX_PHOTOS[sum(map(ord, name or "")) % len(BOX_PHOTOS)]
    else:
        lowered = (name or "").casefold()
        key = next((k for word, k in KEYWORD_PHOTO if word in lowered), None) or CATEGORY_PHOTO.get(category, "dish")
    return _UNSPLASH.format(id=PHOTOS[key])


# --------------------------------------------------------------------------------------
# Formatting
# --------------------------------------------------------------------------------------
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
    """End of the pickup window: «19:00–21:30» → «21:30»."""
    if not working_hours:
        return "конца дня"
    for sep in ("–", "—", "-"):
        if sep in working_hours:
            return working_hours.split(sep)[-1].strip()
    return working_hours.strip()


def short_code(display_code: str) -> str:
    """«#FS-4829» → «FS-4829» for the ticket stub."""
    return str(display_code or "").lstrip("#")


# --------------------------------------------------------------------------------------
# Global CSS
# --------------------------------------------------------------------------------------
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600;700&display=swap');

:root {
  --bg:#F7F6F2; --card:#FFFFFF; --ink:#18181B; --muted:#71717A; --line:#E4E4E7;
  --primary:#1B4332; --primary-hover:#143326; --red:#B91C1C; --red-bg:#FEF2F2;
  --sans:'Plus Jakarta Sans', 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
  --mono:'JetBrains Mono', ui-monospace, 'SFMono-Regular', Menlo, monospace;
}
.stApp { background: var(--bg); }
.stApp, .stApp button, .stApp input, .stApp textarea, .stApp label, .stApp p, .stApp li, .stApp td, .stApp th {
  font-family: var(--sans);
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 { font-family: var(--sans); color: var(--ink); letter-spacing: -0.015em; font-weight: 700; }
.num, .fs-price, .fs-kpi-value, .fs-code { font-variant-numeric: tabular-nums; }

/* Chrome: no Streamlit header bar, menu or footer */
#MainMenu, footer, [data-testid="stDecoration"], [data-testid="stAppDeployButton"], [data-testid="stMainMenu"],
[data-testid="stToolbarActions"], [data-testid="stStatusWidget"] { display: none !important; }
header[data-testid="stHeader"] { background: transparent; height: 0; min-height: 0; }
.block-container, [data-testid="stMainBlockContainer"] { padding-top: 1.5rem !important; padding-bottom: 3rem !important; max-width: 1240px; }

/* Sidebar */
section[data-testid="stSidebar"] { background: var(--card); border-right: 1px solid var(--line); }
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] { height: 1rem; min-height: 1rem; padding: 0; }
.fs-brand { padding: 4px 2px 14px 2px; border-bottom: 1px solid var(--line); margin-bottom: 14px; }
.fs-brand-name { font-weight: 800; font-size: 1.15rem; color: var(--ink); letter-spacing: -0.02em; }
.fs-brand-name span { color: var(--primary); }
.fs-brand-sub { font-size: .72rem; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; margin-top: 2px; }
.fs-user { padding: 2px 2px 12px 2px; }
.fs-user-name { font-weight: 700; color: var(--ink); font-size: .95rem; }
.fs-user-meta { color: var(--muted); font-size: .8rem; margin-top: 2px; }
.fs-nav-label { font-size: .7rem; font-weight: 600; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; margin: 6px 2px 4px 2px; }
section[data-testid="stSidebar"] [role="radiogroup"] { gap: 2px; }
section[data-testid="stSidebar"] [role="radiogroup"] label { width: 100%; padding: 7px 10px; border-radius: 6px; margin: 0; border-left: 2px solid transparent; }
section[data-testid="stSidebar"] [role="radiogroup"] label > div > div:first-child:not([data-testid]) { display: none; }
section[data-testid="stSidebar"] [role="radiogroup"] label p { font-size: .9rem; color: #3F3F46; }
section[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: #F4F4F5; }
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: #EEF2EF; border-left-color: var(--primary); }
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p { color: var(--primary); font-weight: 600; }

/* Buttons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button, .stLinkButton > a {
  border-radius: 8px !important; font-weight: 600 !important; box-shadow: none !important; transition: background-color .15s ease, border-color .15s ease !important;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: var(--primary) !important; border: 1px solid var(--primary) !important; color: #fff !important;
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  background: var(--primary-hover) !important; border-color: var(--primary-hover) !important;
}
.stButton > button[kind="secondary"], .stLinkButton > a, .stDownloadButton > button[kind="secondary"], .stFormSubmitButton > button[kind="secondary"] {
  background: #fff !important; border: 1px solid var(--line) !important; color: var(--ink) !important;
}
.stButton > button[kind="secondary"]:hover, .stLinkButton > a:hover, .stDownloadButton > button[kind="secondary"]:hover { border-color: #A1A1AA !important; }

/* Flat surfaces */
[data-testid="stForm"] { background: var(--card); border: 1px solid var(--line) !important; border-radius: 10px; box-shadow: none; }
[data-testid="stExpander"] details { background: var(--card); border: 1px solid var(--line) !important; border-radius: 10px !important; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: 10px; overflow: hidden; background: var(--card); }
div[data-testid="stMetric"] { background: var(--card); border: 1px solid var(--line); border-radius: 10px; padding: 14px 16px; }
[data-testid="stAlert"] { border-radius: 10px; }
.stTabs [data-baseweb="tab"] { font-weight: 600; }

/* Page header */
.fs-page { margin: 0 0 22px 0; padding-bottom: 16px; border-bottom: 1px solid var(--line); }
.fs-eyebrow { font-size: .72rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.fs-page h1 { font-size: 1.9rem; margin: 4px 0 0 0; padding: 0; line-height: 1.15; }
.fs-page p { color: var(--muted); margin: 6px 0 0 0; font-size: .95rem; max-width: 760px; }
.fs-page-meta { margin-top: 10px; font-size: .82rem; color: #3F3F46; }
.fs-page-meta span + span::before { content: "·"; color: #A1A1AA; margin: 0 8px; }

/* Section header */
.fs-section { margin: 26px 0 12px 0; }
.fs-section h3 { font-size: 1.12rem !important; margin: 0 !important; padding: 0 !important; }
.fs-section p { color: var(--muted); font-size: .86rem; margin: 3px 0 0 0; }

/* Generic card */
.fs-card { background: var(--card); border: 1px solid var(--line); border-radius: 10px; }

/* KPI */
.fs-kpi { padding: 16px 18px; height: 100%; min-height: 108px; }
.fs-kpi-label { color: var(--muted); font-size: .72rem; font-weight: 600; text-transform: uppercase; letter-spacing: .05em; }
.fs-kpi-value { font-size: 1.7rem; font-weight: 700; color: var(--ink); margin-top: 8px; white-space: nowrap; letter-spacing: -0.02em; }
.fs-kpi-sub { font-size: .8rem; margin-top: 4px; color: var(--muted); }
.fs-kpi-sub.danger { color: var(--red); } .fs-kpi-sub.success { color: var(--primary); }

/* Badges / tags */
.fs-badge { display: inline-block; padding: 2px 8px; border-radius: 4px; font-size: .72rem; font-weight: 600; line-height: 1.5; white-space: nowrap; border: 1px solid transparent; }
.fs-badge.danger { background: var(--red-bg); color: var(--red); border-color: #FECACA; }
.fs-badge.warning { background: #FFFBEB; color: #92400E; border-color: #FDE68A; }
.fs-badge.success { background: #EEF2EF; color: var(--primary); border-color: #CFDCD4; }
.fs-badge.neutral, .fs-badge.info { background: #F4F4F5; color: #3F3F46; border-color: var(--line); }

/* Product card: the bordered Streamlit container is the card */
div[class*="st-key-pcard"] { background: var(--card); border: 1px solid var(--line) !important; border-radius: 10px !important;
  padding: 0 0 14px 0 !important; gap: 0 !important; overflow: hidden; }
div[class*="st-key-pcard"] > div { gap: 0 !important; }
div[class*="st-key-pcard"] .stButton { padding: 14px 14px 0 14px; }
.fs-photo { position: relative; height: 165px; overflow: hidden; border-radius: 8px 8px 0 0; background: #EDEBE4; }
.fs-photo img { width: 100%; height: 165px; object-fit: cover; display: block; }
.fs-photo .fs-off { position: absolute; top: 10px; left: 10px; background: var(--red); color: #fff; font-variant-numeric: tabular-nums;
  font-weight: 700; font-size: .78rem; padding: 3px 7px; border-radius: 4px; }
.fs-photo .fs-until { position: absolute; top: 10px; right: 10px; background: rgba(255,255,255,.94); color: var(--ink);
  font-size: .74rem; font-weight: 600; padding: 3px 8px; border-radius: 4px; }
.fs-pbody { padding: 12px 14px 0 14px; }
.fs-pshop { color: var(--muted); font-size: .78rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fs-ptitle { font-weight: 700; font-size: 1rem; color: var(--ink); margin-top: 3px; line-height: 1.3; min-height: 2.6em;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.fs-prow { display: flex; align-items: baseline; gap: 8px; margin-top: 10px; }
.fs-price { font-size: 1.35rem; font-weight: 700; color: var(--ink); letter-spacing: -0.02em; }
.fs-old { color: #A1A1AA; text-decoration: line-through; font-size: .84rem; }
.fs-pmeta { margin-top: 2px; padding-bottom: 2px; font-size: .78rem; color: var(--muted); }
.fs-pmeta .urgent { color: var(--red); font-weight: 600; }

/* Pickup points */
.fs-point { padding: 14px 16px; margin-bottom: 8px; }
.fs-point-head { display: flex; justify-content: space-between; gap: 12px; }
.fs-point-name { font-weight: 700; color: var(--ink); }
.fs-point-addr { color: var(--muted); font-size: .82rem; margin-top: 2px; }
.fs-point-dist { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 700; color: var(--ink); }
.fs-point-dist small { display: block; font-family: var(--sans); font-weight: 500; color: var(--muted); font-size: .76rem; }
.fs-point-tags { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px; }

/* Boarding-pass ticket */
.fs-ticket { display: flex; background: var(--card); border: 1px solid var(--line); border-radius: 10px; margin-bottom: 8px; overflow: hidden; }
.fs-ticket-main { flex: 1 1 auto; padding: 16px 18px; min-width: 0; }
.fs-ticket-eyebrow { font-size: .68rem; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.fs-ticket-shop { font-weight: 700; font-size: 1.02rem; color: var(--ink); margin-top: 4px; }
.fs-ticket-item { color: #3F3F46; font-size: .88rem; margin-top: 2px; }
.fs-ticket-grid { display: grid; grid-template-columns: auto 1fr; gap: 3px 12px; margin-top: 12px; font-size: .82rem; }
.fs-ticket-grid dt { color: var(--muted); } .fs-ticket-grid dd { margin: 0; color: var(--ink); }
.fs-ticket-links { margin-top: 12px; font-size: .82rem; }
.fs-ticket-links a { color: var(--primary); font-weight: 600; text-decoration: none; border-bottom: 1px solid #CFDCD4; }
.fs-ticket-links a + a { margin-left: 14px; }
.fs-ticket-stub { position: relative; flex: 0 0 168px; border-left: 2px dashed var(--line); padding: 16px 14px; display: flex;
  flex-direction: column; justify-content: center; align-items: center; text-align: center; background: #FBFBF9; }
.fs-ticket-stub::before, .fs-ticket-stub::after { content: ""; position: absolute; left: -9px; width: 16px; height: 16px; border-radius: 50%;
  background: var(--bg); border: 1px solid var(--line); }
.fs-ticket-stub::before { top: -9px; } .fs-ticket-stub::after { bottom: -9px; }
.fs-code-label { font-size: .66rem; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); font-weight: 600; }
.fs-code { font-family: var(--mono); font-size: 1.55rem; font-weight: 700; color: var(--ink); margin: 4px 0 10px 0; letter-spacing: .02em; }
.fs-ticket.done .fs-code { color: #A1A1AA; }

/* Empty state */
.fs-empty { padding: 34px 24px; border: 1px dashed #D4D4D8; border-radius: 10px; background: var(--card); text-align: center; margin: 6px 0; }
.fs-empty-title { font-weight: 700; color: var(--ink); }
.fs-empty-text { color: var(--muted); font-size: .88rem; margin-top: 4px; }

/* Eco level */
.fs-level { height: 6px; background: #E4E4E7; border-radius: 999px; overflow: hidden; margin-top: 10px; }
.fs-level > div { height: 100%; background: var(--primary); }
.fs-list-row { display: flex; justify-content: space-between; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: .88rem; }
.fs-list-row:last-child { border-bottom: none; }
.fs-list-row .off { color: #A1A1AA; }

/* Auth */
.fs-demo { padding: 14px 16px; margin-bottom: 10px; }
.fs-demo-title { font-weight: 700; color: var(--ink); }
.fs-demo-text { color: var(--muted); font-size: .82rem; margin-top: 2px; }
</style>
"""


def inject_css() -> None:
    """Inject fonts and component styles."""
    st.markdown(_CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------------------
# HTML components (no leading indentation so Markdown keeps the markup as HTML)
# --------------------------------------------------------------------------------------
def render_html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def badge(text: str, tone: str = "neutral") -> str:
    return f'<span class="fs-badge {esc(tone)}">{esc(text)}</span>'


def role_badge(role: str) -> str:
    label, tone = ROLE_LABELS.get(role, (role, "neutral"))
    return badge(label, tone)


def status_badge(status: str) -> str:
    label, tone = STATUS_LABELS.get(status, (status, "neutral"))
    return badge(label, tone)


def risk_badge(level: str) -> str:
    return badge(f"Риск: {level.lower()}", RISK_TONES.get(level, "neutral"))


def expiry_badge(days_left: int) -> str:
    days = int(days_left)
    if days <= 0:
        return badge("Истекает сегодня", "danger")
    if days == 1:
        return badge("Остался 1 день", "danger")
    if days == 2:
        return badge("Осталось 2 дня", "warning")
    return badge(f"Срок {days} дн.", "neutral")


def hero(title: str, subtitle: str = "", _emoji: str = "", chips: list[str] | None = None, eyebrow: str = "") -> None:
    """Editorial page header: eyebrow, title, muted lede and a quiet meta line."""
    eyebrow_html = f'<div class="fs-eyebrow">{esc(eyebrow)}</div>' if eyebrow else ""
    meta = "".join(f"<span>{esc(c)}</span>" for c in (chips or []))
    meta_html = f'<div class="fs-page-meta">{meta}</div>' if meta else ""
    sub_html = f"<p>{esc(subtitle)}</p>" if subtitle else ""
    render_html(f'<div class="fs-page">{eyebrow_html}<h1>{esc(title)}</h1>{sub_html}{meta_html}</div>')


def section(title: str, subtitle: str | None = None) -> None:
    sub = f"<p>{esc(subtitle)}</p>" if subtitle else ""
    render_html(f'<div class="fs-section"><h3>{esc(title)}</h3>{sub}</div>')


def kpi_card(_icon: str, label: str, value: str, sub: str = "", tone: str = "neutral") -> str:
    sub_tone = tone if tone in ("danger", "success") else ""
    return (
        f'<div class="fs-card fs-kpi"><div class="fs-kpi-label">{esc(label)}</div>'
        f'<div class="fs-kpi-value">{esc(value)}</div><div class="fs-kpi-sub {sub_tone}">{esc(sub)}</div></div>'
    )


def kpi_row(cards: list[tuple[str, str, str, str, str]]) -> None:
    """Row of KPI cards: (icon — ignored, label, value, sub, tone)."""
    cols = st.columns(len(cards))
    for col, card in zip(cols, cards):
        with col:
            render_html(kpi_card(*card))


def product_card(row: dict[str, Any], distance_km: float | None = None) -> str:
    """Marketplace card content: photo with discount and pickup tags, venue, title, prices."""
    is_box = bool(row.get("is_surprise_box"))
    pct = int(row.get("discount_percent", 0))
    stock = int(float(row.get("current_stock", 0)))
    days = int(row.get("expiry_days_left", 0))
    shop_line = esc(row.get("shop_name", ""))
    if distance_km is not None:
        shop_line += f" • {distance_km:.1f} км"
    off = f'<span class="fs-off">-{pct}%</span>' if pct else ""
    until = f'<span class="fs-until">до {esc(pickup_until(row.get("shop_hours")))}</span>'
    old = f'<span class="fs-old">{fmt_kzt(row["original_price"])}</span>' if pct and row.get("original_price") else ""
    if is_box:
        meta = f"Сюрприз-бокс · осталось {stock} шт."
    elif days <= 1:
        meta = f'Осталось {stock} шт. · <span class="urgent">{"срок сегодня" if days <= 0 else "срок до завтра"}</span>'
    else:
        meta = f"Осталось {stock} шт. · срок {days} дн."
    img = esc(photo_url(row.get("category", ""), row.get("name", ""), is_box))
    return (
        f'<div class="fs-photo"><img src="{img}" alt="{esc(row.get("name", ""))}" loading="lazy">{off}{until}</div>'
        f'<div class="fs-pbody"><div class="fs-pshop">{shop_line}</div>'
        f'<div class="fs-ptitle">{esc(row.get("name", ""))}</div>'
        f'<div class="fs-prow"><span class="fs-price">{fmt_kzt(row.get("unit_price"))}</span>{old}</div>'
        f'<div class="fs-pmeta">{meta}</div></div>'
    )


def shop_card(shop: dict[str, Any]) -> str:
    """Nearby pickup point with distance and walking time."""
    tags = [badge(f"Выдача {shop.get('working_hours') or '—'}", "neutral")]
    if shop.get("deals_count"):
        tags.append(badge(f"{shop['deals_count']} предложений", "success"))
    if shop.get("max_discount"):
        tags.append(badge(f"до −{shop['max_discount']}%", "danger"))
    return (
        f'<div class="fs-card fs-point"><div class="fs-point-head"><div>'
        f'<div class="fs-point-name">{esc(shop.get("display_name"))}</div>'
        f'<div class="fs-point-addr">{esc(shop.get("address"))}, Алматы</div></div>'
        f'<div class="fs-point-dist">{shop["distance_km"]:.1f} км<small>~{shop["walk_minutes"]} мин пешком</small></div></div>'
        f'<div class="fs-point-tags">{"".join(tags)}</div></div>'
    )


def ticket(booking: dict[str, Any]) -> str:
    """Boarding-pass style pickup ticket: order details left, monospace code and status right."""
    status = booking.get("status", "active")
    done = " done" if status != "active" else ""
    saved = float(booking.get("original_total", 0) or 0) - float(booking.get("total_price", 0) or 0)
    lat, lon = booking.get("shop_lat"), booking.get("shop_lon")
    links = ""
    if lat is not None and lon is not None and status == "active":
        links = (
            f'<div class="fs-ticket-links"><a href="https://2gis.kz/almaty/geo/{lon},{lat}" target="_blank" rel="noopener">Маршрут в 2ГИС</a>'
            f'<a href="https://www.google.com/maps/dir/?api=1&destination={lat},{lon}" target="_blank" rel="noopener">Google Maps</a></div>'
        )
    saved_row = f"<dt>Экономия</dt><dd class='num'>{fmt_kzt(saved)}</dd>" if saved > 0 else ""
    return (
        f'<div class="fs-ticket{done}"><div class="fs-ticket-main">'
        f'<div class="fs-ticket-eyebrow">Талон самовывоза</div>'
        f'<div class="fs-ticket-shop">{esc(booking.get("shop_name"))}</div>'
        f'<div class="fs-ticket-item">{int(booking.get("quantity", 1))} × {esc(booking.get("product_name"))}</div>'
        f'<dl class="fs-ticket-grid"><dt>Адрес</dt><dd>{esc(booking.get("shop_address"))}, Алматы</dd>'
        f'<dt>Выдача</dt><dd>{esc(booking.get("shop_hours") or "—")}</dd>'
        f"<dt>К оплате</dt><dd class='num'><b>{fmt_kzt(booking.get('total_price'))}</b></dd>{saved_row}</dl>"
        f"{links}</div>"
        f'<div class="fs-ticket-stub"><div class="fs-code-label">Код выдачи</div>'
        f'<div class="fs-code">{esc(short_code(booking.get("display_code")))}</div>{status_badge(status)}</div></div>'
    )


def empty_state(_emoji: str, title: str, text: str) -> None:
    render_html(
        f'<div class="fs-empty"><div class="fs-empty-title">{esc(title)}</div>'
        f'<div class="fs-empty-text">{esc(text)}</div></div>'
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


def style_fig(fig, height: int | None = None, title: str | None = None, legend_bottom: bool = False,
              show_legend: bool | None = None):
    """Unified restrained chart style: transparent background, muted palette, hairline grid."""
    multi = len([t for t in fig.data if getattr(t, "showlegend", None) is not False]) > 1
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=CHART_COLORS,
        separators=". ",  # decimal point, space as thousands separator: 1 800 ₸
        font=dict(family="Plus Jakarta Sans, Inter, Segoe UI, sans-serif", color=MUTED, size=12),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=BORDER, font=dict(color=INK, family="Plus Jakarta Sans, sans-serif")),
        margin=dict(l=8, r=8, t=44 if title else 12, b=8),
        showlegend=multi if show_legend is None else show_legend,
        legend=dict(
            orientation="h",
            yanchor="top" if legend_bottom else "bottom",
            y=-0.18 if legend_bottom else 1.0,
            xanchor="right" if (title and not legend_bottom) else "left",
            x=1 if (title and not legend_bottom) else 0,
            title_text="",
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=11),
        ),
        bargap=0.35,
    )
    if title:
        fig.update_layout(
            title=dict(text=title, x=0, xanchor="left", font=dict(size=14, family="Plus Jakarta Sans, sans-serif", color=INK))
        )
    if height:
        fig.update_layout(height=height)
    if _has_date_x(fig):
        fig.update_xaxes(tickformat="%d.%m", hoverformat="%d.%m.%Y")
    fig.update_xaxes(gridcolor="#EFEFEF", zerolinecolor=BORDER, linecolor=BORDER, showline=False)
    fig.update_yaxes(gridcolor="#EFEFEF", zerolinecolor=BORDER, linecolor=BORDER, showline=False,
                     exponentformat="none", separatethousands=True)
    return fig
