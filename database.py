"""Database models and data-access helpers for FoodSave AI (Almaty Edition).

Three roles share one database:
- ``admin``  — platform super-admin;
- ``shop``   — partner venue (bakery, market, café, restaurant) selling discounted food;
- ``buyer``  — end consumer who books discounted items and picks them up by code.

All monetary values are stored in Kazakhstani tenge (KZT, ₸).
"""

from __future__ import annotations

import hashlib
import hmac
import os
import random
import secrets
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from typing import Any, Generator

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    func,
    inspect,
    text,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

load_dotenv()

# --------------------------------------------------------------------------------------
# Constants
# --------------------------------------------------------------------------------------
ROLE_ADMIN = "admin"
ROLE_SHOP = "shop"
ROLE_BUYER = "buyer"
ROLES = (ROLE_ADMIN, ROLE_SHOP, ROLE_BUYER)

BOOKING_ACTIVE = "active"
BOOKING_COMPLETED = "completed"
BOOKING_CANCELLED = "cancelled"

DEFAULT_CITY = "Алматы"
CURRENCY = "₸"
CO2_PER_KG_FOOD = 2.5  # 1 kg of rescued food ≈ 2.5 kg CO₂ prevented
ECO_POINTS_PER_ORDER = 10
ECO_POINTS_PER_KG = 5

SURPRISE_BOX_CATEGORY = "Сюрприз-бокс"
from sqlalchemy.pool import NullPool


def get_database_url() -> str:
    """Return normalized database URL from environment, defaulting to SQLite."""
    url = os.getenv("DATABASE_URL", "sqlite:///foodsave.db").strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg2://", 1)
    elif url.startswith("postgresql+psycopg://"):
        url = url.replace("postgresql+psycopg://", "postgresql+psycopg2://", 1)
    return url


DATABASE_URL = get_database_url()
_IS_SQLITE = DATABASE_URL.startswith("sqlite")

if _IS_SQLITE:
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
    )
else:
    engine = create_engine(
        DATABASE_URL,
        poolclass=NullPool,
        pool_pre_ping=True,
    )

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# --------------------------------------------------------------------------------------
# Models
# --------------------------------------------------------------------------------------
class User(Base):
    """Platform account: admin, partner venue (shop) or buyer."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(60), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    role = Column(String(10), nullable=False, index=True)
    organization_name = Column(String(150), nullable=True)
    city = Column(String(60), nullable=False, default=DEFAULT_CITY)
    address = Column(String(200), nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    working_hours = Column(String(40), nullable=True)
    phone = Column(String(40), nullable=True)
    eco_points = Column(Integer, nullable=False, default=0)
    is_verified = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)

    products = relationship("Product", back_populates="owner", cascade="all, delete-orphan")


class Product(Base):
    """Item of a partner venue: regular product or a «Magic / Surprise box»."""

    __tablename__ = "products"
    __table_args__ = (UniqueConstraint("owner_id", "name", name="uq_product_owner_name"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name = Column(String(150), nullable=False, index=True)
    category = Column(String(80), nullable=False, index=True)
    description = Column(String(500), nullable=True)
    unit_price = Column(Float, nullable=False)  # current price in ₸ (after discount)
    original_price = Column(Float, nullable=True)  # base price in ₸
    discount_percent = Column(Integer, default=0, nullable=False)
    current_stock = Column(Float, default=0.0, nullable=False)
    expiry_days_left = Column(Integer, default=7, nullable=False)
    is_surprise_box = Column(Boolean, default=False, nullable=False)
    unit_weight_kg = Column(Float, default=0.5, nullable=False)  # for ESG / CO₂ metrics

    owner = relationship("User", back_populates="products")
    sales_records = relationship(
        "SalesHistory", back_populates="product", cascade="all, delete-orphan"
    )


class SalesHistory(Base):
    """Daily sales and waste quantities per product."""

    __tablename__ = "sales_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False, index=True)
    date = Column(Date, nullable=False, index=True)
    quantity_sold = Column(Float, default=0.0, nullable=False)
    waste_quantity = Column(Float, default=0.0, nullable=False)

    product = relationship("Product", back_populates="sales_records")


class Booking(Base):
    """Reservation of a discounted item by a buyer, picked up with a 4-digit code."""

    __tablename__ = "bookings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    buyer_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    product_id = Column(Integer, ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    shop_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    quantity = Column(Integer, nullable=False, default=1)
    total_price = Column(Float, nullable=False)  # ₸ paid at pickup
    original_total = Column(Float, nullable=False, default=0.0)  # ₸ without discount
    pickup_code = Column(String(4), nullable=False, index=True)
    status = Column(String(12), nullable=False, default=BOOKING_ACTIVE, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    completed_at = Column(DateTime, nullable=True)


# --------------------------------------------------------------------------------------
# Session / schema helpers
# --------------------------------------------------------------------------------------
def _migrate_legacy_schema() -> None:
    """Drop the pre-RBAC demo schema (products without owner_id) so it can be recreated.

    The first FoodSave AI version had no users and stored prices in rubles; its tables are
    incompatible with the multi-tenant model, so demo data is regenerated in tenge.
    """
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    if "products" not in tables:
        return
    product_cols = {c["name"] for c in insp.get_columns("products")}
    if "owner_id" in product_cols:
        return
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS bookings"))
        conn.execute(text("DROP TABLE IF EXISTS sales_history"))
        conn.execute(text("DROP TABLE IF EXISTS products"))


_DB_READY = False


def init_db() -> None:
    """Create database tables if they do not exist (migrating the legacy schema once)."""
    global _DB_READY
    if _DB_READY:
        return
    _migrate_legacy_schema()
    Base.metadata.create_all(bind=engine)
    _DB_READY = True


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Provide a transactional scope around a series of operations."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def is_database_empty() -> bool:
    """Return True if there are no user accounts yet (fresh database)."""
    init_db()
    with session_scope() as session:
        return (session.query(func.count(User.id)).scalar() or 0) == 0


# --------------------------------------------------------------------------------------
# Passwords & users
# --------------------------------------------------------------------------------------
_PBKDF2_ITERATIONS = 120_000


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-SHA256 and a random salt."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("utf-8"), _PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Check a password against a stored PBKDF2 hash (constant-time comparison)."""
    try:
        _, iterations, salt, digest = stored_hash.split("$", 3)
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), int(iterations)
        ).hex()
        return hmac.compare_digest(candidate, digest)
    except (ValueError, AttributeError):
        return False


