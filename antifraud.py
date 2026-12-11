"""Antifraud: explainable rules that flag suspicious bookings / buyers and venues with inflated «discounts».

Every signal says which rule fired, on whom, with what evidence and how serious it is. Nothing is
blocked automatically: an administrator reviews each signal and marks it as a violation (optionally
blocking the account, cancelling bookings, resetting a discount or revoking verification) or as a
false alarm. Decisions live in ``fraud_reviews``; a dismissed signal comes back only if its evidence
grows (``fingerprint``). No Streamlit here.

Booking / buyer rules
  hoarding        many active bookings at once (stock is blocked for others)
  rapid           a burst of bookings within a few minutes (bot / script)
  box_resale      many surprise boxes in one day (resale)
  cancel_churn    books and cancels again and again (holds stock, then releases it)
  multi_account   several buyer accounts with the same phone or e-mail
  self_dealing    a buyer account linked to the venue buys the venue's own discounts
  instant_pickup  orders «picked up» seconds after booking (fake orders inflating eco-points / ESG)
Venue rules
  inflated_base   base price far above the category's price per kg on the platform, then discounted
  fake_urgency    a big «discount» on food with plenty of shelf life left
  box_honesty     buyers say the surprise boxes are worth less than declared
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from database import (
    BOOKING_ACTIVE,
    BOOKING_CANCELLED,
    BOOKING_COMPLETED,
    ROLE_BUYER,
    ROLE_SHOP,
    FraudReview,
    Product,
    User,
    _apply_discount_to,
    cancel_booking,
    get_all_products_df,
    get_bookings_df,
    get_shop_ratings,
    init_db,
    list_users_df,
    session_scope,
)

HIGH, MEDIUM, LOW = "high", "medium", "low"
SEVERITY_WEIGHT = {HIGH: 45, MEDIUM: 25, LOW: 10}
SEVERITY_LABELS = {HIGH: "Высокий", MEDIUM: "Средний", LOW: "Низкий"}

# Thresholds (tunable; documented in README)
HOARD_ACTIVE = 4            # active bookings at once
HOARD_ACTIVE_HIGH = 6
RAPID_COUNT, RAPID_MINUTES = 4, 10
BOX_RESALE_PER_DAY = 3
CANCEL_MIN, CANCEL_SHARE, CANCEL_DAYS = 3, 0.5, 30
INSTANT_SECONDS = 120       # «picked up» faster than this after booking
INSTANT_MIN, INSTANT_SHARE = 3, 0.4
INFLATED_RATIO, INFLATED_RATIO_HIGH, INFLATED_MIN_DISCOUNT, CATEGORY_MIN_PRODUCTS = 2.5, 3.5, 30, 3
URGENCY_DISCOUNT, URGENCY_DAYS = 50, 5
HONESTY_MAX, HONESTY_MIN_REVIEWS = 3.0, 2

METHOD_MD = (
    "- **Брони и покупатели.** Скупка: от 4 активных броней одновременно. Серия: от 4 броней за 10 минут. "
    "Перепродажа: от 3 сюрприз-боксов за день. Отмены: от 3 отмен и не меньше половины броней за 30 дней. "
    "Несколько аккаунтов: один телефон (в любом формате) или один e-mail (Gmail — без точек и «+»). "
    "Связь с заведением: телефон или e-mail покупателя совпадает с заведением, где он покупает.\n"
    "- **Заведения и скидки.** Мгновенные выдачи: от 3 заказов, выданных быстрее 2 минут после брони, — так накручивают "
    "эко-баллы и ESG. Завышенная базовая цена: цена и за кг, и за штуку в 2,5 раза выше медианы категории на платформе, "
    "а цена со «скидкой» всё ещё не ниже медианы. Скидка без срочности: от 50% при сроке от 5 дней. "
    "Честность боксов: средняя оценка покупателей 3 и ниже по 2+ отзывам.\n"
    "- **Решения.** «Нарушение» закрывает сигнал; «Ложная тревога» скрывает его, пока доказательств не станет больше. "
    "Автоматически ничего не блокируется."
)

RULE_TITLES = {
    "hoarding": "Скупка: много активных броней",
    "rapid": "Серия броней за несколько минут",
    "box_resale": "Много сюрприз-боксов за день",
    "cancel_churn": "Бронирует и отменяет",
    "multi_account": "Несколько аккаунтов одного человека",
    "self_dealing": "Аккаунт связан с заведением",
    "instant_pickup": "Мгновенные «выдачи»",
    "inflated_base": "Завышенная базовая цена",
    "fake_urgency": "Большая скидка без срочности",
    "box_honesty": "Боксы дешевле заявленного",
}


def _phone(value: Any) -> str:
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 11 and digits[0] in "78":
        digits = "7" + digits[1:]
    return digits if len(digits) >= 10 else ""


def _email(value: Any) -> str:
    """Canonical e-mail: lower case, «+tag» dropped, dots ignored for Gmail."""
    e = str(value or "").strip().lower()
    if "@" not in e:
        return ""
    local, domain = e.split("@", 1)
    local = local.split("+", 1)[0]
    if domain in ("gmail.com", "googlemail.com"):
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def _signal(rule: str, severity: str, entity_type: str, entity_id: int, name: str, evidence: tuple[str, list],
            fingerprint: Any, shop_id: int | None = None, booking_ids: list[int] | None = None,
            product_id: int | None = None, buyer_ids: list[int] | None = None) -> dict[str, Any]:
    return {
        "key": f"{rule}:{entity_type}:{entity_id}", "rule": rule, "title": RULE_TITLES[rule], "severity": severity,
        "entity_type": entity_type, "entity_id": int(entity_id), "entity_name": name,
        # template + values: the UI translates the template; «evidence» is the Russian text
        "evidence_tpl": evidence[0], "evidence_args": list(evidence[1]), "evidence": evidence[0].format(*evidence[1]),
        "fingerprint": str(fingerprint), "shop_id": shop_id, "product_id": product_id,
        "booking_ids": [int(b) for b in (booking_ids or [])], "buyer_ids": [int(b) for b in (buyer_ids or [])],
    }


def _fmt(ts) -> str:
    return pd.Timestamp(ts).strftime("%d.%m %H:%M")


# --------------------------------------------------------------------------------------
# Booking / buyer rules
# --------------------------------------------------------------------------------------
def _booking_rules(b: pd.DataFrame, users: pd.DataFrame, now: datetime) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if b.empty:
        return out
    b = b.copy()
    b["created_at"] = pd.to_datetime(b["created_at"])
    b["completed_at"] = pd.to_datetime(b["completed_at"])
    names = dict(zip(users["id"], users["display_name"])) if not users.empty else {}

    for buyer_id, g in b.groupby("buyer_id"):
        name = names.get(buyer_id, f"#{buyer_id}")
        active = g[g["status"] == BOOKING_ACTIVE]
        if len(active) >= HOARD_ACTIVE:
            shops = active["shop_name"].nunique()
            out.append(_signal("hoarding", HIGH if len(active) >= HOARD_ACTIVE_HIGH else MEDIUM, "buyer", buyer_id, name,
                               ("Активных броней: {0} в заведениях: {1}, всего {2} шт.", [len(active), shops, int(active['quantity'].sum())]),
                               len(active), booking_ids=active["id"].tolist()))

        times = g.sort_values("created_at")
        best, best_ids = 0, []
        ts = times["created_at"].tolist()
        ids = times["id"].tolist()
        j = 0
        for i in range(len(ts)):
            while ts[i] - ts[j] > timedelta(minutes=RAPID_MINUTES):
                j += 1
            if i - j + 1 > best:
                best, best_ids = i - j + 1, ids[j:i + 1]
        if best >= RAPID_COUNT:
            out.append(_signal("rapid", MEDIUM, "buyer", buyer_id, name,
                               ("{0} броней за {1} мин (с {2})", [best, RAPID_MINUTES, _fmt(times[times['id'] == best_ids[0]]['created_at'].iloc[0])]),
                               best, booking_ids=best_ids))

        boxes = g[(g["is_surprise_box"]) & (g["status"] != BOOKING_CANCELLED)]
        if not boxes.empty:
            per_day = boxes.groupby(boxes["created_at"].dt.date)["quantity"].sum()
            day = per_day.idxmax()
            if per_day.max() >= BOX_RESALE_PER_DAY:
                day_rows = boxes[boxes["created_at"].dt.date == day]
                out.append(_signal("box_resale", MEDIUM, "buyer", buyer_id, name,
                                   ("Сюрприз-боксов за {1}: {0}, заведений: {2}", [int(per_day.max()), f"{day:%d.%m}", day_rows['shop_name'].nunique()]),
                                   int(per_day.max()), booking_ids=day_rows["id"].tolist()))

        recent = g[g["created_at"] >= now - timedelta(days=CANCEL_DAYS)]
        cancelled = recent[recent["status"] == BOOKING_CANCELLED]
        if len(cancelled) >= CANCEL_MIN and len(cancelled) / max(1, len(recent)) >= CANCEL_SHARE:
            out.append(_signal("cancel_churn", MEDIUM if len(cancelled) < 2 * CANCEL_MIN else HIGH, "buyer", buyer_id, name,
                               ("Отмен: {0} из {1} броней за {2} дней", [len(cancelled), len(recent), CANCEL_DAYS]),
                               len(cancelled), booking_ids=cancelled["id"].tolist()))

    # instant «pickups» per venue
    done = b[b["status"] == BOOKING_COMPLETED].dropna(subset=["completed_at"])
    if not done.empty:
        done = done.assign(secs=(done["completed_at"] - done["created_at"]).dt.total_seconds())
        for shop_id, g in done.groupby("shop_id"):
            fast = g[g["secs"] < INSTANT_SECONDS]
            top_buyer = int(fast["buyer_id"].value_counts().iloc[0]) if not fast.empty else 0
            if len(fast) >= INSTANT_MIN and (len(fast) / len(g) >= INSTANT_SHARE or top_buyer >= INSTANT_MIN):
                out.append(_signal("instant_pickup", HIGH if len(fast) / len(g) >= 0.7 else MEDIUM, "shop", shop_id,
                                   g["shop_name"].iloc[0],
                                   ("{0} из {1} выдач — меньше чем через {2} мин после брони; покупателей: {3}, у одного из них {4}",
                                    [len(fast), len(g), INSTANT_SECONDS // 60, fast['buyer_id'].nunique(), top_buyer]),
                                   len(fast), shop_id=int(shop_id), booking_ids=fast["id"].tolist(),
                                   buyer_ids=fast["buyer_id"].unique().tolist()))
    return out


def _account_rules(b: pd.DataFrame, users: pd.DataFrame) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if users.empty:
        return out
    u = users.copy()
    u["phone_n"] = u["phone"].map(_phone)
    u["email_n"] = u["email"].map(_email)
    buyers = u[u["role"] == ROLE_BUYER]
    shops = u[u["role"] == ROLE_SHOP]

    seen: set[tuple[int, ...]] = set()
    for col, tpl in (("phone_n", "Аккаунтов с одним телефоном: {0}; броней: {1}, из них боксов: {2}"),
                     ("email_n", "Аккаунтов с одним e-mail: {0}; броней: {1}, из них боксов: {2}")):
        for value, g in buyers[buyers[col] != ""].groupby(col):
            if len(g) < 2:
                continue
            ids = tuple(sorted(int(i) for i in g["id"]))
            if ids in seen:
                continue
            seen.add(ids)
            their = b[b["buyer_id"].isin(ids)] if not b.empty else b
            boxes = int(their["is_surprise_box"].sum()) if not their.empty else 0
            out.append(_signal("multi_account", HIGH if boxes >= 2 else MEDIUM, "buyer", ids[0],
                               " / ".join(g["display_name"].astype(str)),
                               (tpl, [len(ids), len(their), boxes]),
                               f"{len(ids)}-{len(their)}", booking_ids=their["id"].tolist() if not their.empty else [],
                               buyer_ids=list(ids)))

    for _, shop in shops.iterrows():
        sp, se = shop["phone_n"], shop["email_n"]
        linked = buyers[((buyers["phone_n"] == sp) & (sp != "")) | ((buyers["email_n"] == se) & (se != ""))]
        for _, buyer in linked.iterrows():
            own = b[(b["buyer_id"] == buyer["id"]) & (b["shop_id"] == shop["id"])] if not b.empty else b
            if own.empty:
                continue
            out.append(_signal("self_dealing", HIGH, "buyer", int(buyer["id"]), str(buyer["display_name"]),
                               ("Тот же телефон или e-mail, что у «{0}»; броней в этом заведении: {1} на {2} ₸",
                                [shop['display_name'], len(own), int(own['total_price'].sum())]),
                               len(own), shop_id=int(shop["id"]), booking_ids=own["id"].tolist(), buyer_ids=[int(buyer["id"])]))
    return out


# --------------------------------------------------------------------------------------
# Venue rules
# --------------------------------------------------------------------------------------
def _venue_rules(products: pd.DataFrame, users: pd.DataFrame) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if products.empty:
        return out
    names = dict(zip(users["id"], users["display_name"])) if not users.empty else {}
    p = products.copy()
    p["per_kg"] = p["original_price"] / p["unit_weight_kg"].clip(lower=0.05)
    regular = p[~p["is_surprise_box"]]
    regular = regular.assign(sale_per_kg=regular["unit_price"] / regular["unit_weight_kg"].clip(lower=0.05))
    groups = {cat: g for cat, g in regular.groupby("category") if len(g) >= CATEGORY_MIN_PRODUCTS}

    for _, r in regular.iterrows():
        shop = names.get(r["owner_id"], f"#{r['owner_id']}")
        g = groups.get(r["category"])
        peers = g[g["id"] != r["id"]] if g is not None else None  # compare with peers, not itself
        med = float(peers["per_kg"].median()) if peers is not None else None
        med_unit = float(peers["original_price"].median()) if peers is not None else None
        if med and r["discount_percent"] >= INFLATED_MIN_DISCOUNT:
            ratio = r["per_kg"] / med
            unit_ratio = r["original_price"] / med_unit if med_unit else 0
            # expensive both per kg and per item (light pastries are pricey per kg only), and the
            # «discounted» price is still no cheaper than what peers charge without any discount
            if ratio >= INFLATED_RATIO and unit_ratio >= INFLATED_RATIO and r["sale_per_kg"] >= med:
                fair = round(med * float(r["unit_weight_kg"]))
                out.append(_signal("inflated_base", HIGH if ratio >= INFLATED_RATIO_HIGH else MEDIUM, "product", int(r["id"]),
                                   f"{r['name']} · {shop}",
                                   ("Базовая цена {0} ₸ — в {1} раза выше медианы категории «{2}» ({3} ₸/кг ≈ {4} ₸ за единицу). "
                                    "Со «скидкой» {5}% цена {6} ₸ — реальной выгоды почти нет",
                                    [int(r['original_price']), f"{ratio:.1f}", r['category'], int(med), fair,
                                     int(r['discount_percent']), int(r['unit_price'])]),
                                   f"{int(r['original_price'])}-{int(r['discount_percent'])}", shop_id=int(r["owner_id"]),
                                   product_id=int(r["id"])))
        if r["discount_percent"] >= URGENCY_DISCOUNT and r["expiry_days_left"] >= URGENCY_DAYS:
            out.append(_signal("fake_urgency", LOW, "product", int(r["id"]), f"{r['name']} · {shop}",
                               ("Скидка {0}% при сроке годности ещё {1} дн. — похоже на постоянную «скидку» от завышенной цены",
                                [int(r['discount_percent']), int(r['expiry_days_left'])]),
                               f"{int(r['discount_percent'])}-{int(r['expiry_days_left'])}", shop_id=int(r["owner_id"]),
                               product_id=int(r["id"])))

    for shop_id, r in get_shop_ratings().items():
        honesty, n = r.get("honesty"), int(r.get("honesty_count") or 0)
        if honesty is not None and n >= HONESTY_MIN_REVIEWS and honesty <= HONESTY_MAX:
            out.append(_signal("box_honesty", HIGH if honesty <= 2 else MEDIUM, "shop", int(shop_id),
                               names.get(shop_id, f"#{shop_id}"),
                               ("Честность боксов {0} из 5, отзывов: {1} — содержимое дешевле заявленной стоимости",
                                [f"{honesty:.1f}", n]),
                               f"{n}-{honesty:.1f}", shop_id=int(shop_id)))
    return out


# --------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------
def detect(now: datetime | None = None) -> list[dict[str, Any]]:
    """All current signals, most serious first, with the admin decision (if any) attached."""
    init_db()
    now = now or datetime.now()
    users = list_users_df()
    bookings = get_bookings_df()
    signals = (_booking_rules(bookings, users, now) + _account_rules(bookings, users)
               + _venue_rules(get_all_products_df(), users))
    with session_scope() as session:
        reviews = {r.signal_key: (r.status, r.fingerprint, r.note, r.decided_at) for r in session.query(FraudReview).all()}
    order = {HIGH: 0, MEDIUM: 1, LOW: 2}
    for s in signals:
        rv = reviews.get(s["key"])
        s["review"] = rv[0] if rv else None
        s["review_note"] = rv[2] if rv else ""
        # a dismissed signal returns when the evidence changes; a confirmed one stays closed
        s["open"] = rv is None or (rv[0] == "dismissed" and rv[1] != s["fingerprint"])
    return sorted(signals, key=lambda s: (not s["open"], order[s["severity"]], s["rule"], s["entity_id"]))


def risk_scores(signals: list[dict[str, Any]]) -> pd.DataFrame:
    """Risk score 0–100 per entity from its open signals."""
    rows: dict[tuple[str, int], dict[str, Any]] = {}
    for s in signals:
        if not s["open"]:
            continue
        k = (s["entity_type"], s["entity_id"])
        r = rows.setdefault(k, {"entity_type": k[0], "entity_id": k[1], "name": s["entity_name"], "score": 0, "rules": []})
        r["score"] = min(100, r["score"] + SEVERITY_WEIGHT[s["severity"]])
        r["rules"].append(s["title"])
    df = pd.DataFrame(rows.values())
    return df.sort_values("score", ascending=False).reset_index(drop=True) if not df.empty else df


def decide(signal: dict[str, Any], status: str, admin_id: int, note: str = "") -> None:
    """Record «confirmed» (violation) or «dismissed» (false alarm) for a signal."""
    if status not in ("confirmed", "dismissed"):
        raise ValueError("Неизвестное решение.")
    with session_scope() as session:
        r = session.query(FraudReview).filter(FraudReview.signal_key == signal["key"]).first()
        if r is None:
            r = FraudReview(signal_key=signal["key"])
            session.add(r)
        r.status, r.fingerprint, r.note = status, signal["fingerprint"], (note or "")[:300]
        r.admin_id, r.decided_at = int(admin_id), datetime.now()


def reopen(signal_key: str) -> None:
    with session_scope() as session:
        session.query(FraudReview).filter(FraudReview.signal_key == signal_key).delete()


def cancel_active_bookings(booking_ids: list[int]) -> int:
    """Admin action: cancel the still-active bookings of a signal (stock returns, the box queue moves on)."""
    n = 0
    for bid in booking_ids:
        try:
            cancel_booking(int(bid))
            n += 1
        except ValueError:  # already picked up / cancelled
            pass
    return n


def reset_discount(product_id: int) -> None:
    """Admin action: remove the «discount» of a product with an inflated base price."""
    with session_scope() as session:
        product = session.get(Product, int(product_id))
        if not product:
            raise ValueError("Товар не найден.")
        _apply_discount_to(product, 0)


def block_users(user_ids: list[int]) -> int:
    n = 0
    with session_scope() as session:
        for u in session.query(User).filter(User.id.in_([int(i) for i in user_ids]), User.role == ROLE_BUYER).all():
            u.is_active = False
            n += 1
    return n
