"""Realistic 90-day synthetic dataset generator for FoodSave AI."""

from __future__ import annotations

from datetime import date, timedelta

import numpy as np

from database import Product, SalesHistory, init_db, is_database_empty, session_scope

PRODUCT_CATALOG = [
    # Молочка (5)
    {
        "name": "Молоко 3.2% 1л",
        "category": "Молочка",
        "unit_price": 115.0,
        "current_stock": 42,
        "expiry_days_left": 2,
        "base_demand": 18.0,
        "weekend_mult": 1.25,
        "trend": 0.04,
        "waste_prob": 0.30,
    },
    {
        "name": "Кефир 2.5% 1л",
        "category": "Молочка",
        "unit_price": 105.0,
        "current_stock": 28,
        "expiry_days_left": 2,
        "base_demand": 11.0,
        "weekend_mult": 1.15,
        "trend": 0.02,
        "waste_prob": 0.28,
    },
    {
        "name": "Творог 5% 200г",
        "category": "Молочка",
        "unit_price": 135.0,
        "current_stock": 18,
        "expiry_days_left": 5,
        "base_demand": 12.0,
        "weekend_mult": 1.20,
        "trend": 0.03,
        "waste_prob": 0.18,
    },
    {
        "name": "Йогурт греческий 150г",
        "category": "Молочка",
        "unit_price": 95.0,
        "current_stock": 35,
        "expiry_days_left": 3,
        "base_demand": 10.0,
        "weekend_mult": 1.30,
        "trend": 0.05,
        "waste_prob": 0.25,
    },
    {
        "name": "Сыр Российский 200г",
        "category": "Молочка",
        "unit_price": 240.0,
        "current_stock": 14,
        "expiry_days_left": 12,
        "base_demand": 8.0,
        "weekend_mult": 1.35,
        "trend": 0.01,
        "waste_prob": 0.08,
    },
    # Выпечка (4)
    {
        "name": "Багет французский",
        "category": "Выпечка",
        "unit_price": 85.0,
        "current_stock": 26,
        "expiry_days_left": 1,
        "base_demand": 16.0,
        "weekend_mult": 1.45,
        "trend": 0.03,
        "waste_prob": 0.45,
    },
    {
        "name": "Круассан сливочный",
        "category": "Выпечка",
        "unit_price": 110.0,
        "current_stock": 30,
        "expiry_days_left": 1,
        "base_demand": 14.0,
        "weekend_mult": 1.55,
        "trend": 0.06,
        "waste_prob": 0.42,
    },
    {
        "name": "Хлеб Бородинский",
        "category": "Выпечка",
        "unit_price": 75.0,
        "current_stock": 15,
        "expiry_days_left": 3,
        "base_demand": 13.0,
        "weekend_mult": 1.20,
        "trend": 0.01,
        "waste_prob": 0.22,
    },
    {
        "name": "Булочка с корицей",
        "category": "Выпечка",
        "unit_price": 95.0,
        "current_stock": 22,
        "expiry_days_left": 2,
        "base_demand": 9.0,
        "weekend_mult": 1.50,
        "trend": 0.02,
        "waste_prob": 0.38,
    },
    # Овощи (5)
    {
        "name": "Томаты черри 250г",
        "category": "Овощи",
        "unit_price": 180.0,
        "current_stock": 20,
        "expiry_days_left": 4,
        "base_demand": 11.0,
        "weekend_mult": 1.35,
        "trend": 0.04,
        "waste_prob": 0.24,
    },
    {
        "name": "Огурцы свежие 1кг",
        "category": "Овощи",
        "unit_price": 160.0,
        "current_stock": 16,
        "expiry_days_left": 5,
        "base_demand": 14.0,
        "weekend_mult": 1.30,
        "trend": 0.02,
        "waste_prob": 0.20,
    },
    {
        "name": "Салат Айсберг",
        "category": "Овощи",
        "unit_price": 145.0,
        "current_stock": 25,
        "expiry_days_left": 2,
        "base_demand": 7.5,
        "weekend_mult": 1.40,
        "trend": 0.03,
        "waste_prob": 0.40,
    },
    {
        "name": "Авокадо Хасс (шт)",
        "category": "Овощи",
        "unit_price": 150.0,
        "current_stock": 12,
        "expiry_days_left": 4,
        "base_demand": 9.0,
        "weekend_mult": 1.45,
        "trend": 0.05,
        "waste_prob": 0.25,
    },
    {
        "name": "Перец болгарский 1кг",
        "category": "Овощи",
        "unit_price": 230.0,
        "current_stock": 10,
        "expiry_days_left": 6,
        "base_demand": 7.0,
        "weekend_mult": 1.25,
        "trend": 0.01,
        "waste_prob": 0.15,
    },
    # Мясо (4)
    {
        "name": "Филе куриное 1кг",
        "category": "Мясо",
        "unit_price": 390.0,
        "current_stock": 24,
        "expiry_days_left": 3,
        "base_demand": 13.0,
        "weekend_mult": 1.40,
        "trend": 0.03,
        "waste_prob": 0.22,
    },
    {
        "name": "Фарш говяжий 500г",
        "category": "Мясо",
        "unit_price": 340.0,
        "current_stock": 22,
        "expiry_days_left": 2,
        "base_demand": 8.0,
        "weekend_mult": 1.45,
        "trend": 0.02,
        "waste_prob": 0.32,
    },
    {
        "name": "Стейк из говядины 300г",
        "category": "Мясо",
        "unit_price": 620.0,
        "current_stock": 14,
        "expiry_days_left": 2,
        "base_demand": 4.5,
        "weekend_mult": 1.65,
        "trend": 0.04,
        "waste_prob": 0.28,
    },
    {
        "name": "Котлеты домашние 400г",
        "category": "Мясо",
        "unit_price": 280.0,
        "current_stock": 11,
        "expiry_days_left": 4,
        "base_demand": 9.0,
        "weekend_mult": 1.30,
        "trend": 0.02,
        "waste_prob": 0.20,
    },
]


