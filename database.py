"""Database models and data-access helpers for FoodSave AI."""

from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import date, timedelta
from typing import Any, Generator

import pandas as pd
from dotenv import load_dotenv
from sqlalchemy import (
    Column,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    create_engine,
    func,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

load_dotenv()


def get_database_url() -> str:
    """Return normalized database URL from environment, defaulting to SQLite."""
    url = os.getenv("DATABASE_URL", "sqlite:///foodsave.db").strip()
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


DATABASE_URL = get_database_url()
_IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if _IS_SQLITE else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Product(Base):
    """Product catalog with stock, pricing, discount, and remaining shelf life."""

    __tablename__ = "products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), unique=True, nullable=False, index=True)
    category = Column(String(80), nullable=False, index=True)
    unit_price = Column(Float, nullable=False)
    original_price = Column(Float, nullable=True)
    discount_percent = Column(Integer, default=0, nullable=False)
    current_stock = Column(Float, default=0.0, nullable=False)
    expiry_days_left = Column(Integer, default=7, nullable=False)

    sales_records = relationship(
        "SalesHistory",
        back_populates="product",
        cascade="all, delete-orphan",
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


def init_db() -> None:
    """Create database tables if they do not exist."""
    Base.metadata.create_all(bind=engine)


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
    """Return True if the products table has no rows."""
    init_db()
    with session_scope() as session:
        count = session.query(func.count(Product.id)).scalar() or 0
        return count == 0


def find_matching_products(session: Session, product_name: str) -> list[Product]:
    """Find products by case-insensitive exact or partial match (Unicode-safe)."""
    query = product_name.strip().casefold()
    if not query:
        return []

    all_products = session.query(Product).order_by(Product.id).all()
    exact = [p for p in all_products if p.name.casefold() == query]
    if exact:
        return exact

    partial = [p for p in all_products if query in p.name.casefold()]
    return partial


def get_all_products_df() -> pd.DataFrame:
    """Fetch all products as a DataFrame."""
    init_db()
    with session_scope() as session:
        rows = session.query(Product).order_by(Product.category, Product.name).all()
        data = [
            {
                "id": p.id,
                "name": p.name,
                "category": p.category,
                "unit_price": round(float(p.unit_price), 2),
                "original_price": round(float(p.original_price or p.unit_price), 2),
                "discount_percent": int(p.discount_percent or 0),
                "current_stock": round(float(p.current_stock), 2),
                "expiry_days_left": int(p.expiry_days_left),
            }
            for p in rows
        ]
    return pd.DataFrame(data)


def get_sales_history_df(days: int | None = None) -> pd.DataFrame:
    """Fetch sales history joined with product metadata as a DataFrame."""
    init_db()
    with session_scope() as session:
        query = (
            session.query(
                SalesHistory.id,
                SalesHistory.product_id,
                Product.name.label("product_name"),
                Product.category,
                Product.unit_price,
                SalesHistory.date,
                SalesHistory.quantity_sold,
                SalesHistory.waste_quantity,
            )
            .join(Product, SalesHistory.product_id == Product.id)
            .order_by(SalesHistory.date.asc(), Product.id.asc())
        )
        if days is not None and days > 0:
            cutoff = date.today() - timedelta(days=days)
            query = query.filter(SalesHistory.date >= cutoff)

        rows = query.all()
        data = [
            {
                "id": r.id,
                "product_id": r.product_id,
                "product_name": r.product_name,
                "category": r.category,
                "unit_price": float(r.unit_price),
                "date": r.date,
                "quantity_sold": float(r.quantity_sold),
                "waste_quantity": float(r.waste_quantity),
            }
            for r in rows
        ]
    df = pd.DataFrame(data)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df["revenue"] = (df["quantity_sold"] * df["unit_price"]).round(2)
        df["waste_cost"] = (df["waste_quantity"] * df["unit_price"]).round(2)
    return df


def update_product_inventory(
    product_id: int,
    current_stock: float,
    expiry_days_left: int,
    discount_percent: int | None = None,
) -> dict[str, Any]:
    """Update stock, remaining shelf life, and optional discount for a product."""
    with session_scope() as session:
        product = session.query(Product).filter(Product.id == product_id).first()
        if not product:
            raise ValueError(f"Товар с ID {product_id} не найден.")

        product.current_stock = max(0.0, float(current_stock))
        product.expiry_days_left = max(0, int(expiry_days_left))

        if discount_percent is not None:
            pct = max(0, min(90, int(discount_percent)))
            base_price = float(product.original_price or product.unit_price)
            product.original_price = base_price
            product.discount_percent = pct
            product.unit_price = round(base_price * (1.0 - pct / 100.0), 2)

        return {
            "id": product.id,
            "name": product.name,
            "current_stock": product.current_stock,
            "expiry_days_left": product.expiry_days_left,
            "discount_percent": product.discount_percent,
            "unit_price": product.unit_price,
        }


def apply_product_discount(product_name: str, discount_percent: int) -> dict[str, Any]:
    """Apply a percentage discount (0-90) to a product by name."""
    pct = int(discount_percent)
    if pct < 0 or pct > 90:
        return {
            "status": "error",
            "message": "Размер скидки должен быть от 0 до 90%.",
        }

    with session_scope() as session:
        matches = find_matching_products(session, product_name)
        if not matches:
            return {
                "status": "error",
                "message": f"Товар '{product_name}' не найден в базе данных.",
            }
        if len(matches) > 1:
            exact = [p for p in matches if p.name.casefold() == product_name.strip().casefold()]
            if exact:
                matches = exact
            else:
                return {
                    "status": "ambiguous",
                    "message": "Найдено несколько товаров. Уточните название.",
                    "candidates": [p.name for p in matches],
                }

        product = matches[0]
        base_price = float(product.original_price or product.unit_price)
        product.original_price = base_price
        product.discount_percent = pct
        product.unit_price = round(base_price * (1.0 - pct / 100.0), 2)

        return {
            "status": "success",
            "product_name": product.name,
            "original_price": round(base_price, 2),
            "discount_percent": pct,
            "new_unit_price": product.unit_price,
            "current_stock": product.current_stock,
            "expiry_days_left": product.expiry_days_left,
        }


def record_sale_or_supply(
    product_name: str,
    entry_date: date,
    quantity_sold: float = 0.0,
    waste_quantity: float = 0.0,
    supply_quantity: float = 0.0,
    expiry_days_left: int | None = None,
) -> dict[str, Any]:
    """Record a daily sale/waste entry and/or stock replenishment for a product."""
    qty_sold = max(0.0, float(quantity_sold))
    qty_waste = max(0.0, float(waste_quantity))
    qty_supply = max(0.0, float(supply_quantity))

    with session_scope() as session:
        matches = find_matching_products(session, product_name)
        if not matches:
            raise ValueError(f"Товар '{product_name}' не найден.")
        product = matches[0]

        product.current_stock = max(
            0.0,
            round(float(product.current_stock) + qty_supply - qty_sold - qty_waste, 2),
        )
        if expiry_days_left is not None:
            product.expiry_days_left = max(0, int(expiry_days_left))

        if qty_sold > 0 or qty_waste > 0:
            existing = (
                session.query(SalesHistory)
                .filter(
                    SalesHistory.product_id == product.id,
                    SalesHistory.date == entry_date,
                )
                .first()
            )
            if existing:
                existing.quantity_sold += qty_sold
                existing.waste_quantity += qty_waste
            else:
                session.add(
                    SalesHistory(
                        product_id=product.id,
                        date=entry_date,
                        quantity_sold=qty_sold,
                        waste_quantity=qty_waste,
                    )
                )

        return {
            "product_name": product.name,
            "new_stock": product.current_stock,
            "expiry_days_left": product.expiry_days_left,
        }


def add_new_product(
    name: str,
    category: str,
    unit_price: float,
    current_stock: float,
    expiry_days_left: int,
) -> dict[str, Any]:
    """Create a new product in the catalog."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("Название товара не может быть пустым.")

    with session_scope() as session:
        existing = find_matching_products(session, clean_name)
        if any(p.name.casefold() == clean_name.casefold() for p in existing):
            raise ValueError(f"Товар '{clean_name}' уже существует.")

        price = max(0.01, float(unit_price))
        product = Product(
            name=clean_name,
            category=category.strip() or "Прочее",
            unit_price=round(price, 2),
            original_price=round(price, 2),
            discount_percent=0,
            current_stock=max(0.0, float(current_stock)),
            expiry_days_left=max(0, int(expiry_days_left)),
        )
        session.add(product)
        session.flush()
        return {"id": product.id, "name": product.name}


def import_csv_data(df: pd.DataFrame) -> dict[str, int]:
    """Import sales history (and optional new products) from a CSV DataFrame."""
    required = {"product_name", "date", "quantity_sold"}
    normalized_cols = {c.strip().lower(): c for c in df.columns}
    if "name" in normalized_cols and "product_name" not in normalized_cols:
        df = df.rename(columns={normalized_cols["name"]: "product_name"})
        normalized_cols = {c.strip().lower(): c for c in df.columns}

    df = df.rename(columns={orig: low for low, orig in normalized_cols.items()})
    missing = required - set(df.columns)
    if missing:
        raise ValueError(
            f"В CSV отсутствуют обязательные колонки: {', '.join(sorted(missing))}"
        )

    inserted = 0
    updated = 0
    created_products = 0

    with session_scope() as session:
        existing_map = {
            p.name.casefold(): p for p in session.query(Product).all()
        }

        for _, row in df.iterrows():
            p_name = str(row["product_name"]).strip()
            if not p_name:
                continue

            product = existing_map.get(p_name.casefold())
            if product is None:
                price = float(row.get("unit_price", 150.0) or 150.0)
                product = Product(
                    name=p_name,
                    category=str(row.get("category", "Прочее") or "Прочее").strip(),
                    unit_price=round(price, 2),
                    original_price=round(price, 2),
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
                .filter(
                    SalesHistory.product_id == product.id,
                    SalesHistory.date == parsed_date,
                )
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

    return {
        "inserted_rows": inserted,
        "updated_rows": updated,
        "created_products": created_products,
    }


def get_waste_summary_metrics() -> dict[str, Any]:
    """Compute aggregate revenue, waste, and prevented-loss metrics from the database."""
    products_df = get_all_products_df()
    sales_df = get_sales_history_df()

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

    avg_price = (total_revenue / total_sold) if total_sold > 0 else 150.0
    # Baseline retail perishable waste is ~15% of sold volume; lower waste reflects optimization.
    benchmark_saved_units = max(0.0, 0.15 * total_sold - total_waste)
    benchmark_saved_cost = benchmark_saved_units * avg_price

    # Also count value of stock currently protected by active markdown discounts on short-shelf-life items.
    active_discounts_count = 0
    discount_protected_value = 0.0
    if not products_df.empty:
        discounted = products_df[products_df["discount_percent"] > 0]
        active_discounts_count = int(len(discounted))
        if not discounted.empty:
            discount_protected_value = float(
                (discounted["current_stock"] * discounted["unit_price"] * 0.65).sum()
            )

    prevented_losses_cost = benchmark_saved_cost + discount_protected_value

    return {
        "total_revenue": round(total_revenue, 2),
        "total_sold_units": round(total_sold, 1),
        "total_waste_units": round(total_waste, 1),
        "total_waste_cost": round(total_waste_cost, 2),
        "waste_rate_pct": round(waste_rate_pct, 2),
        "prevented_losses_cost": round(prevented_losses_cost, 2),
        "active_discounts_count": active_discounts_count,
        "total_products": int(len(products_df)),
    }
