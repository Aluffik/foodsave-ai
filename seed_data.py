"""Demo dataset for FoodSave AI — Almaty Edition.

Creates 1 admin, 1 buyer («Диана») and 5 partner venues in different districts of Almaty
with real coordinates, evening pickup hours, products priced in tenge (₸), 90 days of
sales history and a few demo bookings.

Demo accounts (passwords are for the local demo database only):

| Role   | Login         | Password  |
|--------|---------------|-----------|
| admin  | admin         | admin123  |
| buyer  | diana         | diana123  |
| shop   | freshbakery   | shop123   |
| shop   | greenmarket   | shop123   |
| shop   | ecobistro     | shop123   |
| shop   | samaldeli     | shop123   |
| shop   | alataufarm    | shop123   |
| charity| meyirim       | charity123|
| charity| bereke        | charity123|
| charity| dastarkhan    | charity123|

The three charities are fictional demo organisations (marked «демо»).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

import numpy as np

import secrets

from dietary import demo_or_inferred, format_allergens
from eco_league import assign_district
from database import (
    BOOKING_ACTIVE,
    BOOKING_CANCELLED,
    BOOKING_NO_SHOW,
    BOOKING_COMPLETED,
    DONATION_HANDED,
    DONATION_OFFERED,
    ROLE_CHARITY,
    ECO_POINTS_PER_KG,
    ECO_POINTS_PER_ORDER,
    ROLE_ADMIN,
    ROLE_BUYER,
    ROLE_SHOP,
    SURPRISE_BOX_CATEGORY,
    Booking,
    Donation,
    Product,
    ProductPhoto,
    Review,
    SalesHistory,
    User,
    WaitlistEntry,
    hash_password,
    init_db,
    is_database_empty,
    session_scope,
)

DEMO_ADMIN = {"username": "admin", "email": "admin@foodsave.kz", "password": "admin123"}
DEMO_BUYER = {
    "username": "diana",
    "email": "diana@foodsave.kz",
    "password": "diana123",
    "organization_name": "Диана",
    "phone": "+7 701 555 16 02",
}
DEMO_SHOP_PASSWORD = "shop123"
DEMO_CHARITY_PASSWORD = "charity123"
# Fictional demo organisations for the «Пожертвовать» mode (names carry «демо» on purpose).
CHARITIES = [
    {"username": "meyirim", "email": "meyirim@demo.foodsave.kz", "organization_name": "Столовая «Мейірім» (демо)",
     "charity_kind": "Социальная столовая", "address": "ул. Сейфуллина, 410", "latitude": 43.2620, "longitude": 76.9450,
     "working_hours": "08:00–22:00", "phone": "+7 727 300 10 01", "accepts": None},
    {"username": "bereke", "email": "bereke@demo.foodsave.kz", "organization_name": "Фудбанк «Береке» (демо)",
     "charity_kind": "Фудбанк", "address": "ул. Толе би, 180", "latitude": 43.2500, "longitude": 76.8900,
     "working_hours": "09:00–23:00", "phone": "+7 727 300 10 02", "accepts": None},
    {"username": "dastarkhan", "email": "dastarkhan@demo.foodsave.kz", "organization_name": "Фонд «Добрый дастархан» (демо)",
     "charity_kind": "Благотворительный фонд", "address": "мкр. Орбита-1, 25", "latitude": 43.2080, "longitude": 76.9000,
     "working_hours": "10:00–21:00", "phone": "+7 727 300 10 03",
     "accepts": "Выпечка,Готовые блюда,Молочка,Овощи и фрукты,Сюрприз-бокс"},
]

# Product tuple: (name, category, price ₸, stock, expiry_days, base_demand, waste_prob,
#                 discount %, unit_weight_kg, description)
SHOPS = [
    {
        "username": "freshbakery",
        "email": "hello@freshbakery.kz",
        "organization_name": "FreshBakery Dostyk",
        "address": "пр. Достык, 89",
        "latitude": 43.2415,
        "longitude": 76.9566,
        "working_hours": "19:00–21:30",
        "phone": "+7 727 311 89 89",
        "products": [
            ("Круассан сливочный", "Выпечка", 650, 24, 1, 16, 0.42, 50, 0.08, "Слоёный круассан на сливочном масле"),
            ("Багет французский", "Выпечка", 450, 18, 1, 14, 0.45, 0, 0.25, "Хрустящий багет на закваске"),
            ("Хлеб Бородинский", "Выпечка", 380, 12, 3, 11, 0.22, 0, 0.5, "Ржаной хлеб с кориандром"),
            ("Булочка с корицей", "Выпечка", 550, 16, 2, 9, 0.38, 30, 0.12, "Синнабон с крем-чиз глазурью"),
            ("Эклер ванильный", "Десерты", 700, 14, 2, 8, 0.35, 0, 0.09, "Заварное тесто, ванильный крем"),
            ("Чизкейк Нью-Йорк (кусок)", "Десерты", 1500, 8, 3, 5, 0.25, 0, 0.15, "Классический чизкейк"),
            ("Сюрприз-бокс «Выпечка дня»", SURPRISE_BOX_CATEGORY, 3600, 5, 0, 0, 0, 50, 1.2,
             "4–6 изделий из сегодняшней выпечки: круассаны, булочки, хлеб"),
        ],
    },
    {
        "username": "greenmarket",
        "email": "info@greenmarket.kz",
        "organization_name": "GreenMarket Арбат",
        "address": "ул. Жибек Жолы, 64",
        "latitude": 43.2618,
        "longitude": 76.9412,
        "working_hours": "20:00–22:00",
        "phone": "+7 727 222 64 64",
        "products": [
            ("Молоко 3.2% 1л", "Молочка", 780, 30, 2, 18, 0.30, 0, 1.03, "Пастеризованное молоко, Алматинская обл."),
            ("Кефир 2.5% 1л", "Молочка", 690, 22, 2, 11, 0.28, 30, 1.03, "Кефир классический"),
            ("Творог 5% 350г", "Молочка", 1150, 15, 4, 9, 0.18, 0, 0.35, "Рассыпчатый творог"),
            ("Йогурт греческий 150г", "Молочка", 520, 26, 3, 10, 0.25, 0, 0.15, "Густой йогурт без сахара"),
            ("Томаты черри 250г", "Овощи и фрукты", 1250, 18, 3, 10, 0.24, 0, 0.25, "Сладкие томаты черри"),
            ("Огурцы тепличные 1кг", "Овощи и фрукты", 990, 14, 4, 12, 0.20, 0, 1.0, "Местные тепличные огурцы"),
            ("Салат Айсберг", "Овощи и фрукты", 890, 20, 1, 7, 0.40, 50, 0.45, "Хрустящий салат"),
            ("Сюрприз-бокс «Свежие продукты»", SURPRISE_BOX_CATEGORY, 5000, 4, 0, 0, 0, 60, 2.5,
             "Набор овощей, фруктов и молочки с коротким сроком"),
        ],
    },
    {
        "username": "ecobistro",
        "email": "chef@ecobistro.kz",
        "organization_name": "EcoBistro Бостандык",
        "address": "ул. Тимирязева, 42",
        "latitude": 43.2265,
        "longitude": 76.9125,
        "working_hours": "18:30–21:00",
        "phone": "+7 727 355 42 42",
        "products": [
            ("Салат Цезарь с курицей", "Готовые блюда", 2400, 10, 1, 8, 0.35, 40, 0.3, "Романо, курица гриль, пармезан"),
            ("Плов по-алматински", "Готовые блюда", 2200, 12, 1, 10, 0.30, 0, 0.4, "Порция плова с говядиной"),
            ("Лагман гуйру", "Готовые блюда", 2300, 9, 1, 7, 0.30, 0, 0.45, "Тянутая лапша с овощами и мясом"),
            ("Суп дня", "Готовые блюда", 1500, 10, 1, 9, 0.32, 0, 0.35, "Крем-суп из тыквы"),
            ("Самса с говядиной", "Выпечка", 600, 20, 2, 15, 0.28, 30, 0.15, "Самса из тандыра"),
            ("Сюрприз-бокс «Ужин от шефа»", SURPRISE_BOX_CATEGORY, 4500, 6, 0, 0, 0, 58, 1.0,
             "2–3 блюда кухни дня: горячее, салат и выпечка"),
        ],
    },
    {
        "username": "samaldeli",
        "email": "deli@samalorganic.kz",
        "organization_name": "Samal Organic Deli",
        "address": "мкр. Самал-2, 111",
        "latitude": 43.2335,
        "longitude": 76.9560,
        "working_hours": "19:30–22:00",
        "phone": "+7 727 264 11 11",
        "products": [
            ("Филе куриное 1кг", "Мясо", 2900, 14, 2, 10, 0.22, 0, 1.0, "Охлаждённое филе, фермерская птица"),
            ("Фарш говяжий 500г", "Мясо", 2700, 12, 2, 7, 0.32, 0, 0.5, "Фарш из мраморной говядины"),
            ("Стейк рибай 300г", "Мясо", 4900, 8, 3, 4, 0.28, 0, 0.3, "Стейк зернового откорма"),
            ("Котлеты домашние 400г", "Мясо", 2600, 9, 1, 8, 0.20, 50, 0.4, "Котлеты из говядины и индейки"),
            ("Хумус классический 200г", "Готовые блюда", 1300, 15, 4, 6, 0.18, 0, 0.2, "Нут, тахини, лимон"),
            ("Смузи ягодный 330мл", "Напитки", 1400, 12, 1, 7, 0.30, 40, 0.33, "Клубника, банан, черника"),
            ("Сюрприз-бокс «Organic Mix»", SURPRISE_BOX_CATEGORY, 6000, 3, 0, 0, 0, 55, 1.8,
             "Органические продукты, деликатесы и напитки дня"),
        ],
    },
    {
        "username": "alataufarm",
        "email": "farm@alataufresh.kz",
        "organization_name": "Alatau Fresh Farm",
        "address": "пр. Райымбека, Алатауский р-н",
        "latitude": 43.2740,
        "longitude": 76.8520,
        "working_hours": "18:00–20:30",
        "phone": "+7 727 390 20 30",
        "products": [
            ("Яблоки Апорт 1кг", "Овощи и фрукты", 900, 25, 6, 12, 0.15, 0, 1.0, "Легендарный алматинский апорт"),
            ("Курт солёный 200г", "Фермерское", 1200, 20, 30, 6, 0.05, 0, 0.2, "Домашний курт"),
            ("Мёд горный 500г", "Фермерское", 3500, 10, 180, 3, 0.01, 0, 0.5, "Мёд с предгорий Заилийского Алатау"),
            ("Яйца куриные С1, 10 шт", "Фермерское", 1100, 18, 5, 10, 0.12, 0, 0.6, "Фермерские яйца"),
            ("Кумыс 1л", "Напитки", 1600, 12, 2, 6, 0.30, 0, 1.0, "Свежий кумыс"),
            ("Шубат 1л", "Напитки", 1800, 8, 1, 4, 0.30, 0, 1.0, "Верблюжье молоко"),
            ("Сюрприз-бокс «Фермерская корзина»", SURPRISE_BOX_CATEGORY, 5500, 4, 0, 0, 0, 55, 3.0,
             "Сезонные фрукты, молочка и фермерские продукты"),
        ],
    },
]


def _generate_history(session, product: Product, base: float, waste_prob: float, days: int, rng) -> None:
    today = date.today()
    start_date = today - timedelta(days=days - 1)
    weekend_mult = float(rng.uniform(1.15, 1.6))
    trend = float(rng.uniform(0.0, 0.06))
    rows = []
    for day_idx in range(days):
        current_day = start_date + timedelta(days=day_idx)
        is_weekend = current_day.weekday() >= 5
        expected = base + trend * (day_idx / 7.0) * 2.0
        expected *= weekend_mult if is_weekend else (1.15 if current_day.weekday() == 4 else 1.0)
        sold = max(1, int(round(expected + rng.normal(0.0, max(1.0, base * 0.16)))))
        waste = 0
        if rng.random() < waste_prob * (0.65 if is_weekend else 1.15):
            waste = int(max(1, round(rng.uniform(0.05, 0.24) * sold)))
        rows.append(
            SalesHistory(
                product_id=product.id,
                date=current_day,
                quantity_sold=float(sold),
                waste_quantity=float(waste),
            )
        )
    session.add_all(rows)


def seed_database(days: int = 90, force: bool = False, seed: int = 42) -> int:
    """Populate the database with Almaty demo accounts, catalog, history and bookings."""
    init_db()
    if not force and not is_database_empty():
        return 0

    rng = np.random.default_rng(seed)
    with session_scope() as session:
        if force:
            session.query(Review).delete()
            session.query(Donation).delete()
            session.query(WaitlistEntry).delete()
            session.query(Booking).delete()
            session.query(SalesHistory).delete()
            session.query(ProductPhoto).delete()
            session.query(Product).delete()
            session.query(User).delete()
            session.flush()

        session.add(
            User(
                username=DEMO_ADMIN["username"],
                email=DEMO_ADMIN["email"],
                password_hash=hash_password(DEMO_ADMIN["password"]),
                role=ROLE_ADMIN,
                organization_name="FoodSave AI Admin",
                is_verified=True,
            )
        )
        buyer = User(
            username=DEMO_BUYER["username"],
            email=DEMO_BUYER["email"],
            password_hash=hash_password(DEMO_BUYER["password"]),
            role=ROLE_BUYER,
            organization_name=DEMO_BUYER["organization_name"],
            phone=DEMO_BUYER["phone"],
            latitude=43.2385,
            longitude=76.9455,
            is_verified=True,
        )
        session.add(buyer)
        session.flush()

        products_by_name: dict[str, Product] = {}
        for shop_def in SHOPS:
            shop = User(
                username=shop_def["username"],
                email=shop_def["email"],
                password_hash=hash_password(DEMO_SHOP_PASSWORD),
                role=ROLE_SHOP,
                organization_name=shop_def["organization_name"],
                address=shop_def["address"],
                latitude=shop_def["latitude"],
                longitude=shop_def["longitude"],
                working_hours=shop_def["working_hours"],
                phone=shop_def["phone"],
                district=assign_district(shop_def["latitude"], shop_def["longitude"]),
                is_verified=True,
            )
            session.add(shop)
            session.flush()

            for (name, category, price, stock, expiry, base, waste_prob, discount, weight, desc) in shop_def[
                "products"
            ]:
                is_box = category == SURPRISE_BOX_CATEGORY
                allergens, halal = demo_or_inferred(name, desc, category)
                product = Product(
                    owner_id=shop.id,
                    name=name,
                    category=category,
                    description=desc,
                    original_price=float(price),
                    unit_price=float(round(price * (1 - discount / 100.0))),
                    discount_percent=int(discount),
                    current_stock=float(stock),
                    expiry_days_left=int(expiry),
                    is_surprise_box=is_box,
                    unit_weight_kg=float(weight),
                    is_halal=halal,
                    allergens=format_allergens(allergens),
                )
                session.add(product)
                session.flush()
                products_by_name[name] = product
                if not is_box:
                    _generate_history(session, product, float(base), float(waste_prob), days, rng)

        # Demo bookings for Диана: two picked up earlier, one active for tonight.
        now = datetime.now()
        demo_bookings = [
            ("Круассан сливочный", 3, BOOKING_COMPLETED, "3184", 6),
            ("Сюрприз-бокс «Свежие продукты»", 1, BOOKING_COMPLETED, "7720", 2),
            ("Сюрприз-бокс «Ужин от шефа»", 1, BOOKING_ACTIVE, "4829", 0),
        ]
        # Demo reviews of the picked-up orders: (rating, box honesty, text)
        demo_reviews = {
            "Круассан сливочный": (5, None, "Круассаны вечером как утренние, хрустящие. Выдали быстро по коду."),
            "Сюрприз-бокс «Свежие продукты»": (4, 5, "В боксе овощи, зелень и йогурт — по стоимости честно, даже больше, чем ожидала."),
        }
        eco_points = 0
        for name, qty, status, code, days_ago in demo_bookings:
            p = products_by_name[name]
            # tonight's booking is fresh, so it is not closed as a no-show at once
            created = now - timedelta(minutes=10) if status == BOOKING_ACTIVE else now - timedelta(days=days_ago, hours=2)
            booking = (
                Booking(
                    buyer_id=buyer.id,
                    product_id=p.id,
                    shop_id=p.owner_id,
                    quantity=qty,
                    total_price=round(p.unit_price * qty),
                    original_total=round(p.original_price * qty),
                    pickup_code=code,
                    status=status,
                    created_at=created,
                    completed_at=created + timedelta(hours=3) if status == BOOKING_COMPLETED else None,
                )
            )
            session.add(booking)
            if status == BOOKING_COMPLETED and name in demo_reviews:
                session.flush()
                rating, honesty, text = demo_reviews[name]
                session.add(Review(booking_id=booking.id, buyer_id=buyer.id, shop_id=p.owner_id, product_name=name,
                                   is_box=bool(p.is_surprise_box), rating=rating, honesty=honesty, text=text,
                                   created_at=created + timedelta(hours=5)))
            if status == BOOKING_COMPLETED:
                eco_points += ECO_POINTS_PER_ORDER + int(round(p.unit_weight_kg * qty * ECO_POINTS_PER_KG))
            else:
                p.current_stock = max(0.0, p.current_stock - qty)
        buyer.eco_points = eco_points
        _seed_league_activity(session, products_by_name, rng, now)
        charities = [_charity(c) for c in CHARITIES]
        session.add_all(charities)
        session.flush()
        _seed_donations(session, products_by_name, charities, rng, now)
        _seed_fraud_cases(session, products_by_name, now)
        _seed_reliability(session, products_by_name, now)

    return sum(len(s["products"]) for s in SHOPS)


# Demo neighbours for the district eco-league: picked-up orders over the last ~75 days.
# They cannot sign in (random password); only Диана and the demo venues are meant for logging in.
LEAGUE_BUYERS = [("dana", "Дана", 28), ("arman", "Арман", 22), ("aliya", "Алия", 18), ("timur", "Тимур", 16),
                 ("madina", "Мадина", 12), ("yerlan", "Ерлан", 10)]


def _seed_league_activity(session, products_by_name: dict, rng, now: datetime) -> None:
    products = list(products_by_name.values())
    # Some venues are busier, so districts end up in a clear order.
    weights = np.array([{"Медеуский": 3.0, "Алмалинский": 2.2, "Бостандыкский": 1.6, "Алатауский": 1.0}
                        .get(assign_district(p.owner.latitude, p.owner.longitude), 1.0) for p in products])
    weights = weights / weights.sum()
    for username, name, orders in LEAGUE_BUYERS:
        u = User(username=username, email=f"{username}@demo.foodsave.kz", password_hash=hash_password(secrets.token_hex(16)),
                 role=ROLE_BUYER, organization_name=name, is_verified=True)
        session.add(u)
        session.flush()
        points = 0
        for _ in range(orders):
            p = products[int(rng.choice(len(products), p=weights))]
            qty = 1 if p.is_surprise_box else int(rng.integers(1, 4))
            days_ago = int(rng.integers(0, 14)) if rng.random() < 0.45 else int(rng.integers(14, 75))  # busier lately
            created = now - timedelta(days=days_ago, hours=int(rng.integers(2, 8)))
            session.add(Booking(
                buyer_id=u.id, product_id=p.id, shop_id=p.owner_id, quantity=qty,
                total_price=round(p.unit_price * qty), original_total=round(p.original_price * qty),
                pickup_code=f"{int(rng.integers(1000, 10000))}", status=BOOKING_COMPLETED,
                created_at=created, completed_at=created + timedelta(hours=2),
            ))
            points += ECO_POINTS_PER_ORDER + int(round(p.unit_weight_kg * qty * ECO_POINTS_PER_KG))
        u.eco_points = points


def _charity(c: dict) -> User:
    return User(username=c["username"], email=c["email"], password_hash=hash_password(DEMO_CHARITY_PASSWORD),
                role=ROLE_CHARITY, organization_name=c["organization_name"], charity_kind=c["charity_kind"],
                address=c["address"], latitude=c["latitude"], longitude=c["longitude"], working_hours=c["working_hours"],
                phone=c["phone"], accepts=c["accepts"], district=assign_district(c["latitude"], c["longitude"]),
                is_verified=True)


def _seed_donations(session, products_by_name: dict, charities: list, rng, now: datetime) -> None:
    """~2 months of handed donations, plus two open offers for tonight; FreshBakery donates automatically."""
    products = [p for p in products_by_name.values() if p.category not in ("Напитки",)]
    for _ in range(26):
        p = products[int(rng.integers(len(products)))]
        c = charities[int(rng.integers(len(charities)))]
        accepts = [x for x in (c.accepts or "").split(",") if x]
        if accepts and p.category not in accepts:
            c = charities[0]
        qty = 1.0 if p.is_surprise_box else float(rng.integers(2, 7))
        created = now - timedelta(days=int(rng.integers(1, 60)), hours=int(rng.integers(0, 3)))
        accepted = created + timedelta(minutes=int(rng.integers(10, 90)))
        session.add(Donation(
            shop_id=p.owner_id, charity_id=c.id, product_id=p.id, product_name=p.name, category=p.category,
            quantity=qty, weight_kg=round(p.unit_weight_kg * qty, 3), value_kzt=round(p.original_price * qty),
            is_halal=p.is_halal, allergens=p.allergens, source="auto" if rng.random() < 0.5 else "manual",
            status=DONATION_HANDED, pickup_code=f"{int(rng.integers(1000, 10000))}", created_at=created,
            expires_at=created + timedelta(hours=12), accepted_at=accepted,
            handed_at=accepted + timedelta(minutes=int(rng.integers(20, 120))),
        ))
    for name, qty in (("Багет французский", 4.0), ("Салат Айсберг", 3.0)):
        p = products_by_name.get(name)
        if p is None or p.current_stock < qty:
            continue
        p.current_stock = round(p.current_stock - qty, 2)
        session.add(Donation(
            shop_id=p.owner_id, product_id=p.id, product_name=p.name, category=p.category, quantity=qty,
            weight_kg=round(p.unit_weight_kg * qty, 3), value_kzt=round(p.original_price * qty), is_halal=p.is_halal,
            allergens=p.allergens, source="manual", status=DONATION_OFFERED, created_at=now - timedelta(minutes=40),
            expires_at=now + timedelta(hours=11),
        ))
    bakery = session.query(User).filter(User.username == "freshbakery").first()
    if bakery:
        bakery.auto_donate = True


def _seed_fraud_cases(session, products_by_name: dict, now: datetime) -> None:
    """Fictional suspicious behaviour for the admin «Антифрод» page (accounts cannot sign in)."""
    def buyer(username: str, name: str, phone: str) -> User:
        u = User(username=username, email=f"{username}@demo.foodsave.kz", password_hash=hash_password(secrets.token_hex(16)),
                 role=ROLE_BUYER, organization_name=name, phone=phone, is_verified=True)
        session.add(u)
        session.flush()
        return u

    def book(u: User, p: Product, status: str, created: datetime, qty: int = 1, done_after: timedelta | None = None) -> None:
        session.add(Booking(buyer_id=u.id, product_id=p.id, shop_id=p.owner_id, quantity=qty,
                            total_price=round(p.unit_price * qty), original_total=round(p.original_price * qty),
                            pickup_code=f"{1000 + (u.id * 37 + p.id * 11 + created.minute) % 9000}", status=status,
                            created_at=created, completed_at=created + done_after if done_after else None))
        if status == BOOKING_ACTIVE:
            p.current_stock = max(0.0, p.current_stock - qty)

    products = list(products_by_name.values())
    boxes = [p for p in products if p.is_surprise_box and p.current_stock >= 2]
    regular = [p for p in products if not p.is_surprise_box and p.current_stock >= 3]
    # 1) A reseller: a burst of active bookings, mostly boxes, plus a cancel-and-rebook habit.
    bulat = buyer("bulat_r", "Булат Р.", "+7 705 111 22 33")
    start = now - timedelta(minutes=50)
    for i, p in enumerate(boxes[:3] + regular[:2]):
        book(bulat, p, BOOKING_ACTIVE, start + timedelta(minutes=i))
    for i, p in enumerate(regular[2:6]):
        book(bulat, p, BOOKING_CANCELLED, now - timedelta(days=i + 1, hours=3))
    # 2) The same person with a second account (same phone, other format) collecting boxes.
    twin = buyer("bulat_k", "Булат К.", "8 (705) 111-22-33")
    for i, p in enumerate(boxes[:2]):
        book(twin, p, BOOKING_COMPLETED, now - timedelta(days=i + 2, hours=4), done_after=timedelta(hours=2))
    # 3) Venue staff buying its own discounts and «picking up» instantly (inflates eco-points / ESG).
    samal = next(p.owner for p in products if p.owner.username == "samaldeli")
    staff = buyer("yerzhan_s", "Ержан С.", samal.phone)
    own = [p for p in products if p.owner_id == samal.id and not p.is_surprise_box][:4]
    for i, p in enumerate(own):
        book(staff, p, BOOKING_COMPLETED, now - timedelta(days=i + 1, hours=6), qty=2, done_after=timedelta(seconds=40))
    # 4) An inflated «discount»: base price ~3× the category price per kg, −65 %, plenty of shelf life.
    by_cat: dict[str, list[Product]] = {}
    for p in products:
        if not p.is_surprise_box:
            by_cat.setdefault(p.category, []).append(p)
    target = next((p for p in own if len(by_cat.get(p.category, [])) >= 3), None)
    if target is not None:
        per_kg = sorted(q.original_price / max(0.05, q.unit_weight_kg) for q in by_cat[target.category] if q is not target)
        median = (per_kg[(len(per_kg) - 1) // 2] + per_kg[len(per_kg) // 2]) / 2
        target.original_price = float(round(median * target.unit_weight_kg * 4, -1))
        target.discount_percent = 65
        target.unit_price = float(round(target.original_price * 0.35))
        target.expiry_days_left = 6
    # 5) Buyers say GreenMarket's boxes are worth less than declared.
    green = next((p for p in products if p.owner.username == "greenmarket" and p.is_surprise_box), None)
    if green is not None:
        for username, text in (("dana", "В боксе пара помятых овощей — явно не на заявленную сумму."),
                               ("arman", "Стоимость бокса сильно завышена, внутри почти ничего.")):
            u = session.query(User).filter(User.username == username).first()
            if u:
                session.add(Review(buyer_id=u.id, shop_id=green.owner_id, product_name=green.name, is_box=True, rating=2,
                                   honesty=1, text=text, created_at=now - timedelta(days=3)))


def _seed_reliability(session, products_by_name: dict, now: datetime) -> None:
    """Demo no-shows: Ерлан often does not come (bookings suspended), Тимур sometimes (limits lowered)."""
    products = [p for p in products_by_name.values() if not p.is_surprise_box]
    plan = {"yerlan": [(2, "no_show"), (5, "no_show"), (9, "no_show"), (15, "no_show")],
            "timur": [(4, "no_show"), (11, "no_show"), (6, "late")]}
    for username, events in plan.items():
        u = session.query(User).filter(User.username == username).first()
        if not u:
            continue
        for i, (days_ago, kind) in enumerate(events):
            p = products[(u.id * 7 + i * 5) % len(products)]
            created = now - timedelta(days=days_ago, hours=5)
            b = Booking(buyer_id=u.id, product_id=p.id, shop_id=p.owner_id, quantity=1, total_price=round(p.unit_price),
                        original_total=round(p.original_price), pickup_code=f"{2000 + u.id * 10 + i}", created_at=created)
            if kind == "no_show":
                b.status, b.no_show_at = BOOKING_NO_SHOW, created + timedelta(hours=4)
            else:
                b.status, b.cancelled_at, b.cancelled_by, b.late_cancel = BOOKING_CANCELLED, created + timedelta(hours=3), "buyer", True
            session.add(b)


def ensure_demo_charities() -> int:
    """Add the demo charity accounts to an existing demo database (no other data is touched)."""
    init_db()
    with session_scope() as session:
        if not session.query(User).filter(User.username == DEMO_ADMIN["username"]).first():
            return 0  # not the demo database
        existing = {u for (u,) in session.query(User.username).filter(User.role == ROLE_CHARITY).all()}
        taken = {u.lower() for (u,) in session.query(User.username).all()} | {e for (e,) in session.query(User.email).all()}
        added = 0
        for c in CHARITIES:
            if c["username"] in existing or c["username"] in taken or c["email"] in taken:
                continue
            session.add(_charity(c))
            added += 1
        return added


def seed_if_empty() -> bool:
    """Seed the database automatically on first launch if empty."""
    if is_database_empty():
        seed_database(days=90, force=False)
        return True
    return False


if __name__ == "__main__":
    count = seed_database(days=90, force=True)
    print(f"База заполнена: 5 заведений Алматы, {count} товаров, история продаж за 90 дней.")