def user_to_dict(user: User) -> dict[str, Any]:
    """Serialize a user to a plain dict (never includes the password hash)."""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "organization_name": user.organization_name,
        "display_name": user.organization_name or user.username,
        "city": user.city,
        "address": user.address,
        "latitude": user.latitude,
        "longitude": user.longitude,
        "working_hours": user.working_hours,
        "phone": user.phone,
        "eco_points": int(user.eco_points or 0),
        "is_verified": bool(user.is_verified),
        "is_active": bool(user.is_active),
        "created_at": user.created_at,
    }


def create_user(
    username: str,
    email: str,
    password: str,
    role: str,
    organization_name: str | None = None,
    address: str | None = None,
    latitude: float | None = None,
    longitude: float | None = None,
    working_hours: str | None = None,
    phone: str | None = None,
    is_verified: bool | None = None,
    eco_points: int = 0,
) -> dict[str, Any]:
    """Register a new account. Shops start unverified until an admin approves them."""
    username = username.strip()
    email = email.strip().lower()
    if role not in ROLES:
        raise ValueError("Неизвестная роль пользователя.")
    if len(username) < 3:
        raise ValueError("Логин должен содержать минимум 3 символа.")
    if "@" not in email or "." not in email.split("@")[-1]:
        raise ValueError("Укажите корректный e-mail.")
    if len(password) < 6:
        raise ValueError("Пароль должен содержать минимум 6 символов.")
    if role == ROLE_SHOP and not (organization_name or "").strip():
        raise ValueError("Укажите название заведения.")

    with session_scope() as session:
        exists = (
            session.query(User)
            .filter((func.lower(User.username) == username.lower()) | (User.email == email))
            .first()
        )
        if exists:
            raise ValueError("Пользователь с таким логином или e-mail уже существует.")

        verified = is_verified if is_verified is not None else role != ROLE_SHOP
        user = User(
            username=username,
            email=email,
            password_hash=hash_password(password),
            role=role,
            organization_name=(organization_name or "").strip() or None,
            city=DEFAULT_CITY,
            address=(address or "").strip() or None,
            latitude=latitude,
            longitude=longitude,
            working_hours=(working_hours or "").strip() or None,
            phone=(phone or "").strip() or None,
            eco_points=int(eco_points),
            is_verified=bool(verified),
            is_active=True,
        )
        session.add(user)
        session.flush()
        return user_to_dict(user)


def authenticate_user(login: str, password: str) -> tuple[dict[str, Any] | None, str | None]:
    """Authenticate by username or e-mail. Returns (user, error_message)."""
    login = login.strip()
    with session_scope() as session:
        user = (
            session.query(User)
            .filter(
                (func.lower(User.username) == login.lower()) | (User.email == login.lower())
            )
            .first()
        )
        if not user or not verify_password(password, user.password_hash):
            return None, "Неверный логин или пароль."
        if not user.is_active:
            return None, "Аккаунт заблокирован администратором платформы."
        return user_to_dict(user), None


def get_user(user_id: int) -> dict[str, Any] | None:
    """Fetch a user by id."""
    with session_scope() as session:
        user = session.get(User, int(user_id))
        return user_to_dict(user) if user else None


def get_user_by_username(username: str) -> dict[str, Any] | None:
    """Fetch a user by username (case-insensitive)."""
    with session_scope() as session:
        user = (
            session.query(User).filter(func.lower(User.username) == username.lower()).first()
        )
        return user_to_dict(user) if user else None


def update_shop_profile(user_id: int, **fields: Any) -> dict[str, Any]:
    """Update editable profile fields of a venue (address, coordinates, hours, phone...)."""
    allowed = {"organization_name", "address", "latitude", "longitude", "working_hours", "phone"}
    with session_scope() as session:
        user = session.get(User, int(user_id))
        if not user:
            raise ValueError("Пользователь не найден.")
        for key, value in fields.items():
            if key in allowed:
                setattr(user, key, value)
        return user_to_dict(user)


