from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_admin, get_current_user
from app.models.commerce import ProductReview, WishlistItem, PromoCode
from app.models.product import Product
from app.models.user import User


router = APIRouter(prefix="/api", tags=["Отзывы, избранное и промокоды"])


@router.get("/products/{product_id}/reviews")
def list_reviews(product_id: int, db: Session = Depends(get_db)):
    return db.query(ProductReview).filter(ProductReview.product_id == product_id).order_by(ProductReview.created_at.desc()).all()


@router.post("/products/{product_id}/reviews", status_code=201)
def create_or_update_review(
    product_id: int,
    rating: int,
    comment: str = "",
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if rating < 1 or rating > 5:
        raise HTTPException(status_code=422, detail="Оценка должна быть от 1 до 5")
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")
    review = db.query(ProductReview).filter(
        ProductReview.user_id == user.id,
        ProductReview.product_id == product_id,
    ).first()
    if review:
        review.rating = rating
        review.comment = comment.strip()
    else:
        review = ProductReview(user_id=user.id, product_id=product_id, rating=rating, comment=comment.strip())
        db.add(review)
    db.commit()
    db.refresh(review)
    return review


@router.get("/wishlist")
def list_wishlist(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return db.query(Product).join(WishlistItem, WishlistItem.product_id == Product.id).filter(
        WishlistItem.user_id == user.id,
        Product.is_active.is_(True),
    ).all()


@router.post("/wishlist/{product_id}", status_code=201)
def add_wishlist(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    product = db.get(Product, product_id)
    if not product or not product.is_active:
        raise HTTPException(status_code=404, detail="Товар не найден")
    item = db.query(WishlistItem).filter(WishlistItem.user_id == user.id, WishlistItem.product_id == product_id).first()
    if not item:
        item = WishlistItem(user_id=user.id, product_id=product_id)
        db.add(item)
        db.commit()
        db.refresh(item)
    return item


@router.delete("/wishlist/{product_id}", status_code=204)
def remove_wishlist(product_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    item = db.query(WishlistItem).filter(WishlistItem.user_id == user.id, WishlistItem.product_id == product_id).first()
    if item:
        db.delete(item)
        db.commit()
    return None


@router.post("/promo-codes", status_code=201)
def create_promo(
    code: str,
    discount_percent: Decimal,
    max_uses: int | None = None,
    expires_at: datetime | None = None,
    db: Session = Depends(get_db),
    _admin: User = Depends(get_current_admin),
):
    code = code.strip().upper()
    if not code or discount_percent < 0 or discount_percent > 100:
        raise HTTPException(status_code=422, detail="Некорректный промокод")
    if db.query(PromoCode).filter(PromoCode.code == code).first():
        raise HTTPException(status_code=409, detail="Промокод уже существует")
    promo = PromoCode(code=code, discount_percent=discount_percent, max_uses=max_uses, expires_at=expires_at)
    db.add(promo)
    db.commit()
    db.refresh(promo)
    return promo
