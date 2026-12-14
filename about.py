"""«О нас» — landing page of FoodSave AI rendered inside the app (st.components.v1.html).

Pure HTML + CSS + a small vanilla script; no frameworks. Light/dark follow the app theme
(the page reads ``html[data-fs-theme]`` of the parent document), all motion respects
``prefers-reduced-motion``. Texts in kk / ru / en.

FILL IN BEFORE RELEASE (see also README «Страница „О нас“»):
- CONTACTS: Telegram, Instagram, e-mail, phone.
- TEAM: names, roles, photos.
- LOCAL_FACTS: Kazakhstan / Almaty food-waste figures with a source (no verified figure was found).
- PHOTOS / testimonials: the food photos are stock placeholders, testimonials are demo texts.
"""

from __future__ import annotations

import html
import json
from typing import Any

# ----------------------------------------------------------------------------------------------
# Placeholders to fill in (an empty value is shown as a visible «[заполнить]» chip)
# ----------------------------------------------------------------------------------------------
CONTACTS: dict[str, str] = {
    "telegram": "",   # e.g. https://t.me/<channel>
    "instagram": "",  # e.g. https://instagram.com/<account>
    "email": "",      # e.g. hello@<domain>
    "phone": "",      # e.g. +7 7xx xxx xx xx
}
TEAM: list[dict[str, str]] = [  # name / photo URL are filled in later; role keys are translated below
    {"name": "Амиров Руслан", "photo": "", "role": "founder"},
    {"name": "Билалова Аделя", "photo": "", "role": "product"},
    {"name": "Серик Абылай", "photo": "", "role": "tech"},
    {"name": "Жансеитова Амира", "photo": "", "role": "partners"},
]
# Verified global facts: UNEP Food Waste Index Report 2024 (data year 2022).
GLOBAL_FACTS = [
    {"value": 1.05, "decimals": 2, "prefix": "", "key": "f1"},
    {"value": 19, "decimals": 0, "prefix": "", "key": "f2"},
    {"value": 10, "decimals": 0, "prefix": "8–", "key": "f3"},
]
FACT_SOURCE_URL = "https://www.unep.org/resources/publication/food-waste-index-report-2024"
# Kazakhstan / Almaty: no verified figure yet — keep the placeholder until a source is added.
LOCAL_FACTS = [
{
        "value": "157.7 тыс.",
        "source": "EnergyProm (по данным статистики за 2025 г. — собранные пищевые отходы)",
        "key": "kz",
    },
    {
        "value": "47.5%",
        "source": "Inform.kz / данные по морфологии отходов Алматы (2024–2025 гг.)",
        "key": "almaty",
    },
]