def list_users_df(role: str | None = None) -> pd.DataFrame:
    """List users (optionally by role) as a DataFrame for the admin console."""
    with session_scope() as session:
        query = session.query(User).order_by(User.role, User.id)
        if role:
            query = query.filter(User.role == role)
        rows = [user_to_dict(u) for u in query.all()]
    return pd.DataFrame(rows)


def set_user_verified(user_id: int, verified: bool) -> None:
    """Verify / un-verify a partner venue."""
    with session_scope() as session:
        user = session.get(User, int(user_id))
        if user:
            user.is_verified = bool(verified)


def set_user_active(user_id: int, active: bool) -> None:
    """Block / unblock an account."""
    with session_scope() as session:
        user = session.get(User, int(user_id))
        if user and user.role != ROLE_ADMIN:
            user.is_active = bool(active)


def get_shops(verified_only: bool = True) -> list[dict[str, Any]]:
    """Return partner venues with coordinates and live deal statistics."""
    with session_scope() as session:
        query = session.query(User).filter(User.role == ROLE_SHOP, User.is_active.is_(True))
        if verified_only:
            query = query.filter(User.is_verified.is_(True))
        shops = []
        for shop in query.order_by(User.id).all():
            deals = [
                p
                for p in shop.products
                if p.current_stock > 0 and (p.discount_percent > 0 or p.is_surprise_box)
            ]
            data = user_to_dict(shop)
            data["deals_count"] = len(deals)
            data["boxes_count"] = sum(1 for p in deals if p.is_surprise_box)
            data["max_discount"] = max((int(p.discount_percent) for p in deals), default=0)
            data["min_price"] = min((float(p.unit_price) for p in deals), default=0.0)
            shops.append(data)
    return shops


# --------------------------------------------------------------------------------------
# Products
# --------------------------------------------------------------------------------------
def _apply_discount_to(product: Product, pct: int) -> None:
    pct = max(0, min(90, int(pct)))
    base_price = float(product.original_price or product.unit_price)
    product.original_price = base_price
    product.discount_percent = pct
    product.unit_price = round(base_price * (1.0 - pct / 100.0))


def find_matching_products(
    session: Session, product_name: str, owner_id: int | None = None
) -> list[Product]:
    """Find products by case-insensitive exact or partial match (Unicode-safe)."""
    query = product_name.strip().casefold()
    if not query:
        return []
    q = session.query(Product).order_by(Product.id)
    if owner_id is not None:
        q = q.filter(Product.owner_id == int(owner_id))
    all_products = q.all()
    exact = [p for p in all_products if p.name.casefold() == query]
    if exact:
        return exact
    return [p for p in all_products if query in p.name.casefold()]


def _product_row(p: Product) -> dict[str, Any]:
    return {
        "id": p.id,
        "owner_id": p.owner_id,
        "name": p.name,
        "category": p.category,
        "description": p.description or "",
        "unit_price": round(float(p.unit_price)),
        "original_price": round(float(p.original_price or p.unit_price)),
        "discount_percent": int(p.discount_percent or 0),
        "current_stock": round(float(p.current_stock), 2),
        "expiry_days_left": int(p.expiry_days_left),
        "is_surprise_box": bool(p.is_surprise_box),
        "unit_weight_kg": float(p.unit_weight_kg or 0.5),
    }


def get_all_products_df(owner_id: int | None = None) -> pd.DataFrame:
    """Fetch products (optionally of one venue) as a DataFrame."""
    init_db()
    with session_scope() as session:
        query = session.query(Product).order_by(Product.category, Product.name)
        if owner_id is not None:
            query = query.filter(Product.owner_id == int(owner_id))
        data = [_product_row(p) for p in query.all()]
    return pd.DataFrame(data)


def get_marketplace_df() -> pd.DataFrame:
    """Discounted items and surprise boxes in stock at verified, active venues."""
    init_db()
    with session_scope() as session:
        rows = (
            session.query(Product, User)
            .join(User, Product.owner_id == User.id)
            .filter(
                User.is_verified.is_(True),
                User.is_active.is_(True),
                Product.current_stock >= 1,
                (Product.discount_percent > 0) | (Product.is_surprise_box.is_(True)),
            )
            .all()
        )
        data = []
        for p, shop in rows:
            row = _product_row(p)
            row.update(
                {
                    "shop_id": shop.id,
                    "shop_name": shop.organization_name or shop.username,
                    "shop_address": shop.address or "",
                    "shop_lat": shop.latitude,
                    "shop_lon": shop.longitude,
                    "shop_hours": shop.working_hours or "",
                    "shop_phone": shop.phone or "",
                }
            )
            data.append(row)
    return pd.DataFrame(data)


def get_product(product_id: int) -> dict[str, Any] | None:
    """Fetch one product by id."""
    with session_scope() as session:
        p = session.get(Product, int(product_id))
        return _product_row(p) if p else None


