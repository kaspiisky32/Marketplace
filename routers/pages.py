import re
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from decimal import Decimal
from datetime import datetime, timezone
from math import ceil

from fastapi import (
    APIRouter,
    Depends,
    Request,
    Form,
    HTTPException,
    Query,
    UploadFile,
    File,
    status,
)
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session, joinedload, selectinload
from sqlalchemy.exc import IntegrityError

from app.database import SessionLocal, get_db
from app.models.order import CartItem, Order, OrderItem
from app.models.product import Category, Product
from app.models.listing_submission import ListingSubmission, SellerProduct
from app.models.user import User
from app.models.commerce import ProductReview, WishlistItem, PromoCode
from app.schemas.user import UserCreate
from app.email_notifications import send_order_confirmation
from app.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_token,
)


router = APIRouter(tags=["Страницы"])

UPLOAD_DIR = Path(__file__).resolve().parents[1] / "static" / "products" / "uploads"
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
}


def _save_product_image(image: UploadFile | None) -> str | None:
    if image is None or not image.filename:
        return None

    if image.content_type not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Разрешены только изображения JPG, PNG или WebP",
        )

    expected_type = image.content_type
    header = image.file.read(12)
    valid_signature = (
        (expected_type == "image/jpeg" and header.startswith(b"\xff\xd8\xff"))
        or (
            expected_type == "image/png"
            and header.startswith(b"\x89PNG\r\n\x1a\n")
        )
        or (
            expected_type == "image/webp"
            and header.startswith(b"RIFF")
            and header[8:12] == b"WEBP"
        )
    )
    if not valid_signature:
        raise HTTPException(
            status_code=400,
            detail="Файл не соответствует формату изображения",
        )

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ALLOWED_IMAGE_TYPES[expected_type]}"
    destination = UPLOAD_DIR / filename
    size = 0

    with destination.open("wb") as output:
        output.write(header)
        size += len(header)
        while chunk := image.file.read(64 * 1024):
            size += len(chunk)
            if size > 5 * 1024 * 1024:
                output.close()
                destination.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=400,
                    detail="Размер изображения не должен превышать 5 МБ",
                )
            output.write(chunk)

    return f"/static/products/uploads/{filename}"


def _stock_unavailable_redirect(product_id: int, requested: int) -> RedirectResponse:
    return RedirectResponse(
        f"/stock-unavailable?product_id={product_id}&requested={requested}&from_cart=1",
        status_code=303,
    )


def _active_promo(db: Session, code: str | None) -> PromoCode | None:
    if not code or not code.strip():
        return None

    promo = db.query(PromoCode).filter(
        PromoCode.code == code.strip().upper(),
        PromoCode.is_active.is_(True),
    ).first()

    if not promo:
        return None

    if promo.max_uses is not None and promo.used_count >= promo.max_uses:
        return None

    if promo.expires_at:
        expires = promo.expires_at
        now = datetime.now(timezone.utc)
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= now:
            return None

    return promo


def _template_notifications(request: Request) -> dict[str, int]:
    token = request.cookies.get("access_token")
    if not token:
        return {"pending_listing_count": 0}

    db = SessionLocal()
    try:
        user = _user_from_cookie(request, db)
        if not user or user.role != "admin":
            return {"pending_listing_count": 0}
        count = (
            db.query(ListingSubmission)
            .filter(ListingSubmission.status == "pending")
            .count()
        )
        return {"pending_listing_count": count}
    finally:
        db.close()


templates = Jinja2Templates(
    directory="app/templates",
    context_processors=[_template_notifications],
)


def _user_from_cookie(request: Request, db: Session) -> User | None:
    """Получает текущего пользователя из JWT-cookie."""

    token = request.cookies.get("access_token")

    if not token:
        return None

    payload = decode_token(token)

    if not payload:
        return None

    try:
        user_id = int(payload.get("sub"))
    except (TypeError, ValueError):
        return None

    if user_id <= 0:
        return None

    user = db.get(User, user_id)

    if not user or not user.is_active:
        return None

    return user


