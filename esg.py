"""ESG report of a partner venue: metrics, partner level, verifiable certificate number, PDF certificate
and the «Eco Partner FoodSave» door sticker with a QR code. No Streamlit here; texts are translated
through the ``t`` callable passed in by the UI (identity by default, i.e. Russian).

The QR codes open the venue's public page in the app (``?partner=<id>``); the certificate QR also
carries the certificate number (``&cert=...``) so anyone can check the figures on the platform.
"""

from __future__ import annotations

import hashlib
import hmac
import io
import os
import re
from datetime import date, datetime, timedelta
from typing import Any, Callable

import pandas as pd

from database import get_bookings_df, get_sales_history_df, get_shops, get_user
from eco_league import CO2_PER_KG, league_table, rescues, shop_district

KG_PER_MEAL = 0.42  # FareShare / WRAP: one meal ≈ 420 g of food
# Partner levels by kg rescued per year (scaled to the period length).
LEVELS = [("Золотой партнёр", 150.0), ("Серебряный партнёр", 50.0), ("Бронзовый партнёр", 10.0)]
BASE_LEVEL = "Участник программы"
PERIODS = {
    "Y": "За 12 месяцев",
    "T": "С начала года",
    "C": "Прошлый календарный год",
}
_CERT_RE = re.compile(r"^FS-([YTC])(\d{8})-(\d{4,})-([0-9A-F]{8})$")

Tr = Callable[..., str]


def _identity(s: str, *args: Any) -> str:
    return s.format(*args) if args else s


def _setting(name: str, default: str = "") -> str:
    value = os.getenv(name, "").strip()
    if not value:
        try:
            import streamlit as st  # optional: Streamlit Cloud / .streamlit/secrets.toml

            value = str(st.secrets.get(name, "")).strip()
        except Exception:  # noqa: BLE001 — no secrets file or not under Streamlit
            value = ""
    return value or default


def public_base_url() -> str:
    """Address printed in QR codes: FOODSAVE_PUBLIC_URL (env or st.secrets), localhost otherwise."""
    return _setting("FOODSAVE_PUBLIC_URL", "http://localhost:8501").rstrip("/")


def partner_url(shop_id: int, cert_id: str | None = None) -> str:
    url = f"{public_base_url()}/?partner={int(shop_id)}"
    return url + (f"&cert={cert_id}" if cert_id else "")


# --------------------------------------------------------------------------------------
# Periods, certificate number
# --------------------------------------------------------------------------------------
def period_bounds(kind: str, today: date) -> tuple[date, date]:
    """[start, end] inclusive dates of a report period."""
    if kind == "T":
        return date(today.year, 1, 1), today
    if kind == "C":
        return date(today.year - 1, 1, 1), date(today.year - 1, 12, 31)
    return today - timedelta(days=364), today


def _secret() -> bytes:
    # Set FOODSAVE_CERT_SECRET in production; the fallback keeps the demo working.
    return _setting("FOODSAVE_CERT_SECRET", "foodsave-demo-secret").encode("utf-8")


def certificate_id(shop_id: int, kind: str, end: date) -> str:
    payload = f"{int(shop_id)}|{kind}|{end.isoformat()}".encode("utf-8")
    sig = hmac.new(_secret(), payload, hashlib.sha256).hexdigest()[:8].upper()
    return f"FS-{kind}{end:%Y%m%d}-{int(shop_id):04d}-{sig}"


def parse_certificate(cert_id: str) -> dict[str, Any] | None:
    """Shop, period and validity of a certificate number; None if it is not one of ours."""
    m = _CERT_RE.match((cert_id or "").strip().upper())
    if not m:
        return None
    kind, end_s, shop_s, _ = m.groups()
    try:
        end = datetime.strptime(end_s, "%Y%m%d").date()
    except ValueError:
        return None
    shop_id = int(shop_s)
    valid = hmac.compare_digest(certificate_id(shop_id, kind, end), cert_id.strip().upper())
    start = period_bounds(kind, end)[0] if kind != "C" else date(end.year, 1, 1)
    return {"shop_id": shop_id, "kind": kind, "start": start, "end": end, "valid": valid}