def get_sales_history_df(days: int | None = None, owner_id: int | None = None) -> pd.DataFrame:
    """Fetch sales history joined with product metadata as a DataFrame."""
    init_db()
    with session_scope() as session:
        query = (
            session.query(
                SalesHistory.id,
                SalesHistory.product_id,
                Product.owner_id,
                Product.name.label("product_name"),
                Product.category,
                Product.unit_price,
                Product.unit_weight_kg,
                SalesHistory.date,
                SalesHistory.quantity_sold,
                SalesHistory.waste_quantity,
            )
            .join(Product, SalesHistory.product_id == Product.id)
            .order_by(SalesHistory.date.asc(), Product.id.asc())
        )
        if owner_id is not None:
            query = query.filter(Product.owner_id == int(owner_id))
        if days is not None and days > 0:
            query = query.filter(SalesHistory.date >= date.today() - timedelta(days=days))

        data = [
            {
                "id": r.id,
                "product_id": r.product_id,
                "owner_id": r.owner_id,
                "product_name": r.product_name,
                "category": r.category,
                "unit_price": float(r.unit_price),
                "unit_weight_kg": float(r.unit_weight_kg or 0.5),
                "date": r.date,
                "quantity_sold": float(r.quantity_sold),
                "waste_quantity": float(r.waste_quantity),
            }
            for r in query.all()
        ]
    df = pd.DataFrame(data)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df["revenue"] = (df["quantity_sold"] * df["unit_price"]).round(0)
        df["waste_cost"] = (df["waste_quantity"] * df["unit_price"]).round(0)
    return df


def _get_owned_product(session: Session, product_id: int, owner_id: int | None) -> Product:
    product = session.get(Product, int(product_id))
    if not product or (owner_id is not None and product.owner_id != int(owner_id)):
        raise ValueError(f"Товар с ID {product_id} не найден.")
    return product


def update_product_inventory(
    product_id: int,
    current_stock: float,
    expiry_days_left: int,
    discount_percent: int | None = None,
    owner_id: int | None = None,
) -> dict[str, Any]:
    """Update stock, remaining shelf life, and optional discount for a product."""
    with session_scope() as session:
        product = _get_owned_product(session, product_id, owner_id)
        product.current_stock = max(0.0, float(current_stock))
        product.expiry_days_left = max(0, int(expiry_days_left))
        if discount_percent is not None:
            _apply_discount_to(product, discount_percent)
        return _product_row(product)


def set_product_discount(product_id: int, discount_percent: int, owner_id: int | None = None) -> dict[str, Any]:
    """Set the discount of a product by id (ownership-checked)."""
    with session_scope() as session:
        product = _get_owned_product(session, product_id, owner_id)
        _apply_discount_to(product, discount_percent)
        return _product_row(product)


def delete_product(product_id: int, owner_id: int | None = None) -> None:
    """Remove a product (and its history / bookings) from the catalog."""
    with session_scope() as session:
        product = _get_owned_product(session, product_id, owner_id)
        session.query(Booking).filter(Booking.product_id == product.id).delete()
        session.delete(product)


def apply_product_discount(
    product_name: str, discount_percent: int, owner_id: int | None = None
) -> dict[str, Any]:
    """Apply a percentage discount (0-90) to a product by name within a venue."""
    pct = int(discount_percent)
    if pct < 0 or pct > 90:
        return {"status": "error", "message": "Размер скидки должен быть от 0 до 90%."}

    with session_scope() as session:
        matches = find_matching_products(session, product_name, owner_id)
        if not matches:
            return {"status": "error", "message": f"Товар '{product_name}' не найден."}
        if len(matches) > 1:
            return {
                "status": "ambiguous",
                "message": "Найдено несколько товаров. Уточните название.",
                "candidates": [p.name for p in matches],
            }
        product = matches[0]
        base_price = float(product.original_price or product.unit_price)
        _apply_discount_to(product, pct)
        return {
            "status": "success",
            "product_name": product.name,
            "original_price_kzt": round(base_price),
            "discount_percent": pct,
            "new_unit_price_kzt": round(product.unit_price),
            "current_stock": product.current_stock,
            "expiry_days_left": product.expiry_days_left,
        }


def smart_discount_for_days(days_left: int) -> int:
    """Smart Auto-Discount rule: 2 days left → 30%, 1 day or less → 50%."""
    if days_left <= 1:
        return 50
    if days_left == 2:
        return 30
    return 0


def apply_smart_auto_discounts(shop_id: int) -> dict[str, Any]:
    """Automatically discount expiring items of a venue (never lowers an existing discount)."""
    changes: list[dict[str, Any]] = []
    with session_scope() as session:
        products = (
            session.query(Product)
            .filter(
                Product.owner_id == int(shop_id),
                Product.is_surprise_box.is_(False),
                Product.current_stock > 0,
            )
            .all()
        )
        for p in products:
            target = smart_discount_for_days(int(p.expiry_days_left))
            if target and target > int(p.discount_percent or 0):
                old_pct = int(p.discount_percent or 0)
                _apply_discount_to(p, target)
                changes.append(
                    {
                        "product_name": p.name,
                        "expiry_days_left": int(p.expiry_days_left),
                        "old_discount": old_pct,
                        "new_discount": target,
                        "new_price_kzt": round(p.unit_price),
                        "original_price_kzt": round(p.original_price or p.unit_price),
                    }
                )
    return {"status": "success", "shop_id": int(shop_id), "updated": len(changes), "changes": changes}


