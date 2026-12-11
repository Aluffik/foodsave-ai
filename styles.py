"""Design system for FoodSave AI — Almaty Edition.

Brand idea: «Алматы — город яблок». Deep apple red and leaf green accents on a warm cream
background, Zailiysky Alatau mountain blue for charts and maps, a mountain silhouette in page
headers, a restrained Kazakh «қошқар мүйіз» ornament on awards, and an apple mascot that
gives hints, praises rescued food and gets sad when food is written off.

Every colour, spacing step, radius, shadow and button state is defined once in TOKENS and
emitted as CSS variables; components only reference the variables. Light and dark themes
share the same variable names, so no component needs to know which theme is active.
Native Streamlit widgets take the same colours from .streamlit/config.toml.
"""

from __future__ import annotations

import html
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Iterator
from urllib.parse import quote

import streamlit as st

from dietary import ALLERGENS, parse_allergens
from i18n import t

# --------------------------------------------------------------------------------------
# Design tokens
# --------------------------------------------------------------------------------------
TOKENS: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#FBF7EF",            # warm cream
        "surface": "#FFFFFF",
        "surface-2": "#F5EFE4",
        "ink": "#1F1A17",
        "ink-2": "#463E38",
        "muted": "#756C64",
        "line": "#E8DFD0",
        "line-strong": "#D6CAB6",
        "apple": "#B3202E",         # deep apple red: primary actions, discounts
        "apple-hover": "#951A26",
        "apple-soft": "#FBEBEC",
        "apple-line": "#F2C6CA",
        "leaf": "#2F7D3E",          # leaf green: eco, success
        "leaf-soft": "#E9F3E8",
        "leaf-line": "#C5DEC4",
        "sky": "#2F5D8A",           # Zailiysky Alatau blue: charts, map, links
        "sky-soft": "#E8EFF6",
        "amber": "#B86E0F",
        "amber-soft": "#FCF3E3",
        "amber-line": "#F0D9AE",
        "focus": "rgba(47,93,138,.45)",
        "skel": "#EFE8DC",
        "skel-hi": "#F8F3EA",
        "shadow-sm": "0 1px 2px rgba(31,26,23,.05)",
        "shadow-md": "0 10px 28px -12px rgba(31,26,23,.22)",
        "mountain-far": "#DCE6F0",
        "mountain-near": "#B7CBE0",
        "snow": "#FFFFFF",
    },
    "dark": {
        "bg": "#14110F",
        "surface": "#1F1B18",
        "surface-2": "#27221E",
        "ink": "#F2ECE3",
        "ink-2": "#D9D0C5",
        "muted": "#A89E93",
        "line": "#3A322B",
        "line-strong": "#4A4038",
        "apple": "#E5484D",
        "apple-hover": "#F06A6E",
        "apple-soft": "rgba(229,72,77,.14)",
        "apple-line": "rgba(229,72,77,.35)",
        "leaf": "#6FBF73",
        "leaf-soft": "rgba(111,191,115,.14)",
        "leaf-line": "rgba(111,191,115,.35)",
        "sky": "#8DB4DE",
        "sky-soft": "rgba(141,180,222,.14)",
        "amber": "#E8A951",
        "amber-soft": "rgba(232,169,81,.14)",
        "amber-line": "rgba(232,169,81,.35)",
        "focus": "rgba(141,180,222,.55)",
        "skel": "#28231F",
        "skel-hi": "#332D28",
        "shadow-sm": "0 1px 2px rgba(0,0,0,.35)",
        "shadow-md": "0 12px 30px -12px rgba(0,0,0,.6)",
        "mountain-far": "#1D2833",
        "mountain-near": "#293B4E",
        "snow": "#C8D5E2",
    },
}
# Spacing scale (4-pt grid), radii and type are theme-independent.
SPACE = {"1": "4px", "2": "8px", "3": "12px", "4": "16px", "5": "24px", "6": "32px", "7": "48px"}
RADIUS = {"sm": "6px", "md": "10px", "lg": "16px", "pill": "999px"}
FONT_UI = "'Manrope', 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif"
FONT_HEAD = "'Unbounded', 'Manrope', system-ui, sans-serif"
FONT_MONO = "'JetBrains Mono', ui-monospace, 'SFMono-Regular', Menlo, monospace"

# Python-side colours for Plotly traces (mid tones that read on both themes).
APPLE = "#C0283A"
LEAF = "#3E8E4C"
SKY = "#3A6EA5"
AMBER = "#C98420"
GREY = "#9A9088"
CHART_COLORS = [SKY, LEAF, AMBER, APPLE, GREY]

# Names used across app.py: charts and the map are mountain blue, waste and «you» are apple red.
PRIMARY = SKY
BLUE = LEAF
RED = APPLE

ROLE_LABELS = {"admin": ("Администратор", "neutral"), "shop": ("Партнёр", "success"), "buyer": ("Покупатель", "info"),
               "charity": ("Фонд", "warning")}
STATUS_LABELS = {
    "active": ("Ждёт вас", "warning"),
    "completed": ("Выдан", "success"),
    "cancelled": ("Отменён", "neutral"),
    "no_show": ("Не забран", "danger"),
}
RISK_TONES = {"Высокий": "danger", "Средний": "warning", "Низкий": "success"}


def theme_type() -> str:
    """Server-side guess for the first paint. The real theme is applied in the browser by
    _THEME_SYNC_JS (st.context.theme is not used: on a cold start it stalled the first run)."""
    return "light"


