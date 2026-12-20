
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine, ensure_schema
from app import models  # noqa: F401 — регистрирует модели
from app.routers import (
    auth,
    products,
    cart,
    orders,
    pages,
    commerce,
    movies,
    movie_stats,
)


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Создание таблиц при запуске приложения.
    Base.metadata.create_all(bind=engine)
    ensure_schema()
    yield


app = FastAPI(
    title="Handmade Marketplace API",
    description=(
        "Маркетплейс уникальных изделий ручной работы: "
        "украшения, аксессуары, керамика и авторский декор."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.mount(
    "/static",
    StaticFiles(directory=str(STATIC_DIR), check_dir=True),
    name="static",
)

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(pages.router)
app.include_router(commerce.router)
app.include_router(movies.router)
app.include_router(movie_stats.router)