def record_sale_or_supply(
    product_name: str,
    entry_date: date,
    quantity_sold: float = 0.0,
    waste_quantity: float = 0.0,
    supply_quantity: float = 0.0,
    expiry_days_left: int | None = None,
    owner_id: int | None = None,
) -> dict[str, Any]:
    """Record a daily sale/waste entry and/or stock replenishment for a product."""
    qty_sold = max(0.0, float(quantity_sold))
    qty_waste = max(0.0, float(waste_quantity))
    qty_supply = max(0.0, float(supply_quantity))

    with session_scope() as session:
        matches = find_matching_products(session, product_name, owner_id)
        if not matches:
            raise ValueError(f"Товар '{product_name}' не найден.")
        product = matches[0]
        product.current_stock = max(
            0.0, round(float(product.current_stock) + qty_supply - qty_sold - qty_waste, 2)
        )
        if expiry_days_left is not None:
            product.expiry_days_left = max(0, int(expiry_days_left))
        if qty_sold > 0 or qty_waste > 0:
            _add_sales_entry(session, product.id, entry_date, qty_sold, qty_waste)
        return {
            "product_name": product.name,
            "new_stock": product.current_stock,
            "expiry_days_left": product.expiry_days_left,
        }


def _add_sales_entry(session: Session, product_id: int, entry_date: date, sold: float, waste: float) -> None:
    existing = (
        session.query(SalesHistory)
        .filter(SalesHistory.product_id == product_id, SalesHistory.date == entry_date)
        .first()
    )
    if existing:
        existing.quantity_sold += sold
        existing.waste_quantity += waste
    else:
        session.add(
            SalesHistory(product_id=product_id, date=entry_date, quantity_sold=sold, waste_quantity=waste)
        )


def add_new_product(
    owner_id: int,
    name: str,
    category: str,
    unit_price: float,
    current_stock: float,
    expiry_days_left: int,
    description: str = "",
    unit_weight_kg: float = 0.5,
    discount_percent: int = 0,
    is_surprise_box: bool = False,
) -> dict[str, Any]:
    """Create a new product in a venue's catalog (price in ₸)."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Название товара не может быть пустым.")

    with session_scope() as session:
        existing = find_matching_products(session, clean_name, owner_id)
        if any(p.name.casefold() == clean_name.casefold() for p in existing):
            raise ValueError(f"Товар '{clean_name}' уже существует.")
        price = max(1.0, float(unit_price))
        product = Product(
            owner_id=int(owner_id),
            name=clean_name,
            category=(category or "").strip() or "Прочее",
            description=(description or "").strip() or None,
            unit_price=round(price),
            original_price=round(price),
            discount_percent=0,
            current_stock=max(0.0, float(current_stock)),
            expiry_days_left=max(0, int(expiry_days_left)),
            is_surprise_box=bool(is_surprise_box),
            unit_weight_kg=max(0.05, float(unit_weight_kg)),
        )
        if discount_percent:
            _apply_discount_to(product, discount_percent)
        session.add(product)
        session.flush()
        return {"id": product.id, "name": product.name, "unit_price": product.unit_price}


def create_surprise_box(
    owner_id: int,
    title: str,
    original_value: float,
    discount_percent: int,
    quantity: int,
    description: str,
    unit_weight_kg: float = 1.5,
) -> dict[str, Any]:
    """Create a «Magic Box» from leftovers of the day (valid for today's pickup)."""
    pct = max(30, min(70, int(discount_percent)))
    name = title.strip() or "Сюрприз-бокс"
    if not name.lower().startswith("сюрприз"):
        name = f"Сюрприз-бокс «{name}»"
    return add_new_product(
        owner_id=owner_id,
        name=name,
        category=SURPRISE_BOX_CATEGORY,
        unit_price=original_value,
        current_stock=quantity,
        expiry_days_left=0,
        description=description,
        unit_weight_kg=unit_weight_kg,
        discount_percent=pct,
        is_surprise_box=True,
    )


def import_csv_data(df: pd.DataFrame, owner_id: int) -> dict[str, int]:
    """Import sales history (and optional new products) of a venue from a CSV DataFrame."""
    required = {"product_name", "date", "quantity_sold"}
    df = df.rename(columns={c: c.strip().lower() for c in df.columns})
    if "name" in df.columns and "product_name" not in df.columns:
        df = df.rename(columns={"name": "product_name"})
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"В CSV отсутствуют обязательные колонки: {', '.join(sorted(missing))}")

    inserted = updated = created_products = 0
    with session_scope() as session:
        existing_map = {
            p.name.casefold(): p
            for p in session.query(Product).filter(Product.owner_id == int(owner_id)).all()
        }
        for _, row in df.iterrows():
            p_name = str(row["product_name"]).strip()
            if not p_name:
                continue
            product = existing_map.get(p_name.casefold())
            if product is None:
                price = float(row.get("unit_price", 700.0) or 700.0)
                product = Product(
                    owner_id=int(owner_id),
                    name=p_name,
                    category=str(row.get("category", "Прочее") or "Прочее").strip(),
                    unit_price=round(price),
                    original_price=round(price),
                    discount_percent=0,
                    current_stock=float(row.get("current_stock", 20.0) or 20.0),
                    expiry_days_left=int(row.get("expiry_days_left", 5) or 5),
                )
                session.add(product)
                session.flush()
                existing_map[p_name.casefold()] = product
                created_products += 1

            parsed_date = pd.to_datetime(row["date"]).date()
            qty_sold = max(0.0, float(row.get("quantity_sold", 0.0) or 0.0))
            qty_waste = max(0.0, float(row.get("waste_quantity", 0.0) or 0.0))
            existing_sale = (
                session.query(SalesHistory)
                .filter(SalesHistory.product_id == product.id, SalesHistory.date == parsed_date)
                .first()
            )
            if existing_sale:
                existing_sale.quantity_sold = qty_sold
                existing_sale.waste_quantity = qty_waste
                updated += 1
            else:
                session.add(
                    SalesHistory(
                        product_id=product.id,
                        date=parsed_date,
                        quantity_sold=qty_sold,
                        waste_quantity=qty_waste,
                    )
                )
                inserted += 1
    return {"inserted_rows": inserted, "updated_rows": updated, "created_products": created_products}