# --------------------------------------------------------------------------------------
# Metrics
# --------------------------------------------------------------------------------------
def level_for(kg: float, days: int) -> tuple[str, str | None, float]:
    """(level, next level or None, kg still needed) with yearly thresholds scaled to the period."""
    scale = max(30, days) / 365.0
    current, nxt, need = BASE_LEVEL, None, 0.0
    for title, yearly in reversed(LEVELS):  # bronze → gold
        threshold = round(yearly * scale, 1)
        if kg >= threshold:
            current = title
        else:
            nxt, need = title, round(threshold - kg, 1)
            break
    return current, nxt, need


def shop_esg(shop_id: int, start: date, end: date) -> dict[str, Any]:
    """ESG figures of one venue for [start, end] (completed FoodSave orders + sales history)."""
    shop = get_user(int(shop_id)) or {}
    if shop.get("role") != "shop":
        raise ValueError("Заведение не найдено.")
    lo, hi = datetime.combine(start, datetime.min.time()), datetime.combine(end + timedelta(days=1), datetime.min.time())
    b = get_bookings_df(shop_id=int(shop_id), status="completed")
    if not b.empty:
        b = b[(pd.to_datetime(b["completed_at"]) >= lo) & (pd.to_datetime(b["completed_at"]) < hi)]
    kg = round(float(b["weight_kg"].sum()), 1) if not b.empty else 0.0
    paid = float(b["total_price"].sum()) if not b.empty else 0.0
    original = float(b["original_total"].sum()) if not b.empty else 0.0

    sales = get_sales_history_df(owner_id=int(shop_id))
    waste_rate = None
    if not sales.empty:
        s = sales[(pd.to_datetime(sales["date"]) >= lo) & (pd.to_datetime(sales["date"]) < hi)]
        sold, waste = float(s["quantity_sold"].sum()), float(s["waste_quantity"].sum())
        waste_rate = round(waste / (sold + waste) * 100, 1) if sold + waste > 0 else None

    shops = get_shops(verified_only=False)
    me = next((s for s in shops if int(s["id"]) == int(shop_id)), shop)
    district = shop_district(me) if me else None
    table = league_table(rescues(get_bookings_df(status="completed"), shops), lo, hi, shops)
    rank = int(table.loc[table["district"] == district, "rank"].iloc[0]) if district in set(table["district"]) else None
    days = (end - start).days + 1
    from donations import donation_summary  # local import: donations imports esg for the act PDF

    don = donation_summary(shop_id=int(shop_id), start=start, end=end)
    total = round(kg + don["kg"], 1)
    level, next_level, need = level_for(total, days)
    return {
        "shop_id": int(shop_id),
        "name": shop.get("organization_name") or shop.get("display_name") or "",
        "address": shop.get("address") or "",
        "district": district,
        "district_rank": rank,
        "verified": bool(shop.get("is_verified")),
        "start": start, "end": end, "days": days,
        "kg": kg,  # sold to buyers through FoodSave
        "donated_kg": don["kg"], "donations": don["count"], "donated_value_kzt": don["value_kzt"],
        "kg_total": total,
        "co2": round(total * CO2_PER_KG, 1),
        "meals": int(total / KG_PER_MEAL),
        "orders": int(len(b)),
        "buyers": int(b["buyer_id"].nunique()) if not b.empty else 0,
        "boxes": int(b["is_surprise_box"].sum()) if not b.empty else 0,
        "revenue_kzt": round(paid),
        "buyer_savings_kzt": round(max(0.0, original - paid)),
        "waste_rate_pct": waste_rate,
        "rating": float(me.get("rating") or 0.0),
        "reviews": int(me.get("reviews_count") or 0),
        "box_honesty": me.get("box_honesty"),
        "level": level, "next_level": next_level, "next_need_kg": need,
    }