# ----------------------------------------------------------------------------------------------
# Texts
# ----------------------------------------------------------------------------------------------
TEXT: dict[str, dict[str, Any]] = {
    "ru": {
        "nav": "О нас",
        "eyebrow": "FoodSave AI · Алматы — город яблок",
        "h1": "Спасаем еду Алматы",
        "sub": "Пекарни, кофейни и магазины отдают остатки дня со скидкой до 70%. Вы забираете вечером по коду — и еда не попадает в мусор.",
        "find": "Найти бокс", "partner": "Стать партнёром",
        "chip_kg": "{0} кг уже спасено", "chip_partners": "{0} заведений", "chip_off": "Скидки 30–70%",
        "p_kicker": "Проблема", "p_h2": "Еда не должна заканчиваться в мусорке",
        "p_lead": "Выброшенная еда — это потерянные деньги, вода, труд и лишние выбросы. Масштаб в мире:",
        "f1_unit": "млрд т", "f1": "еды выброшено в мире за 2022 год — дома, в кафе и магазинах",
        "f2_unit": "%", "f2": "еды, доступной покупателям, уходит в отходы — почти каждая пятая тарелка",
        "f3_unit": "%", "f3": "мировых выбросов парниковых газов связаны с потерями и отходами еды",
        "src": "Источник: UNEP, Food Waste Index Report 2024",
        "local_h3": "А в Казахстане и Алматы?",
        "kz": "т еды в год выбрасывается в Казахстане", "almaty": "доля пищевых отходов в мусоре Алматы",
        "placeholder": "Проверенных данных пока нет — вставьте цифру и источник",
        "fill": "заполнить",
        "h_kicker": "Как это работает", "h_h2": "Четыре шага от витрины до ужина",
        "steps": [
            ("Заведение выставляет остатки", "Пекарня или магазин добавляет непроданное за день: фото витрины за секунды превращается в карточки."),
            ("Скидка или сюрприз-бокс", "Цена падает на 30–70%, остатки собираются в бокс. ИИ подсказывает, когда и насколько снижать."),
            ("Вы бронируете", "Выбираете на витрине или карте рядом с домом и получаете талон с кодом."),
            ("Забираете по коду", "Вечером называете код на кассе — и ужин спасён."),
        ],
        "m_kicker": "Движение", "m_h2": "Вместе мы уже спасли",
        "m_labels": ["кг еды", "₸ сэкономили покупатели", "кг CO₂ не попало в воздух", "заведений-партнёров",
                     "участников", "сюрприз-боксов"],
        "m_note": "Цифры живые: они берутся из базы FoodSave при каждом открытии страницы.",
        "w_kicker": "Для кого", "w_h2": "Выигрывают все",
        "who": [
            ("Покупателям", "Вкусная еда до −70%, сюрприз-боксы, эко-баллы и соревнование районов.",
             ["Витрина и карта рядом с домом", "Халал и фильтр аллергенов", "ИИ-Шеф подскажет рецепт"]),
            ("Заведениям", "Меньше списаний и дополнительная выручка вечером — без лишней работы.",
             ["ИИ-прогноз спроса", "Умные скидки по сроку", "ESG-сертификат и наклейка"]),
            ("Городу", "Меньше отходов на полигонах, меньше выбросов и помощь тем, кому нужна еда.",
             ["Передача остатков фондам", "Районные эко-лиги", "Прозрачная ESG-отчётность"]),
        ],
        "pt_h2": "Станьте партнёром", "pt_lead": "Подключение за 5 минут, без вложений и сложных договоров.",
        "pt_items": ["Продавайте то, что раньше списывали", "Новые гости приходят по вечерам",
                     "ИИ сам подскажет скидку и объём заказа", "Наклейка «Eco Partner» и ESG-сертификат"],
        "pt_btn": "Подключить заведение",
        "t_kicker": "Технологии", "t_h2": "ИИ, который считает каждую булочку",
        "tech": [
            ("forecast", "ИИ-прогноз спроса", "Учитывает погоду, выходные, праздники и Рамадан, чтобы заказывать столько, сколько продастся."),
            ("discount", "Умные скидки", "Цена снижается сама, когда срок годности подходит к концу."),
            ("chef", "ИИ-Шеф", "Придумывает рецепты из того, что вы забронировали."),
            ("camera", "Фото → карточка", "Сфотографируйте витрину — ИИ распознает товары и создаст карточки."),
            ("shield", "Антифрод", "Следит за честностью скидок, броней и отзывов."),
            ("leaf", "ESG-отчёт", "Килограммы, CO₂ и сертификат для отчётности в один клик."),
        ],
        "r_kicker": "Отзывы", "r_h2": "Что говорят о FoodSave", "demo": "Демо-отзыв",
        "reviews": [
            ("Забираю круассаны по пути с работы — по цене кофе. И приятно, что они не пропали.", "Покупательница, Медеуский район"),
            ("Раньше вечером выбрасывали по пакету выпечки. Теперь всё уходит за час до закрытия.", "Пекарня-партнёр, Алмалинский район"),
            ("Непроданное приезжает к нам с актом передачи — удобно и честно.", "Фонд-партнёр"),
        ],
        "team_kicker": "Команда", "team_h2": "Люди за FoodSave", "team_note": "Имена, роли и фото заполняются в about.py",
        "roles": {"founder": "Основатель и CEO", "product": "Продукт и дизайн", "tech": "Разработка и ИИ", "partners": "Партнёрства"},
        "name_ph": "Имя Фамилия",
        "photos_note": "Фото-заглушки — замените на свои",
        "c_h2": "Спасайте еду вместе с нами", "c_lead": "Откройте витрину сегодня вечером или подключите своё заведение.",
        "contacts": {"telegram": "Telegram", "instagram": "Instagram", "email": "E-mail", "phone": "Телефон"},
        "footer": "© 2026 FoodSave AI · Алматы — город яблок",
    },
    "kk": {
        "nav": "Біз туралы",
        "eyebrow": "FoodSave AI · Алматы — алма қаласы",
        "h1": "Алматының тағамын құтқарамыз",
        "sub": "Наубайханалар, кофеханалар мен дүкендер күн қалдықтарын 70%-ға дейін жеңілдікпен береді. Сіз кешке кодпен аласыз — тағам қоқысқа түспейді.",
        "find": "Бокс табу", "partner": "Серіктес болу",
        "chip_kg": "{0} кг құтқарылды", "chip_partners": "{0} мекеме", "chip_off": "30–70% жеңілдік",
        "p_kicker": "Мәселе", "p_h2": "Тағам қоқысқа түспеуі керек",
        "p_lead": "Лақтырылған тағам — жоғалған ақша, су, еңбек және артық шығарындылар. Әлемдегі ауқымы:",
        "f1_unit": "млрд т", "f1": "тағам 2022 жылы әлемде лақтырылды — үйде, кафеде және дүкенде",
        "f2_unit": "%", "f2": "сатып алушыларға қолжетімді тағам қалдыққа кетеді — әр бесінші тарелка дерлік",
        "f3_unit": "%", "f3": "әлемдік парниктік газ шығарындылары тағам шығыны мен қалдықтарына байланысты",
        "src": "Дереккөз: UNEP, Food Waste Index Report 2024",
        "local_h3": "Қазақстан мен Алматыда ше?",
        "kz": "т тағам Қазақстанда жыл сайын лақтырылады", "almaty": "Алматы қоқысындағы тағам қалдықтарының үлесі",
        "placeholder": "Расталған деректер әзірге жоқ — сан мен дереккөзді енгізіңіз",
        "fill": "толтыру",
        "h_kicker": "Бұл қалай жұмыс істейді", "h_h2": "Витринадан кешкі асқа дейін төрт қадам",
        "steps": [
            ("Мекеме қалдықтарды қояды", "Наубайхана немесе дүкен күні сатылмағанды қосады: витрина суреті бірнеше секундта карточкаға айналады."),
            ("Жеңілдік немесе сюрприз-бокс", "Баға 30–70%-ға төмендейді, қалдықтар бокске жиналады. ЖИ қашан және қаншалықты төмендету керегін айтады."),
            ("Сіз брондайсыз", "Үйіңізге жақын витринадан немесе картадан таңдап, кодты талон аласыз."),
            ("Кодпен аласыз", "Кешке кассада кодты айтасыз — кешкі ас құтқарылды."),
        ],
        "m_kicker": "Қозғалыс", "m_h2": "Бірге құтқардық",
        "m_labels": ["кг тағам", "₸ сатып алушылар үнемдеді", "кг CO₂ ауаға шықпады", "серіктес мекеме",
                     "қатысушы", "сюрприз-бокс"],
        "m_note": "Сандар тірі: бет ашылған сайын FoodSave базасынан алынады.",
        "w_kicker": "Кімге", "w_h2": "Барлығы ұтады",
        "who": [
            ("Сатып алушыларға", "−70%-ға дейін дәмді тағам, сюрприз-бокстар, эко-ұпайлар және аудандар жарысы.",
             ["Үйге жақын витрина мен карта", "Халал және аллерген сүзгісі", "ЖИ-Шеф рецепт ұсынады"]),
            ("Мекемелерге", "Кешке есептен шығару азаяды, қосымша түсім артады — артық жұмыссыз.",
             ["ЖИ сұраныс болжамы", "Мерзім бойынша ақылды жеңілдіктер", "ESG сертификаты мен жапсырма"]),
            ("Қалаға", "Полигондарда қалдық аз, шығарынды аз және тағамға мұқтаждарға көмек.",
             ["Қалдықтарды қорларға беру", "Аудандық эко-лигалар", "Ашық ESG есептілігі"]),
        ],
        "pt_h2": "Серіктес болыңыз", "pt_lead": "5 минутта қосылу, салымсыз және күрделі шартсыз.",
        "pt_items": ["Бұрын есептен шығарғанды сатыңыз", "Жаңа қонақтар кешке келеді",
                     "ЖИ жеңілдік пен тапсырыс көлемін өзі ұсынады", "«Eco Partner» жапсырмасы мен ESG сертификаты"],
        "pt_btn": "Мекемені қосу",
        "t_kicker": "Технологиялар", "t_h2": "Әр тоқашты есептейтін ЖИ",
        "tech": [
            ("forecast", "ЖИ сұраныс болжамы", "Сатылатын мөлшерде тапсырыс беру үшін ауа райын, демалыс күндерін, мерекелер мен Рамазанды ескереді."),
            ("discount", "Ақылды жеңілдіктер", "Жарамдылық мерзімі аяқталуға жақындағанда баға өзі төмендейді."),
            ("chef", "ЖИ-Шеф", "Брондағаныңыздан рецепттер ойлап табады."),
            ("camera", "Сурет → карточка", "Витринаны суретке түсіріңіз — ЖИ тауарларды танып, карточкалар жасайды."),
            ("shield", "Антифрод", "Жеңілдіктер, брондар мен пікірлердің адалдығын қадағалайды."),
            ("leaf", "ESG есебі", "Килограмдар, CO₂ және есептілікке арналған сертификат бір батырмамен."),
        ],
        "r_kicker": "Пікірлер", "r_h2": "FoodSave туралы не айтады", "demo": "Демо-пікір",
        "reviews": [
            ("Жұмыстан қайтып бара жатып круассан аламын — кофенің бағасымен. Олардың ысырап болмағаны да жағымды.", "Сатып алушы, Медеу ауданы"),
            ("Бұрын кешке бір пакет тоқаш лақтыратынбыз. Енді бәрі жабылуға бір сағат қалғанда сатылып кетеді.", "Серіктес наубайхана, Алмалы ауданы"),
            ("Сатылмағаны бізге беру актісімен келеді — ыңғайлы әрі адал.", "Серіктес қор"),
        ],
        "team_kicker": "Команда", "team_h2": "FoodSave-тің артындағы адамдар", "team_note": "Аты-жөні, рөлі мен суреті about.py ішінде толтырылады",
        "roles": {"founder": "Негізін қалаушы және CEO", "product": "Өнім және дизайн", "tech": "Әзірлеу және ЖИ", "partners": "Серіктестік"},
        "name_ph": "Аты-жөні",
        "photos_note": "Суреттер уақытша — өзіңіздікіне ауыстырыңыз",
        "c_h2": "Тағамды бізбен бірге құтқарыңыз", "c_lead": "Бүгін кешке витринаны ашыңыз немесе мекемеңізді қосыңыз.",
        "contacts": {"telegram": "Telegram", "instagram": "Instagram", "email": "E-mail", "phone": "Телефон"},
        "footer": "© 2026 FoodSave AI · Алматы — алма қаласы",
    },
    "en": {
        "nav": "About us",
        "eyebrow": "FoodSave AI · Almaty, the city of apples",
        "h1": "Saving Almaty's food",
        "sub": "Bakeries, cafés and shops sell the day's leftovers at up to 70% off. You pick them up in the evening with a code — and good food stays out of the bin.",
        "find": "Find a box", "partner": "Become a partner",
        "chip_kg": "{0} kg rescued so far", "chip_partners": "{0} venues", "chip_off": "30–70% off",
        "p_kicker": "The problem", "p_h2": "Food doesn't belong in the bin",
        "p_lead": "Wasted food means lost money, water, work and extra emissions. The scale worldwide:",
        "f1_unit": "bn t", "f1": "of food wasted worldwide in 2022 — at home, in cafés and in shops",
        "f2_unit": "%", "f2": "of food available to consumers ends up as waste — almost one plate in five",
        "f3_unit": "%", "f3": "of global greenhouse-gas emissions come from food loss and waste",
        "src": "Source: UNEP, Food Waste Index Report 2024",
        "local_h3": "And in Kazakhstan and Almaty?",
        "kz": "t of food wasted in Kazakhstan every year", "almaty": "share of food waste in Almaty's rubbish",
        "placeholder": "No verified figure yet — add the number and its source",
        "fill": "fill in",
        "h_kicker": "How it works", "h_h2": "Four steps from shop window to dinner",
        "steps": [
            ("The venue lists leftovers", "A bakery or shop adds what didn't sell today: a photo of the counter becomes product cards in seconds."),
            ("A discount or a surprise box", "Prices drop 30–70%, leftovers go into a surprise box. AI suggests when and how much to cut."),
            ("You book", "Pick from the storefront or the map near home and get a ticket with a code."),
            ("Pick up with the code", "In the evening, say the code at the counter — dinner rescued."),
        ],
        "m_kicker": "The movement", "m_h2": "Together we've already rescued",
        "m_labels": ["kg of food", "₸ saved by buyers", "kg of CO₂ kept out of the air", "partner venues",
                     "participants", "surprise boxes"],
        "m_note": "Live numbers: taken from the FoodSave database every time the page opens.",
        "w_kicker": "Who it's for", "w_h2": "Everybody wins",
        "who": [
            ("For buyers", "Tasty food up to 70% off, surprise boxes, eco-points and a race between districts.",
             ["Storefront and map near home", "Halal and allergen filters", "AI Chef suggests a recipe"]),
            ("For venues", "Fewer write-offs and extra evening revenue — without extra work.",
             ["AI demand forecast", "Smart discounts by shelf life", "ESG certificate and sticker"]),
            ("For the city", "Less waste at landfills, fewer emissions and help for those who need food.",
             ["Leftovers donated to charities", "District eco-leagues", "Transparent ESG reporting"]),
        ],
        "pt_h2": "Become a partner", "pt_lead": "Join in 5 minutes — no investment, no complicated contracts.",
        "pt_items": ["Sell what you used to throw away", "New guests come in the evening",
                     "AI suggests the discount and order size", "«Eco Partner» sticker and ESG certificate"],
        "pt_btn": "Connect your venue",
        "t_kicker": "Technology", "t_h2": "AI that counts every bun",
        "tech": [
            ("forecast", "AI demand forecast", "Takes weather, weekends, holidays and Ramadan into account, so you order just what will sell."),
            ("discount", "Smart discounts", "The price drops by itself as the best-before date approaches."),
            ("chef", "AI Chef", "Comes up with recipes from what you've booked."),
            ("camera", "Photo → card", "Snap the counter — AI recognises products and creates the cards."),
            ("shield", "Antifraud", "Keeps discounts, bookings and reviews honest."),
            ("leaf", "ESG report", "Kilograms, CO₂ and a certificate for reporting in one click."),
        ],
        "r_kicker": "Reviews", "r_h2": "What people say about FoodSave", "demo": "Demo review",
        "reviews": [
            ("I grab croissants on the way home from work — for the price of a coffee. And it feels good they didn't go to waste.", "Buyer, Medeu district"),
            ("We used to throw out a bag of pastries every evening. Now everything is gone an hour before closing.", "Partner bakery, Almaly district"),
            ("Unsold food arrives with a handover act — convenient and fair.", "Partner charity"),
        ],
        "team_kicker": "Team", "team_h2": "The people behind FoodSave", "team_note": "Names, roles and photos are filled in in about.py",
        "roles": {"founder": "Founder & CEO", "product": "Product & design", "tech": "Engineering & AI", "partners": "Partnerships"},
        "name_ph": "Full name",
        "photos_note": "Placeholder photos — replace with your own",
        "c_h2": "Rescue food with us", "c_lead": "Open the storefront tonight or connect your venue.",
        "contacts": {"telegram": "Telegram", "instagram": "Instagram", "email": "E-mail", "phone": "Phone"},
        "footer": "© 2026 FoodSave AI · Almaty, the city of apples",
    },
}

