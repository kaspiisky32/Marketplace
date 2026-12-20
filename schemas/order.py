
from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
    field_validator,
    computed_field,
)


# ==========================================================
# ОБЩИЕ НАСТРОЙКИ
# ==========================================================

class BaseSchema(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        extra="forbid",
    )


# ==========================================================
# КОРЗИНА
# ==========================================================

class CartItemAdd(BaseSchema):
    """Добавление товара в корзину."""

    product_id: int = Field(
        gt=0,
        description="Идентификатор товара",
    )

    quantity: int = Field(
        default=1,
        ge=1,
        le=100,
        description="Количество товара",
    )


class CartItemUpdate(BaseSchema):
    """Изменение количества товара в корзине."""

    quantity: int = Field(
        ge=1,
        le=100,
        description="Новое количество товара",
    )


class CartProductRead(BaseSchema):
    """Информация о товаре в корзине."""

    id: int
    title: str
    slug: str
    price: Decimal
    discount_percent: Decimal
    discounted_price: Decimal
    image_url: str | None
    stock: int


class CartItemRead(BaseSchema):
    """Отображение отдельной позиции корзины."""

    id: int
    product_id: int
    quantity: int
    product: CartProductRead

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        """Стоимость позиции с учетом скидки."""

        return (
            self.product.discounted_price * self.quantity
        ).quantize(Decimal("0.01"))


class CartRead(BaseSchema):
    """Полное содержимое корзины."""

    items: list[CartItemRead]

    @computed_field
    @property
    def total_quantity(self) -> int:
        """Общее количество товаров."""

        return sum(item.quantity for item in self.items)

    @computed_field
    @property
    def total_price(self) -> Decimal:
        """Общая стоимость корзины."""

        total = sum(
            (item.subtotal for item in self.items),
            Decimal("0.00"),
        )

        return total.quantize(Decimal("0.01"))


# ==========================================================
# ОФОРМЛЕНИЕ ЗАКАЗА
# ==========================================================

class OrderCreate(BaseSchema):
    """Схема оформления нового заказа."""

    address: str = Field(
        min_length=5,
        max_length=500,
        description="Адрес доставки",
    )

    promo_code: str | None = Field(default=None, max_length=50)

    @field_validator("address")
    @classmethod
    def validate_address(cls, value: str) -> str:
        value = " ".join(value.split())

        if len(value) < 5:
            raise ValueError(
                "Адрес доставки должен содержать минимум 5 символов"
            )

        return value


# ==========================================================
# СТАТУСЫ ЗАКАЗОВ
# ==========================================================

OrderStatus = Literal[
    "Новый",
    "Подтверждён",
    "В обработке",
    "Отправлен",
    "Доставлен",
    "Отменён",
]


class OrderStatusUpdate(BaseSchema):
    """Изменение статуса заказа администратором."""

    status: OrderStatus = Field(
        description="Новый статус заказа",
    )


# ==========================================================
# ПОЗИЦИИ ЗАКАЗА
# ==========================================================

class OrderItemRead(BaseSchema):
    """Отдельная позиция оформленного заказа."""

    id: int
    product_id: int
    quantity: int

    # Цена фиксируется на момент покупки
    price: Decimal

    @computed_field
    @property
    def subtotal(self) -> Decimal:
        """Стоимость позиции в заказе."""

        return (
            self.price * self.quantity
        ).quantize(Decimal("0.01"))


# ==========================================================
# ЗАКАЗЫ
# ==========================================================

class OrderRead(BaseSchema):
    """Подробная информация о заказе."""

    id: int

    total: Decimal

    status: OrderStatus

    address: str

    promo_code: str | None = None
    discount_amount: Decimal = Decimal("0.00")

    created_at: datetime
    updated_at: datetime

    items: list[OrderItemRead]

    @computed_field
    @property
    def items_count(self) -> int:
        """Количество единиц товара в заказе."""

        return sum(
            item.quantity for item in self.items
        )


class OrderPage(BaseSchema):
    """Постраничная история заказов."""

    items: list[OrderRead]

    total: int = Field(ge=0)

    page: int = Field(ge=1)

    size: int = Field(ge=1, le=100)

    pages: int = Field(ge=0)
