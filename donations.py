"""«Пожертвовать» mode: unsold food goes free of charge to foundations, food banks and social canteens.

Flow
1. A venue offers a product (manually, or automatically once its evening pickup window has closed —
   ``users.auto_donate``). The quantity leaves the storefront at once.
2. Verified charities nearby (``PICKUP_RADIUS_KM``) that accept the category see the offer; the first
   one to accept gets a 4-digit pickup code.
3. The venue enters the code at handover → the donation is «handed» and counts in reports (kg, ₸, CO₂)
   and in the handover act (PDF) for both sides' accounting.

Offers nobody accepts within ``OFFER_HOURS`` (or accepted but not collected within ``HOLD_HOURS``)
expire: food that still has shelf life returns to stock, food at the end of its shelf life is recorded
as a write-off. Only food within its shelf life can be offered.
"""

from __future__ import annotations

import random
from datetime import date, datetime, timedelta
from typing import Any, Callable

import pandas as pd

from database import (
    DONATION_ACCEPTED,
    DONATION_CANCELLED,
    DONATION_EXPIRED,
    DONATION_HANDED,
    DONATION_LIVE,
    DONATION_OFFERED,
    ROLE_ADMIN,
    ROLE_CHARITY,
    ROLE_SHOP,
    Donation,
    Product,
    User,
    _add_sales_entry,
    format_pickup_code,
    init_db,
    parse_pickup_code,
    session_scope,
)
from dietary import ALLERGENS
from eco_league import CO2_PER_KG
from geo_utils import calculate_distance_km
from last_call import CLOSED, almaty_now, window_status

CHARITY_KINDS = ["Благотворительный фонд", "Фудбанк", "Социальная столовая", "Приют"]
PICKUP_RADIUS_KM = 15.0
OFFER_HOURS = 12
HOLD_HOURS = 12
KG_PER_MEAL = 0.42

STATUS_LABELS = {
    DONATION_OFFERED: "Ждёт фонд",
    DONATION_ACCEPTED: "Фонд едет",
    DONATION_HANDED: "Передано",
    DONATION_EXPIRED: "Истекло",
    DONATION_CANCELLED: "Отменено",
}


def _row(d: Donation, shop: User | None, charity: User | None) -> dict[str, Any]:
    return {
        "id": d.id, "act_number": act_number(d.id), "status": d.status, "source": d.source,
        "shop_id": d.shop_id, "shop_name": (shop.organization_name or shop.username) if shop else "—",
        "shop_address": shop.address if shop else "", "shop_hours": shop.working_hours if shop else "",
        "shop_phone": shop.phone if shop else "", "shop_lat": shop.latitude if shop else None,
        "shop_lon": shop.longitude if shop else None,
        "charity_id": d.charity_id, "charity_name": (charity.organization_name or charity.username) if charity else "",
        "charity_address": charity.address if charity else "", "charity_phone": charity.phone if charity else "",
        "charity_kind": charity.charity_kind if charity else "",
        "product_id": d.product_id, "product_name": d.product_name, "category": d.category,
        "quantity": float(d.quantity), "weight_kg": round(float(d.weight_kg), 2), "value_kzt": round(float(d.value_kzt)),
        "is_halal": bool(d.is_halal), "allergens": [a for a in (d.allergens or "").split(",") if a],
        "pickup_code": d.pickup_code, "display_code": format_pickup_code(d.pickup_code) if d.pickup_code else "",
        "created_at": d.created_at, "expires_at": d.expires_at, "accepted_at": d.accepted_at, "handed_at": d.handed_at,
    }


def act_number(donation_id: int) -> str:
    return f"D-{int(donation_id):06d}"


def _active_venue(session, shop_id: int) -> User:
    shop = session.get(User, int(shop_id))
    if not shop or shop.role != ROLE_SHOP or not shop.is_active:
        raise ValueError("Заведение не найдено.")
    if not shop.is_verified:
        raise ValueError("Пожертвования доступны после верификации заведения.")
    return shop


def _active_charity(session, charity_id: int) -> User:
    charity = session.get(User, int(charity_id))
    if not charity or charity.role != ROLE_CHARITY or not charity.is_active:
        raise ValueError("Организация не найдена.")
    if not charity.is_verified:
        raise ValueError("Принимать пожертвования можно после проверки организации администратором.")
    return charity


