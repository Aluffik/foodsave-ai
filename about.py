"""«О нас» — landing page of FoodSave AI rendered inside the app (st.components.v1.html).

Pure HTML + CSS + a small vanilla script; no frameworks. Light/dark follow the app theme
(the page reads ``html[data-fs-theme]`` of the parent document), all motion respects
``prefers-reduced-motion``. Texts in kk / ru / en.

FILL IN BEFORE RELEASE (see also README «Страница „О нас“»):
- CONTACTS: Telegram, Instagram, e-mail, phone.
- TEAM: names, roles, photos.
- LOCAL_FACTS: verify exact wording/methodology for Kazakhstan vs Almaty figures before release.
- PHOTOS / testimonials: replace placeholder food photos and mark/replace demo reviews.
"""

from __future__ import annotations

import html
import json
from typing import Any

# ----------------------------------------------------------------------------------------------
# Placeholders to fill in (an empty value is shown as a visible «[заполнить]» chip)
# Kept empty so no synthetic or unverified personal/contact details are fabricated.
# ----------------------------------------------------------------------------------------------
CONTACTS: dict[str, str] = {
    "telegram": "",   # e.g. https://t.me/<channel>
    "instagram": "",  # e.g. https://instagram.com/<account>
    "email": "",      # e.g. hello@<domain>
    "phone": "",      # e.g. +7 7xx xxx xx xx
}
TEAM: list[dict[str, str]] = [  # photo URLs are filled in before release; role keys are translated below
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

# Kazakhstan / Almaty figures from open statistical/media reports (verify methodology before release).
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
        "kz": "т собранных пищевых отходов за год в Казахстане",
        "almaty": "доля пищевых отходов в составе отходов Алматы",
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
        "kz": "т жиналған тағам қалдықтары Қазақстанда жыл сайын",
        "almaty": "Алматы қалдықтары құрамындағы тағам қалдықтарының үлесі",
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
        "kz": "t of collected food waste in Kazakhstan per year",
        "almaty": "share of food waste in Almaty's waste composition",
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