# --------------------------------------------------------------------------------------
# Food photography (Unsplash, checked direct links)
# --------------------------------------------------------------------------------------
_UNSPLASH = "https://images.unsplash.com/{id}?auto=format&fit=crop&w=640&h=400&q=70"
PHOTOS = {
    "bakery": "photo-1608198093002-ad4e005484ec",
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
    "box": "photo-1588964895597-cfccd6e2dbf9",   # kraft grocery bag with bread and fruit
    "box2": "photo-1543168256-418811576931",     # groceries unpacked from a bag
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
        return t("конца дня")
    for sep in ("–", "—", "-"):
        if sep in working_hours:
            return working_hours.split(sep)[-1].strip()
    return working_hours.strip()


def short_code(display_code: str) -> str:
    """«#FS-4829» → «FS-4829» for the ticket stub."""
    return str(display_code or "").lstrip("#")


# --------------------------------------------------------------------------------------
# Brand graphics (inline SVG, no emoji)
# --------------------------------------------------------------------------------------
_FACES = {
    # eyes + mouth + extras for each mood
    "happy": (
        '<path d="M22 37q3-4 6 0M36 37q3-4 6 0" stroke="#3B1D17" stroke-width="2.4" fill="none" stroke-linecap="round"/>'
        '<path d="M25 44q7 7 14 0" stroke="#3B1D17" stroke-width="2.4" fill="none" stroke-linecap="round"/>'
        '<ellipse cx="20" cy="43" rx="3.2" ry="2" fill="#FF8A8A" opacity=".75"/>'
        '<ellipse cx="44" cy="43" rx="3.2" ry="2" fill="#FF8A8A" opacity=".75"/>'
    ),
    "hint": (
        '<circle cx="25" cy="37" r="2.6" fill="#3B1D17"/><circle cx="39" cy="37" r="2.6" fill="#3B1D17"/>'
        '<path d="M36 31.5q3-2 6 0" stroke="#3B1D17" stroke-width="2" fill="none" stroke-linecap="round"/>'
        '<path d="M27 45q5 3 10 0" stroke="#3B1D17" stroke-width="2.4" fill="none" stroke-linecap="round"/>'
    ),
    "sad": (
        '<circle cx="25" cy="38" r="2.6" fill="#3B1D17"/><circle cx="39" cy="38" r="2.6" fill="#3B1D17"/>'
        '<path d="M21 33l7 2M43 33l-7 2" stroke="#3B1D17" stroke-width="2" stroke-linecap="round"/>'
        '<path d="M26 48q6-5 12 0" stroke="#3B1D17" stroke-width="2.4" fill="none" stroke-linecap="round"/>'
        '<path d="M42 42q2 3.5 0 5.5q-2-2 0-5.5z" fill="#8EC5F0"/>'
    ),
}


def mascot_svg(mood: str = "hint", size: int = 56) -> str:
    """Apple mascot «Апорт»: hint / happy / sad."""
    face = _FACES.get(mood, _FACES["hint"])
    return (
        f'<svg class="fs-mascot-svg {esc(mood)}" width="{size}" height="{size}" viewBox="0 0 64 64" '
        'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Aport">'
        '<path d="M32 19c-4-4-14-6-20 2-6 8-4 22 2 30 4 6 10 9 14 8 2-.5 3-1 4-1s2 .5 4 1c4 1 10-2 14-8 '
        '6-8 8-22 2-30-6-8-16-6-20-2z" fill="#C8202F"/>'
        '<path d="M32 19c-4-4-14-6-20 2-2 3-3 7-3 11 4-9 12-12 23-9z" fill="#E0414E" opacity=".55"/>'
        '<ellipse cx="18" cy="29" rx="3" ry="6" fill="#FFFFFF" opacity=".25" transform="rotate(25 18 29)"/>'
        '<path d="M32 19c0-5 1-8 4-11" stroke="#6B4423" stroke-width="3" stroke-linecap="round" fill="none"/>'
        '<path d="M35 11c4-5 11-6 15-4-2 5-8 8-15 4z" fill="#3E8E4C"/>'
        f"{face}</svg>"
    )


def _svg_uri(svg: str) -> str:
    return "data:image/svg+xml;utf8," + quote(svg, safe=" =:/'(),.-")


def _mountains_uri(t: dict[str, str]) -> str:
    """Zailiysky Alatau silhouette for page headers: far ridge, near ridge, snow caps."""
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 1200 140' preserveAspectRatio='none'>"
        f"<path d='M0 140V96l90-36 80 28 90-48 80 38 90-48 90 42 80-27 90 40 90-50 90 35 90-20 90 32 80-24 70 17v65z' fill='{t['mountain-far']}'/>"
        f"<path d='M0 140v-28l120-32 90 24 110-42 80 36 100-28 100 36 120-48 100 38 110-22 110 34 100-24 60 12v44z' fill='{t['mountain-near']}'/>"
        f"<path d='M320 62l-16 10 8-1 8 6 7-7 9 3zM720 58l-18 11 9-1 9 7 8-8 10 4z' fill='{t['snow']}'/>"
        "</svg>"
    )
    return _svg_uri(svg)


def _ornament_uri(color: str) -> str:
    """«Қошқар мүйіз» (ram's horn) motif, kept small and single-colour."""
    svg = (
        "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' "
        f"stroke='{color}' stroke-width='1.8' stroke-linecap='round'>"
        "<path d='M12 21v-8'/>"
        "<path d='M12 13c0-5-4-8-7-6-2 1.5-1 5 2 4.5 1.5-.3 1.6-2.2.3-2.5'/>"
        "<path d='M12 13c0-5 4-8 7-6 2 1.5 1 5-2 4.5-1.5-.3-1.6-2.2-.3-2.5'/>"
        "</svg>"
    )
    return _svg_uri(svg)


# --------------------------------------------------------------------------------------
# Global CSS
# --------------------------------------------------------------------------------------
_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;600;700;800&family=Unbounded:wght@500;600;700&family=JetBrains+Mono:wght@500;700&display=swap');

.stApp { background: var(--bg); }
/* the theme-sync <script> renders as an empty element; keep it out of the layout */
.stElementContainer:has(> .stHtml script:only-child), [data-testid="stElementContainer"]:has(> [data-testid="stHtml"] script:only-child) { display: none; }
.stApp, .stApp button, .stApp input, .stApp textarea, .stApp label, .stApp p, .stApp li, .stApp td, .stApp th { font-family: var(--font-ui); }
.stApp h1, .stApp h2 { font-family: var(--font-head); letter-spacing: -0.01em; font-weight: 600; color: var(--ink); }
.stApp h3, .stApp h4 { font-family: var(--font-ui); font-weight: 800; letter-spacing: -0.01em; color: var(--ink); }
.num, .fs-price, .fs-kpi-value, .fs-code, .fs-counter-value { font-variant-numeric: tabular-nums; }

/* Chrome: keep only the compact settings menu (theme switch), hide deploy / footer */
footer, [data-testid="stDecoration"], [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"] { display: none !important; }
header[data-testid="stHeader"] { background: transparent; }
.block-container, [data-testid="stMainBlockContainer"] { padding-top: 1.5rem !important; padding-bottom: 3rem !important; max-width: 1240px; }

/* Sidebar */
section[data-testid="stSidebar"] { background: var(--surface); border-right: 1px solid var(--line); }
.fs-brand { display: flex; align-items: center; gap: var(--s-3); padding: 0 2px var(--s-4) 2px; border-bottom: 1px solid var(--line); margin-bottom: var(--s-4); }
.fs-brand-name { font-family: var(--font-head); font-weight: 600; font-size: 1.05rem; color: var(--ink); letter-spacing: -0.01em; }
.fs-brand-name span { color: var(--apple); }
.fs-brand-sub { font-size: .7rem; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; margin-top: 2px; }
.fs-user { padding: 2px 2px var(--s-3) 2px; }
.fs-user-name { font-weight: 800; color: var(--ink); font-size: .95rem; }
.fs-user-meta { color: var(--muted); font-size: .8rem; margin-top: 4px; }
.fs-nav-label { font-size: .7rem; font-weight: 700; color: var(--muted); letter-spacing: .08em; text-transform: uppercase; margin: 6px 2px 4px 2px; }
section[data-testid="stSidebar"] [role="radiogroup"] { gap: 2px; }
section[data-testid="stSidebar"] [role="radiogroup"] label { width: 100%; padding: 8px 10px; border-radius: var(--r-sm); margin: 0; border-left: 3px solid transparent; transition: background-color .15s ease; }
section[data-testid="stSidebar"] [role="radiogroup"] label > div > div:first-child:not([data-testid]) { display: none; }
section[data-testid="stSidebar"] [role="radiogroup"] label p { font-size: .9rem; color: var(--ink-2); }
section[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: var(--surface-2); }
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) { background: var(--apple-soft); border-left-color: var(--apple); }
section[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) p { color: var(--apple); font-weight: 700; }