def _offer(session, shop: User, product: Product, qty: float, source: str, now: datetime) -> Donation:
    if product.owner_id != shop.id:
        raise ValueError("Товар не найден.")
    if int(product.expiry_days_left) < 0:
        raise ValueError("Продукты с истёкшим сроком годности передавать нельзя.")
    if qty <= 0:
        raise ValueError("Количество должно быть больше нуля.")
    if float(product.current_stock) < qty:
        raise ValueError(f"Недостаточно товара: осталось {int(product.current_stock)} шт.")
    product.current_stock = round(float(product.current_stock) - qty, 2)
    d = Donation(
        shop_id=shop.id, product_id=product.id, product_name=product.name, category=product.category,
        quantity=qty, weight_kg=round(float(product.unit_weight_kg or 0.5) * qty, 3),
        value_kzt=round(float(product.original_price or product.unit_price) * qty),
        is_halal=bool(product.is_halal), allergens=product.allergens or "", source=source,
        status=DONATION_OFFERED, created_at=now, expires_at=now + timedelta(hours=OFFER_HOURS),
    )
    session.add(d)
    session.flush()
    return d


def offer_donation(shop_id: int, product_id: int, quantity: float, now: datetime | None = None) -> dict[str, Any]:
    """Venue offers part of a product's stock to charities (manual mode)."""
    now = now or datetime.now()
    with session_scope() as session:
        shop = _active_venue(session, shop_id)
        product = session.get(Product, int(product_id))
        if not product:
            raise ValueError("Товар не найден.")
        d = _offer(session, shop, product, round(float(quantity), 2), "manual", now)
        return _row(d, shop, None)


def cancel_donation(donation_id: int, shop_id: int) -> None:
    """Withdraw an offer nobody has accepted yet; the quantity returns to stock."""
    with session_scope() as session:
        d = session.get(Donation, int(donation_id))
        if not d or d.shop_id != int(shop_id):
            raise ValueError("Пожертвование не найдено.")
        if d.status != DONATION_OFFERED:
            raise ValueError("Отменить можно только предложение, которое ещё не принял фонд.")
        product = session.get(Product, d.product_id) if d.product_id else None
        if product:
            product.current_stock = round(float(product.current_stock) + float(d.quantity), 2)
        d.status = DONATION_CANCELLED


def _close_expired(session, d: Donation, now: datetime) -> None:
    product = session.get(Product, d.product_id) if d.product_id else None
    if product and int(product.expiry_days_left) > 0:
        product.current_stock = round(float(product.current_stock) + float(d.quantity), 2)  # still sellable
    elif product:
        _add_sales_entry(session, product.id, now.date(), 0.0, float(d.quantity))  # end of shelf life → write-off
    d.status = DONATION_EXPIRED


def process_donations(now: datetime | None = None, local_now: datetime | None = None) -> dict[str, int]:
    """Expire stale offers / pickups and make automatic offers for venues whose pickup window closed.

    ``now`` is the naive server time used in the database; ``local_now`` is Almaty time for pickup windows.
    """
    init_db()
    now = now or datetime.now()
    local_now = local_now or almaty_now()
    expired = offered = 0
    with session_scope() as session:
        stale = session.query(Donation).filter(Donation.status.in_(DONATION_LIVE)).all()
        for d in stale:
            deadline = d.expires_at if d.status == DONATION_OFFERED else (d.accepted_at or d.created_at) + timedelta(hours=HOLD_HOURS)
            if now >= deadline:
                _close_expired(session, d, now)
                expired += 1
        venues = (session.query(User)
                  .filter(User.role == ROLE_SHOP, User.auto_donate.is_(True), User.is_active.is_(True),
                          User.is_verified.is_(True)).all())
        for shop in venues:
            status = window_status(shop.working_hours, local_now)
            if not status or status["state"] != CLOSED:
                continue  # sell first: auto-donation starts only after tonight's pickup window
            leftovers = (session.query(Product)
                         .filter(Product.owner_id == shop.id, Product.current_stock >= 1, Product.expiry_days_left == 0)
                         .all())
            for product in leftovers:
                _offer(session, shop, product, float(int(product.current_stock)), "auto", now)
                offered += 1
    return {"expired": expired, "auto_offered": offered}


