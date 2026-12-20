
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import get_current_user
from app.models.order import CartItem, Order, OrderItem
from app.models.product import Product
from app.models.user import User
from app.models.commerce import PromoCode
from app.schemas.order import OrderCreate, OrderRead
from app.email_notifications import send_order_confirmation
from datetime import datetime, timezone


router = APIRouter(
    prefix="/api/orders",
    tags=["Заказы"],
)


@router.post(
    "",
    response_model=OrderRead,
    status_code=status.HTTP_201_CREATED,
)
def create_order(
    payload: OrderCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Оформление заказа из корзины."""

    try:
        # Получаем корзину пользователя.
        cart = (
            db.query(CartItem)
            .filter(CartItem.user_id == user.id)
            .with_for_update()
            .all()
        )

        if not cart:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Корзина пуста",
            )

        promo = None
        if payload.promo_code:
            promo = db.query(PromoCode).filter(
                PromoCode.code == payload.promo_code.strip().upper(),
                PromoCode.is_active.is_(True),
            ).first()
            if (
                not promo
                or (promo.max_uses is not None and promo.used_count >= promo.max_uses)
                or (
                    promo.expires_at
                    and (
                        promo.expires_at.replace(tzinfo=timezone.utc)
                        if promo.expires_at.tzinfo is None
                        else promo.expires_at
                    ) <= datetime.now(timezone.utc)
                )
            ):
                raise HTTPException(status_code=400, detail="Промокод недействителен")

        order = Order(
            user_id=user.id,
            address=payload.address,
            total=Decimal("0.00"),
            promo_code=promo.code if promo else None,
            discount_amount=Decimal("0.00"),
        )

        db.add(order)
        db.flush()

        total = Decimal("0.00")

        for cart_item in cart:
            # Блокируем строку товара на время проверки и списания.
            product = (
                db.query(Product)
                .filter(Product.id == cart_item.product_id)
                .with_for_update()
                .first()
            )

            if not product or not product.is_active:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Товар с ID {cart_item.product_id} больше недоступен",
                )

            if product.stock < cart_item.quantity:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Недостаточно товара «{product.title}» на складе. "
                        f"Доступно: {product.stock}"
                    ),
                )

            # Используем цену с учётом скидки.
            unit_price = product.discounted_price
            item_total = unit_price * cart_item.quantity

            # Списываем товар со склада.
            product.stock -= cart_item.quantity

            # Сохраняем цену на момент покупки.
            order_item = OrderItem(
                order_id=order.id,
                product_id=product.id,
                quantity=cart_item.quantity,
                price=unit_price,
            )

            db.add(order_item)

            total += item_total

            # Удаляем позицию из корзины.
            db.delete(cart_item)

        discount_amount = Decimal("0.00")
        if promo:
            discount_amount = (
                total * promo.discount_percent / Decimal("100")
            ).quantize(Decimal("0.01"))
            total -= discount_amount
            order.discount_amount = discount_amount
            promo.used_count += 1

        order.total = total.quantize(Decimal("0.01"))

        db.commit()

        try:
            send_order_confirmation(user.email, order.id, order.total)
        except Exception:
            pass

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise

    # Загружаем заказ вместе с его позициями.
    created_order = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.id == order.id)
        .first()
    )

    return created_order


@router.get("", response_model=list[OrderRead])
def list_orders(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """История заказов текущего пользователя."""

    orders = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )

    return orders