def report_for(shop_id: int, kind: str, today: date) -> tuple[dict[str, Any], str]:
    start, end = period_bounds(kind, today)
    return shop_esg(shop_id, start, end), certificate_id(shop_id, kind, end)


# --------------------------------------------------------------------------------------
# PDF
# --------------------------------------------------------------------------------------
INK, MUTED, LEAF, APPLE, CREAM, LINE = (31, 26, 23), (110, 104, 98), (47, 125, 62), (196, 43, 43), (250, 246, 239), (228, 222, 212)
FONT = "FS"


def _font_paths() -> tuple[str, str]:
    """A Unicode TTF pair (regular, bold) with Cyrillic and Kazakh letters."""
    custom = _setting("FOODSAVE_PDF_FONT")
    candidates: list[tuple[str, str]] = []
    if custom:
        candidates.append((custom, _setting("FOODSAVE_PDF_FONT_BOLD", custom)))
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
    candidates.append((os.path.join(here, "DejaVuSans.ttf"), os.path.join(here, "DejaVuSans-Bold.ttf")))
    try:
        import matplotlib

        mpl = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
        candidates.append((os.path.join(mpl, "DejaVuSans.ttf"), os.path.join(mpl, "DejaVuSans-Bold.ttf")))
    except ImportError:
        pass
    candidates += [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
    ]
    for regular, bold in candidates:
        if os.path.exists(regular):
            return regular, bold if os.path.exists(bold) else regular
    raise RuntimeError("Не найден шрифт с кириллицей для PDF. Установите matplotlib или укажите FOODSAVE_PDF_FONT.")


def _pdf(orientation: str, fmt: Any):
    from fpdf import FPDF

    pdf = FPDF(orientation=orientation, unit="mm", format=fmt)
    regular, bold = _font_paths()
    pdf.add_font(FONT, "", regular)
    pdf.add_font(FONT, "B", bold)
    pdf.set_auto_page_break(False)
    pdf.set_margins(0, 0, 0)
    pdf.add_page()
    return pdf


def _apple(pdf, x: float, y: float, size: float) -> None:
    """The FoodSave apple: two lobes, a stem and a leaf (vector)."""
    pdf.set_fill_color(*APPLE)
    w = size * 0.56
    pdf.ellipse(x, y + size * 0.18, w, size * 0.8, style="F")
    pdf.ellipse(x + size * 0.44, y + size * 0.18, w, size * 0.8, style="F")
    pdf.set_draw_color(*INK)
    pdf.set_line_width(size * 0.05)
    pdf.line(x + size * 0.5, y + size * 0.24, x + size * 0.56, y + size * 0.02)
    pdf.set_fill_color(*LEAF)
    with pdf.rotation(-30, x + size * 0.62, y + size * 0.1):
        pdf.ellipse(x + size * 0.58, y + size * 0.02, size * 0.36, size * 0.17, style="F")


def _qr(pdf, text: str, x: float, y: float, size: float) -> None:
    """Vector QR code (crisp when printed)."""
    import segno

    qr = segno.make(text, error="m")
    rows = list(qr.matrix)
    border = 2
    n = len(rows) + 2 * border
    cell = size / n
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(x, y, size, size, style="F")
    pdf.set_fill_color(*INK)
    for r, row in enumerate(rows):
        c = 0
        while c < len(row):
            if row[c]:
                start = c
                while c < len(row) and row[c]:
                    c += 1
                pdf.rect(x + (start + border) * cell, y + (r + border) * cell, (c - start) * cell + 0.01, cell + 0.01, style="F")
            else:
                c += 1


def _num(v: float, digits: int = 0) -> str:
    s = f"{v:,.{digits}f}".replace(",", "\u202f")
    return s.replace(".", ",") if digits else s


