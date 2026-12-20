import os
from decimal import Decimal
from sqlalchemy import select
from app.database import SessionLocal, Base, engine
from app import models  # noqa: F401
from app.models.user import User
from app.models.product import Category, Product
from app.security import hash_password

ADMIN_EMAIL = os.getenv("SEED_ADMIN_EMAIL", "admin@shop.kz")
ADMIN_PASSWORD = os.getenv("SEED_ADMIN_PASSWORD", "admin123")
PRODUCT_IMAGES = "/static/products"

CATEGORIES = [
 {"name":"Украшения","slug":"jewelry","description":"Авторские украшения из бисера, керамики и натуральных материалов."},
 {"name":"Керамика","slug":"ceramics","description":"Посуда и интерьерная керамика, созданная вручную."},
 {"name":"Текстиль и аксессуары","slug":"textile","description":"Вязаные сумки, шарфы и уютные текстильные изделия."},
 {"name":"Свечи и ароматы","slug":"candles","description":"Свечи и ароматы для дома."},
 {"name":"Дерево и декор","slug":"wood-decor","description":"Небольшие предметы интерьера и декор из дерева."},
 {"name":"Подарки","slug":"gifts","description":"Авторские подарки и предметы для особых случаев."},
]

ITEMS = [
    ("Браслет «Морская волна»", "jewelry", 4500, "bracelet_sea_wave.jpg"),
    ("Колье с сухоцветами «Лето»", "jewelry", 7800, "necklace_dried_flowers.jpg"),
    ("Серьги «Тихий сад»", "jewelry", 5200, "earrings_quiet_garden.jpg"),
    ("Браслет из натурального камня", "jewelry", 6300, "natural_stone_bracelet.jpg"),
    ("Мини-кольцо «Роса»", "jewelry", 3900, "dew_ring.jpg"),
    ("Серьги-керамика «Песок»", "jewelry", 5700, "sand_ceramic_earrings.jpg"),
    ("Брошь «Лист»", "jewelry", 4200, "leaf_brooch.jpg"),
    ("Кулон «Янтарный свет»", "jewelry", 6900, "amber_pendant.jpg"),

    ("Керамическая кружка «Тёплая глина»", "ceramics", 3200, "warm_clay_mug.jpg"),
    ("Ваза «Природная форма»", "ceramics", 6800, "organic_ceramic_vase.jpg"),
    ("Тарелка «Утренняя дымка»", "ceramics", 4100, "morning_mist_plate.jpg"),
    ("Подсвечник «Лепесток»", "ceramics", 3600, "petal_candle_holder.jpg"),
    ("Чашка для эспрессо", "ceramics", 2700, "espresso_cup.jpg"),
    ("Ваза «Молочная глазурь»", "ceramics", 7500, "milk_glaze_vase.jpg"),
    ("Миска ручной лепки", "ceramics", 3900, "handmade_clay_bowl.jpg"),
    ("Набор керамических пиал", "ceramics", 8400, "ceramic_bowls_set.jpg"),

    ("Сумка «Уютный день»", "textile", 6900, "cozy_day_bag.jpg"),
    ("Шарф «Мягкое облако»", "textile", 5400, "soft_cloud_scarf.jpg"),
    ("Косметичка крючком", "textile", 3500, "crochet_cosmetic_bag.jpg"),
    ("Панама из хлопка", "textile", 4800, "cotton_bucket_hat.jpg"),
    ("Сумка «Шалфей»", "textile", 7900, "sage_knitted_bag.jpg"),
    ("Чехол для книги", "textile", 2900, "book_cover_handmade.jpg"),
    ("Подставка под кружку", "textile", 1600, "crochet_coaster.jpg"),
    ("Текстильная игрушка-зайчик", "textile", 4300, "textile_bunny.jpg"),

    ("Свеча «Лавандовый вечер»", "candles", 2500, "lavender_evening_candle.jpg"),
    ("Свеча «Мёд и ваниль»", "candles", 2800, "honey_vanilla_candle.jpg"),
    ("Свеча «Тихий лес»", "candles", 3100, "quiet_forest_candle.jpg"),
    ("Свеча в керамическом стакане", "candles", 3900, "ceramic_jar_candle.jpg"),
    ("Свеча «Цветочный сад»", "candles", 3300, "flower_garden_candle.jpg"),
    ("Набор мини-свечей", "candles", 4600, "mini_candles_set.jpg"),
    ("Свеча «Утренний чай»", "candles", 2900, "morning_tea_candle.jpg"),
    ("Свеча «Тёплый янтарь»", "candles", 3500, "warm_amber_candle.jpg"),

    ("Шкатулка из дерева", "wood-decor", 6200, "wooden_jewelry_box.jpg"),
    ("Подставка для украшений", "wood-decor", 3800, "jewelry_stand.jpg"),
    ("Деревянный органайзер", "wood-decor", 7500, "wooden_organizer.jpg"),
    ("Поднос из натурального дерева", "wood-decor", 8900, "natural_wood_tray.jpg"),
    ("Панно макраме «Линии»", "wood-decor", 7200, "macrame_lines.jpg"),
    ("Настенный декор «Плетение»", "wood-decor", 6500, "woven_wall_decor.jpg"),
    ("Мини-панно для прихожей", "wood-decor", 4900, "entryway_mini_panel.jpg"),
    ("Декоративная подвеска", "wood-decor", 2600, "decorative_hanging.jpg"),

    ("Подарочный набор «Домашний уют»", "gifts", 9200, "home_comfort_gift.jpg"),
    ("Набор «Чайная пауза»", "gifts", 6800, "tea_break_gift.jpg"),
    ("Подарочная коробка украшений", "gifts", 9900, "jewelry_gift_box.jpg"),
    ("Набор свечей «Вечер вдвоём»", "gifts", 5700, "evening_for_two.jpg"),
    ("Набор «Тёплая мастерская»", "gifts", 8200, "warm_workshop_set.jpg"),
    ("Подарок «Маленький сад»", "gifts", 6100, "little_garden_gift.jpg"),
    ("Интерьерный набор «Натуральный»", "gifts", 10500, "natural_interior_set.jpg"),
    ("Подарочная шкатулка", "gifts", 7300, "gift_wooden_box.jpg"),
]

