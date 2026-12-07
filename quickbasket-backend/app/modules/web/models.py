
"""
SQLAlchemy ORM Models — QuickBasket (PostgreSQL)
All prices in INR. Timestamps are UTC ISO 8601.
Monetary columns use Numeric(12,2) to avoid floating-point rounding errors.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Optional, List
from geoalchemy2 import Geometry

from sqlalchemy import (
    String, Integer, Float, Boolean, Text,
    ForeignKey, DateTime, JSON, Numeric, Index,
    UniqueConstraint
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.modules.web.database import Base


def gen_uuid() -> str:
    return str(uuid.uuid4())


# ─── Customer ─────────────────────────────────────────────────────────────────

class Customer(Base):
    __tablename__ = "customers"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    phone: Mapped[str] = mapped_column(
        String(15), unique=True, nullable=False, index=True
    )
    name: Mapped[Optional[str]] = mapped_column(String(60))
    email: Mapped[Optional[str]] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    addresses: Mapped[List["Address"]] = relationship(
        "Address", back_populates="customer", cascade="all, delete"
    )
    orders: Mapped[List["Order"]] = relationship(
        "Order", back_populates="customer"
    )
    shopping_list: Mapped[Optional["ShoppingList"]] = relationship(
        "ShoppingList", back_populates="customer", uselist=False
    )
    reviews: Mapped[List["ProductReview"]] = relationship(
        "ProductReview", back_populates="customer"
    )
    support_tickets: Mapped[List["SupportTicket"]] = relationship(
        "SupportTicket", back_populates="customer"
    )
    notify_subs: Mapped[List["NotifySubscription"]] = relationship(
        "NotifySubscription", back_populates="customer"
    )
    refresh_tokens: Mapped[List["RefreshToken"]] = relationship(
        "RefreshToken", back_populates="customer", cascade="all, delete"
    )
    active_location: Mapped[Optional["CustomerLocation"]] = relationship(
        "CustomerLocation",
        back_populates="customer",
        uselist=False,
        cascade="all, delete"
    )


# ─── Refresh Token ────────────────────────────────────────────────────────────

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    token: Mapped[str] = mapped_column(String, primary_key=True)
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="refresh_tokens"
    )


# ─── OTP Challenge ────────────────────────────────────────────────────────────

class OTPChallenge(Base):
    __tablename__ = "otp_challenges"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    phone: Mapped[str] = mapped_column(String(15), nullable=False)
    otp: Mapped[str] = mapped_column(String(4), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    resend_after: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0)


# ─── Address ──────────────────────────────────────────────────────────────────

class Address(Base):
    __tablename__ = "addresses"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE")
    )
    label: Mapped[str] = mapped_column(String(10), nullable=False)
    recipient: Mapped[str] = mapped_column(String(60), nullable=False)
    phone: Mapped[str] = mapped_column(String(10), nullable=False)
    line1: Mapped[str] = mapped_column(String(255), nullable=False)
    line2: Mapped[Optional[str]] = mapped_column(String(255))
    landmark: Mapped[Optional[str]] = mapped_column(String(120))
    city: Mapped[str] = mapped_column(String(80), nullable=False)
    state: Mapped[str] = mapped_column(String(80), nullable=False)
    postal_code: Mapped[str] = mapped_column(String(6), nullable=False)
    lat: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    lng: Mapped[Optional[Decimal]] = mapped_column(Numeric(10, 7))
    place_id: Mapped[Optional[str]] = mapped_column(String(255))
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="addresses"
    )


# ─── Store (Dark Store) ───────────────────────────────────────────────────────

# ─── Store (Dark Store) ───────────────────────────────────────────────────────

class Store(Base):
    __tablename__ = "stores"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    tagline: Mapped[Optional[str]] = mapped_column(String(200))
    service_area: Mapped[Optional[str]] = mapped_column(String(120))
    delivery_estimate: Mapped[str] = mapped_column(
        String(30), nullable=False
    )

    lat: Mapped[Decimal] = mapped_column(
        Numeric(10, 7), nullable=False
    )
    lng: Mapped[Decimal] = mapped_column(
        Numeric(10, 7), nullable=False
    )
    delivery_radius_km: Mapped[Decimal] = mapped_column(
        Numeric(8, 3), default=4.0
    )
    min_order_free_delivery: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=499.0
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=30.0
    )
    postal_codes: Mapped[list] = mapped_column(JSON, default=list)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True)

    inventory: Mapped[List["StoreInventory"]] = relationship(
        "StoreInventory", back_populates="store"
    )
    banners: Mapped[List["Banner"]] = relationship(
        "Banner", back_populates="store"
    )
    zones: Mapped[List["StoreDeliveryZone"]] = relationship(
        "StoreDeliveryZone",
        back_populates="store",
        cascade="all, delete-orphan"
    )


# ─── Store Delivery Zones ────────────────────────────────────────────────────

class StoreDeliveryZone(Base):
    __tablename__ = "store_delivery_zones"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )

    store_id: Mapped[str] = mapped_column(
        String,
        ForeignKey("stores.id", ondelete="CASCADE"),
        nullable=False
    )

    name: Mapped[str] = mapped_column(
        String(120), nullable=False
    )

    boundary: Mapped[object] = mapped_column(
        Geometry(
            geometry_type="MULTIPOLYGON",
            srid=4326,
            spatial_index=False
        ),
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    store: Mapped["Store"] = relationship(
        "Store", back_populates="zones"
    )

    __table_args__ = (
        Index(
            "ix_store_delivery_zones_boundary_gist",
            "boundary",
            postgresql_using="gist"
        ),
        Index(
            "ix_store_delivery_zones_store_id",
            "store_id"
        ),
    )


# ─── Category ────────────────────────────────────────────────────────────────

class Category(Base):
    __tablename__ = "categories"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[Optional[str]] = mapped_column(String(80))
    description: Mapped[Optional[str]] = mapped_column(Text)
    image_url: Mapped[Optional[str]] = mapped_column(String(500))
    image_mode: Mapped[Optional[str]] = mapped_column(String(20))
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    subcategories: Mapped[List["Subcategory"]] = relationship(
        "Subcategory", back_populates="category"
    )
    products: Mapped[List["Product"]] = relationship(
        "Product", back_populates="category"
    )


# ─── Subcategory ─────────────────────────────────────────────────────────────

class Subcategory(Base):
    __tablename__ = "subcategories"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    category_id: Mapped[str] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    slug: Mapped[Optional[str]] = mapped_column(String(80))

    category: Mapped["Category"] = relationship(
        "Category", back_populates="subcategories"
    )
    products: Mapped[List["Product"]] = relationship(
        "Product", back_populates="subcategory"
    )


# ─── Product ─────────────────────────────────────────────────────────────────

class Product(Base):
    __tablename__ = "products"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category_id: Mapped[str] = mapped_column(
        ForeignKey("categories.id")
    )
    subcategory_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("subcategories.id")
    )
    selling_price: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    mrp: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    unit: Mapped[str] = mapped_column(String(20), nullable=False)
    image_url: Mapped[Optional[str]] = mapped_column(String(500))
    image_alt: Mapped[Optional[str]] = mapped_column(String(200))
    image_mode: Mapped[Optional[str]] = mapped_column(String(20))
    images: Mapped[list] = mapped_column(JSON, default=list)
    badge: Mapped[Optional[str]] = mapped_column(String(50))
    description: Mapped[Optional[str]] = mapped_column(Text)
    rating: Mapped[Optional[float]] = mapped_column(Float)
    review_count: Mapped[int] = mapped_column(Integer, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    category: Mapped["Category"] = relationship(
        "Category", back_populates="products"
    )
    subcategory: Mapped[Optional["Subcategory"]] = relationship(
        "Subcategory", back_populates="products"
    )
    inventory: Mapped[List["StoreInventory"]] = relationship(
        "StoreInventory", back_populates="product"
    )
    reviews: Mapped[List["ProductReview"]] = relationship(
        "ProductReview", back_populates="product"
    )


# ─── Store Inventory ─────────────────────────────────────────────────────────

class StoreInventory(Base):
    __tablename__ = "store_inventory"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    store_id: Mapped[str] = mapped_column(
        ForeignKey("stores.id", ondelete="CASCADE")
    )
    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE")
    )
    available_quantity: Mapped[int] = mapped_column(
        Integer, default=0
    )
    store_price: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2)
    )

    store: Mapped["Store"] = relationship(
        "Store", back_populates="inventory"
    )
    product: Mapped["Product"] = relationship(
        "Product", back_populates="inventory"
    )

    __table_args__ = (
        UniqueConstraint(
            "store_id",
            "product_id",
            name="uq_store_inventory_store_product"
        ),
    )


# ─── Banner ──────────────────────────────────────────────────────────────────

class Banner(Base):
    __tablename__ = "banners"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    store_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("stores.id")
    )
    image_url: Mapped[str] = mapped_column(
        String(500), nullable=False
    )
    title: Mapped[str] = mapped_column(
        String(120), nullable=False
    )
    subtitle: Mapped[Optional[str]] = mapped_column(String(200))
    cta_link: Mapped[Optional[str]] = mapped_column(String(500))

    store: Mapped[Optional["Store"]] = relationship(
        "Store", back_populates="banners"
    )


# ─── Product Review ──────────────────────────────────────────────────────────

class ProductReview(Base):
    __tablename__ = "product_reviews"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE")
    )
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE")
    )
    order_id: Mapped[Optional[str]] = mapped_column(String)
    rating: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(100))
    comment: Mapped[str] = mapped_column(Text, nullable=False)
    verified_purchase: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    product: Mapped["Product"] = relationship(
        "Product", back_populates="reviews"
    )
    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="reviews"
    )

    __table_args__ = (
        UniqueConstraint(
            "product_id",
            "customer_id",
            "order_id",
            name="uq_review_product_customer_order"
        ),
        Index("ix_product_reviews_product_id", "product_id"),
    )


# ─── Shopping List ───────────────────────────────────────────────────────────

class ShoppingList(Base):
    __tablename__ = "shopping_lists"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"),
        unique=True
    )
    raw_text: Mapped[str] = mapped_column(Text, default="")
    items: Mapped[list] = mapped_column(JSON, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="shopping_list"
    )


# ─── Coupon ──────────────────────────────────────────────────────────────────

class Coupon(Base):
    __tablename__ = "coupons"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    code: Mapped[str] = mapped_column(
        String(30), nullable=False
    )
    business_module: Mapped[str] = mapped_column(
        String(20),
        default="GROCERY",
        server_default="GROCERY",
        nullable=False
    )
    description: Mapped[str] = mapped_column(
        String(200), nullable=False
    )
    discount_type: Mapped[str] = mapped_column(
        String(10), nullable=False
    )
    value: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    min_order_value: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0
    )
    max_discount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2)
    )
    starts_at: Mapped[str] = mapped_column(
        String(10), nullable=False
    )
    ends_at: Mapped[str] = mapped_column(
        String(10), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "code",
            "business_module",
            name="uq_coupon_code_module"
        ),
        Index(
            "ix_coupons_module_code",
            "business_module",
            "code"
        ),
    )


# ─── Order ───────────────────────────────────────────────────────────────────


# ─── Order ───────────────────────────────────────────────────────────────────

class Order(Base):
    __tablename__ = "orders"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    order_number: Mapped[str] = mapped_column(
        String(20), unique=True, nullable=False
    )
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id")
    )
    store_id: Mapped[str] = mapped_column(
        ForeignKey("stores.id")
    )
    business_module: Mapped[str] = mapped_column(
        String(20),
        default="GROCERY",
        server_default="GROCERY",
        nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20), default="PENDING_PAYMENT"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Payment reservation expiry (10 minutes after checkout)
    payment_expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    # NONE, RESERVED, COMMITTED, RELEASED
    inventory_reservation_status: Mapped[str] = mapped_column(
        String(20),
        default="NONE",
        server_default="NONE",
        nullable=False
    )

    total: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    subtotal: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), nullable=False
    )
    delivery_fee: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0
    )
    discount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0
    )
    coupon_code: Mapped[Optional[str]] = mapped_column(String(30))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    items_snapshot: Mapped[list] = mapped_column(JSON, default=list)
    delivery_address_snapshot: Mapped[dict] = mapped_column(
        JSON, default=dict
    )
    payment_session_id: Mapped[Optional[str]] = mapped_column(
        String(80)
    )
    payment_method: Mapped[Optional[str]] = mapped_column(
        String(20)
    )
    status_history: Mapped[list] = mapped_column(JSON, default=list)
    cancellable_until: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    tracking_available: Mapped[bool] = mapped_column(
        Boolean, default=False
    )
    delivery_instructions: Mapped[list] = mapped_column(
        JSON, default=list
    )
    tip_amount: Mapped[Decimal] = mapped_column(
        Numeric(12, 2), default=0
    )
    rated: Mapped[bool] = mapped_column(Boolean, default=False)
    partner_id: Mapped[Optional[str]] = mapped_column(String)
    partner_snapshot: Mapped[Optional[dict]] = mapped_column(JSON)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)

    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="orders"
    )
    store: Mapped["Store"] = relationship("Store")
    issues: Mapped[List["Issue"]] = relationship(
        "Issue", back_populates="order"
    )

    __table_args__ = (
        Index("ix_orders_customer_id", "customer_id"),
        Index("ix_orders_status", "status"),
        Index("ix_orders_created_at", "created_at"),
        Index("ix_orders_business_module", "business_module"),
        Index(
            "ix_orders_payment_expiry_status",
            "status",
            "payment_expires_at"
        ),
    )

# ─── Module-specific Cart ────────────────────────────────────────────────────

class Cart(Base):
    __tablename__ = "carts"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"),
        nullable=False
    )
    business_module: Mapped[str] = mapped_column(
        String(20),
        default="GROCERY",
        server_default="GROCERY",
        nullable=False
    )
    selected_store_id: Mapped[Optional[str]] = mapped_column(
        String(100)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    items: Mapped[List["CartItem"]] = relationship(
        "CartItem",
        back_populates="cart",
        cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "customer_id",
            "business_module",
            name="uq_cart_customer_module"
        ),
        Index("ix_carts_customer_id", "customer_id"),
    )


# ─── Cart Items ──────────────────────────────────────────────────────────────

class CartItem(Base):
    __tablename__ = "cart_items"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    cart_id: Mapped[str] = mapped_column(
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False
    )
    item_id: Mapped[str] = mapped_column(
        String(100), nullable=False
    )
    quantity: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1
    )
    item_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    cart: Mapped["Cart"] = relationship(
        "Cart", back_populates="items"
    )

    __table_args__ = (
        UniqueConstraint(
            "cart_id",
            "item_id",
            name="uq_cart_item"
        ),
        Index("ix_cart_items_cart_id", "cart_id"),
    )


# ─── Issue (Order Problem Report) ─────────────────────────────────────────────

class Issue(Base):
    __tablename__ = "issues"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    order_id: Mapped[str] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE")
    )
    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id")
    )
    reason: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    item_ids: Mapped[list] = mapped_column(JSON, default=list)
    attachments: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(
        String(20), default="REQUESTED"
    )
    resolution: Mapped[Optional[str]] = mapped_column(String(30))
    refund_amount: Mapped[Optional[Decimal]] = mapped_column(
        Numeric(12, 2)
    )
    history: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    idempotency_key: Mapped[Optional[str]] = mapped_column(
        String(80), unique=True
    )

    order: Mapped["Order"] = relationship(
        "Order", back_populates="issues"
    )
    notes: Mapped[List["IssueNote"]] = relationship(
        "IssueNote", back_populates="issue", cascade="all, delete"
    )


# ─── Issue Note ──────────────────────────────────────────────────────────────

class IssueNote(Base):
    __tablename__ = "issue_notes"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    issue_id: Mapped[str] = mapped_column(
        ForeignKey("issues.id", ondelete="CASCADE")
    )
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    issue: Mapped["Issue"] = relationship(
        "Issue", back_populates="notes"
    )


# ─── Support Ticket ───────────────────────────────────────────────────────────

class SupportTicket(Base):
    __tablename__ = "support_tickets"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    ticket_number: Mapped[str] = mapped_column(
        String(20), unique=True
    )
    customer_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("customers.id")
    )
    subject: Mapped[str] = mapped_column(
        String(120), nullable=False
    )
    category: Mapped[str] = mapped_column(
        String(40), nullable=False
    )
    order_id: Mapped[Optional[str]] = mapped_column(String)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default="Open"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    customer: Mapped[Optional["Customer"]] = relationship(
        "Customer", back_populates="support_tickets"
    )


# ─── Notify Me Subscription ───────────────────────────────────────────────────

class NotifySubscription(Base):
    __tablename__ = "notify_subscriptions"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    customer_id: Mapped[Optional[str]] = mapped_column(
        ForeignKey("customers.id")
    )
    product_id: Mapped[str] = mapped_column(
        ForeignKey("products.id")
    )
    phone: Mapped[str] = mapped_column(String(10), nullable=False)
    channel: Mapped[str] = mapped_column(String(10), default="SMS")
    store_id: Mapped[str] = mapped_column(String, default="default")
    status: Mapped[str] = mapped_column(String(10), default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    customer: Mapped[Optional["Customer"]] = relationship(
        "Customer", back_populates="notify_subs"
    )


# ─── Rider Location ───────────────────────────────────────────────────────────

class RiderLocation(Base):
    __tablename__ = "rider_locations"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=gen_uuid
    )
    order_id: Mapped[str] = mapped_column(
        String, nullable=False, index=True
    )
    rider_id: Mapped[str] = mapped_column(
        String, nullable=False
    )
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lng: Mapped[float] = mapped_column(Float, nullable=False)
    accuracy: Mapped[float] = mapped_column(Float)
    heading: Mapped[Optional[float]] = mapped_column(Float)
    speed: Mapped[Optional[float]] = mapped_column(Float)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# ─── Guest Location ───────────────────────────────────────────────────────────

class GuestLocation(Base):
    __tablename__ = "guest_locations"

    token: Mapped[str] = mapped_column(
        String, primary_key=True
    )
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# ─── Customer Active Location ─────────────────────────────────────────────────

class CustomerLocation(Base):
    __tablename__ = "customer_locations"

    customer_id: Mapped[str] = mapped_column(
        ForeignKey("customers.id", ondelete="CASCADE"),
        primary_key=True
    )
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    customer: Mapped["Customer"] = relationship(
        "Customer", back_populates="active_location"
    )


# ─── Idempotency Key ──────────────────────────────────────────────────────────

class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(
        String, primary_key=True
    )
    response: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