/* Buttons: default / hover / active / focus / disabled */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button, .stLinkButton > a {
  border-radius: var(--r-md) !important; font-weight: 700 !important; box-shadow: none !important; min-height: 40px;
  transition: background-color .15s ease, border-color .15s ease, transform .08s ease !important;
}
.stButton > button:active, .stDownloadButton > button:active, .stFormSubmitButton > button:active, .stLinkButton > a:active { transform: translateY(1px); }
.stButton > button:focus-visible, .stDownloadButton > button:focus-visible, .stFormSubmitButton > button:focus-visible, .stLinkButton > a:focus-visible {
  outline: none !important; box-shadow: 0 0 0 3px var(--focus) !important;
}
.stButton > button:disabled, .stFormSubmitButton > button:disabled { opacity: .5; cursor: not-allowed; }
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {
  background: var(--apple) !important; border: 1px solid var(--apple) !important; color: #fff !important;
}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover, .stDownloadButton > button[kind="primary"]:hover {
  background: var(--apple-hover) !important; border-color: var(--apple-hover) !important;
}
.stButton > button[kind="secondary"], .stLinkButton > a, .stDownloadButton > button[kind="secondary"], .stFormSubmitButton > button[kind="secondary"] {
  background: var(--surface) !important; border: 1px solid var(--line-strong) !important; color: var(--ink) !important;
}
.stButton > button[kind="secondary"]:hover, .stLinkButton > a:hover, .stDownloadButton > button[kind="secondary"]:hover { border-color: var(--ink-2) !important; background: var(--surface-2) !important; }

/* Surfaces */
[data-testid="stForm"] { background: var(--surface); border: 1px solid var(--line) !important; border-radius: var(--r-md); box-shadow: var(--shadow-sm); }
[data-testid="stExpander"] details { background: var(--surface); border: 1px solid var(--line) !important; border-radius: var(--r-md) !important; }
[data-testid="stDataFrame"] { border: 1px solid var(--line); border-radius: var(--r-md); overflow: hidden; background: var(--surface); }
div[data-testid="stMetric"] { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md); padding: 14px 16px; }
[data-testid="stAlert"] { border-radius: var(--r-md); }
.stTabs [data-baseweb="tab"] { font-weight: 700; }
.fs-card { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md); box-shadow: var(--shadow-sm); }

/* Page header with Alatau silhouette */
.fs-page { position: relative; margin: 0 0 var(--s-5) 0; padding: var(--s-5) var(--s-5) 76px var(--s-5); border: 1px solid var(--line);
  border-radius: var(--r-lg); background: var(--surface) var(--mountains) bottom / 100% 70px no-repeat; overflow: hidden; box-shadow: var(--shadow-sm); }
.fs-eyebrow { display: flex; align-items: center; gap: 6px; font-size: .72rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.fs-eyebrow::before { content: ""; width: 16px; height: 16px; background: var(--ornament) center / contain no-repeat; }
.fs-page h1 { font-size: 1.85rem; margin: 6px 0 0 0; padding: 0; line-height: 1.2; }
.fs-page p { color: var(--muted); margin: 8px 0 0 0; font-size: .95rem; max-width: 760px; }
.fs-page-meta { margin-top: var(--s-3); display: flex; flex-wrap: wrap; gap: 6px; }
.fs-page-meta span { font-size: .78rem; font-weight: 600; color: var(--ink-2); background: var(--surface-2); border: 1px solid var(--line); border-radius: var(--r-pill); padding: 3px 10px; }

/* Section header */
.fs-section { margin: 26px 0 12px 0; }
.fs-section h3 { font-size: 1.12rem !important; margin: 0 !important; padding: 0 !important; }
.fs-section p { color: var(--muted); font-size: .86rem; margin: 3px 0 0 0; }

/* KPI */
.fs-kpi { padding: 16px 18px; height: 100%; min-height: 108px; }
.fs-kpi-label { color: var(--muted); font-size: .72rem; font-weight: 700; text-transform: uppercase; letter-spacing: .05em; }
.fs-kpi-value { font-family: var(--font-head); font-size: 1.55rem; font-weight: 600; color: var(--ink); margin-top: 8px; white-space: nowrap; letter-spacing: -0.02em; }
.fs-kpi-sub { font-size: .8rem; margin-top: 4px; color: var(--muted); }
.fs-kpi-sub.danger { color: var(--apple); } .fs-kpi-sub.success { color: var(--leaf); }

/* Badges */
.fs-badge { display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px; border-radius: var(--r-pill); font-size: .72rem; font-weight: 700; line-height: 1.6; white-space: nowrap; border: 1px solid transparent; }
.fs-badge.danger { background: var(--apple-soft); color: var(--apple); border-color: var(--apple-line); }
.fs-badge.warning { background: var(--amber-soft); color: var(--amber); border-color: var(--amber-line); }
.fs-badge.success { background: var(--leaf-soft); color: var(--leaf); border-color: var(--leaf-line); }
.fs-badge.info { background: var(--sky-soft); color: var(--sky); border-color: transparent; }
.fs-badge.neutral { background: var(--surface-2); color: var(--ink-2); border-color: var(--line); }
.fs-badge.award::before { content: ""; width: 13px; height: 13px; background: var(--ornament-leaf) center / contain no-repeat; }
.fs-badge.award.locked { background: var(--surface-2); color: var(--muted); border-color: var(--line); }
.fs-badge.award.locked::before { background-image: var(--ornament-muted); }

/* Mascot */
.fs-mascot { display: flex; align-items: flex-end; gap: var(--s-3); margin: var(--s-2) 0 var(--s-4) 0; }
.fs-mascot-svg { flex: 0 0 auto; }
.fs-mascot-svg.happy { animation: fs-hop 1.1s cubic-bezier(.3,1.6,.5,1) .15s 2 both; }
.fs-mascot-svg.sad { filter: saturate(.75); }
.fs-bubble { position: relative; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-lg); border-bottom-left-radius: 4px;
  padding: 10px 14px; font-size: .9rem; color: var(--ink-2); box-shadow: var(--shadow-sm); max-width: 640px; }
.fs-bubble b { color: var(--ink); }
.fs-mascot.happy .fs-bubble { border-color: var(--leaf-line); background: var(--leaf-soft); }
.fs-mascot.sad .fs-bubble { border-color: var(--apple-line); background: var(--apple-soft); }

/* Eco counter that «jumps» after a booking */
.fs-counter { padding: 14px 18px; display: flex; align-items: center; justify-content: space-between; gap: var(--s-4); }
.fs-counter-value { font-family: var(--font-head); font-size: 1.9rem; font-weight: 600; color: var(--leaf); display: inline-flex; align-items: baseline; gap: 8px; }
.fs-counter.bump .fs-counter-value { animation: fs-bump .8s cubic-bezier(.3,1.7,.5,1) .25s both; transform-origin: left bottom; }
.fs-delta { font-family: var(--font-ui); font-size: .85rem; font-weight: 800; color: var(--leaf); background: var(--leaf-soft); border-radius: var(--r-pill); padding: 2px 8px; }
.fs-counter.bump .fs-delta { animation: fs-float 1.8s ease-out .3s both; }
.fs-count { animation: fs-count 1.4s cubic-bezier(.2,.8,.2,1) .2s both; counter-reset: fsn var(--n); }
.fs-count::after { content: counter(fsn); }
@property --n { syntax: '<integer>'; initial-value: 0; inherits: false; }
@keyframes fs-count { from { --n: 0; } to { --n: var(--to); } }
@keyframes fs-bump { 0% { transform: scale(.7) translateY(8px); opacity: .3; } 55% { transform: scale(1.14) translateY(-6px); opacity: 1; } 100% { transform: none; } }
@keyframes fs-float { 0% { transform: translateY(10px); opacity: 0; } 25% { transform: translateY(-4px); opacity: 1; } 100% { transform: translateY(0); opacity: 1; } }
@keyframes fs-hop { 0%, 100% { transform: translateY(0); } 40% { transform: translateY(-8px) rotate(-4deg); } 70% { transform: translateY(0) rotate(2deg); } }