def _accepts(charity: User, category: str) -> bool:
    cats = [c for c in (charity.accepts or "").split(",") if c]
    return not cats or category in cats


def _distance(a: User, b: User) -> float | None:
    if None in (a.latitude, a.longitude, b.latitude, b.longitude):
        return None
    return round(calculate_distance_km(a.latitude, a.longitude, b.latitude, b.longitude), 1)


def available_for_charity(charity_id: int) -> list[dict[str, Any]]:
    """Open offers this charity may accept: within the radius and in accepted categories, nearest first."""
    with session_scope() as session:
        charity = session.get(User, int(charity_id))
        if not charity or charity.role != ROLE_CHARITY:
            return []
        out = []
        for d in session.query(Donation).filter(Donation.status == DONATION_OFFERED).order_by(Donation.created_at).all():
            shop = session.get(User, d.shop_id)
            if not shop or not shop.is_active or not _accepts(charity, d.category):
                continue
            dist = _distance(charity, shop)
            if dist is not None and dist > PICKUP_RADIUS_KM:
                continue
            row = _row(d, shop, None)
            row["distance_km"] = dist
            out.append(row)
        return sorted(out, key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0, r["expires_at"]))


def _code(session, shop_id: int) -> str:
    used = {c for (c,) in session.query(Donation.pickup_code)
            .filter(Donation.shop_id == shop_id, Donation.status == DONATION_ACCEPTED).all()}
    rng = random.SystemRandom()
    for _ in range(200):
        code = f"{rng.randint(1000, 9999)}"
        if code not in used:
            return code
    raise RuntimeError("Не удалось сгенерировать уникальный код выдачи.")


def accept_donation(donation_id: int, charity_id: int, now: datetime | None = None) -> dict[str, Any]:
    """A charity takes an offer; the first one wins. Returns the donation with its pickup code."""
    now = now or datetime.now()
    with session_scope() as session:
        charity = _active_charity(session, charity_id)
        d = session.get(Donation, int(donation_id))
        if not d or d.status != DONATION_OFFERED or now >= d.expires_at:
            raise ValueError("Это пожертвование уже забрала другая организация или оно истекло.")
        shop = session.get(User, d.shop_id)
        if not _accepts(charity, d.category):
            raise ValueError("Категория не входит в список, который принимает ваша организация.")
        dist = _distance(charity, shop) if shop else None
        if dist is not None and dist > PICKUP_RADIUS_KM:
            raise ValueError("Заведение слишком далеко от вашей организации.")
        d.status, d.charity_id, d.accepted_at = DONATION_ACCEPTED, charity.id, now
        d.pickup_code = _code(session, d.shop_id)
        session.flush()
        return _row(d, shop, charity)


def release_donation(donation_id: int, charity_id: int) -> None:
    """The charity cannot come after all: the offer goes back to the other organisations."""
    with session_scope() as session:
        d = session.get(Donation, int(donation_id))
        if not d or d.charity_id != int(charity_id) or d.status != DONATION_ACCEPTED:
            raise ValueError("Пожертвование не найдено.")
        d.status, d.charity_id, d.accepted_at, d.pickup_code = DONATION_OFFERED, None, None, None


def complete_donation_by_code(shop_id: int, raw_code: str, now: datetime | None = None) -> dict[str, Any]:
    """Venue confirms the handover with the charity's 4-digit code."""
    code = parse_pickup_code(raw_code)
    if len(code) != 4:
        raise ValueError("Введите 4-значный код выдачи (например, #FS-4829).")
    with session_scope() as session:
        d = (session.query(Donation)
             .filter(Donation.shop_id == int(shop_id), Donation.pickup_code == code, Donation.status == DONATION_ACCEPTED)
             .first())
        if not d:
            raise ValueError(f"Пожертвование с кодом {format_pickup_code(code)} не найдено.")
        d.status, d.handed_at = DONATION_HANDED, now or datetime.now()
        session.flush()
        return _row(d, session.get(User, d.shop_id), session.get(User, d.charity_id))