# ----------------------------------------------------------------------------------------------
# Icons (simple 24px stroke icons drawn for this page)
# ----------------------------------------------------------------------------------------------
_I = {
    "store": '<path d="M3 9l1.5-5h15L21 9M3 9h18v11H3zM9 20v-6h6v6"/>',
    "tag": '<path d="M3 12V4h8l10 10-8 8zM7.5 7.5h.01"/><path d="M9 15l6-6"/>',
    "ticket": '<path d="M4 7h16v4a2 2 0 000 4v4H4v-4a2 2 0 000-4z"/><path d="M10 7v12" stroke-dasharray="2 2"/>',
    "code": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 10h2M7 14h6M15 10h2"/>',
    "forecast": '<path d="M3 20h18M5 16l4-5 4 3 6-8"/><path d="M19 6v4h-4"/>',
    "discount": '<circle cx="12" cy="12" r="9"/><path d="M9 15l6-6M9.5 9.5h.01M14.5 14.5h.01"/>',
    "chef": '<path d="M6 14a4 4 0 01-.5-8A5 5 0 0115 4a4 4 0 013 7.5V14z"/><path d="M6 14v6h12v-6M10 17h4"/>',
    "camera": '<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>',
    "shield": '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
    "leaf": '<path d="M5 19c0-9 6-14 15-14 0 9-5 15-14 15"/><path d="M5 19l7-7"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
    "city": '<path d="M3 21h18M5 21V9l5-3v15M10 21V4l6 3v14M16 21v-9l3 2v7"/>',
    "check": '<path d="M5 12l5 5L20 7"/>',
    "telegram": '<path d="M21 4L3 11l6 2 2 6 3-4 5 4z"/><path d="M9 13l8-6"/>',
    "instagram": '<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17.5 6.5h.01"/>',
    "email": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M3 7l9 6 9-6"/>',
    "phone": '<path d="M5 4h4l2 5-3 2a12 12 0 005 5l2-3 5 2v4a2 2 0 01-2 2A17 17 0 013 6a2 2 0 012-2z"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
}


