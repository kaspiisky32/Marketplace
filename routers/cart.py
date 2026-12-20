
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.dependencies import get_current_user
from app.models.order import CartItem
from app.models.product import Product
from app.models.user import User
from app.schemas.order import CartItemAdd, CartItemUpdate, CartItemRead


router = APIRouter(
    prefix="/api/cart",
    tags=["Корзина"],
)


@router.get("", response_model=list[CartItemRead])
def get_cart(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Получение корзины текущего пользователя."""

    items = (
        db.query(CartItem)
        .options(joinedload(CartItem.product))
        .filter(CartItem.user_id == user.id)
        .all()
    )

    return items


@router.post(
    "",
    response_model=CartItemRead,
    status_code=status.HTTP_201_CREATED,
)
def add_to_cart(
    payload: CartItemAdd,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Добавление товара в корзину."""

    product = db.get(Product, payload.product_id)

    if not product or not product.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден или недоступен",
        )

    item = (
        db.query(CartItem)
        .filter(
            CartItem.user_id == user.id,
            CartItem.product_id == payload.product_id,
        )
        .first()
    )

    current_quantity = item.quantity if item else 0
    new_quantity = current_quantity + payload.quantity

    if new_quantity > product.stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Недостаточно товара на складе. Доступно: {product.stock}",
        )

    if item:
        item.quantity = new_quantity
    else:
        item = CartItem(
            user_id=user.id,
            product_id=payload.product_id,
            quantity=payload.quantity,
        )
        db.add(item)

    db.commit()

    # Повторно загружаем позицию вместе с товаром.
    item = (
        db.query(CartItem)
        .options(joinedload(CartItem.product))
        .filter(CartItem.id == item.id)
        .first()
    )

    return item


@router.put("/{item_id}", response_model=CartItemRead)
def update_cart_item(
    item_id: int,
    payload: CartItemUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Изменение количества товара в корзине."""

    item = (
        db.query(CartItem)
        .options(joinedload(CartItem.product))
        .filter(
            CartItem.id == item_id,
            CartItem.user_id == user.id,
        )
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Позиция не найдена",
        )

    product = item.product

    if not product or not product.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар больше недоступен",
        )

    if payload.quantity > product.stock:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Недостаточно товара на складе. Доступно: {product.stock}",
        )

    item.quantity = payload.quantity

    db.commit()

    db.refresh(item)

    return item


@router.delete(
    "/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_cart_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Удаление позиции из корзины."""

    item = (
        db.query(CartItem)
        .filter(
            CartItem.id == item_id,
            CartItem.user_id == user.id,
        )
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Позиция не найдена",
        )

    db.delete(item)
    db.commit()

    return None