def donations_df(shop_id: int | None = None, charity_id: int | None = None, status: str | None = None) -> pd.DataFrame:
    init_db()
    with session_scope() as session:
        q = session.query(Donation).order_by(Donation.created_at.desc())
        if shop_id is not None:
            q = q.filter(Donation.shop_id == int(shop_id))
        if charity_id is not None:
            q = q.filter(Donation.charity_id == int(charity_id))
        if status:
            q = q.filter(Donation.status == status)
        users = {u.id: u for u in session.query(User).filter(User.role.in_((ROLE_SHOP, ROLE_CHARITY, ROLE_ADMIN))).all()}
        rows = [_row(d, users.get(d.shop_id), users.get(d.charity_id)) for d in q.all()]
    return pd.DataFrame(rows)


def get_donation(donation_id: int) -> dict[str, Any] | None:
    with session_scope() as session:
        d = session.get(Donation, int(donation_id))
        return _row(d, session.get(User, d.shop_id), session.get(User, d.charity_id) if d.charity_id else None) if d else None


def donation_summary(shop_id: int | None = None, charity_id: int | None = None,
                     start: date | None = None, end: date | None = None) -> dict[str, Any]:
    """Handed donations in [start, end]: count, kg, ₸, meals, CO₂ and per-partner breakdown."""
    df = donations_df(shop_id=shop_id, charity_id=charity_id, status=DONATION_HANDED)
    if not df.empty and (start or end):
        ts = pd.to_datetime(df["handed_at"])
        if start:
            df = df[ts >= pd.Timestamp(start)]
            ts = pd.to_datetime(df["handed_at"])
        if end:
            df = df[ts < pd.Timestamp(end) + pd.Timedelta(days=1)]
    kg = round(float(df["weight_kg"].sum()), 1) if not df.empty else 0.0
    by = []
    if not df.empty:
        key = "charity_name" if charity_id is None or shop_id is not None else "shop_name"
        g = df.groupby(key).agg(count=("id", "count"), kg=("weight_kg", "sum"), value=("value_kzt", "sum")).reset_index()
        by = [{"name": r[key], "count": int(r["count"]), "kg": round(float(r["kg"]), 1), "value_kzt": round(float(r["value"]))}
              for _, r in g.sort_values("kg", ascending=False).iterrows()]
    return {"count": int(len(df)), "kg": kg, "value_kzt": round(float(df["value_kzt"].sum())) if not df.empty else 0,
            "meals": int(kg / KG_PER_MEAL), "co2": round(kg * CO2_PER_KG, 1), "by_partner": by}


def report_csv(df: pd.DataFrame, t: Callable[..., str] = lambda s, *a: s.format(*a) if a else s) -> bytes:
    """Accounting export of donations (UTF-8 with BOM so Excel opens Cyrillic correctly)."""
    if df.empty:
        return "﻿".encode("utf-8")
    out = pd.DataFrame({
        t("Акт"): df["act_number"], t("Статус"): df["status"].map(lambda s: t(STATUS_LABELS.get(s, s))),
        t("Создано"): pd.to_datetime(df["created_at"]).dt.strftime("%d.%m.%Y %H:%M"),
        t("Передано"): pd.to_datetime(df["handed_at"]).dt.strftime("%d.%m.%Y %H:%M").fillna(""),
        t("Заведение"): df["shop_name"], t("Организация"): df["charity_name"], t("Товар"): df["product_name"],
        t("Категория"): df["category"].map(t), t("Количество"): df["quantity"], t("Вес, кг"): df["weight_kg"],
        t("Стоимость, ₸"): df["value_kzt"], t("Источник"): df["source"].map(lambda s: t("авто") if s == "auto" else t("вручную")),
    })
    return out.to_csv(index=False).encode("utf-8-sig")