def icon(name: str, size: int = 24) -> str:
    return (f'<svg class="ico" width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{_I[name]}</svg>')


def _apple(cls: str, color: str = "#D42B3A") -> str:
    """A small apple for the hero (decorative)."""
    return (f'<svg class="apple {cls}" viewBox="0 0 64 64" aria-hidden="true">'
            f'<path d="M32 19c-4-4-14-6-20 2-6 8-4 22 2 30 4 6 10 9 14 8 2-.5 3-1 4-1s2 .5 4 1c4 1 10-2 14-8 6-8 8-22 2-30-6-8-16-6-20-2z" fill="{color}"/>'
            '<ellipse cx="19" cy="30" rx="3" ry="6" fill="#fff" opacity=".3" transform="rotate(25 19 30)"/>'
            '<path d="M32 19c0-5 1-8 4-11" stroke="#6B4423" stroke-width="3" stroke-linecap="round" fill="none"/>'
            '<path d="M35 11c4-5 11-6 15-4-2 5-8 8-15 4z" fill="#3E8E4C"/></svg>')


# ----------------------------------------------------------------------------------------------
# Page
# ----------------------------------------------------------------------------------------------
_CSS = r"""
:root{--bg:#FBF5EA;--surface:#FFFFFF;--surface-2:#F4EBDD;--ink:#1E1A16;--ink-2:#3F3730;--muted:#6B6158;--line:#E8DCC8;
--apple:#C41E3A;--apple-deep:#A3162D;--on-apple:#FFFFFF;--leaf:#2E7D32;--leaf-deep:#1F5E23;--on-leaf:#FFFFFF;--leaf-soft:#E7F2E7;
--sky:#2F5D8A;--sky-soft:#E6EEF6;--apricot:#F4B860;--night:#1E3A5C;
--hero:linear-gradient(180deg,#8FB6DE 0%,#B9D3EC 52%,#FCE3D2 100%);--ridge1:#DCE6F0;--ridge2:#FBF5EA;
--shadow:0 18px 40px -22px rgba(30,26,22,.45);--shadow-lift:0 26px 50px -24px rgba(30,26,22,.55);
--r:28px;--r-sm:18px;--font-ui:'Onest','Manrope',system-ui,sans-serif;--font-head:'Nunito','Onest',system-ui,sans-serif}
[data-theme="dark"]{--bg:#14100D;--surface:#211B17;--surface-2:#2A231E;--ink:#F4EDE4;--ink-2:#DCD2C6;--muted:#B3A89C;--line:#3A3029;
--apple:#FF6B6E;--apple-deep:#E5484D;--on-apple:#14100D;--leaf:#7FCB84;--leaf-deep:#5FAE65;--on-leaf:#14100D;--leaf-soft:rgba(127,203,132,.14);
--sky:#93BBE4;--sky-soft:rgba(147,187,228,.14);--apricot:#E8A951;--night:#F4EDE4;
--hero:linear-gradient(180deg,#1D2A3D 0%,#263B57 60%,#3A2C33 100%);--ridge1:#263B57;--ridge2:#14100D;
--shadow:0 18px 40px -20px rgba(0,0,0,.7);--shadow-lift:0 26px 50px -22px rgba(0,0,0,.8)}
*{box-sizing:border-box}html,body{margin:0;padding:0;background:var(--bg);color:var(--ink);font:16px/1.55 var(--font-ui);
-webkit-font-smoothing:antialiased;overflow:hidden}
h1,h2,h3{font-family:var(--font-head);margin:0;letter-spacing:-.01em}
a{color:inherit}
.wrap{max-width:1140px;margin:0 auto;padding:0 20px}
.band{padding:84px 0;position:relative}
.kicker{display:inline-flex;align-items:center;gap:8px;font-weight:800;font-size:.8rem;letter-spacing:.12em;text-transform:uppercase;
padding:6px 14px;border-radius:999px;background:var(--surface);color:var(--ink);box-shadow:0 6px 16px -10px rgba(0,0,0,.35)}
h2.big{font-size:clamp(2rem,5.2vw,3.6rem);font-weight:900;line-height:1.04;margin:18px 0 14px;max-width:18ch}
.lead{font-size:clamp(1rem,2.2vw,1.2rem);max-width:56ch;opacity:.92}
/* buttons */
.btn{--b:var(--apple);--c:var(--on-apple);position:relative;display:inline-flex;align-items:center;gap:10px;font:800 1.02rem var(--font-ui);
padding:15px 26px;border-radius:999px;border:0;background:var(--b);color:var(--c);cursor:pointer;text-decoration:none;overflow:hidden;
box-shadow:0 14px 26px -14px rgba(0,0,0,.6);transition:transform .25s cubic-bezier(.2,.8,.2,1),box-shadow .25s,filter .2s;min-height:52px}
.btn:hover{transform:translateY(-3px);box-shadow:0 22px 34px -16px rgba(0,0,0,.6)}
.btn:active{transform:scale(.97)}
.btn:focus-visible{outline:3px solid var(--apricot);outline-offset:3px}
.btn .ico{transition:transform .25s}.btn:hover .ico{transform:translateX(4px)}
.btn::after{content:"";position:absolute;inset:0;background:linear-gradient(110deg,transparent 30%,rgba(255,255,255,.35) 50%,transparent 70%);
transform:translateX(-120%);transition:transform .7s}.btn:hover::after{transform:translateX(120%)}
.btn.light{--b:var(--surface);--c:var(--ink)}.btn.leaf{--b:var(--leaf);--c:var(--on-leaf)}
.btn.ink{--b:#1E1A16;--c:#FFFFFF}
/* reveal */
.js .rv{opacity:0;transform:translateY(26px);transition:opacity .7s cubic-bezier(.2,.8,.2,1),transform .7s cubic-bezier(.2,.8,.2,1)}
.js .rv.in{opacity:1;transform:none}
.rv.d1{transition-delay:.08s}.rv.d2{transition-delay:.16s}.rv.d3{transition-delay:.24s}.rv.d4{transition-delay:.32s}.rv.d5{transition-delay:.4s}
/* hero */
.hero{position:relative;background:var(--hero);color:var(--night);padding:72px 0 170px;overflow:hidden;border-radius:36px}
.hero .eyebrow{font-weight:800;font-size:.82rem;letter-spacing:.12em;text-transform:uppercase;opacity:.9}
.hero h1{font-size:clamp(2.6rem,8.4vw,5.6rem);font-weight:900;line-height:.98;margin:14px 0 18px;max-width:12ch}
.hero .sub{font-size:clamp(1.02rem,2.4vw,1.3rem);max-width:52ch;font-weight:500}
.hero .cta{display:flex;flex-wrap:wrap;gap:12px;margin-top:28px}
.hero .chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:26px}
.chip{font-weight:800;font-size:.86rem;padding:7px 14px;border-radius:999px;background:rgba(255,255,255,.82);color:#1E3A5C}
[data-theme="dark"] .chip{background:rgba(20,16,13,.55);color:#F4EDE4}
.ridges{position:absolute;left:0;right:0;bottom:-1px;height:180px;pointer-events:none}
.ridges svg{position:absolute;left:0;bottom:0;width:100%;height:100%}
.apples{position:absolute;inset:0;pointer-events:none}
.apple{position:absolute;filter:drop-shadow(0 14px 18px rgba(30,26,22,.25));animation:float 7s ease-in-out infinite}
.apple.a1{width:96px;right:8%;top:16%}.apple.a2{width:58px;right:26%;top:58%;animation-delay:-2s;animation-duration:8s}
.apple.a3{width:44px;right:4%;top:64%;animation-delay:-4s;animation-duration:6s}.apple.a4{width:70px;left:62%;top:10%;animation-delay:-1s;animation-duration:9s}
@keyframes float{0%,100%{transform:translateY(0) rotate(-4deg)}50%{transform:translateY(-18px) rotate(5deg)}}
@media (max-width:700px){.apple.a1{width:66px;right:4%;top:6%}.apple.a4{display:none}.apple.a2{right:8%;top:auto;bottom:70px}.apple.a3{display:none}
.hero{padding:44px 0 150px;border-radius:28px}}
/* problem */
.problem{background:var(--bg)}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px;margin-top:36px}
.fact{background:var(--surface);border-radius:var(--r);padding:28px 26px;box-shadow:var(--shadow);transition:transform .3s,box-shadow .3s}
.fact:hover{transform:translateY(-6px);box-shadow:var(--shadow-lift)}
.fact .num{font:900 clamp(2.6rem,6vw,3.6rem)/1 var(--font-head);color:var(--apple);display:flex;align-items:baseline;gap:6px;font-variant-numeric:tabular-nums}
.fact .num small{font-size:.45em;font-weight:900}
.fact p{margin:12px 0 0;color:var(--ink-2)}
.src{margin-top:16px;font-size:.84rem;color:var(--muted)}.src a{color:var(--sky);font-weight:700}
.local{margin-top:34px;display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:18px}
.local h3{grid-column:1/-1;font-size:1.4rem;font-weight:900}
.ph{border:2px dashed var(--apricot);border-radius:var(--r);padding:22px 24px;background:var(--surface)}
.ph .num{font:900 1.8rem var(--font-head);color:var(--muted)}
.ph .tag{display:inline-block;margin-top:10px;font-size:.8rem;font-weight:800;color:#1E1A16;background:var(--apricot);border-radius:999px;padding:3px 10px}
.fillchip{display:inline-block;font:800 .78rem var(--font-ui);color:#1E1A16;background:var(--apricot);border-radius:999px;padding:2px 9px;vertical-align:middle}
/* how */
.how{background:var(--leaf);color:#fff;border-radius:44px;margin:0 12px}
[data-theme="dark"] .how{background:#1F3D23}
.how .kicker{background:rgba(255,255,255,.95);color:#1F5E23}
.how h2.big{color:#fff}
.steps{position:relative;display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-top:44px}
.track{position:absolute;left:8%;right:8%;top:38px;height:6px;border-radius:6px;background:rgba(255,255,255,.25)}
.track i{display:block;height:100%;width:100%;border-radius:6px;background:var(--apricot);transform-origin:left;transform:scaleX(var(--p,0));
transition:transform 1.1s cubic-bezier(.2,.8,.2,1)}
.step{position:relative;background:rgba(255,255,255,.12);border-radius:var(--r);padding:22px 20px 24px;backdrop-filter:blur(2px);
transition:transform .3s,background .3s}
.step:hover{transform:translateY(-6px);background:rgba(255,255,255,.2)}
.step .n{width:56px;height:56px;border-radius:50%;display:grid;place-items:center;background:#fff;color:var(--leaf-deep);margin-bottom:16px;
box-shadow:0 10px 20px -10px rgba(0,0,0,.5);position:relative;z-index:1}
[data-theme="dark"] .step .n{color:#1F5E23}
.step h3{font-size:1.2rem;font-weight:900;margin-bottom:6px}.step p{margin:0;opacity:.92;font-size:.96rem}
.code{display:inline-block;margin-top:10px;font:900 1.05rem var(--font-head);letter-spacing:.06em;background:#fff;color:#1F5E23;border-radius:12px;padding:4px 12px}
@media (max-width:900px){.steps{grid-template-columns:1fr 1fr}.track{display:none}}
@media (max-width:560px){.steps{grid-template-columns:1fr}.how{margin:0 8px;border-radius:32px}}
/* movement */
.move{background:var(--apple);color:#fff;margin:84px 12px 0;border-radius:44px}
@media (max-width:560px){.move{margin:60px 8px 0;border-radius:32px}}
[data-theme="dark"] .move{background:#7A1A28}
.move .kicker{color:var(--apple-deep)}[data-theme="dark"] .move .kicker{color:#FFB3B8}
.move h2.big{color:#fff}
.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:40px}
.metric{background:rgba(255,255,255,.12);border-radius:var(--r);padding:26px 24px;transition:transform .3s,background .3s}
.metric:hover{transform:translateY(-6px);background:rgba(255,255,255,.18)}
.metric .num{font:900 clamp(2.4rem,6vw,3.8rem)/1 var(--font-head);font-variant-numeric:tabular-nums;white-space:nowrap}
.metric p{margin:8px 0 0;font-weight:600;opacity:.95}
.move .note{margin-top:22px;opacity:.9;font-size:.92rem}
@media (max-width:820px){.metrics{grid-template-columns:1fr 1fr}}
@media (max-width:420px){.metric .num{font-size:2.1rem}.metric{padding:20px 18px}}
/* who */
.who{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:40px}
.card{border-radius:var(--r);padding:30px 26px;box-shadow:var(--shadow);transition:transform .3s,box-shadow .3s;color:#1E1A16}
.card:hover{transform:translateY(-8px);box-shadow:var(--shadow-lift)}
.card .ic{width:56px;height:56px;border-radius:18px;display:grid;place-items:center;background:rgba(255,255,255,.7);margin-bottom:16px}
.card h3{font-size:1.5rem;font-weight:900}.card p{margin:8px 0 14px}
.card ul{list-style:none;padding:0;margin:0}.card li{display:flex;gap:8px;align-items:flex-start;padding:5px 0;font-weight:600}
.card li .ico{flex:0 0 auto;margin-top:2px}
.c-apricot{background:#F8D9A8}.c-leaf{background:#CFE8CF}.c-sky{background:#CFE0F1}
[data-theme="dark"] .c-apricot{background:#5A4325;color:#F4EDE4}[data-theme="dark"] .c-leaf{background:#24402A;color:#F4EDE4}
[data-theme="dark"] .c-sky{background:#22364D;color:#F4EDE4}[data-theme="dark"] .card .ic{background:rgba(0,0,0,.25)}
@media (max-width:900px){.who{grid-template-columns:1fr}}
/* partner */
.partner{margin:0 12px;border-radius:44px;background:var(--night);color:#fff;overflow:hidden}
[data-theme="dark"] .partner{background:#22364D}
.partner .grid{display:grid;grid-template-columns:1.1fr 1fr;gap:34px;align-items:center}
.partner h2.big{color:#fff}.partner .lead{color:#fff}
.benefits{list-style:none;margin:0;padding:0;display:grid;gap:12px}
.benefits li{display:flex;gap:12px;align-items:center;background:rgba(255,255,255,.1);border-radius:18px;padding:14px 16px;font-weight:700;
transition:transform .3s,background .3s}.benefits li:hover{transform:translateX(6px);background:rgba(255,255,255,.16)}
.benefits .ok{flex:0 0 34px;height:34px;border-radius:50%;display:grid;place-items:center;background:var(--apricot);color:#1E1A16}
@media (max-width:820px){.partner .grid{grid-template-columns:1fr}.partner{margin:0 8px;border-radius:32px}}
/* tech */
.techs{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:40px}
.tech{background:var(--surface);border-radius:var(--r);padding:26px 24px;box-shadow:var(--shadow);transition:transform .3s,box-shadow .3s}
.tech:hover{transform:translateY(-6px);box-shadow:var(--shadow-lift)}
.tech .ic{width:58px;height:58px;border-radius:20px;display:grid;place-items:center;color:#fff;margin-bottom:16px;transition:transform .4s cubic-bezier(.3,1.6,.5,1)}
.tech:hover .ic{transform:rotate(-8deg) scale(1.08)}
.tech h3{font-size:1.2rem;font-weight:900}.tech p{margin:6px 0 0;color:var(--ink-2)}
.i0{background:var(--sky)}.i1{background:var(--apple)}.i2{background:var(--leaf)}.i3{background:#C9822A}.i4{background:#6B5AA8}.i5{background:#2E8B7A}
[data-theme="dark"] .tech .ic{color:#14100D}
@media (max-width:900px){.techs{grid-template-columns:1fr 1fr}}@media (max-width:560px){.techs{grid-template-columns:1fr}}
/* photos */
.photos{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:8px}
.photo{position:relative;border-radius:24px;overflow:hidden;aspect-ratio:4/5;background:var(--surface-2);box-shadow:var(--shadow)}
.photo img{width:100%;height:100%;object-fit:cover;display:block;transition:transform .8s cubic-bezier(.2,.8,.2,1)}
.photo:hover img{transform:scale(1.07)}
.photo .ph-note{position:absolute;left:10px;bottom:10px;font-size:.72rem;font-weight:800;background:rgba(255,255,255,.9);color:#1E1A16;padding:3px 9px;border-radius:999px}
.photos-note{margin-top:10px;font-size:.84rem;color:var(--muted)}
@media (max-width:700px){.photos{grid-template-columns:1fr 1fr}}
/* reviews */
.reviews{display:grid;grid-template-columns:repeat(3,1fr);gap:18px;margin-top:40px}
.review{background:var(--surface);border-radius:var(--r);padding:28px 26px;box-shadow:var(--shadow);position:relative;transition:transform .3s,box-shadow .3s}
.review:hover{transform:translateY(-6px);box-shadow:var(--shadow-lift)}
.review blockquote{margin:0;font:800 1.15rem/1.4 var(--font-head)}
.review .who2{margin-top:16px;display:flex;align-items:center;gap:10px;color:var(--muted);font-weight:600;font-size:.92rem}
.avatar{width:42px;height:42px;border-radius:50%;display:grid;place-items:center;font:900 1rem var(--font-head);color:#fff;flex:0 0 auto}
.demo{position:absolute;top:16px;right:16px;font-size:.72rem;font-weight:800;padding:2px 9px;border-radius:999px;background:var(--surface-2);color:var(--muted)}
.quote{font:900 4rem/0.6 var(--font-head);color:var(--apple);display:block;margin-bottom:6px}
@media (max-width:900px){.reviews{grid-template-columns:1fr}}
/* team */
.team{display:grid;grid-template-columns:repeat(4,1fr);gap:18px;margin-top:40px}
.member{background:var(--surface);border-radius:var(--r);padding:18px;box-shadow:var(--shadow);text-align:center;transition:transform .3s,box-shadow .3s}
.member:hover{transform:translateY(-6px);box-shadow:var(--shadow-lift)}
.member .pic{aspect-ratio:1;border-radius:22px;display:grid;place-items:center;margin-bottom:14px;overflow:hidden;
background:repeating-linear-gradient(45deg,var(--surface-2) 0 12px,var(--bg) 12px 24px);color:var(--muted)}
.member .pic img{width:100%;height:100%;object-fit:cover}
.member h3{font-size:1.1rem;font-weight:900}.member p{margin:4px 0 0;color:var(--muted);font-weight:600;font-size:.92rem}
.team-note{margin-top:12px;font-size:.84rem;color:var(--muted)}
@media (max-width:900px){.team{grid-template-columns:1fr 1fr}}
/* final cta */
.final{background:var(--apricot);color:#1E1A16;margin:84px 12px 0;border-radius:44px;text-align:center;overflow:hidden}
[data-theme="dark"] .final{background:#5A4325;color:#F4EDE4}
.final h2.big{margin-left:auto;margin-right:auto;max-width:16ch}.final .lead{margin:0 auto}
.final .cta{display:flex;justify-content:center;flex-wrap:wrap;gap:12px;margin-top:28px}
.socials{display:flex;justify-content:center;flex-wrap:wrap;gap:10px;margin-top:30px}
.social{display:inline-flex;align-items:center;gap:8px;padding:10px 16px;border-radius:999px;background:rgba(255,255,255,.7);text-decoration:none;
font-weight:800;transition:transform .25s,background .25s;color:#1E1A16}
.social:hover{transform:translateY(-3px);background:#fff}
[data-theme="dark"] .social{background:rgba(0,0,0,.3);color:#F4EDE4}
.final .apple{position:absolute;width:70px;opacity:.9}.final .ap1{left:5%;top:20%}.final .ap2{right:6%;bottom:16%;width:54px;animation-delay:-3s}
@media (max-width:700px){.final .apple{display:none}.final{margin:64px 8px 0;border-radius:32px}}
footer{text-align:center;color:var(--muted);font-size:.86rem;padding:34px 0 40px}
@media (max-width:560px){.band{padding:60px 0}h2.big{margin-top:14px}}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}
.js .rv{opacity:1!important;transform:none!important}.track i{transform:scaleX(1)!important}}
"""