def seed_database(days: int = 90, force: bool = False, seed: int = 42) -> int:
    """Populate database with 18 products and 90 days of sales/waste history."""
    init_db()
    if not force and not is_database_empty():
        return 0

    rng = np.random.default_rng(seed)
    today = date.today()
    start_date = today - timedelta(days=days - 1)

    with session_scope() as session:
        if force:
            session.query(SalesHistory).delete()
            session.query(Product).delete()
            session.flush()

        for item in PRODUCT_CATALOG:
            product = Product(
                name=item["name"],
                category=item["category"],
                unit_price=item["unit_price"],
                original_price=item["unit_price"],
                discount_percent=0,
                current_stock=float(item["current_stock"]),
                expiry_days_left=int(item["expiry_days_left"]),
            )
            session.add(product)
            session.flush()

            base = item["base_demand"]
            weekend_mult = item["weekend_mult"]
            trend = item["trend"]
            waste_prob = item["waste_prob"]

            history_rows = []
            for day_idx in range(days):
                current_day = start_date + timedelta(days=day_idx)
                is_weekend = current_day.weekday() >= 5
                friday_boost = 1.15 if current_day.weekday() == 4 else 1.0

                expected = base + trend * (day_idx / 7.0) * 2.0
                if is_weekend:
                    expected *= weekend_mult
                else:
                    expected *= friday_boost

                # Add slight cyclical monthly pulse + Poisson/Normal noise
                noise = rng.normal(0.0, max(1.0, base * 0.16))
                sold = max(1, int(round(expected + noise)))

                # Waste occurs sporadically, more often on slower weekdays
                waste = 0
                effective_prob = waste_prob * (0.65 if is_weekend else 1.15)
                if rng.random() < effective_prob:
                    waste = int(max(1, round(rng.uniform(0.05, 0.24) * sold)))

                history_rows.append(
                    SalesHistory(
                        product_id=product.id,
                        date=current_day,
                        quantity_sold=float(sold),
                        waste_quantity=float(waste),
                    )
                )

            session.add_all(history_rows)

    return len(PRODUCT_CATALOG)


def seed_if_empty() -> bool:
    """Seed the database automatically on first launch if empty."""
    if is_database_empty():
        seed_database(days=90, force=False)
        return True
    return False


if __name__ == "__main__":
    count = seed_database(days=90, force=True)
    print(f"База данных успешно заполнена: {count} товаров и история продаж за 90 дней.")