def seed_database():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    try:
        admin = db.scalar(
            select(User).where(User.email == ADMIN_EMAIL)
        )

        if admin is None:
            db.add(
                User(
                    email=ADMIN_EMAIL,
                    full_name="Администратор Handmade",
                    hashed_password=hash_password(ADMIN_PASSWORD),
                    role="admin",
                    is_active=True,
                )
            )

        for data in CATEGORIES:
            category = db.scalar(
                select(Category).where(
                    Category.slug == data["slug"]
                )
            )

            if category is None:
                db.add(Category(**data))

        db.commit()

        cats = {
            category.slug: category.id
            for category in db.scalars(select(Category)).all()
        }

        added = 0
        updated = 0

        for i, (title, cat, price, image) in enumerate(ITEMS, 1):
            slug = f"handmade-item-{i:02d}"
            image_url = f"{PRODUCT_IMAGES}/{image}"

            product = db.scalar(
                select(Product).where(Product.slug == slug)
            )

            if product is None:
                product = Product(
                    title=title,
                    slug=slug,
                    description=(
                        f"Авторское изделие ручной работы «{title}». "
                        "Создано небольшими партиями с вниманием "
                        "к материалам, фактуре и деталям. "
                        "Небольшие особенности каждого экземпляра "
                        "подчёркивают его индивидуальность."
                    ),
                    price=Decimal(str(price)),
                    stock=3 + (i % 12),
                    discount_percent=Decimal("0.00"),
                    image_url=image_url,
                    category_id=cats[cat],
                    is_active=True,
                )

                db.add(product)
                added += 1

            else:
                product.title = title
                product.price = Decimal(str(price))
                product.image_url = image_url
                product.category_id = cats[cat]
                updated += 1

        db.commit()

        print(
            f"Категорий: {len(cats)}; "
            f"новых товаров: {added}; "
            f"обновлено товаров: {updated}; "
            f"всего товаров: {db.query(Product).count()}"
        )

        print(f"Администратор: {ADMIN_EMAIL}")
        print(
            "Пароль по умолчанию: "
            f"{ADMIN_PASSWORD}"
        )
        print("Смените пароль администратора перед публикацией проекта.")

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()