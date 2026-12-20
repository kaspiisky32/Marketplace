
from datetime import datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


# ==========================================================
# КАТЕГОРИИ
# ==========================================================

class CategoryCreate(BaseModel):
    """Схема создания категории."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(
        min_length=2,
        max_length=100,
        description="Название категории",
    )

    slug: str = Field(
        min_length=2,
        max_length=100,
        pattern=r"^[a-z0-9\-]+$",
        description="Уникальный URL-адрес категории",
    )

    description: str = Field(
        default="",
        max_length=2000,
    )

    image_url: str | None = Field(
        default=None,
        max_length=500,
    )

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        value = " ".join(value.split())

        if len(value) < 2:
            raise ValueError("Название категории слишком короткое")

        return value


class CategoryUpdate(BaseModel):
    """Схема редактирования категории."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
    )

    slug: str | None = Field(
        default=None,
        min_length=2,
        max_length=100,
        pattern=r"^[a-z0-9\-]+$",
    )

    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    image_url: str | None = Field(
        default=None,
        max_length=500,
    )

    is_active: bool | None = None


class CategoryRead(BaseModel):
    """Схема отображения категории."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str
    image_url: str | None
    is_active: bool


# ==========================================================
# ТОВАРЫ
# ==========================================================

class ProductCreate(BaseModel):
    """Схема создания товара."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(
        min_length=3,
        max_length=200,
        description="Название товара",
    )

    slug: str = Field(
        min_length=2,
        max_length=220,
        pattern=r"^[a-z0-9\-]+$",
        description="Уникальный URL-адрес товара",
    )

    description: str = Field(
        default="",
        max_length=10000,
    )

    price: Decimal = Field(
        gt=0,
        max_digits=10,
        decimal_places=2,
        description="Цена товара в тенге",
    )

    stock: int = Field(
        default=0,
        ge=0,
        description="Количество товара на складе",
    )

    discount_percent: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
        description="Размер скидки в процентах",
    )

    image_url: str | None = Field(
        default=None,
        max_length=500,
    )

    category_id: int = Field(
        gt=0,
        description="Идентификатор категории",
    )

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        value = " ".join(value.split())

        if len(value) < 3:
            raise ValueError("Название товара должно содержать минимум 3 символа")

        return value

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return None

        parsed = urlsplit(value)

        is_external = (
            parsed.scheme in ("http", "https")
            and bool(parsed.netloc)
        )

        is_local = (
            value.startswith("/")
            and not value.startswith("//")
        )

        if not (is_external or is_local):
            raise ValueError(
                "Укажите корректный HTTP(S) URL или локальный путь изображения"
            )

        return value


class ProductUpdate(BaseModel):
    """Схема редактирования товара."""

    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(
        default=None,
        min_length=3,
        max_length=200,
    )

    slug: str | None = Field(
        default=None,
        min_length=2,
        max_length=220,
        pattern=r"^[a-z0-9\-]+$",
    )

    description: str | None = Field(
        default=None,
        max_length=10000,
    )

    price: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=10,
        decimal_places=2,
    )

    stock: int | None = Field(
        default=None,
        ge=0,
    )

    discount_percent: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    image_url: str | None = Field(
        default=None,
        max_length=500,
    )

    category_id: int | None = Field(
        default=None,
        gt=0,
    )

    is_active: bool | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return value

        value = " ".join(value.split())

        if len(value) < 3:
            raise ValueError("Название товара слишком короткое")

        return value

    @field_validator("image_url")
    @classmethod
    def validate_image_url(cls, value: str | None) -> str | None:
        if value is None or value == "":
            return value

        parsed = urlsplit(value)

        is_external = (
            parsed.scheme in ("http", "https")
            and bool(parsed.netloc)
        )

        is_local = (
            value.startswith("/")
            and not value.startswith("//")
        )

        if not (is_external or is_local):
            raise ValueError("Некорректный адрес изображения")

        return value


class ProductRead(BaseModel):
    """Схема подробного отображения товара."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    slug: str
    description: str

    price: Decimal
    discount_percent: Decimal
    discounted_price: Decimal

    stock: int
    image_url: str | None

    category: CategoryRead

    is_active: bool
    created_at: datetime
    updated_at: datetime


# ==========================================================
# ПОИСК, ФИЛЬТРАЦИЯ И СОРТИРОВКА
# ==========================================================

class ProductFilter(BaseModel):
    """Параметры поиска и фильтрации каталога."""

    model_config = ConfigDict(extra="forbid")

    search: str | None = Field(
        default=None,
        max_length=200,
        description="Поиск товара по названию",
    )

    category_id: int | None = Field(
        default=None,
        gt=0,
    )

    min_price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )

    max_price: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=10,
        decimal_places=2,
    )

    in_stock: bool | None = None

    sort_by: Literal[
        "newest",
        "oldest",
        "price_asc",
        "price_desc",
        "title",
    ] = "newest"

    @field_validator("search")
    @classmethod
    def normalize_search(cls, value: str | None) -> str | None:
        if value is None:
            return None

        value = value.strip()

        return value or None

    @field_validator("max_price")
    @classmethod
    def validate_price_range(
        cls,
        value: Decimal | None,
        info,
    ) -> Decimal | None:
        min_price = info.data.get("min_price")

        if (
            value is not None
            and min_price is not None
            and value < min_price
        ):
            raise ValueError(
                "Максимальная цена не может быть меньше минимальной"
            )

        return value


# ==========================================================
# ПАГИНАЦИЯ
# ==========================================================

class ProductPage(BaseModel):
    """Схема постраничного вывода каталога."""

    items: list[ProductRead]

    total: int = Field(
        ge=0,
        description="Общее количество товаров",
    )

    page: int = Field(
        ge=1,
        description="Текущая страница",
    )

    size: int = Field(
        ge=1,
        le=100,
        description="Количество товаров на странице",
    )

    pages: int = Field(
        ge=0,
        description="Общее количество страниц",
    )
