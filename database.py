
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, DeclarativeBase, Session

from app.config import DATABASE_URL


# Определяем тип используемой базы данных
database_url = make_url(DATABASE_URL)
is_sqlite = database_url.get_backend_name() == "sqlite"


# Настройки подключения
engine_options = {
    "pool_pre_ping": True,
}

# Дополнительные настройки только для SQLite
if is_sqlite:
    engine_options["connect_args"] = {
        "check_same_thread": False,
    }


# Создание подключения к базе данных
engine = create_engine(
    DATABASE_URL,
    **engine_options,
)


# Включаем поддержку внешних ключей SQLite
if is_sqlite:

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(
        dbapi_connection,
        connection_record,
    ):
        cursor = dbapi_connection.cursor()

        try:
            cursor.execute("PRAGMA foreign_keys=ON")
        finally:
            cursor.close()


# Фабрика сессий базы данных
SessionLocal = sessionmaker(
    bind=engine,
    class_=Session,
    autocommit=False,
    autoflush=False,
    expire_on_commit=True,
)


# Базовый класс моделей SQLAlchemy
class Base(DeclarativeBase):
    pass


def ensure_schema() -> None:
    """Добавляет новые колонки к существующей SQLite-базе курсового проекта."""

    if not is_sqlite:
        return

    with engine.begin() as connection:
        columns = connection.exec_driver_sql("PRAGMA table_info(orders)").all()
        names = {row[1] for row in columns}
        if "promo_code" not in names:
            connection.exec_driver_sql(
                "ALTER TABLE orders ADD COLUMN promo_code VARCHAR(50)"
            )
        if "discount_amount" not in names:
            connection.exec_driver_sql(
                "ALTER TABLE orders ADD COLUMN discount_amount NUMERIC(12, 2) "
                "NOT NULL DEFAULT 0"
            )


# Зависимость FastAPI для получения сессии
def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