# --------------------------------------------------------------------------------------
# Bookings
# --------------------------------------------------------------------------------------
def format_pickup_code(code: str) -> str:
    """Display form of a pickup code, e.g. ``4829`` → ``#FS-4829``."""
    return f"#FS-{code}"


def parse_pickup_code(raw: str) -> str:
    """Extract the 4 digits from user input like ``#FS-4829``, ``fs4829`` or ``4829``."""
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    return digits[-4:] if len(digits) >= 4 else digits


def _generate_pickup_code(session: Session, shop_id: int) -> str:
    active_codes = {
        c
        for (c,) in session.query(Booking.pickup_code)
        .filter(Booking.shop_id == shop_id, Booking.status == BOOKING_ACTIVE)
        .all()
    }
    rng = random.SystemRandom()
    for _ in range(200):
        code = f"{rng.randint(1000, 9999)}"
        if code not in active_codes:
            return code
    raise RuntimeError("Не удалось сгенерировать уникальный код выдачи.")


def create_booking(buyer_id: int, product_id: int, quantity: int = 1) -> dict[str, Any]:
    """Reserve an item: decrements stock and returns the booking with its pickup code."""
    qty = int(quantity)
    if qty < 1:
        raise ValueError("Количество должно быть не меньше 1.")
    with session_scope() as session:
        buyer = session.get(User, int(buyer_id))
        if not buyer or buyer.role != ROLE_BUYER or not buyer.is_active:
            raise ValueError("Бронирование доступно только активным покупателям.")
        product = session.get(Product, int(product_id))
        if not product:
            raise ValueError("Товар не найден.")
        shop = session.get(User, product.owner_id)
        if not shop or not shop.is_verified or not shop.is_active:
            raise ValueError("Заведение сейчас не принимает бронирования.")
        if float(product.current_stock) < qty:
            raise ValueError(f"Недостаточно товара: осталось {int(product.current_stock)} шт.")

        product.current_stock = round(float(product.current_stock) - qty, 2)
        booking = Booking(
            buyer_id=buyer.id,
            product_id=product.id,
            shop_id=shop.id,
            quantity=qty,
            total_price=round(float(product.unit_price) * qty),
            original_total=round(float(product.original_price or product.unit_price) * qty),
            pickup_code=_generate_pickup_code(session, shop.id),
            status=BOOKING_ACTIVE,
        )
        session.add(booking)
        session.flush()
        return {
            "id": booking.id,
            "pickup_code": booking.pickup_code,
            "display_code": format_pickup_code(booking.pickup_code),
            "product_name": product.name,
            "quantity": qty,
            "total_price": booking.total_price,
            "original_total": booking.original_total,
            "shop_name": shop.organization_name,
            "shop_address": shop.address,
            "shop_hours": shop.working_hours,
            "shop_lat": shop.latitude,
            "shop_lon": shop.longitude,
        }


def cancel_booking(booking_id: int, buyer_id: int | None = None, shop_id: int | None = None) -> None:
    """Cancel an active booking and return the reserved quantity to stock."""
    with session_scope() as session:
        booking = session.get(Booking, int(booking_id))
        if not booking:
            raise ValueError("Бронирование не найдено.")
        if buyer_id is not None and booking.buyer_id != int(buyer_id):
            raise ValueError("Бронирование не найдено.")
        if shop_id is not None and booking.shop_id != int(shop_id):
            raise ValueError("Бронирование не найдено.")
        if booking.status != BOOKING_ACTIVE:
            raise ValueError("Можно отменить только активное бронирование.")
        product = session.get(Product, booking.product_id)
        if product:
            product.current_stock = round(float(product.current_stock) + booking.quantity, 2)
        booking.status = BOOKING_CANCELLED


