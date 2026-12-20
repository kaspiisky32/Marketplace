from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class ListingSubmission(Base):
    """Product listing awaiting an administrator's review."""

    __tablename__ = "listing_submissions"
    __table_args__ = (
        Index("ix_listing_submissions_status", "status"),
        Index("ix_listing_submissions_user_id", "user_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id"),
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    stock: Mapped[int] = mapped_column(Integer, nullable=False)
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    seller = relationship("User")
    category = relationship("Category")
    published_product = relationship(
        "SellerProduct",
        back_populates="submission",
        uselist=False,
        cascade="all, delete-orphan",
    )


class SellerProduct(Base):
    """Ownership record connecting a seller to an approved listing."""

    __tablename__ = "seller_products"
    __table_args__ = (
        Index("ix_seller_products_user_id", "user_id"),
    )

    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    submission_id: Mapped[int] = mapped_column(
        ForeignKey("listing_submissions.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )

    product = relationship("Product")
    submission = relationship(
        "ListingSubmission",
        back_populates="published_product",
    )