/* Skeletons */
.fs-skel { background: linear-gradient(90deg, var(--skel) 25%, var(--skel-hi) 37%, var(--skel) 63%); background-size: 400% 100%;
  animation: fs-shimmer 1.4s ease infinite; border-radius: var(--r-sm); }
@keyframes fs-shimmer { 0% { background-position: 100% 50%; } 100% { background-position: 0 50%; } }
.fs-skel-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: var(--s-4); margin: var(--s-2) 0 var(--s-4) 0; }
.fs-skel-card { padding: 0 0 var(--s-4) 0; overflow: hidden; }
.fs-skel-card .fs-skel.img { height: 150px; border-radius: 0; }
.fs-skel-card .fs-skel.line { height: 12px; margin: 12px 14px 0 14px; }
.fs-skel-card .fs-skel.line.w60 { width: 60%; } .fs-skel-card .fs-skel.line.w40 { width: 40%; height: 18px; }
.fs-skel-lines { padding: var(--s-4); }
.fs-skel-lines .fs-skel { height: 12px; margin-bottom: 10px; }
.fs-skel-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: var(--s-4); margin-bottom: var(--s-4); }
.fs-skel-kpis .fs-card { padding: 16px 18px; }

/* Product card: the bordered Streamlit container is the card */
div[class*="st-key-pcard"] { background: var(--surface); border: 1px solid var(--line) !important; border-radius: var(--r-md) !important;
  padding: 0 0 14px 0 !important; gap: 0 !important; overflow: hidden; box-shadow: var(--shadow-sm); transition: box-shadow .2s ease, transform .2s ease; }
div[class*="st-key-pcard"]:hover { box-shadow: var(--shadow-md); transform: translateY(-2px); }
div[class*="st-key-pcard"] > div { gap: 0 !important; }
div[class*="st-key-pcard"] .stButton { padding: 14px 14px 0 14px; }
.fs-photo { position: relative; height: 165px; overflow: hidden; border-radius: 8px 8px 0 0;
  background: linear-gradient(90deg, var(--skel) 25%, var(--skel-hi) 37%, var(--skel) 63%); background-size: 400% 100%; animation: fs-shimmer 1.4s ease infinite; }
.fs-photo img { position: relative; width: 100%; height: 165px; object-fit: cover; display: block; }
.fs-photo .fs-off { position: absolute; top: 10px; left: 10px; background: var(--apple); color: #fff; font-variant-numeric: tabular-nums;
  font-weight: 800; font-size: .78rem; padding: 3px 8px; border-radius: var(--r-pill); }
.fs-photo .fs-until { position: absolute; top: 10px; right: 10px; background: rgba(255,255,255,.94); color: #1F1A17;
  font-size: .74rem; font-weight: 700; padding: 3px 9px; border-radius: var(--r-pill); }
