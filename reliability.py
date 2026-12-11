"""Buyer reliability scoring: no-shows and late cancellations limit how much a buyer can book.

No-show
    A booking nobody collected before the venue's pickup window closed (+ ``GRACE_MINUTES``). It is
    closed automatically by ``process_no_shows`` (stock returns to the venue) or marked by the venue
    («Не пришёл») once the window has opened.
Late cancel
    The buyer cancels less than ``LATE_CANCEL_MINUTES`` before the window opens, or during it.

Score (last ``WINDOW_DAYS`` days, after an admin «forgive» if any)
    100 − 25 × no-shows − 8 × late cancels + 4 × pickups (pickup bonus at most +20), clamped to 0…100.

Levels and limits
    ≥ 80  reliable           up to 5 active bookings, up to 2 surprise boxes at once
    50–79 had no-shows       up to 2 active bookings, 1 box
    25–49 limited            1 active booking, no surprise boxes (they are scarce)
    < 25  suspended          no bookings for 7 days after the last no-show, then «limited»
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from database import (
    BOOKING_ACTIVE,
    BOOKING_CANCELLED,
    BOOKING_COMPLETED,
    BOOKING_NO_SHOW,
    ROLE_BUYER,
    Booking,
    Product,
    User,
    _process_waitlist,
    init_db,
    session_scope,
)
from last_call import almaty_now, parse_window

WINDOW_DAYS = 60
GRACE_MINUTES = 30
LATE_CANCEL_MINUTES = 60
NO_SHOW_PENALTY, LATE_PENALTY, PICKUP_BONUS, PICKUP_BONUS_MAX = 25, 8, 4, 20
SUSPEND_DAYS = 7

LEVELS = [  # (min score, key, title, max active bookings, max active boxes)
    (80, "reliable", "Надёжный покупатель", 5, 2),
    (50, "warned", "Были неявки", 2, 1),
    (25, "limited", "Бронирование ограничено", 1, 0),
    (0, "suspended", "Бронирование приостановлено", 0, 0),
]
TIPS = {
    "reliable": "Спасибо, что забираете заказы вовремя.",
    "warned": "Заберите пару заказов вовремя — и лимиты вернутся. Если планы поменялись, отменяйте бронь заранее.",
    "limited": "Сейчас доступна одна бронь и без сюрприз-боксов. Каждый вовремя забранный заказ поднимает надёжность.",
    "suspended": "Из-за неявок бронирование приостановлено на 7 дней с последней неявки.",
}


# --------------------------------------------------------------------------------------
# Time: the database stores naive server-local times; pickup windows are in Almaty time.
# --------------------------------------------------------------------------------------
def _offset() -> timedelta:
    """Almaty local time − server local time (0 when the server runs in Almaty)."""
    diff = almaty_now().replace(tzinfo=None) - datetime.now()
    return timedelta(minutes=round(diff.total_seconds() / 60))


def pickup_window(created_at: datetime, hours: str | None) -> tuple[datetime, datetime] | None:
    """(opens, closes) of the first pickup window that closes after the booking was made, in DB time."""
    win = parse_window(hours)
    if not win:
        return None
    off = _offset()
    local = created_at + off
    start_t, end_t = win
    for shift in (-1, 0, 1, 2):
        day = (local + timedelta(days=shift)).date()
        opens = datetime.combine(day, start_t)
        closes = datetime.combine(day, end_t)
        if closes <= opens:
            closes += timedelta(days=1)
        if closes > local:
            return opens - off, closes - off
    return None


def pickup_deadline(created_at: datetime, hours: str | None) -> datetime:
    win = pickup_window(created_at, hours)
    return (win[1] if win else created_at + timedelta(hours=24)) + timedelta(minutes=GRACE_MINUTES)


def is_late_cancel(created_at: datetime, hours: str | None, cancelled_at: datetime) -> bool:
    win = pickup_window(created_at, hours)
    return bool(win and cancelled_at >= win[0] - timedelta(minutes=LATE_CANCEL_MINUTES))


# --------------------------------------------------------------------------------------
# No-shows
# --------------------------------------------------------------------------------------
def _close_as_no_show(session, b: Booking, when: datetime) -> None:
    product = session.get(Product, b.product_id)
    if product:
        product.current_stock = round(float(product.current_stock) + b.quantity, 2)
    b.status, b.no_show_at = BOOKING_NO_SHOW, when
    session.flush()
    if product and product.is_surprise_box:
        _process_waitlist(session, b.shop_id)


def process_no_shows(now: datetime | None = None) -> int:
    """Close active bookings whose pickup window (+ grace) is over; stock returns to the venue."""
    init_db()
    now = now or datetime.now()
    n = 0
    with session_scope() as session:
        shops: dict[int, User | None] = {}
        for b in session.query(Booking).filter(Booking.status == BOOKING_ACTIVE).all():
            if b.shop_id not in shops:
                shops[b.shop_id] = session.get(User, b.shop_id)
            shop = shops[b.shop_id]
            deadline = pickup_deadline(b.created_at, shop.working_hours if shop else None)
            if now >= deadline:
                _close_as_no_show(session, b, deadline)
                n += 1
    return n


def mark_no_show(booking_id: int, shop_id: int, now: datetime | None = None) -> None:
    """The venue says the buyer did not come (allowed once the pickup window has opened)."""
    now = now or datetime.now()
    with session_scope() as session:
        b = session.get(Booking, int(booking_id))
        if not b or b.shop_id != int(shop_id):
            raise ValueError("Бронирование не найдено.")
        if b.status != BOOKING_ACTIVE:
            raise ValueError("Отметить неявку можно только для активной брони.")
        shop = session.get(User, b.shop_id)
        win = pickup_window(b.created_at, shop.working_hours if shop else None)
        if win and now < win[0]:
            raise ValueError("Отметить неявку можно после начала выдачи.")
        _close_as_no_show(session, b, now)


def can_mark_no_show(created_at: datetime, hours: str | None, now: datetime | None = None) -> bool:
    win = pickup_window(created_at, hours)
    return not win or (now or datetime.now()) >= win[0]


# --------------------------------------------------------------------------------------
# Score
# --------------------------------------------------------------------------------------
def _level(score: int) -> tuple[int, str, str, int, int]:
    return next(lv for lv in LEVELS if score >= lv[0])


def _score_from(bookings: list[Booking], reset_at: datetime | None, now: datetime) -> dict[str, Any]:
    since = now - timedelta(days=WINDOW_DAYS)
    if reset_at and reset_at > since:
        since = reset_at
    no_shows = [b for b in bookings if b.status == BOOKING_NO_SHOW and b.no_show_at and b.no_show_at >= since]
    late = [b for b in bookings if b.status == BOOKING_CANCELLED and b.late_cancel and b.cancelled_at
            and b.cancelled_at >= since]
    done = [b for b in bookings if b.status == BOOKING_COMPLETED and b.completed_at and b.completed_at >= since]
    bonus = min(PICKUP_BONUS_MAX, PICKUP_BONUS * len(done))
    score = max(0, min(100, 100 - NO_SHOW_PENALTY * len(no_shows) - LATE_PENALTY * len(late) + bonus))
    _, key, title, max_active, max_boxes = _level(score)
    last_no_show = max((b.no_show_at for b in no_shows), default=None)
    suspended_until = None
    if key == "suspended":
        suspended_until = (last_no_show or now) + timedelta(days=SUSPEND_DAYS)
        if now >= suspended_until:  # cooldown over: back to «limited»
            _, key, title, max_active, max_boxes = LEVELS[2]
            suspended_until = None
    active = [b for b in bookings if b.status == BOOKING_ACTIVE]
    return {
        "score": int(score), "level": key, "title": title, "tip": TIPS[key],
        "max_active": max_active, "max_boxes": max_boxes, "suspended_until": suspended_until,
        "no_shows": len(no_shows), "late_cancels": len(late), "pickups": len(done), "bonus": bonus,
        "active": len(active), "since": since, "window_days": WINDOW_DAYS,
    }


def _boxes_active(session, bookings: list[Booking]) -> int:
    ids = [b.product_id for b in bookings if b.status == BOOKING_ACTIVE]
    if not ids:
        return 0
    boxes = {p.id for p in session.query(Product).filter(Product.id.in_(ids), Product.is_surprise_box.is_(True)).all()}
    return sum(b.quantity for b in bookings if b.status == BOOKING_ACTIVE and b.product_id in boxes)


def buyer_reliability(buyer_id: int, now: datetime | None = None) -> dict[str, Any]:
    now = now or datetime.now()
    with session_scope() as session:
        user = session.get(User, int(buyer_id))
        bookings = session.query(Booking).filter(Booking.buyer_id == int(buyer_id)).all()
        res = _score_from(bookings, user.reliability_reset_at if user else None, now)
        res["active_boxes"] = _boxes_active(session, bookings)
        return res


def check_can_book(session, buyer: User, is_box: bool, count_active: bool = True, now: datetime | None = None) -> None:
    """Raise ValueError (with a reason the buyer understands) when the reliability level forbids it."""
    now = now or datetime.now()
    bookings = session.query(Booking).filter(Booking.buyer_id == buyer.id).all()
    r = _score_from(bookings, buyer.reliability_reset_at, now)
    if r["level"] == "suspended":
        raise ValueError(f"Бронирование приостановлено из-за неявок до {r['suspended_until']:%d.%m.%Y}.")
    if is_box and r["max_boxes"] == 0:
        raise ValueError("Сюрприз-боксы недоступны при низкой надёжности. Заберите вовремя обычный заказ, чтобы вернуть доступ.")
    if count_active and r["active"] >= r["max_active"]:
        raise ValueError(f"Лимит активных броней для вашего уровня надёжности: {r['max_active']}. "
                         "Заберите или отмените текущую бронь.")
    if count_active and is_box and _boxes_active(session, bookings) >= r["max_boxes"]:
        raise ValueError(f"Лимит сюрприз-боксов для вашего уровня надёжности: {r['max_boxes']}.")


def all_buyers(now: datetime | None = None) -> list[dict[str, Any]]:
    """Reliability of every buyer (for the admin), least reliable first."""
    now = now or datetime.now()
    with session_scope() as session:
        out = []
        by_buyer: dict[int, list[Booking]] = {}
        for b in session.query(Booking).all():
            by_buyer.setdefault(b.buyer_id, []).append(b)
        for u in session.query(User).filter(User.role == ROLE_BUYER).all():
            r = _score_from(by_buyer.get(u.id, []), u.reliability_reset_at, now)
            out.append({"id": u.id, "name": u.organization_name or u.username, "is_active": bool(u.is_active), **r})
    return sorted(out, key=lambda r: (r["score"], -r["no_shows"]))


def forgive(buyer_id: int, now: datetime | None = None) -> None:
    """Admin: start the buyer's history afresh (no-shows and late cancels so far no longer count)."""
    with session_scope() as session:
        u = session.get(User, int(buyer_id))
        if not u or u.role != ROLE_BUYER:
            raise ValueError("Покупатель не найден.")
        u.reliability_reset_at = now or datetime.now()