def _text(pdf, x: float, y: float, w: float, txt: str, size: float, bold: bool = False, color=INK, align: str = "L",
          h: float | None = None) -> float:
    pdf.set_font(FONT, "B" if bold else "", size)
    pdf.set_text_color(*color)
    pdf.set_xy(x, y)
    pdf.multi_cell(w, h or size * 0.45, txt, align=align)
    return pdf.get_y()


def _fmt_date(d: date, t: Tr) -> str:
    months = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября",
              "ноября", "декабря"]
    return t("{0} {1} {2}", d.day, t(months[d.month - 1]), d.year)


def certificate_pdf(report: dict[str, Any], cert_id: str, t: Tr = _identity, issued: date | None = None) -> bytes:
    """A4 landscape ESG certificate."""
    issued = issued or date.today()
    pdf = _pdf("L", "A4")
    W, H = 297, 210
    pdf.set_fill_color(*CREAM)
    pdf.rect(0, 0, W, H, style="F")
    pdf.set_draw_color(*LEAF)
    pdf.set_line_width(1.2)
    pdf.rect(8, 8, W - 16, H - 16)
    pdf.set_line_width(0.3)
    pdf.rect(11, 11, W - 22, H - 22)

    _apple(pdf, 22, 20, 13)
    _text(pdf, 38, 22, 120, "FoodSave AI", 13, True)
    _text(pdf, 38, 28.5, 140, t("Алматы · платформа спасения еды"), 9, color=MUTED)
    _text(pdf, W - 132, 22, 110, t("№ {0}", cert_id), 9, color=MUTED, align="R")
    _text(pdf, W - 132, 28, 110, t("Выдан {0}", _fmt_date(issued, t)), 9, color=MUTED, align="R")

    _text(pdf, 22, 44, W - 44, t("ESG-сертификат"), 30, True, align="C", h=13)
    _text(pdf, 22, 58, W - 44, t("о вкладе в сокращение пищевых отходов"), 13, color=MUTED, align="C")
    _text(pdf, 22, 70, W - 44, t("Настоящим подтверждается, что заведение"), 11, color=MUTED, align="C")
    _text(pdf, 22, 77, W - 44, report["name"], 22, True, align="C", h=10)
    place = ", ".join(x for x in (report["address"], t(report["district"]) if report["district"] else "") if x)
    _text(pdf, 22, 88, W - 44, place, 10, color=MUTED, align="C")
    period = t("{0} — {1}", _fmt_date(report["start"], t), _fmt_date(report["end"], t))
    _text(pdf, 22, 95, W - 44, t("за период {0} спасло через FoodSave AI", period), 11, align="C")

    # level ribbon
    level = t(report["level"]).upper()
    pdf.set_font(FONT, "B", 11)
    lw = pdf.get_string_width(level) + 16
    pdf.set_fill_color(*LEAF)
    pdf.rect((W - lw) / 2, 102, lw, 8, style="F")
    _text(pdf, (W - lw) / 2, 103.6, lw, level, 11, True, color=(255, 255, 255), align="C")

    tiles = [
        (_num(report["kg_total"], 1), t("кг еды спасено")),
        (_num(report["co2"], 1), t("кг CO₂-экв. предотвращено")),
        (_num(report["meals"]), t("порций не попало в мусор")),
        (_num(report["orders"]), t("заказов · {0} покупателей", report["buyers"])),
    ]
    tw, gap, x0, y0 = 58, 6, (W - (4 * 58 + 3 * 6)) / 2, 117
    for i, (value, label) in enumerate(tiles):
        x = x0 + i * (tw + gap)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(*LINE)
        pdf.set_line_width(0.3)
        pdf.rect(x, y0, tw, 26, style="DF")
        _text(pdf, x, y0 + 4, tw, value, 20, True, color=LEAF, align="C", h=9)
        _text(pdf, x + 3, y0 + 15, tw - 6, label, 8.5, color=MUTED, align="C")

    extra = [t("Выручка со спасённой еды: {0} ₸", _num(report["revenue_kzt"])),
             *([t("Передано фондам: {0} кг", _num(report["donated_kg"], 1))] if report["donated_kg"] else []),
             t("Экономия покупателей: {0} ₸", _num(report["buyer_savings_kzt"]))]
    if report["waste_rate_pct"] is not None:
        extra.append(t("Доля списаний: {0}%", _num(report["waste_rate_pct"], 1)))
    if report["reviews"]:
        extra.append(t("Рейтинг: {0} из 5, отзывов: {1}", _num(report["rating"], 1), report["reviews"]))
    if report["district_rank"]:
        extra.append(t("{0}: {1} место в эко-лиге", t(report["district"]), report["district_rank"]))
    _text(pdf, 22, 148, W - 44, "   ·   ".join(extra), 9.5, align="C")

    # footer: method + QR
    qr_size = 30
    _qr(pdf, partner_url(report["shop_id"], cert_id), W - 22 - qr_size, H - 20 - qr_size, qr_size)
    _text(pdf, W - 22 - qr_size - 2, H - 18.5, qr_size + 4, t("Проверить подлинность"), 7, color=MUTED, align="C")
    method = t("Методика: вес — по весу единицы товара, указанному заведением, для выданных заказов FoodSave. "
               "CO₂: 2,5 кг CO₂-экв. на 1 кг пищевых отходов (FAO, 2013). Порция — 0,42 кг (FareShare/WRAP). "
               "Вклад в Цель устойчивого развития ООН 12.3 — сократить пищевые отходы вдвое к 2030 году.")
    _text(pdf, 22, H - 44, W - 44 - qr_size - 12, method, 7.5, color=MUTED, h=3.6)
    _text(pdf, 22, H - 25, 120, t("Подпись: команда FoodSave AI"), 9, True)
    _text(pdf, 22, H - 20, 160, t("Данные сертификата можно сверить по QR-коду на платформе"), 7.5, color=MUTED)
    return bytes(pdf.output())