.fs-pbody { padding: 12px 14px 0 14px; }
.fs-pshop { color: var(--muted); font-size: .78rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.fs-ptitle { font-weight: 800; font-size: 1rem; color: var(--ink); margin-top: 3px; line-height: 1.3; min-height: 2.6em;
  display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.fs-prow { display: flex; align-items: baseline; gap: 8px; margin-top: 10px; }
.fs-price { font-size: 1.35rem; font-weight: 800; color: var(--ink); letter-spacing: -0.02em; }
.fs-old { color: var(--muted); text-decoration: line-through; font-size: .84rem; }
.fs-pmeta { margin-top: 2px; padding-bottom: 2px; font-size: .78rem; color: var(--muted); }
.fs-pmeta .urgent { color: var(--apple); font-weight: 700; }
.fs-ptags { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 8px; }
.fs-tag { font-size: .72rem; line-height: 1.5; padding: 1px 8px; border-radius: var(--r-pill); border: 1px solid var(--line);
  background: var(--surface-2); color: var(--muted); }
.fs-tag.halal { background: var(--leaf-soft); color: var(--leaf); border-color: var(--leaf-line); font-weight: 700; }
.fs-tag.free { color: var(--leaf); }

/* Context forecast */
.fs-ctx-week { display: grid; grid-template-columns: repeat(7, minmax(108px, 1fr)); gap: 8px; overflow-x: auto;
  padding-bottom: 4px; margin: 4px 0 6px; }
.fs-ctx-day { background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md, 12px); padding: 10px 11px;
  display: flex; flex-direction: column; gap: 4px; min-height: 112px; }
.fs-ctx-day.wknd { background: var(--surface-2); }
.fs-ctx-date { font-weight: 700; font-size: .85rem; color: var(--ink); }
.fs-ctx-weather { font-size: .76rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.fs-ctx-tags { display: flex; flex-wrap: wrap; gap: 4px; flex: 1; align-content: flex-start; }
.fs-ctx-tags span { font-size: .7rem; font-weight: 600; padding: 1px 7px; border-radius: 99px; background: var(--surface-2);
  color: var(--ink-2); border: 1px solid var(--line); }
.fs-ctx-factor { font-weight: 800; font-size: 1rem; color: var(--muted); font-variant-numeric: tabular-nums; }
.fs-ctx-day.up .fs-ctx-factor { color: var(--leaf); }
.fs-ctx-day.down .fs-ctx-factor { color: var(--apple); }
.fs-ctx-why { font-size: .84rem; color: var(--ink-2); margin-top: 2px; }
.fs-ctx-why ul { margin: 4px 0 0 18px; padding: 0; }
.fs-ctx-why li { margin: 2px 0; }
.fs-iftar { padding: 14px 18px; border-left: 3px solid var(--leaf); }

/* Eco-leagues */
.fs-league-row { display: flex; gap: 12px; align-items: flex-start; padding: 10px 0; border-bottom: 1px solid var(--line); }
.fs-league-row:last-child { border-bottom: 0; }
.fs-league-row.mine .fs-league-name { color: var(--leaf); }
.fs-league-rank { flex: 0 0 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; font-weight: 800;
  font-size: .8rem; background: var(--surface-2); color: var(--muted); font-variant-numeric: tabular-nums; }
.fs-league-row:first-child .fs-league-rank { background: var(--leaf); color: #fff; }
.fs-league-main { flex: 1; min-width: 0; }
.fs-league-name { display: flex; justify-content: space-between; gap: 8px; font-weight: 700; color: var(--ink); font-size: .92rem; }
.fs-league-name span { font-variant-numeric: tabular-nums; color: var(--ink-2); font-weight: 700; }
.fs-league-bar { height: 6px; border-radius: 99px; background: var(--surface-2); margin-top: 6px; overflow: hidden; }
.fs-league-bar div { height: 100%; border-radius: 99px; background: var(--leaf); }
.fs-league-meta { font-size: .76rem; color: var(--muted); margin-top: 3px; }

/* Ratings and reviews */
.fs-star path { fill: var(--line-strong); }
.fs-star.full path { fill: var(--amber); }
.fs-stars { display: inline-flex; gap: 1px; vertical-align: -2px; }
.fs-rating { display: inline-flex; align-items: center; gap: 3px; font-size: .78rem; color: var(--ink); }
.fs-rating small { color: var(--muted); font-size: .74rem; }
.fs-review { padding: 10px 0 12px; border-bottom: 1px solid var(--line); }
.fs-review:last-child { border-bottom: 0; }
.fs-review-head { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.fs-review-date { color: var(--muted); font-size: .76rem; margin-left: auto; }
.fs-review-item { color: var(--muted); font-size: .8rem; margin-top: 2px; }
.fs-review-text { margin-top: 6px; font-size: .9rem; color: var(--ink); line-height: 1.45; }
.fs-review-photo { display: block; margin-top: 8px; max-width: 180px; border-radius: 10px; border: 1px solid var(--line); }

/* «Последний звонок»: countdown to the end of the venue's pickup window */
.fs-lc { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 8px 12px;
  margin-bottom: 10px; border-radius: var(--r-md, 12px); background: var(--surface-2); border: 1px solid var(--line); }
.fs-lc-label { font-size: .76rem; color: var(--muted); line-height: 1.3; }
.fs-lc-label b { display: block; color: var(--ink); font-size: .8rem; }
.fs-countdown { font-variant-numeric: tabular-nums; font-weight: 800; font-size: 1.15rem; color: var(--ink);
  letter-spacing: -0.01em; white-space: nowrap; }
.fs-lc.hot { background: var(--apple-soft, #FBE9E7); border-color: var(--apple); }
.fs-lc.hot .fs-countdown, .fs-lc.hot .fs-lc-label b { color: var(--apple); }
.fs-lc.soon .fs-countdown { color: var(--muted); }
.fs-lc.done { opacity: .55; }
.fs-lc-banner { display: flex; align-items: center; justify-content: space-between; gap: 14px; padding: 12px 16px;
  border-radius: var(--r-lg, 16px); border: 1px solid var(--apple); background: var(--apple-soft, #FBE9E7); margin: 4px 0 6px; }
.fs-lc-banner .t { font-weight: 800; color: var(--apple); }
.fs-lc-banner .s { font-size: .84rem; color: var(--ink); }

/* Waitlist */
.fs-wl { padding: 12px 14px; }
.fs-wl-name { font-weight: 800; color: var(--ink); }
.fs-wl-meta { font-size: .8rem; color: var(--muted); margin-top: 2px; }
.fs-wl-pos { display: inline-block; margin-top: 8px; font-size: .78rem; font-weight: 700; padding: 2px 10px;
  border-radius: var(--r-pill); background: var(--sky-soft); color: var(--sky); }

/* Pickup points */
.fs-point { padding: 14px 16px; margin-bottom: 8px; }
.fs-point-head { display: flex; justify-content: space-between; gap: 12px; }
.fs-point-name { font-weight: 800; color: var(--ink); }
.fs-point-addr { color: var(--muted); font-size: .82rem; margin-top: 2px; }
.fs-point-dist { text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; font-weight: 800; color: var(--sky); }
.fs-point-dist small { display: block; font-weight: 500; color: var(--muted); font-size: .76rem; }
.fs-point-tags { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 10px; }

/* Boarding-pass ticket */
.fs-ticket { display: flex; background: var(--surface); border: 1px solid var(--line); border-radius: var(--r-md); margin-bottom: 8px; overflow: hidden; box-shadow: var(--shadow-sm); }
.fs-ticket-main { flex: 1 1 auto; padding: 16px 18px; min-width: 0; }
.fs-ticket-eyebrow { font-size: .68rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; color: var(--muted); }
.fs-ticket-shop { font-weight: 800; font-size: 1.02rem; color: var(--ink); margin-top: 4px; }
.fs-ticket-item { color: var(--ink-2); font-size: .88rem; margin-top: 2px; }
.fs-ticket-grid { display: grid; grid-template-columns: auto 1fr; gap: 3px 12px; margin: 12px 0 0 0; font-size: .82rem; }
.fs-ticket-grid dt { color: var(--muted); } .fs-ticket-grid dd { margin: 0; color: var(--ink); }
.fs-ticket-links { margin-top: 12px; font-size: .82rem; }
.fs-ticket-links a { color: var(--sky); font-weight: 700; text-decoration: none; border-bottom: 1px solid var(--sky-soft); }
.fs-ticket-links a + a { margin-left: 14px; }
.fs-ticket-stub { position: relative; flex: 0 0 168px; border-left: 2px dashed var(--line); padding: 16px 14px; display: flex;
  flex-direction: column; justify-content: center; align-items: center; text-align: center; background: var(--surface-2); }
.fs-ticket-stub::before, .fs-ticket-stub::after { content: ""; position: absolute; left: -9px; width: 16px; height: 16px; border-radius: 50%;
  background: var(--bg); border: 1px solid var(--line); }
.fs-ticket-stub::before { top: -9px; } .fs-ticket-stub::after { bottom: -9px; }
.fs-code-label { font-size: .66rem; letter-spacing: .1em; text-transform: uppercase; color: var(--muted); font-weight: 700; }
.fs-code { font-family: var(--font-mono); font-size: 1.55rem; font-weight: 700; color: var(--ink); margin: 4px 0 10px 0; letter-spacing: .02em; }
.fs-ticket.done .fs-code { color: var(--muted); }

/* Empty state */
.fs-empty { display: flex; align-items: center; gap: var(--s-4); padding: var(--s-5); border: 1px dashed var(--line-strong); border-radius: var(--r-lg); background: var(--surface); margin: 6px 0; }
.fs-empty-title { font-weight: 800; color: var(--ink); }
.fs-empty-text { color: var(--muted); font-size: .9rem; margin-top: 4px; }

/* Eco level / lists */
.fs-level { height: 8px; background: var(--surface-2); border-radius: var(--r-pill); overflow: hidden; margin-top: 10px; }
.fs-level > div { height: 100%; background: linear-gradient(90deg, var(--leaf), var(--apple)); border-radius: var(--r-pill); }
.fs-list-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 9px 0; border-bottom: 1px solid var(--line); font-size: .88rem; color: var(--ink-2); }
.fs-list-row:last-child { border-bottom: none; }
.fs-list-row .off { color: var(--muted); }

/* Auth demo cards */
.fs-demo { padding: 14px 16px; margin-bottom: 10px; }
.fs-demo-title { font-weight: 800; color: var(--ink); }
.fs-demo-text { color: var(--muted); font-size: .82rem; margin-top: 2px; }

/* Mobile-first adjustments (phones ≈ 80% of buyers) */
@media (max-width: 640px) {
  .block-container, [data-testid="stMainBlockContainer"] { padding: 3.25rem .75rem 4rem .75rem !important; }
  .fs-page { padding: var(--s-4) var(--s-4) 60px var(--s-4); background-size: 100% 54px; border-radius: var(--r-md); }
  .fs-page h1 { font-size: 1.35rem; }
  .fs-page p { font-size: .9rem; }
  .fs-kpi { min-height: 0; padding: 12px 14px; }
  .fs-kpi-value { font-size: 1.3rem; }
  .fs-ticket { flex-direction: column; }
  .fs-ticket-stub { flex-basis: auto; border-left: none; border-top: 2px dashed var(--line); flex-direction: row; justify-content: space-between; gap: 10px; }
  .fs-ticket-stub::before, .fs-ticket-stub::after { display: none; }
  .fs-code { margin: 0; font-size: 1.35rem; }
  .fs-skel-grid { grid-template-columns: 1fr; }
  .fs-skel-kpis { grid-template-columns: repeat(2, 1fr); }
  .fs-empty { flex-direction: column; text-align: center; }
  .fs-counter { flex-direction: column; align-items: flex-start; }
  .stButton > button, .stFormSubmitButton > button, .stLinkButton > a { min-height: 44px; }
  .fs-photo, .fs-photo img { height: 190px; }
}
@media (prefers-reduced-motion: reduce) {
  .fs-skel, .fs-photo, .fs-counter.bump .fs-counter-value, .fs-counter.bump .fs-delta, .fs-mascot-svg.happy, .fs-count { animation: none !important; }
  div[class*="st-key-pcard"]:hover { transform: none; }
}
</style>
"""


def _theme_vars(mode: str) -> str:
    t = TOKENS[mode]
    lines = [f"--{k}: {v};" for k, v in t.items()]
    lines += [
        f'--mountains: url("{_mountains_uri(t)}");',
        f'--ornament: url("{_ornament_uri(t["apple"])}");',
        f'--ornament-leaf: url("{_ornament_uri(t["leaf"])}");',
        f'--ornament-muted: url("{_ornament_uri(t["muted"])}");',
    ]
    return "".join(lines)


def _root_vars() -> str:
    """Both theme token sets. :root holds the server's best guess for the first paint;
    html[data-fs-theme] (set by _THEME_SYNC_JS) switches instantly when the viewer changes theme."""
    shared = [f"--s-{k}: {v};" for k, v in SPACE.items()]
    shared += [f"--r-{k}: {v};" for k, v in RADIUS.items()]
    shared += [f"--font-ui: {FONT_UI};", f"--font-head: {FONT_HEAD};", f"--font-mono: {FONT_MONO};"]
    return (
        "<style>"
        f":root{{{''.join(shared)}{_theme_vars(theme_type())}}}"
        f'html[data-fs-theme="light"]{{{_theme_vars("light")}}}'
        f'html[data-fs-theme="dark"]{{{_theme_vars("dark")}}}'
        "</style>"
    )


# Streamlit does not rerun the script when the viewer switches theme, so the page keeps the
# theme in sync itself: it reads the text colour Streamlit applies to <body> (light text ⇒ dark
# theme) and mirrors it to <html data-fs-theme>. Installed once per page.
_THEME_SYNC_JS = """
<script>
(function () {
  if (window.__fsThemeSync) return;
  var root = document.documentElement;
  function luminance(c) {
    var m = (c || "").match(/[\\d.]+/g);
    if (!m || m.length < 3) return 0;
    return (0.299 * m[0] + 0.587 * m[1] + 0.114 * m[2]) / 255;
  }
  function sync() {
    var mode = luminance(getComputedStyle(document.body).color) > 0.5 ? "dark" : "light";
    if (root.getAttribute("data-fs-theme") !== mode) root.setAttribute("data-fs-theme", mode);
  }
  sync();
  window.__fsThemeSync = setInterval(sync, 300);
})();
</script>
"""


# Countdown ticker: every second rewrites each .fs-countdown from its data-deadline (epoch ms).
# The server renders the same text first, so the page reads correctly even before the script runs.
_COUNTDOWN_JS = """
<script>
(function () {
  if (window.__fsCountdown) return;
  function fmt(s) {
    var h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), x = s % 60;
    var mm = (h && m < 10 ? "0" : "") + m, xx = (x < 10 ? "0" : "") + x;
    return h ? h + ":" + mm + ":" + xx : mm + ":" + xx;
  }
  function tick() {
    var now = Date.now();
    document.querySelectorAll(".fs-countdown[data-deadline]").forEach(function (el) {
      var left = Math.max(0, Math.round((+el.getAttribute("data-deadline") - now) / 1000));
      var box = el.closest(".fs-lc");
      if (left === 0) {
        el.textContent = el.getAttribute("data-done") || "0:00";
        if (box) box.classList.add("done");
        return;
      }
      el.textContent = fmt(left);
      var hot = +el.getAttribute("data-hot") || 0;
      if (box && hot && left <= hot && !box.classList.contains("soon")) box.classList.add("hot");
    });
  }
  tick();
  window.__fsCountdown = setInterval(tick, 1000);
})();
</script>
"""


def inject_css() -> None:
    """Inject both themes' design tokens, component styles, the theme-sync and countdown scripts."""
    st.markdown(_root_vars() + _CSS, unsafe_allow_html=True)
    st.html(_THEME_SYNC_JS + _COUNTDOWN_JS, unsafe_allow_javascript=True)


def countdown(row: dict[str, Any], hot_minutes: int = 45) -> str:
    """Strip above a card: «До конца выдачи · 1:23:45» or «Выдача откроется через 25:00».

    Expects the lc_* fields added by last_call.build_feed.
    """
    soon = row.get("lc_state") == "soon"
    seconds = int(row.get("lc_to_open" if soon else "lc_to_close") or 0)
    hot = bool(row.get("lc_hot"))
    if soon:
        return deadline_strip(t("Скоро выдача"), t("откроется через"), seconds, t("Выдача открыта"), tone="soon")
    if hot:
        return deadline_strip(t("Последний звонок"), t("выдача до {0}", row.get("lc_closes", "")), seconds,
                              t("Выдача закрыта"), tone="hot")
    return deadline_strip(t("Выдача идёт"), t("до {0}, осталось", row.get("lc_closes", "")), seconds,
                          t("Выдача закрыта"), hot_after=hot_minutes * 60)


def deadline_strip(title: str, sub: str, seconds: int, done: str, tone: str = "", hot_after: int = 0) -> str:
    """Live countdown strip (ticks in the browser). tone: "" / "hot" / "soon"; turns hot under ``hot_after`` s."""
    import time as _time

    from last_call import fmt_duration

    deadline_ms = int((_time.time() + max(0, int(seconds))) * 1000)
    cls = f"fs-lc {tone}".strip()
    return (
        f'<div class="{cls}"><span class="fs-lc-label"><b>{esc(title)}</b>{esc(sub)}</span>'
        f'<span class="fs-countdown" data-deadline="{deadline_ms}" data-hot="{int(hot_after)}" '
        f'data-done="{esc(done)}">{fmt_duration(seconds)}</span></div>'
    )


# --------------------------------------------------------------------------------------
# HTML components (no leading indentation so Markdown keeps the markup as HTML)
# --------------------------------------------------------------------------------------
def render_html(markup: str) -> None:
    st.markdown(markup, unsafe_allow_html=True)


def badge(text: str, tone: str = "neutral") -> str:
    return f'<span class="fs-badge {esc(tone)}">{esc(text)}</span>'


def award_badge(text: str, earned: bool = True) -> str:
    """Award with the ram's-horn ornament; greyed out until earned."""
    return f'<span class="fs-badge success award{"" if earned else " locked"}">{esc(text)}</span>'


def role_badge(role: str) -> str:
    label, tone = ROLE_LABELS.get(role, (role, "neutral"))
    return badge(t(label), tone)


def status_badge(status: str) -> str:
    label, tone = STATUS_LABELS.get(status, (status, "neutral"))
    return badge(t(label), tone)


def risk_badge(level: str) -> str:
    return badge(t("Риск: {0}", t(level).lower()), RISK_TONES.get(level, "neutral"))


def expiry_badge(days_left: int) -> str:
    days = int(days_left)
    if days <= 0:
        return badge(t("Истекает сегодня"), "danger")
    if days == 1:
        return badge(t("Остался 1 день"), "danger")
    if days == 2:
        return badge(t("Осталось 2 дня"), "warning")
    return badge(t("Срок {0} дн.", days), "neutral")


def brand_html() -> str:
    return (
        f'<div class="fs-brand">{mascot_svg("happy", 38)}<div>'
        '<div class="fs-brand-name">FoodSave<span>.</span>AI</div>'
        f'<div class="fs-brand-sub">{esc(t("Алматы · город яблок"))}</div></div></div>'
    )


def mascot(text: str, mood: str = "hint", size: int = 52) -> None:
    """Apple mascot with a speech bubble. `text` may contain trusted <b> markup only."""
    render_html(f'<div class="fs-mascot {esc(mood)}">{mascot_svg(mood, size)}<div class="fs-bubble">{text}</div></div>')


def hero(title: str, subtitle: str = "", _emoji: str = "", chips: list[str] | None = None, eyebrow: str = "") -> None:
    """Page header on a card with the Alatau silhouette at the bottom."""
    eyebrow_html = f'<div class="fs-eyebrow">{esc(eyebrow or t("FoodSave AI · Алматы"))}</div>'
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


def eco_counter(label: str, total_kg: float, delta_kg: float = 0.0, note: str = "") -> str:
    """Rescued-food counter; with a positive delta the number jumps and a «+N кг» chip floats in."""
    bump = " bump" if delta_kg > 0 else ""
    delta = f'<span class="fs-delta">+{fmt_num(delta_kg, 1)} {esc(t("кг"))}</span>' if delta_kg > 0 else ""
    note_html = f'<div class="fs-kpi-sub">{esc(note)}</div>' if note else ""
    return (
        f'<div class="fs-card fs-counter{bump}"><div><div class="fs-kpi-label">{esc(label)}</div>{note_html}</div>'
        f'<div class="fs-counter-value">{fmt_num(total_kg, 1)} {esc(t("кг"))}{delta}</div></div>'
    )


def count_up(value: int) -> str:
    """Integer that counts up from 0 on first paint (CSS @property; static number as fallback)."""
    v = int(value)
    return f'<span class="fs-count" style="--to:{v}" role="img" aria-label="{v}"></span>'


def product_card(row: dict[str, Any], distance_km: float | None = None) -> str:
    """Marketplace card content: photo with discount and pickup tags, venue, title, prices."""
    is_box = bool(row.get("is_surprise_box"))
    pct = int(row.get("discount_percent", 0))
    stock = int(float(row.get("current_stock", 0)))
    days = int(row.get("expiry_days_left", 0))
    shop_line = esc(row.get("shop_name", ""))
    if distance_km is not None:
        shop_line += " • " + esc(t("{0:.1f} км", distance_km))
    if int(row.get("shop_reviews") or 0):
        shop_line += " • " + rating_chip(float(row.get("shop_rating") or 0), int(row["shop_reviews"]))
    off = f'<span class="fs-off">-{pct}%</span>' if pct else ""
    hours = row.get("shop_hours")
    until_txt = t("до {0}", pickup_until(hours)) if hours else t("до конца дня")
    until = f'<span class="fs-until">{esc(until_txt)}</span>'
    old = f'<span class="fs-old">{fmt_kzt(row["original_price"])}</span>' if pct and row.get("original_price") else ""
    if is_box:
        meta = esc(t("Сюрприз-бокс · осталось {0} шт.", stock))
    elif days <= 1:
        urgent = t("срок сегодня") if days <= 0 else t("срок до завтра")
        meta = f'{esc(t("Осталось {0} шт.", stock))} · <span class="urgent">{esc(urgent)}</span>'
    else:
        meta = esc(t("Осталось {0} шт. · срок {1} дн.", stock, days))
    own = row.get("photo")
    own = own if isinstance(own, str) and own.startswith("data:image/jpeg;base64,") else ""
    img = esc(own or photo_url(row.get("category", ""), row.get("name", ""), is_box))
    return (
        f'<div class="fs-photo"><img src="{img}" alt="{esc(row.get("name", ""))}" loading="lazy">{off}{until}</div>'
        f'<div class="fs-pbody"><div class="fs-pshop">{shop_line}</div>'
        f'<div class="fs-ptitle">{esc(row.get("name", ""))}</div>'
        f'<div class="fs-prow"><span class="fs-price">{fmt_kzt(row.get("unit_price"))}</span>{old}</div>'
        f'<div class="fs-pmeta">{meta}</div>{dietary_tags(row)}</div>'
    )


def dietary_tags(row: dict[str, Any]) -> str:
    """Halal mark and allergens as small chips («Содержит: глютен, молоко» / «Без основных аллергенов»)."""
    codes = parse_allergens(row.get("allergens"))
    chips = []
    if row.get("is_surprise_box") and float(row.get("box_honesty") or 0) > 0:
        hon = "%.1f" % float(row.get("box_honesty"))
        tip = esc(t("Совпадает ли содержимое боксов с описанием — по отзывам"))
        chips.append(f'<span class="fs-tag" title="{tip}">{esc(t("Честность боксов {0}/5", hon))}</span>')
    if row.get("is_halal"):
        chips.append(f'<span class="fs-tag halal">{esc(t("Халал"))}</span>')
    if codes:
        names = ", ".join(t(ALLERGENS[c]).lower() for c in codes)
        chips.append(f'<span class="fs-tag" title="{esc(t("Аллергены"))}">{esc(t("Содержит: {0}", names))}</span>')
    elif "allergens" in row and not row.get("is_surprise_box"):  # a box's contents vary — make no claim
        chips.append(f'<span class="fs-tag free">{esc(t("Без основных аллергенов"))}</span>')
    return f'<div class="fs-ptags">{"".join(chips)}</div>' if chips else ""


def shop_card(shop: dict[str, Any]) -> str:
    """Nearby pickup point with distance and walking time."""
    tags = [badge(t("Выдача {0}", shop.get('working_hours') or '—'), "neutral")]
    if shop.get("deals_count"):
        tags.append(badge(t("{0} предложений", shop['deals_count']), "success"))
    if shop.get("max_discount"):
        tags.append(badge(t("до −{0}%", shop['max_discount']), "danger"))
    if shop.get("reviews_count"):
        tags.append(badge(t("Рейтинг {0} · отзывов: {1}", f"{float(shop['rating']):.1f}", shop['reviews_count']), "neutral"))
    if shop.get("box_honesty"):
        tags.append(badge(t("Честность боксов {0}/5", f"{float(shop['box_honesty']):.1f}"), "success"))
    return (
        f'<div class="fs-card fs-point"><div class="fs-point-head"><div>'
        f'<div class="fs-point-name">{esc(shop.get("display_name"))}</div>'
        f'<div class="fs-point-addr">{esc(t("{0}, Алматы", shop.get("address")))}</div></div>'
        f'<div class="fs-point-dist">{esc(t("{0:.1f} км", shop["distance_km"]))}'
        f'<small>{esc(t("~{0} мин пешком", shop["walk_minutes"]))}</small></div></div>'
        f'<div class="fs-point-tags">{"".join(tags)}</div></div>'
    )



# --------------------------------------------------------------------------------------
# Reviews and ratings (stars are inline SVG — no emoji)
# --------------------------------------------------------------------------------------
_STAR_PATH = "M10 1.5l2.6 5.3 5.9.9-4.3 4.1 1 5.8L10 14.8 4.8 17.6l1-5.8L1.5 7.7l5.9-.9z"


def stars_svg(value: float, size: int = 14) -> str:
    """Five stars, filled to the nearest half."""
    halves = int(round(float(value or 0) * 2))
    out = []
    for i in range(5):
        fill = "full" if halves >= (i + 1) * 2 else ("half" if halves == i * 2 + 1 else "empty")
        out.append(
            f'<svg class="fs-star {fill}" width="{size}" height="{size}" viewBox="0 0 20 20" aria-hidden="true">'
            f'<defs><linearGradient id="fsh{size}"><stop offset="50%" stop-color="var(--amber)"/>'
            f'<stop offset="50%" stop-color="var(--line-strong)"/></linearGradient></defs>'
            f'<path d="{_STAR_PATH}"' + (f' style="fill:url(#fsh{size})"' if fill == "half" else "") + '/></svg>'
        )
    label = esc(t("Оценка {0} из 5", f"{float(value or 0):.1f}"))
    return f'<span class="fs-stars" role="img" aria-label="{label}">{"".join(out)}</span>'


def rating_chip(rating: float, count: int) -> str:
    """«★ 4.7 (23)» for card headers; empty when the venue has no reviews yet."""
    if not count:
        return ""
    return (f'<span class="fs-rating">{_one_star()}'
            f'<b>{float(rating):.1f}</b><small>({int(count)})</small></span>')


def _one_star(size: int = 12) -> str:
    return (f'<svg class="fs-star full" width="{size}" height="{size}" viewBox="0 0 20 20" aria-hidden="true">'
            f'<path d="{_STAR_PATH}"/></svg>')


def review_html(r: dict[str, Any]) -> str:
    """One review: author, date, stars, product, box honesty, text and photo."""
    when = r.get("created_at")
    when_txt = when.strftime("%d.%m.%Y") if hasattr(when, "strftime") else ""
    honesty = (f'<span class="fs-tag halal">{esc(t("Честность бокса {0}/5", r["honesty"]))}</span>'
               if r.get("honesty") else "")
    photo = r.get("photo") or ""
    photo_html = (f'<img class="fs-review-photo" src="{esc(photo)}" alt="{esc(t("Фото бокса"))}" loading="lazy">'
                  if photo.startswith("data:image/jpeg;base64,") else "")
    hidden = f'<span class="fs-tag">{esc(t("Скрыт модератором"))}</span>' if r.get("is_hidden") else ""
    text = esc(r.get("text") or "")
    return (
        f'<div class="fs-review"><div class="fs-review-head"><b>{esc(r.get("author") or "")}</b>'
        f'{stars_svg(r.get("rating", 0))}<span class="fs-review-date">{esc(when_txt)}</span></div>'
        f'<div class="fs-review-item">{esc(r.get("product_name") or "")}</div>'
        f'{f"<div class=fs-review-text>{text}</div>" if text else ""}'
        f'<div class="fs-ptags">{honesty}{hidden}</div>{photo_html}</div>'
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
            f'<div class="fs-ticket-links"><a href="https://2gis.kz/almaty/geo/{lon},{lat}" target="_blank" rel="noopener">{esc(t("Маршрут в 2ГИС"))}</a>'
            f'<a href="https://www.google.com/maps/dir/?api=1&destination={lat},{lon}" target="_blank" rel="noopener">Google Maps</a></div>'
        )
    saved_row = f"<dt>{esc(t('Экономия'))}</dt><dd class='num'>{fmt_kzt(saved)}</dd>" if saved > 0 else ""
    free = bool(booking.get("free"))  # a donation ticket: nothing to pay
    pay_row = (f"<dt>{esc(t('Стоимость'))}</dt><dd><b>{esc(t('Бесплатно'))}</b></dd>" if free
               else f"<dt>{esc(t('К оплате'))}</dt><dd class='num'><b>{fmt_kzt(booking.get('total_price'))}</b></dd>{saved_row}")
    eyebrow = t("Талон пожертвования") if free else t("Талон самовывоза")
    return (
        f'<div class="fs-ticket{done}"><div class="fs-ticket-main">'
        f'<div class="fs-ticket-eyebrow">{esc(eyebrow)}</div>'
        f'<div class="fs-ticket-shop">{esc(booking.get("shop_name"))}</div>'
        f'<div class="fs-ticket-item">{int(booking.get("quantity", 1))} × {esc(booking.get("product_name"))}</div>'
        f'<dl class="fs-ticket-grid"><dt>{esc(t("Адрес"))}</dt><dd>{esc(t("{0}, Алматы", booking.get("shop_address")))}</dd>'
        f'<dt>{esc(t("Выдача"))}</dt><dd>{esc(booking.get("shop_hours") or "—")}</dd>'
        f"{pay_row}</dl>"
        f"{links}</div>"
        f'<div class="fs-ticket-stub"><div class="fs-code-label">{esc(t("Код выдачи"))}</div>'
        f'<div class="fs-code">{esc(short_code(booking.get("display_code")))}</div>{status_badge(status)}</div></div>'
    )


def empty_state(mood: str, title: str, text: str) -> None:
    """Friendly empty state with the mascot. `mood`: hint / happy / sad (anything else → hint)."""
    m = mood if mood in _FACES else "hint"
    render_html(
        f'<div class="fs-empty">{mascot_svg(m, 56)}<div><div class="fs-empty-title">{esc(title)}</div>'
        f'<div class="fs-empty-text">{esc(text)}</div></div></div>'
    )


# --------------------------------------------------------------------------------------
# Skeletons (instead of spinners)
# --------------------------------------------------------------------------------------
def skeleton_html(kind: str = "cards", n: int = 3) -> str:
    if kind == "kpis":
        cell = '<div class="fs-card"><div class="fs-skel" style="height:10px;width:50%"></div><div class="fs-skel" style="height:24px;width:70%;margin-top:12px"></div></div>'
        return f'<div class="fs-skel-kpis">{cell * n}</div>'
    if kind == "lines":
        widths = [92, 78, 85, 60, 70, 88][: max(1, n)]
        rows = "".join(f'<div class="fs-skel" style="width:{w}%"></div>' for w in widths)
        return f'<div class="fs-card fs-skel-lines">{rows}</div>'
    card = ('<div class="fs-card fs-skel-card"><div class="fs-skel img"></div><div class="fs-skel line w60"></div>'
            '<div class="fs-skel line"></div><div class="fs-skel line w40"></div></div>')
    return f'<div class="fs-skel-grid">{card * n}</div>'


@contextmanager
def loading(kind: str = "cards", n: int = 3, caption: str | None = None) -> Iterator[None]:
    """Show a skeleton while the block runs, then remove it."""
    ph = st.empty()
    cap = f'<div class="fs-kpi-sub" style="margin:-6px 0 12px 2px">{esc(caption)}</div>' if caption else ""
    ph.markdown(skeleton_html(kind, n) + cap, unsafe_allow_html=True)
    try:
        yield
    finally:
        ph.empty()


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
    """Unified chart style: transparent background, mountain-blue palette, hairline grid.

    Charts are rendered server-side and do not rerun on a theme switch, so text and grid use
    neutral mid-tones that stay readable on both the cream and the dark background."""
    t = {"muted": "#8A8178", "ink": "#8A8178", "line": "rgba(138,129,120,.22)",
         "surface": "#FFFFFF", "hover_ink": "#1F1A17"}
    multi = len([tr for tr in fig.data if getattr(tr, "showlegend", None) is not False]) > 1
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        colorway=CHART_COLORS,
        separators=". ",  # decimal point, space as thousands separator: 1 800 ₸
        font=dict(family="Manrope, Inter, Segoe UI, sans-serif", color=t["muted"], size=12),
        hoverlabel=dict(bgcolor=t["surface"], bordercolor="#E8DFD0", font=dict(color=t["hover_ink"], family="Manrope, sans-serif")),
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
            title=dict(text=title, x=0, xanchor="left", font=dict(size=14, family="Manrope, sans-serif", color=t["ink"]))
        )
    if height:
        fig.update_layout(height=height)
    if _has_date_x(fig):
        fig.update_xaxes(tickformat="%d.%m", hoverformat="%d.%m.%Y")
    fig.update_xaxes(gridcolor=t["line"], zerolinecolor=t["line"], linecolor=t["line"], showline=False)
    fig.update_yaxes(gridcolor=t["line"], zerolinecolor=t["line"], linecolor=t["line"], showline=False,
                     exponentformat="none", separatethousands=True)
    return fig