def _redirect_to_login():
    return RedirectResponse("/login", status_code=303)


# =========================================================
# ГЛАВНАЯ СТРАНИЦА И КАТАЛОГ
# =========================================================


@router.get("/", response_class=HTMLResponse)
def home(
    request: Request,
    q: str | None = None,
    category_id: int | None = Query(default=None, ge=0),
    min_price: str | None = Query(default=None),
    max_price: str | None = Query(default=None),
    in_stock: str | None = Query(default=None),
    sort: str = Query(default="newest"),
    page: int = Query(default=1, ge=1),
    db: Session = Depends(get_db),
):
    """Главная страница и каталог товаров."""

    in_stock = (in_stock or "").lower() in ("1", "true", "yes", "on")

    # Преобразуем цены в Decimal, игнорируя пустые строки.
    try:
        min_price_value = (
            Decimal(min_price.strip())
            if min_price and min_price.strip()
            else None
        )
        max_price_value = (
            Decimal(max_price.strip())
            if max_price and max_price.strip()
            else None
        )
    except Exception:
        raise HTTPException(
            status_code=422,
            detail="Введите корректное значение цены",
        )

    if (
        (min_price_value is not None and min_price_value < 0)
        or (max_price_value is not None and max_price_value < 0)
    ):
        raise HTTPException(
            status_code=422,
            detail="Цена не может быть отрицательной",
        )

    if (
        min_price_value is not None
        and max_price_value is not None
        and min_price_value > max_price_value
    ):
        raise HTTPException(
            status_code=422,
            detail="Минимальная цена не может превышать максимальную",
        )

    # Базовый запрос: только активные товары.
    query = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.is_active.is_(True))
    )

    # Поиск по названию.
    if q and q.strip():
        query = query.filter(
            Product.title.ilike(f"%{q.strip()}%")
        )

    # Фильтр категории.
    if category_id is not None and category_id > 0:
        query = query.filter(
            Product.category_id == category_id
        )

    # Расчёт цены со скидкой.
    discounted_price = (
        Product.price * (1 - Product.discount_percent / 100)
    )

    if min_price_value is not None:
        query = query.filter(
            discounted_price >= min_price_value
        )

    if max_price_value is not None:
        query = query.filter(
            discounted_price <= max_price_value
        )

    if in_stock:
        query = query.filter(Product.stock > 0)

    # Количество товаров после фильтрации.
    size = 6
    total = query.count()
    pages = ceil(total / size) if total > 0 else 1

    # Не допускаем перехода на несуществующую страницу.
    if page > pages:
        return RedirectResponse(
            url="/",
            status_code=303,
        )

    # Получаем товары текущей страницы.
    if sort == "price_asc":
        order_by = discounted_price.asc()
    elif sort == "price_desc":
        order_by = discounted_price.desc()
    elif sort == "title":
        order_by = Product.title.asc()
    elif sort == "oldest":
        order_by = Product.created_at.asc()
    else:
        order_by = Product.created_at.desc()

    products = (
        query
        .order_by(order_by, Product.id.desc())
        .offset((page - 1) * size)
        .limit(size)
        .all()
    )

    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True))
        .order_by(Category.name)
        .all()
    )

    user = _user_from_cookie(request, db)
    seller_product_ids = set()
    if user and user.role != "admin":
        seller_product_ids = {
            row[0]
            for row in db.query(SellerProduct.product_id)
            .filter(SellerProduct.user_id == user.id)
            .all()
        }

    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "products": products,
            "categories": categories,
            "user": user,
            "seller_product_ids": seller_product_ids,
            "q": q or "",
            "category_id": category_id or 0,
            "min_price": (
                str(min_price_value)
                if min_price_value is not None
                else ""
            ),
            "max_price": (
                str(max_price_value)
                if max_price_value is not None
                else ""
            ),
            "page": page,
            "pages": pages,
            "in_stock": in_stock,
            "sort": sort,
        },
    )



