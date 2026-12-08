# 🥬 FoodSave AI

Веб-платформа для прогнозирования спроса, контроля сроков годности и сокращения пищевых отходов в розничной торговле со встроенным ИИ-агентом на базе Google Gemini (`gemini-2.5-flash`).

## Основные возможности
- **Дашборд аналитики**: ключевые KPI (выручка, объем и % списаний, предотвращенные потери, потенциальный риск), интерактивные графики Plotly по дням, категориям и товарам риска.
- **ML-прогнозирование спроса**: прогноз продаж на 7 дней вперед (`RandomForestRegressor` + календарные признаки, тренды и скользящие средние) и автоматический расчет **Риска списания** (`current_stock > прогноза за expiry_days_left`).
- **ИИ-Агент FoodSave Assistant**: чат-интерфейс на базе официального SDK `google-genai` (`gemini-2.5-flash`) с Function Calling:
  - `get_expiring_products(max_days)` — поиск товаров с истекающим сроком годности;
  - `get_demand_forecast(product_name)` — прогноз спроса и рекомендация по закупке;
  - `apply_discount(product_name, discount_percent)` — применение скидки напрямую в БД;
  - `get_waste_analytics()` — сводная статистика потерь и экономии.
- **Ввод данных и CSV-импорт**: ручное добавление продаж, поставок, новых SKU и массовый импорт из CSV.
- **Гибкая БД**: SQLAlchemy с локальной SQLite (`foodsave.db`) по умолчанию и простым переключением на PostgreSQL через `DATABASE_URL`.

## Структура проекта
```text
foodsave-ai/
├── app.py              # Главное Streamlit-приложение (4 вкладки + боковое меню)
├── database.py         # Модели SQLAlchemy (products, sales_history) и функции работы с БД
├── seed_data.py        # Генератор реалистичных данных (18 товаров, 90 дней истории)
├── ml_model.py         # ML-прогнозирование спроса и оценка риска списания
├── ai_agent.py         # ИИ-агент на google-genai (gemini-2.5-flash) с 4 инструментами
├── requirements.txt    # Зависимости Python
├── .env.example        # Шаблон переменных окружения
└── README.md           # Документация
```

## Локальный запуск

1. **Создайте виртуальное окружение и установите зависимости**:
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .\.venv\Scripts\Activate.ps1
   # Linux / macOS:
   # source .venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Настройте переменные окружения**:
   Скопируйте `.env.example` в `.env` и укажите ваш ключ Gemini API (получить можно в [Google AI Studio](https://aistudio.google.com/)):
   ```bash
   cp .env.example .env
   ```
   Содержимое `.env`:
   ```env
   GEMINI_API_KEY=ваш_ключ_gemini
   DATABASE_URL=sqlite:///foodsave.db
   ```
   *(Опционально для PostgreSQL: `DATABASE_URL=postgresql://user:password@host:5432/foodsave`)*

3. **(Опционально) Заполните базу данных вручную**:
   При первом запуске `app.py` база заполняется автоматически, но вы также можете запустить скрипт генерации напрямую:
   ```bash
   python seed_data.py
   ```

4. **Запустите приложение**:
   ```bash
   streamlit run app.py
   ```
   После запуска откройте в браузере `http://localhost:8501`.

## Деплой на Streamlit Community Cloud

1. Загрузите репозиторий на GitHub (убедитесь, что файл `.env` и `foodsave.db` не попали в репозиторий, либо добавьте их в `.gitignore`).
2. Перейдите на [share.streamlit.io](https://share.streamlit.io/) и нажмите **New app**.
3. Выберите ваш репозиторий, ветку и главный файл `app.py`.
4. В разделе **Advanced settings → Secrets** добавьте переменные окружения в формате TOML:
   ```toml
   GEMINI_API_KEY = "ваш_ключ_gemini"
   # Опционально для внешней PostgreSQL (например, Neon или Supabase):
   DATABASE_URL = "postgresql://user:password@host:5432/foodsave"
   ```
5. Нажмите **Deploy** — Streamlit автоматически установит зависимости из `requirements.txt` и запустит приложение.