def sticker_pdf(report: dict[str, Any], t: Tr = _identity) -> bytes:
    """A6 portrait door sticker «Eco Partner FoodSave» with a QR to the venue page."""
    pdf = _pdf("P", (105, 148))  # A6
    W, H = 105, 148
    pdf.set_fill_color(255, 255, 255)
    pdf.rect(0, 0, W, H, style="F")
    pdf.set_fill_color(*LEAF)
    pdf.rect(0, 0, W, 38, style="F")
    pdf.set_fill_color(*CREAM)
    pdf.ellipse(W / 2 - 13, 9, 26, 26, style="F")
    _apple(pdf, W / 2 - 7.5, 13.5, 15)
    _text(pdf, 0, 40, W, "ECO PARTNER", 20, True, color=LEAF, align="C", h=9)
    _text(pdf, 0, 49, W, "FoodSave", 13, True, align="C", h=6)
    name = report["name"] if len(report["name"]) <= 30 else report["name"][:29] + "…"
    _text(pdf, 6, 57, W - 12, name, 10.5, color=MUTED, align="C")
    qr = 52
    _qr(pdf, partner_url(report["shop_id"]), (W - qr) / 2, 65, qr)
    _text(pdf, 8, 119, W - 16, t("Сканируйте — заберите вечером еду со скидкой до 70% и спасите её от мусора"), 8.5,
          align="C", h=4)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.3)
    pdf.line(10, 134, W - 10, 134)
    footer = t("{0} · {1} кг спасено · {2}", t(report["level"]), _num(report["kg_total"], 1), report["end"].year)
    _text(pdf, 4, 137, W - 8, footer, 7.5, True, color=LEAF, align="C")
    _text(pdf, 4, 141.5, W - 8, t("foodsave · Алматы — город яблок"), 6.5, color=MUTED, align="C")
    return bytes(pdf.output())


def qr_png(text: str, scale: int = 10) -> bytes:
    import segno

    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="png", scale=scale, border=2, dark="#1F1A17")
    return buf.getvalue()