# =========================================================
# СТРАНИЦА ОТДЕЛЬНОГО ТОВАРА
# =========================================================

@router.get("/product/{pid}", response_class=HTMLResponse)
def product_page(
    pid: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Страница отдельного товара."""

    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.id == pid,
            Product.is_active.is_(True),
        )
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден",
        )

    user = _user_from_cookie(request, db)
    is_seller_product = bool(
        user
        and db.query(SellerProduct.product_id)
        .filter(
            SellerProduct.product_id == product.id,
            SellerProduct.user_id == user.id,
        )
        .first()
    )

    return templates.TemplateResponse(
        "product_detail.html",
        {
            "request": request,
            "product": product,
            "user": user,
            "is_seller_product": is_seller_product,
            "is_wishlist": bool(
                user
                and db.query(WishlistItem.id)
                .filter(WishlistItem.user_id == user.id, WishlistItem.product_id == pid)
                .first()
            ),
            "reviews": db.query(ProductReview)
            .filter(ProductReview.product_id == pid)
            .order_by(ProductReview.created_at.desc())
            .all(),
        },
    )


@router.post("/wishlist/{pid}")
def toggle_wishlist(pid: int, request: Request, db: Session = Depends(get_db)):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()

    product = db.get(Product, pid)
    if not product or not product.is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")

    item = db.query(WishlistItem).filter(
        WishlistItem.user_id == user.id,
        WishlistItem.product_id == pid,
    ).first()
    if item:
        db.delete(item)
    else:
        db.add(WishlistItem(user_id=user.id, product_id=pid))
    db.commit()
    return RedirectResponse(f"/product/{pid}", status_code=303)


@router.get("/wishlist", response_class=HTMLResponse)
def wishlist_page(request: Request, db: Session = Depends(get_db)):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()

    products = (
        db.query(Product)
        .join(WishlistItem, WishlistItem.product_id == Product.id)
        .options(joinedload(Product.category))
        .filter(WishlistItem.user_id == user.id, Product.is_active.is_(True))
        .order_by(WishlistItem.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        "wishlist.html",
        {"request": request, "user": user, "products": products},
    )


@router.post("/product/{pid}/review")
def add_review(
    pid: int,
    request: Request,
    rating: int = Form(..., ge=1, le=5),
    comment: str = Form("", max_length=2000),
    db: Session = Depends(get_db),
):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()
    if not db.get(Product, pid) or not db.get(Product, pid).is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")

    review = db.query(ProductReview).filter(
        ProductReview.user_id == user.id,
        ProductReview.product_id == pid,
    ).first()
    if review:
        review.rating = rating
        review.comment = comment.strip()
    else:
        db.add(ProductReview(
            user_id=user.id,
            product_id=pid,
            rating=rating,
            comment=comment.strip(),
        ))
    db.commit()
    return RedirectResponse(f"/product/{pid}", status_code=303)




# ==================== ПАНЕЛЬ АДМИНИСТРАТОРА ====================
@router.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request, db: Session = Depends(get_db)):
    user = _user_from_cookie(request, db)
    if not user: return _redirect_to_login()
    if user.role != "admin": raise HTTPException(status_code=403, detail="Доступ только для администратора")
    products = db.query(Product).options(joinedload(Product.category)).order_by(Product.id.desc()).all()
    categories = db.query(Category).filter(Category.is_active.is_(True)).order_by(Category.name).all()
    submissions = (
        db.query(ListingSubmission)
        .options(joinedload(ListingSubmission.seller), joinedload(ListingSubmission.category))
        .filter(ListingSubmission.status == "pending")
        .order_by(ListingSubmission.created_at.asc())
        .all()
    )
    return templates.TemplateResponse("admin.html", {"request":request,"user":user,"products":products,"categories":categories,"submissions":submissions})


@router.get("/sell", response_class=HTMLResponse)
def seller_page(request: Request, db: Session = Depends(get_db)):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()
    if user.role == "admin":
        return RedirectResponse("/admin", status_code=303)

    submissions = (
        db.query(ListingSubmission)
        .options(
            joinedload(ListingSubmission.category),
            joinedload(ListingSubmission.published_product).joinedload(
                SellerProduct.product
            ),
        )
        .filter(ListingSubmission.user_id == user.id)
        .order_by(ListingSubmission.created_at.desc())
        .all()
    )
    categories = (
        db.query(Category)
        .filter(Category.is_active.is_(True))
        .order_by(Category.name)
        .all()
    )
    return templates.TemplateResponse(
        "seller.html",
        {
            "request": request,
            "user": user,
            "submissions": submissions,
            "categories": categories,
            "submitted": request.query_params.get("submitted") == "1",
        },
    )


@router.post("/sell")
def submit_listing(
    request: Request,
    title: str = Form(..., min_length=3, max_length=200),
    description: str = Form("", max_length=10000),
    price: Decimal = Form(..., gt=0, le=99999999.99),
    stock: int = Form(..., ge=0),
    category_id: int = Form(...),
    image_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()
    if user.role == "admin":
        raise HTTPException(status_code=403, detail="Администратор не может отправлять заявки продавца")

    category = db.get(Category, category_id)
    if not category or not category.is_active:
        raise HTTPException(status_code=400, detail="Выберите действующую категорию")

    image_url = _save_product_image(image_file)
    db.add(
        ListingSubmission(
            user_id=user.id,
            category_id=category_id,
            title=" ".join(title.split()),
            description=description.strip(),
            price=price,
            stock=stock,
            image_url=image_url,
        )
    )
    db.commit()
    return RedirectResponse("/sell?submitted=1", status_code=303)


@router.post("/admin/listings/{submission_id}/approve")
def approve_listing(
    submission_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Доступ запрещён")

    submission = db.get(ListingSubmission, submission_id)
    if not submission or submission.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже рассмотрена")

    product = Product(
        title=submission.title,
        slug=f"seller-{submission.id}-{uuid.uuid4().hex[:12]}",
        description=submission.description,
        price=submission.price,
        stock=submission.stock,
        category_id=submission.category_id,
        image_url=submission.image_url,
        is_active=True,
    )
    db.add(product)
    db.flush()
    db.add(
        SellerProduct(
            product_id=product.id,
            user_id=submission.user_id,
            submission_id=submission.id,
        )
    )
    submission.status = "approved"
    submission.rejection_reason = None
    db.commit()
    return RedirectResponse("/admin", status_code=303)


@router.post("/admin/listings/{submission_id}/reject")
def reject_listing(
    submission_id: int,
    request: Request,
    reason: str = Form("", max_length=500),
    db: Session = Depends(get_db),
):
    user = _user_from_cookie(request, db)
    if not user:
        return _redirect_to_login()
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Доступ запрещён")

    submission = db.get(ListingSubmission, submission_id)
    if not submission or submission.status != "pending":
        raise HTTPException(status_code=404, detail="Заявка не найдена или уже рассмотрена")

    submission.status = "rejected"
    submission.rejection_reason = reason.strip() or "Заявка не прошла проверку."
    db.commit()
    return RedirectResponse("/admin", status_code=303)

@router.post("/admin/products/create")
def admin_create_product(
    request: Request,
    title: str = Form(..., min_length=2, max_length=200),
    slug: str = Form(..., min_length=2, max_length=220),
    description: str = Form(""),
    price: Decimal = Form(..., gt=0),
    stock: int = Form(..., ge=0),
    category_id: int = Form(...),
    image_url: str = Form(""),
    image_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    user = _user_from_cookie(request, db)
    if not user: return _redirect_to_login()
    if user.role != "admin": raise HTTPException(status_code=403, detail="Доступ запрещён")
    if not db.get(Category, category_id): raise HTTPException(status_code=400, detail="Категория не найдена")
    uploaded_image = _save_product_image(image_file)
    final_image_url = uploaded_image or image_url.strip() or None
    db.add(Product(title=title.strip(),slug=slug.strip(),description=description.strip(),price=price,stock=stock,category_id=category_id,image_url=final_image_url,is_active=True))
    try: db.commit()
    except IntegrityError:
        db.rollback(); raise HTTPException(status_code=409, detail="Такой slug уже используется")
    return RedirectResponse("/admin", status_code=303)

@router.post("/admin/products/{product_id}/delete")
def admin_delete_product(product_id: int, request: Request, db: Session = Depends(get_db)):
    user = _user_from_cookie(request, db)
    if not user: return _redirect_to_login()
    if user.role != "admin": raise HTTPException(status_code=403, detail="Доступ запрещён")
    product=db.get(Product, product_id)
    if product:
        # Мягкое удаление сохраняет историю заказов и ссылки в order_items.
        product.is_active=False; db.commit()
    return RedirectResponse("/admin", status_code=303)

@router.post("/admin/products/{product_id}/update")
def admin_update_product(
    product_id: int,
    request: Request,
    title: str = Form(...),
    price: Decimal = Form(..., gt=0),
    stock: int = Form(..., ge=0),
    description: str = Form(""),
    image_file: UploadFile | None = File(None),
    db: Session = Depends(get_db),
):
    user = _user_from_cookie(request, db)
    if not user: return _redirect_to_login()
    if user.role != "admin": raise HTTPException(status_code=403, detail="Доступ запрещён")
    product=db.get(Product, product_id)
    if not product: raise HTTPException(status_code=404, detail="Товар не найден")
    uploaded_image = _save_product_image(image_file)
    product.title=title.strip(); product.price=price; product.stock=stock; product.description=description.strip()
    if uploaded_image:
        product.image_url = uploaded_image
    db.commit()
    return RedirectResponse("/admin", status_code=303)


# =========================================================
# РЕГИСТРАЦИЯ
# =========================================================

@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    return templates.TemplateResponse(
        "register.html",
        {"request": request},
    )


@router.post("/register")
def register_action(
    request: Request,
    email: str = Form(...),
    full_name: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    """Регистрация пользователя через HTML-форму."""

    try:
        payload = UserCreate(
            email=email,
            full_name=full_name,
            password=password,
        )

    except ValidationError as exc:
        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "; ".join(
                    error["msg"] for error in exc.errors()
                ),
            },
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role="customer",
    )

    db.add(user)

    try:
        db.commit()

    except IntegrityError:
        db.rollback()

        return templates.TemplateResponse(
            "register.html",
            {
                "request": request,
                "error": "Email уже зарегистрирован",
            },
            status_code=status.HTTP_409_CONFLICT,
        )

    return RedirectResponse(
        "/login",
        status_code=303,
    )


# =========================================================
# АВТОРИЗАЦИЯ
# =========================================================

@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    return templates.TemplateResponse(
        "login.html",
        {"request": request},
    )


@router.post("/login")
def login_action(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    """Авторизация через HTML-форму."""

    user = (
        db.query(User)
        .filter(User.email == email.strip().lower())
        .first()
    )

    if not user or not verify_password(
        password,
        user.hashed_password,
    ):
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "Неверный email или пароль",
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        return templates.TemplateResponse(
            "login.html",
            {
                "request": request,
                "error": "Ваш аккаунт заблокирован",
            },
            status_code=status.HTTP_403_FORBIDDEN,
        )

    token = create_access_token(
        {
            "sub": str(user.id),
            "role": user.role,
        }
    )

    response = RedirectResponse(
        "/",
        status_code=303,
    )

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        max_age=86400,
        samesite="lax",
        secure=False,
    )

    return response


# =========================================================
# ВЫХОД ИЗ АККАУНТА
# =========================================================

@router.get("/logout")
def logout():
    """Выход из аккаунта."""

    response = RedirectResponse(
        "/",
        status_code=303,
    )

    response.delete_cookie(
        key="access_token",
        httponly=True,
        samesite="lax",
    )

    return response


@router.post("/language")
def set_language(
    request: Request,
    language: str = Form(...),
):
    if language not in {"ru", "en", "kk"}:
        raise HTTPException(status_code=422, detail="Unsupported language")

    referer = request.headers.get("referer", "/")
    parsed = urlsplit(referer)
    if parsed.netloc and parsed.netloc != request.url.netloc:
        redirect_to = "/"
    elif (
        parsed.path.startswith("/")
        and not parsed.path.startswith("//")
        and "\\" not in parsed.path
    ):
        redirect_to = parsed.path + (f"?{parsed.query}" if parsed.query else "")
    else:
        redirect_to = "/"

    response = RedirectResponse(redirect_to, status_code=303)
    response.set_cookie(
        key="site_language",
        value=language,
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        samesite="lax",
        secure=False,
        path="/",
    )
    return response


# =========================================================
# КОРЗИНА
# =========================================================

@router.get("/cart", response_class=HTMLResponse)
def cart_page(
    request: Request,
    db: Session = Depends(get_db),
):
    """Страница корзины."""

    user = _user_from_cookie(request, db)

    if not user:
        return _redirect_to_login()

    items = (
        db.query(CartItem)
        .options(joinedload(CartItem.product))
        .filter(CartItem.user_id == user.id)
        .all()
    )

    total = sum(
        (
            item.product.discounted_price * item.quantity
            for item in items
            if item.product
        ),
        Decimal("0.00"),
    )

    return templates.TemplateResponse(
        "cart.html",
        {
            "request": request,
            "user": user,
            "items": items,
            "total": total,
        },
    )


@router.post("/cart/add/{pid}")
def cart_add(
    pid: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Добавление товара в корзину."""

    user = _user_from_cookie(request, db)

    if not user:
        return _redirect_to_login()

    product = db.get(Product, pid)

    if not product or not product.is_active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Товар не найден или недоступен",
        )

    item = (
        db.query(CartItem)
        .filter_by(
            user_id=user.id,
            product_id=pid,
        )
        .first()
    )

    current_quantity = item.quantity if item else 0

    if current_quantity + 1 > product.stock:
        return _stock_unavailable_redirect(pid, current_quantity + 1)

    if item:
        item.quantity += 1

    else:
        db.add(
            CartItem(
                user_id=user.id,
                product_id=pid,
                quantity=1,
            )
        )

    db.commit()

    return RedirectResponse(
        "/cart",
        status_code=303,
    )


