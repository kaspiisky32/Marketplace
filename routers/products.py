
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.dependencies import get_current_admin
from app.models.product import Category, Product
from app.schemas.product import (
    CategoryCreate,
    CategoryUpdate,
    CategoryRead,
    ProductCreate,
    ProductUpdate,
    ProductRead,
    ProductPage,
)


router = APIRouter(
    prefix="/api",
    tags=["Каталог"],
)


# ==================== Категории ====================

@router.get("/categories", response_model=list[CategoryRead])
def list_categories(
    db: Session = Depends(get_db),
):
    """Получение списка активных категорий."""

    return (
        db.query(Category)
        .filter(Category.is_active.is_(True))
        .order_by(Category.name)
        .all()
    )


@router.post(
    "/categories",
    response_model=CategoryRead,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: CategoryCreate,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """Создание категории (только администратор)."""

    category = Category(**payload.model_dump())

    db.add(category)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Категория с таким slug уже существует",
        )

    db.refresh(category)
    return category


@router.put("/categories/{cat_id}", response_model=CategoryRead)
def update_category(
    cat_id: int,
    payload: CategoryUpdate,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """Обновление категории."""

    category = db.get(Category, cat_id)

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Категория не найдена",
        )

    updates = payload.model_dump(exclude_unset=True)

    for field, value in updates.items():
        setattr(category, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Категория с таким slug уже существует",
        )

    db.refresh(category)
    return category


@router.delete(
    "/categories/{cat_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_category(
    cat_id: int,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """Мягкое удаление категории."""

    category = db.get(Category, cat_id)

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Категория не найдена",
        )

    # Не удаляем запись физически, чтобы не нарушить связи.
    category.is_active = False

    db.commit()

    return None


# ==================== Товары ====================

@router.get("/products", response_model=ProductPage)
def list_products(
    db: Session = Depends(get_db),
    q: str | None = Query(
        default=None,
        description="Поиск по названию и описанию",
    ),
    category_id: int | None = Query(default=None, ge=0),
    min_price: Decimal | None = Query(default=None, ge=0),
    max_price: Decimal | None = Query(default=None, ge=0),
    in_stock: bool = Query(default=False),
    sort_by: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=9, ge=1, le=50),
):
    """Публичный каталог с поиском, фильтрами и пагинацией."""

    if (
        min_price is not None
        and max_price is not None
        and min_price > max_price
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Минимальная цена не может превышать максимальную",
        )

    query = (
        db.query(Product)
        .join(Category, Product.category_id == Category.id)
        .options(joinedload(Product.category))
        .filter(
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
    )

    if q and q.strip():
        search = f"%{q.strip()}%"

        query = query.filter(
            or_(
                Product.title.ilike(search),
                Product.description.ilike(search),
            )
        )

    if category_id is not None:
        query = query.where(Product.category_id == category_id)
       

    # Цена с учётом скидки.
    discounted_price = (
        Product.price
        * (Decimal("1.00") - Product.discount_percent / Decimal("100.00"))
    )

    if min_price is not None:
        query = query.filter(discounted_price >= min_price)

    if max_price is not None:
        query = query.filter(discounted_price <= max_price)

    if in_stock:
        query = query.filter(Product.stock > 0)

    total = query.count()

    if sort_by == "price_asc":
        order_by = discounted_price.asc()
    elif sort_by == "price_desc":
        order_by = discounted_price.desc()
    elif sort_by == "title":
        order_by = Product.title.asc()
    elif sort_by == "oldest":
        order_by = Product.created_at.asc()
    else:
        order_by = Product.created_at.desc()

    items = (
        query
        .order_by(order_by)
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    return ProductPage(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=(total + size - 1) // size,
    )


@router.get("/products/{product_id}", response_model=ProductRead)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
):
    """Получение информации об одном активном товаре."""

    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .join(Category, Product.category_id == Category.id)
        .filter(
            Product.id == product_id,
            Product.is_active.is_(True),
            Category.is_active.is_(True),
        )
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден",
        )

    return product


@router.post(
    "/products",
    response_model=ProductRead,
    status_code=status.HTTP_201_CREATED,
)
def create_product(
    payload: ProductCreate,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """Создание товара (только администратор)."""

    category = db.get(Category, payload.category_id)

    if not category or not category.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Категория не найдена или неактивна",
        )

    product = Product(**payload.model_dump())

    db.add(product)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Товар с таким slug уже существует",
        )

    db.refresh(product)

    return (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product.id)
        .first()
    )


@router.put("/products/{product_id}", response_model=ProductRead)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """Обновление товара (только администратор)."""

    product = db.get(Product, product_id)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден",
        )

    updates = payload.model_dump(exclude_unset=True)

    if "category_id" in updates:
        category_id = updates["category_id"]

        category = db.get(Category, category_id) if category_id else None

        if not category or not category.is_active:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Категория не найдена или неактивна",
            )

    for field, value in updates.items():
        setattr(product, field, value)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Товар с таким slug уже существует",
        )

    db.refresh(product)

    return (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product.id)
        .first()
    )


@router.delete(
    "/products/{product_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    _admin=Depends(get_current_admin),
):
    """Мягкое удаление товара (только администратор)."""

    product = db.get(Product, product_id)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден",
        )

    # Сохраняем товар для истории заказов.
    product.is_active = False

    db.commit()

    return None