def complete_booking_by_code(shop_id: int, raw_code: str) -> dict[str, Any]:
    """Confirm pickup by 4-digit code: records the sale and awards buyer eco-points."""
    code = parse_pickup_code(raw_code)
    if len(code) != 4:
        raise ValueError("Введите 4-значный код выдачи (например, #FS-4829).")
    with session_scope() as session:
        booking = (
            session.query(Booking)
            .filter(
                Booking.shop_id == int(shop_id),
                Booking.pickup_code == code,
                Booking.status == BOOKING_ACTIVE,
            )
            .first()
        )
        if not booking:
            raise ValueError(f"Активная бронь с кодом {format_pickup_code(code)} не найдена.")
        product = session.get(Product, booking.product_id)
        buyer = session.get(User, booking.buyer_id)
        weight = float(product.unit_weight_kg or 0.5) * booking.quantity if product else 0.0
        points = ECO_POINTS_PER_ORDER + int(round(weight * ECO_POINTS_PER_KG))

        booking.status = BOOKING_COMPLETED
        booking.completed_at = datetime.now()
        if product:
            _add_sales_entry(session, product.id, date.today(), float(booking.quantity), 0.0)
        if buyer:
            buyer.eco_points = int(buyer.eco_points or 0) + points
        return {
            "booking_id": booking.id,
            "display_code": format_pickup_code(code),
            "product_name": product.name if product else "—",
            "quantity": booking.quantity,
            "total_price": booking.total_price,
            "buyer_name": buyer.username if buyer else "—",
            "eco_points_awarded": points,
            "rescued_kg": round(weight, 2),
        }


def get_bookings_df(
    buyer_id: int | None = None, shop_id: int | None = None, status: str | None = None
) -> pd.DataFrame:
    """Bookings joined with product, venue and buyer details."""
    init_db()
    with session_scope() as session:
        query = session.query(Booking).order_by(Booking.created_at.desc())
        if buyer_id is not None:
            query = query.filter(Booking.buyer_id == int(buyer_id))
        if shop_id is not None:
            query = query.filter(Booking.shop_id == int(shop_id))
        if status:
            query = query.filter(Booking.status == status)
        bookings = query.all()
        users = {u.id: u for u in session.query(User).all()}
        products = {p.id: p for p in session.query(Product).all()}
        data = []
        for b in bookings:
            shop = users.get(b.shop_id)
            buyer = users.get(b.buyer_id)
            product = products.get(b.product_id)
            weight = float(product.unit_weight_kg or 0.5) * b.quantity if product else 0.0
            data.append(
                {
                    "id": b.id,
                    "pickup_code": b.pickup_code,
                    "display_code": format_pickup_code(b.pickup_code),
                    "status": b.status,
                    "created_at": b.created_at,
                    "completed_at": b.completed_at,
                    "quantity": b.quantity,
                    "total_price": float(b.total_price),
                    "original_total": float(b.original_total or b.total_price),
                    "saved_kzt": float((b.original_total or b.total_price) - b.total_price),
                    "weight_kg": round(weight, 2),
                    "product_id": b.product_id,
                    "product_name": product.name if product else "—",
                    "category": product.category if product else "—",
                    "is_surprise_box": bool(product.is_surprise_box) if product else False,
                    "shop_id": b.shop_id,
                    "shop_name": (shop.organization_name or shop.username) if shop else "—",
                    "shop_address": shop.address if shop else "",
                    "shop_hours": shop.working_hours if shop else "",
                    "shop_phone": shop.phone if shop else "",
                    "shop_lat": shop.latitude if shop else None,
                    "shop_lon": shop.longitude if shop else None,
                    "buyer_id": b.buyer_id,
                    "buyer_name": buyer.username if buyer else "—",
                }
            )
    return pd.DataFrame(data, columns=BOOKING_COLUMNS)


BOOKING_COLUMNS = [
    "id", "pickup_code", "display_code", "status", "created_at", "completed_at", "quantity", "total_price",
    "original_total", "saved_kzt", "weight_kg", "product_id", "product_name", "category", "is_surprise_box",
    "shop_id", "shop_name", "shop_address", "shop_hours", "shop_phone", "shop_lat", "shop_lon", "buyer_id",
    "buyer_name",
]


def compute_esg(rescued_kg: float, saved_kzt: float = 0.0) -> dict[str, float]:
    """ESG calculator: rescued food → prevented CO₂ and money saved in ₸."""
    return {
        "rescued_kg": round(float(rescued_kg), 1),
        "co2_kg": round(float(rescued_kg) * CO2_PER_KG_FOOD, 1),
        "saved_kzt": round(float(saved_kzt)),
    }