_JS = r"""
(function(){
  var doc=document.documentElement, P=null;
  try{ P=window.parent.document; }catch(e){ P=null; }
  var reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  doc.classList.add('js');
  /* theme: follow the app (html[data-fs-theme] of the parent), fall back to the system */
  function theme(){
    var t=null;
    try{ t=P && P.documentElement.getAttribute('data-fs-theme'); }catch(e){}
    if(!t){ t=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'; }
    if(doc.getAttribute('data-theme')!==t) doc.setAttribute('data-theme',t);
  }
  theme(); setInterval(theme,500);
  /* auto-height of the iframe so the app page scrolls as one */
  function fit(){ try{ var f=window.frameElement; if(f){ var h=Math.ceil(document.body.scrollHeight); if(Math.abs(f.offsetHeight-h)>2){ f.style.height=h+'px'; f.setAttribute('height',h); } } }catch(e){} }
  fit(); window.addEventListener('load',fit); if(document.fonts) document.fonts.ready.then(fit);
  if(window.ResizeObserver) new ResizeObserver(fit).observe(document.body);
  /* counters */
  function fmt(v,d,lang){ return v.toLocaleString(lang==='en'?'en-US':'ru-RU',{minimumFractionDigits:d,maximumFractionDigits:d}); }
  function count(el){
    if(el.dataset.done) return; el.dataset.done=1;
    var to=parseFloat(el.dataset.to), d=+el.dataset.dec||0, lang=doc.lang||'ru', span=el.querySelector('b')||el;
    if(reduce||!isFinite(to)){ span.textContent=fmt(to,d,lang); return; }
    var t0=null, dur=1600;
    function step(ts){ if(!t0) t0=ts; var k=Math.min(1,(ts-t0)/dur), e=1-Math.pow(1-k,3); span.textContent=fmt(to*e,d,lang); if(k<1) requestAnimationFrame(step); }
    requestAnimationFrame(step);
  }
  /* reveal relative to the PARENT viewport (the iframe itself is as tall as the page) */
  var items=[].slice.call(document.querySelectorAll('.rv')), counters=[].slice.call(document.querySelectorAll('[data-to]'));
  var steps=[].slice.call(document.querySelectorAll('.step')), track=document.querySelector('.track i'), ridges=[].slice.call(document.querySelectorAll('[data-par]'));
  function view(){
    var top=0, h=window.innerHeight;
    try{ if(window.frameElement){ var r=window.frameElement.getBoundingClientRect(); top=-r.top; h=window.parent.innerHeight; } }catch(e){}
    return {top:top, bottom:top+h, h:h};
  }
  var ticking=false;
  function update(){
    ticking=false; var v=view();
    items.forEach(function(el){ if(el.classList.contains('in')) return; var r=el.getBoundingClientRect(); if(r.top < v.bottom-60 && r.bottom > v.top) el.classList.add('in'); });
    counters.forEach(function(el){ var r=el.getBoundingClientRect(); if(r.top < v.bottom-40 && r.bottom > v.top) count(el); });
    if(track && steps.length){ var n=steps.filter(function(s){return s.classList.contains('in');}).length; track.style.setProperty('--p', n/steps.length); }
    if(!reduce) ridges.forEach(function(el){ var k=+el.dataset.par; el.style.transform='translateY('+(-Math.min(600,Math.max(0,v.top))*k)+'px)'; });
  }
  function onScroll(){ if(!ticking){ ticking=true; requestAnimationFrame(update); } }
  if(reduce){ items.forEach(function(el){el.classList.add('in');}); counters.forEach(count); if(track) track.style.setProperty('--p',1); }
  try{ if(P) P.addEventListener('scroll',onScroll,true); window.parent.addEventListener('resize',onScroll); }catch(e){ items.forEach(function(el){el.classList.add('in');}); counters.forEach(count); }
  window.addEventListener('scroll',onScroll,true);
  setTimeout(update,60); setTimeout(update,600); setInterval(update,1200);
  /* buttons → app actions (hidden Streamlit buttons in the parent page), or scroll to a section */
  document.querySelectorAll('[data-act]').forEach(function(b){
    b.addEventListener('click',function(ev){
      ev.preventDefault(); var act=b.dataset.act, done=false;
      try{ var t=P && P.querySelector('.st-key-about_'+act+' button'); if(t){ t.click(); done=true; } }catch(e){}
      if(!done && b.dataset.scroll){ var s=document.getElementById(b.dataset.scroll); if(s){ try{ var fr=window.frameElement.getBoundingClientRect(); var y=s.getBoundingClientRect().top+fr.top; var sc=P.querySelector('[data-testid="stMain"]')||P.scrollingElement; sc.scrollBy({top:y-20,behavior:reduce?'auto':'smooth'}); }catch(e){ s.scrollIntoView(); } } }
    });
  });
})();
"""