# --------------------------------------------------------------------------------------
# Handover act (PDF)
# --------------------------------------------------------------------------------------
def act_pdf(d: dict[str, Any], t: Callable[..., str] = lambda s, *a: s.format(*a) if a else s) -> bytes:
    """«Акт приёма-передачи пищевой продукции» for a handed donation (A4 portrait)."""
    from esg import CREAM, INK, LEAF, LINE, MUTED, _apple, _fmt_date, _num, _pdf, _text

    if d["status"] != DONATION_HANDED:
        raise ValueError("Акт формируется после передачи по коду.")
    pdf = _pdf("P", "A4")
    W = 210
    _apple(pdf, 18, 16, 11)
    _text(pdf, 31, 17, 100, "FoodSave AI", 12, True)
    _text(pdf, 31, 23, 120, t("Алматы · платформа спасения еды"), 8.5, color=MUTED)
    _text(pdf, 18, 38, W - 36, t("Акт приёма-передачи пищевой продукции № {0}", d["act_number"]), 15, True, align="C", h=7)
    handed = d["handed_at"]
    _text(pdf, 18, 47, W - 36, t("г. Алматы, {0}, {1}", _fmt_date(handed.date(), t), handed.strftime("%H:%M")), 10,
          color=MUTED, align="C")

    def party(y: float, title: str, name: str, address: str, phone: str) -> float:
        _text(pdf, 18, y, 40, title, 9.5, True, color=MUTED)
        y2 = _text(pdf, 58, y, W - 76, name, 10.5, True)
        details = ", ".join(x for x in (address, phone) if x) or "—"
        return _text(pdf, 58, y2 + 0.5, W - 76, details, 9.5, color=MUTED)

    y = party(60, t("Передающая сторона"), d["shop_name"], d["shop_address"] or "", d["shop_phone"] or "")
    y = party(y + 4, t("Принимающая сторона"), d["charity_name"] + (f" ({t(d['charity_kind'])})" if d["charity_kind"] else ""),
              d["charity_address"] or "", d["charity_phone"] or "")
    y += 6
    _text(pdf, 18, y, W - 36, t("Передающая сторона безвозмездно передала, а принимающая сторона приняла следующую пищевую продукцию:"),
          10, h=5)
    y = pdf.get_y() + 3
    cols = [(t("Наименование"), 70), (t("Категория"), 34), (t("Кол-во"), 18), (t("Вес, кг"), 20), (t("Стоимость, ₸"), 32)]
    pdf.set_fill_color(*CREAM)
    pdf.set_draw_color(*LINE)
    x = 18
    for title, w in cols:
        pdf.rect(x, y, w, 8, style="DF")
        _text(pdf, x + 1.5, y + 1.8, w - 3, title, 8.5, True, color=MUTED)
        x += w
    y += 8
    values = [d["product_name"], t(d["category"]), _num(d["quantity"], 0 if float(d["quantity"]).is_integer() else 1),
              _num(d["weight_kg"], 1), _num(d["value_kzt"])]
    x = 18
    for (title, w), v in zip(cols, values):
        pdf.rect(x, y, w, 10, style="D")
        _text(pdf, x + 1.5, y + 2.8, w - 3, str(v), 9.5)
        x += w
    y += 14
    tags = []
    if d["is_halal"]:
        tags.append(t("Халал (по данным заведения)"))
    tags.append(t("Аллергены: {0}", ", ".join(t(ALLERGENS.get(a, a)) for a in d["allergens"])) if d["allergens"] else t("Основные аллергены не указаны"))
    _text(pdf, 18, y, W - 36, " · ".join(tags), 9, color=MUTED)
    y = pdf.get_y() + 3
    notes = [
        t("Продукция передана в пределах срока годности и подлежит употреблению в кратчайший срок."),
        t("Стоимость указана по базовой цене заведения без скидки и приведена для учёта."),
        t("Экологический эффект: {0} кг еды не стали отходами, ≈ {1} кг CO₂-экв. предотвращено.",
          _num(d["weight_kg"], 1), _num(d["weight_kg"] * CO2_PER_KG, 1)),
        t("Основание: заявка на платформе FoodSave AI, код выдачи {0}.", d["display_code"]),
    ]
    for line in notes:
        y = _text(pdf, 18, y, W - 36, "— " + line, 9.5, h=5) + 1
    y += 10
    for i, side in enumerate((t("Передал"), t("Принял"))):
        x = 18 + i * 92
        _text(pdf, x, y, 80, side, 9.5, True)
        pdf.set_draw_color(*INK)
        pdf.line(x, y + 16, x + 80, y + 16)
        _text(pdf, x, y + 17, 80, t("подпись, Ф. И. О."), 7.5, color=MUTED)
        pdf.line(x, y + 30, x + 40, y + 30)
        _text(pdf, x, y + 31, 80, t("М. П. (при наличии)"), 7.5, color=MUTED)
    _text(pdf, 18, 280, W - 36, t("Сформировано автоматически платформой FoodSave AI. Подписи сторон обязательны."),
          7.5, color=LEAF, align="C")
    return bytes(pdf.output())