def get_buyer_eco_stats(buyer_id: int) -> dict[str, Any]:
    """Gamified eco-profile of a buyer: kg rescued, ₸ saved, CO₂ prevented, eco-points."""
    user = get_user(buyer_id) or {}
    df = get_bookings_df(buyer_id=buyer_id)
    done = df[df["status"] == BOOKING_COMPLETED] if not df.empty else df
    rescued = float(done["weight_kg"].sum()) if not done.empty else 0.0
    saved = float(done["saved_kzt"].sum()) if not done.empty else 0.0
    esg = compute_esg(rescued, saved)
    return {
        **esg,
        "eco_points": int(user.get("eco_points", 0)),
        "orders_completed": int(len(done)),
        "orders_active": int((df["status"] == BOOKING_ACTIVE).sum()) if not df.empty else 0,
        "spent_kzt": round(float(done["total_price"].sum())) if not done.empty else 0,
    }


# --------------------------------------------------------------------------------------
# Analytics
# --------------------------------------------------------------------------------------
def get_waste_summary_metrics(owner_id: int | None = None) -> dict[str, Any]:
    """Aggregate revenue, waste and prevented-loss metrics in ₸ (per venue or platform-wide)."""
    products_df = get_all_products_df(owner_id)
    sales_df = get_sales_history_df(owner_id=owner_id)

    if sales_df.empty:
        return {
            "total_revenue": 0.0,
            "total_sold_units": 0.0,
            "total_waste_units": 0.0,
            "total_waste_cost": 0.0,
            "waste_rate_pct": 0.0,
            "prevented_losses_cost": 0.0,
            "active_discounts_count": 0,
            "total_products": len(products_df),
        }

    total_revenue = float(sales_df["revenue"].sum())
    total_sold = float(sales_df["quantity_sold"].sum())
    total_waste = float(sales_df["waste_quantity"].sum())
    total_waste_cost = float(sales_df["waste_cost"].sum())
    denom = total_sold + total_waste
    waste_rate_pct = (total_waste / denom * 100.0) if denom > 0 else 0.0

    avg_price = (total_revenue / total_sold) if total_sold > 0 else 700.0
    # Baseline perishable retail waste ≈ 15% of sold volume; lower waste reflects optimization.
    benchmark_saved_cost = max(0.0, 0.15 * total_sold - total_waste) * avg_price

    active_discounts_count = 0
    discount_protected_value = 0.0
    if not products_df.empty:
        discounted = products_df[products_df["discount_percent"] > 0]
        active_discounts_count = int(len(discounted))
        if not discounted.empty:
            discount_protected_value = float(
                (discounted["current_stock"] * discounted["unit_price"] * 0.65).sum()
            )

    return {
        "total_revenue": round(total_revenue),
        "total_sold_units": round(total_sold, 1),
        "total_waste_units": round(total_waste, 1),
        "total_waste_cost": round(total_waste_cost),
        "waste_rate_pct": round(waste_rate_pct, 2),
        "prevented_losses_cost": round(benchmark_saved_cost + discount_protected_value),
        "active_discounts_count": active_discounts_count,
        "total_products": int(len(products_df)),
    }


def get_platform_metrics() -> dict[str, Any]:
    """Global Almaty-wide analytics for the admin console."""
    bookings = get_bookings_df()
    users = list_users_df()
    sales = get_sales_history_df()
    done = bookings[bookings["status"] == BOOKING_COMPLETED] if not bookings.empty else bookings

    rescued_kg = float(done["weight_kg"].sum()) if not done.empty else 0.0
    # Discounted sell-through in partners' own sales also counts as rescued food
    # only through the platform bookings; partner revenue = POS sales + platform pickups.
    partner_revenue = (float(sales["revenue"].sum()) if not sales.empty else 0.0) + (
        float(done["total_price"].sum()) if not done.empty else 0.0
    )

    top_shops = pd.DataFrame()
    top_buyers = pd.DataFrame()
    if not done.empty:
        top_shops = (
            done.groupby("shop_name", as_index=False)
            .agg(orders=("id", "count"), revenue=("total_price", "sum"), rescued_kg=("weight_kg", "sum"))
            .sort_values("orders", ascending=False)
        )
        top_buyers = (
            done.groupby("buyer_name", as_index=False)
            .agg(orders=("id", "count"), spent=("total_price", "sum"), rescued_kg=("weight_kg", "sum"))
            .sort_values("orders", ascending=False)
        )

    role_counts = users["role"].value_counts().to_dict() if not users.empty else {}
    pending_shops = (
        int(((users["role"] == ROLE_SHOP) & (~users["is_verified"])).sum()) if not users.empty else 0
    )
    return {
        **compute_esg(rescued_kg, float(done["saved_kzt"].sum()) if not done.empty else 0.0),
        "partner_revenue": round(partner_revenue),
        "platform_gmv": round(float(done["total_price"].sum())) if not done.empty else 0,
        "bookings_total": int(len(bookings)),
        "bookings_active": int((bookings["status"] == BOOKING_ACTIVE).sum()) if not bookings.empty else 0,
        "bookings_completed": int(len(done)),
        "shops": int(role_counts.get(ROLE_SHOP, 0)),
        "buyers": int(role_counts.get(ROLE_BUYER, 0)),
        "pending_shops": pending_shops,
        "top_shops": top_shops,
        "top_buyers": top_buyers,
    }