@router.post("/cart/update/{item_id}")
def cart_update(
    item_id: int,
    request: Request,
    quantity: int = Form(..., ge=1, le=100),
    db: Session = Depends(get_db),
):
    """Изменение количества товара в корзине."""

    user = _user_from_cookie(request, db)

    if not user:
        return _redirect_to_login()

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
        return _stock_unavailable_redirect(item.product_id, quantity)

    if quantity > product.stock:
        return _stock_unavailable_redirect(product.id, quantity)

    item.quantity = quantity
    db.commit()

    return RedirectResponse(
        "/cart",
        status_code=303,
    )


@router.post("/cart/delete/{item_id}")
def cart_delete(
    item_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Удаление позиции из корзины."""

    user = _user_from_cookie(request, db)

    if not user:
        return _redirect_to_login()

    item = (
        db.query(CartItem)
        .filter(
            CartItem.id == item_id,
            CartItem.user_id == user.id,
        )
        .first()
    )

    if item:
        db.delete(item)
        db.commit()

    return RedirectResponse(
        "/cart",
        status_code=303,
    )


@router.get("/stock-unavailable", response_class=HTMLResponse)
def stock_unavailable_page(
    request: Request,
    product_id: int = Query(..., ge=1),
    requested: int = Query(..., ge=1),
    from_cart: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    product = db.get(Product, product_id)
    available = product.stock if product and product.is_active else 0
    return templates.TemplateResponse(
        "stock_unavailable.html",
        {
            "request": request,
            "user": _user_from_cookie(request, db),
            "product": product if product and product.is_active else None,
            "requested": requested,
            "available": available,
            "back_url": "/cart" if from_cart else f"/product/{product_id}",
        },
        status_code=409,
    )


# =========================================================
# ОФОРМЛЕНИЕ ЗАКАЗА
# =========================================================

@router.post("/checkout")
def checkout(
    request: Request,
    address: str = Form(..., min_length=5, max_length=500),
    promo_code: str = Form(default=""),
    cardholder: str = Form(..., min_length=2, max_length=100),
    card_number: str = Form(..., min_length=13, max_length=23),
    card_expiry: str = Form(..., min_length=5, max_length=5),
    card_cvv: str = Form(..., min_length=3, max_length=4),
    db: Session = Depends(get_db),
):
    """Демонстрационная оплата. Реквизиты карты не сохраняются."""

    user = _user_from_cookie(request, db)

    if not user:
        return _redirect_to_login()

    address = " ".join(address.split())

    if len(address) < 5:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Укажите корректный адрес доставки",
        )

    digits = "".join(ch for ch in card_number if ch.isdigit())
    if not (13 <= len(digits) <= 19) or not cardholder.strip() or not card_cvv.isdigit() or len(card_cvv) not in (3, 4):
        raise HTTPException(status_code=422, detail="Проверьте демонстрационные реквизиты карты")
    if not re.fullmatch(r"(0[1-9]|1[0-2])/([0-9]{2})", card_expiry):
        raise HTTPException(status_code=422, detail="Срок действия должен быть в формате MM/YY")

    try:
        promo = _active_promo(db, promo_code)
        if promo_code.strip() and not promo:
            db.rollback()
            raise HTTPException(status_code=400, detail="Промокод недействителен или срок его действия истёк")

        cart = (
            db.query(CartItem)
            .filter(CartItem.user_id == user.id)
            .with_for_update()
            .all()
        )

        if not cart:
            return RedirectResponse(
                "/cart",
                status_code=303,
            )

        order = Order(
            user_id=user.id,
            address=address,
            total=Decimal("0.00"),
            promo_code=promo.code if promo else None,
            discount_amount=Decimal("0.00"),
        )

        db.add(order)
        db.flush()

        total = Decimal("0.00")

        for cart_item in cart:
            product = (
                db.query(Product)
                .filter(Product.id == cart_item.product_id)
                .with_for_update()
                .first()
            )

            if not product or not product.is_active:
                db.rollback()
                return _stock_unavailable_redirect(
                    cart_item.product_id,
                    cart_item.quantity,
                )

            if product.stock < cart_item.quantity:
                db.rollback()
                return _stock_unavailable_redirect(
                    product.id,
                    cart_item.quantity,
                )

            unit_price = product.discounted_price
            total += unit_price * cart_item.quantity

            product.stock -= cart_item.quantity

            db.add(
                OrderItem(
                    order_id=order.id,
                    product_id=product.id,
                    quantity=cart_item.quantity,
                    price=unit_price,
                )
            )

            db.delete(cart_item)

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

    return RedirectResponse(
        "/orders",
        status_code=303,
    )


# =========================================================
# ИСТОРИЯ ЗАКАЗОВ
# =========================================================

@router.get("/orders", response_class=HTMLResponse)
def orders_page(
    request: Request,
    db: Session = Depends(get_db),
):
    """История заказов пользователя."""

    user = _user_from_cookie(request, db)

    if not user:
        return _redirect_to_login()

    orders = (
        db.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
        .all()
    )

    return templates.TemplateResponse(
        "orders.html",
        {
            "request": request,
            "user": user,
            "orders": orders,
        },
    )