def _e(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _num(v: float, d: int = 0) -> str:
    return f"{v:,.{d}f}".replace(",", " ")


def about_html(lang: str, role: str | None, metrics: dict[str, float], photos: list[str]) -> str:
    """Full HTML document of the «О нас» page. ``role``: None (signed out), buyer, shop, charity, admin."""
    T = TEXT.get(lang, TEXT["ru"])
    fill = f'<span class="fillchip">{_e(T["fill"])}</span>'
    # which app actions the two hero buttons trigger (others scroll inside the page)
    find_act = "find" if role in (None, "buyer") else ""
    partner_act = "partner" if role in (None, "shop") else ""

    def btn(text: str, act: str, scroll: str, cls: str = "", ic: str = "arrow") -> str:
        return (f'<a class="btn {cls}" href="#{scroll}" data-act="{act or "none"}" data-scroll="{scroll}">'
                f'{_e(text)}{icon(ic, 20)}</a>')

    hero = f"""
<header class="hero" id="top">
  <div class="apples" data-par="0.25">{_apple("a1")}{_apple("a2", "#E04452")}{_apple("a3")}{_apple("a4", "#E8A23A")}</div>
  <div class="ridges">
    <svg viewBox="0 0 1200 180" preserveAspectRatio="none" aria-hidden="true"><path fill="var(--ridge1)" d="M0 180V96l100-40 90 30 110-58 90 44 110-56 100 48 90-30 110 46 100-58 100 40 100-24 100 36v72z"/></svg>
    <svg viewBox="0 0 1200 180" preserveAspectRatio="none" aria-hidden="true"><path fill="var(--ridge2)" d="M0 180v-40l120-36 100 26 120-46 90 40 110-30 110 40 130-52 110 42 120-24 120 38 70-14v56z"/></svg>
  </div>
  <div class="wrap" style="position:relative">
    <div class="eyebrow rv">{_e(T["eyebrow"])}</div>
    <h1 class="rv d1">{_e(T["h1"])}</h1>
    <p class="sub rv d2">{_e(T["sub"])}</p>
    <div class="cta rv d3">{btn(T["find"], find_act, "how")}{btn(T["partner"], partner_act, "partners", "light", "store")}</div>
    <div class="chips rv d4"><span class="chip">{_e(T["chip_kg"].format(_num(metrics.get("kg", 0), 1)))}</span>
      <span class="chip">{_e(T["chip_partners"].format(int(metrics.get("partners", 0))))}</span><span class="chip">{_e(T["chip_off"])}</span></div>
  </div>
</header>"""

    facts = "".join(
        f'<div class="fact rv d{i + 1}"><div class="num" data-to="{f["value"]}" data-dec="{f["decimals"]}">'
        f'{_e(f["prefix"])}<b>{_num(f["value"], f["decimals"])}</b><small>{_e(T[f["key"] + "_unit"])}</small></div>'
        f'<p>{_e(T[f["key"]])}</p></div>' for i, f in enumerate(GLOBAL_FACTS))
    local = "".join(
        f'<div class="ph rv d{i + 1}"><div class="num">{_e(f["value"]) if f["value"] else "[ ? ]"}</div><p>{_e(T[f["key"]])}</p>'
        + (f'<div class="src">{_e(f["source"])}</div>' if f["source"] else f'<span class="tag">{_e(T["placeholder"])}</span>')
        + "</div>" for i, f in enumerate(LOCAL_FACTS))
    problem = f"""
<section class="band problem" id="problem"><div class="wrap">
  <span class="kicker rv">{_e(T["p_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["p_h2"])}</h2>
  <p class="lead rv d2">{_e(T["p_lead"])}</p>
  <div class="facts">{facts}</div>
  <div class="src rv">{_e(T["src"])} · <a href="{FACT_SOURCE_URL}" target="_blank" rel="noopener">unep.org</a></div>
  <div class="local"><h3 class="rv">{_e(T["local_h3"])}</h3>{local}</div>
</div></section>"""

    step_icons = ["store", "tag", "ticket", "code"]
    steps = "".join(
        f'<div class="step rv d{i + 1}"><div class="n">{icon(step_icons[i], 26)}</div><h3>{i + 1}. {_e(h)}</h3><p>{_e(p)}</p>'
        + ('<span class="code">#FS-4829</span>' if i == 3 else "") + "</div>" for i, (h, p) in enumerate(T["steps"]))
    how = f"""
<section class="band how" id="how"><div class="wrap">
  <span class="kicker rv">{_e(T["h_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["h_h2"])}</h2>
  <div class="steps"><div class="track" aria-hidden="true"><i></i></div>{steps}</div>
</div></section>"""

    m = [(metrics.get("kg", 0), 1), (metrics.get("saved", 0), 0), (metrics.get("co2", 0), 1),
         (metrics.get("partners", 0), 0), (metrics.get("participants", 0), 0), (metrics.get("boxes", 0), 0)]
    cells = "".join(
        f'<div class="metric rv d{i % 3 + 1}"><div class="num" data-to="{v}" data-dec="{d}"><b>{_num(v, d)}</b></div>'
        f'<p>{_e(T["m_labels"][i])}</p></div>' for i, (v, d) in enumerate(m))
    movement = f"""
<section class="band move" id="impact"><div class="wrap">
  <span class="kicker rv">{_e(T["m_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["m_h2"])}</h2>
  <div class="metrics">{cells}</div>
  <p class="note rv">{_e(T["m_note"])}</p>
</div></section>"""

    who_ic, who_cls, check = ["user", "store", "city"], ["c-apricot", "c-leaf", "c-sky"], icon("check", 18)
    who = "".join(
        f'<div class="card {who_cls[i]} rv d{i + 1}"><div class="ic">{icon(who_ic[i], 28)}</div><h3>{_e(h)}</h3><p>{_e(p)}</p>'
        f'<ul>{"".join(f"<li>{check}{_e(x)}</li>" for x in items)}</ul></div>'
        for i, (h, p, items) in enumerate(T["who"]))
    who_sec = f"""
<section class="band" id="who"><div class="wrap">
  <span class="kicker rv">{_e(T["w_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["w_h2"])}</h2>
  <div class="who">{who}</div>
</div></section>"""

    benefits = "".join(f'<li class="rv d{i + 1}"><span class="ok">{icon("check", 18)}</span>{_e(x)}</li>'
                       for i, x in enumerate(T["pt_items"]))
    partner = f"""
<section class="band partner" id="partners"><div class="wrap grid">
  <div><h2 class="big rv">{_e(T["pt_h2"])}</h2><p class="lead rv d1">{_e(T["pt_lead"])}</p>
  <div class="rv d2" style="margin-top:24px">{btn(T["pt_btn"], partner_act, "partners", "", "store")}</div></div>
  <ul class="benefits">{benefits}</ul>
</div></section>"""

    techs = "".join(
        f'<div class="tech rv d{i % 3 + 1}"><div class="ic i{i}">{icon(k, 28)}</div><h3>{_e(h)}</h3><p>{_e(p)}</p></div>'
        for i, (k, h, p) in enumerate(T["tech"]))
    tech = f"""
<section class="band" id="tech"><div class="wrap">
  <span class="kicker rv">{_e(T["t_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["t_h2"])}</h2>
  <div class="techs">{techs}</div>
</div></section>"""

    photo_html = "".join(
        f'<div class="photo rv d{i + 1}"><img src="{_e(u)}" alt="" loading="lazy"><span class="ph-note">{_e(T["fill"])}</span></div>'
        for i, u in enumerate(photos[:4]))
    photos_sec = f"""
<section class="band" style="padding-top:0"><div class="wrap">
  <div class="photos">{photo_html}</div><p class="photos-note rv">{_e(T["photos_note"])}</p>
</div></section>"""

    colors = ["var(--apple)", "var(--leaf)", "var(--sky)"]
    reviews = "".join(
        f'<figure class="review rv d{i + 1}" style="margin:0"><span class="demo">{_e(T["demo"])}</span><span class="quote">“</span>'
        f'<blockquote>{_e(q)}</blockquote><figcaption class="who2"><span class="avatar" style="background:{colors[i]}">{_e(a[:1])}</span>{_e(a)}</figcaption></figure>'
        for i, (q, a) in enumerate(T["reviews"]))
    reviews_sec = f"""
<section class="band" id="reviews" style="background:var(--surface-2);border-radius:44px;margin:0 12px"><div class="wrap">
  <span class="kicker rv">{_e(T["r_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["r_h2"])}</h2>
  <div class="reviews">{reviews}</div>
</div></section>"""

    members = "".join(
        f'<div class="member rv d{i + 1}"><div class="pic">'
        + (f'<img src="{_e(mb["photo"])}" alt="{_e(mb["name"])}">' if mb.get("photo") else icon("user", 56))
        + f'</div><h3>{_e(mb["name"]) if mb.get("name") else _e(T["name_ph"]) + " " + fill}</h3>'
        f'<p>{_e(T["roles"].get(mb["role"], mb["role"]))}</p></div>' for i, mb in enumerate(TEAM))
    team = f"""
<section class="band" id="team"><div class="wrap">
  <span class="kicker rv">{_e(T["team_kicker"])}</span>
  <h2 class="big rv d1">{_e(T["team_h2"])}</h2>
  <div class="team">{members}</div><p class="team-note rv">{_e(T["team_note"])}</p>
</div></section>"""

    socials = "".join(
        (f'<a class="social" href="{_e(CONTACTS[k] if k != "email" else "mailto:" + CONTACTS[k])}" target="_blank" rel="noopener">{icon(k, 20)}{_e(label)}</a>'
         if CONTACTS.get(k) else f'<span class="social">{icon(k, 20)}{_e(label)} {fill}</span>')
        for k, label in T["contacts"].items())
    final = f"""
<section class="band final" id="contact">
  {_apple("ap1")}{_apple("ap2", "#E04452")}
  <div class="wrap" style="position:relative">
    <h2 class="big rv">{_e(T["c_h2"])}</h2><p class="lead rv d1">{_e(T["c_lead"])}</p>
    <div class="cta rv d2">{btn(T["find"], find_act, "how", "ink")}{btn(T["partner"], partner_act, "partners", "light", "store")}</div>
    <div class="socials rv d3">{socials}</div>
  </div>
</section>
<footer>{_e(T["footer"])}</footer>"""

    fonts = ("https://fonts.googleapis.com/css2?family=Nunito:wght@700;800;900&family=Onest:wght@400;500;600;700;800&display=swap")
    return (f'<!DOCTYPE html><html lang="{_e(lang)}" data-theme="light"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<link rel="preconnect" href="https://fonts.googleapis.com"><link href="{fonts}" rel="stylesheet">'
            f"<style>{_CSS}</style></head><body>"
            f"{hero}{problem}{how}{movement}{who_sec}{partner}{tech}{photos_sec}{reviews_sec}{team}{final}"
            f"<script>{_JS}</script></body></html>")


def page_title(lang: str) -> str:
    return TEXT.get(lang, TEXT["ru"])["nav"]


__all__ = ["about_html", "page_title", "TEXT", "CONTACTS", "TEAM", "LOCAL_FACTS", "GLOBAL_FACTS"]
_ = json  # kept for callers that serialise metrics
