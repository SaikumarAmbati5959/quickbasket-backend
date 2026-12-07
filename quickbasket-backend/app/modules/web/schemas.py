"""
Pydantic v2 schemas for all request/response models — QuickBasket v1.7
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field, field_validator, EmailStr
import re


# ─── 2. Auth ──────────────────────────────────────────────────────────────────

class ErrorDetail(BaseModel):
    field: Optional[str] = None
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: List[ErrorDetail] = []


class ErrorResponse(BaseModel):
    error: ErrorBody


class OTPRequestIn(BaseModel):
    phone: str = Field(..., description="10-digit mobile, with or without +91")


class OTPRequestOut(BaseModel):
    challengeId: str
    expiresInSeconds: int = 300
    resendAfterSeconds: int = 120
    ok: bool = True


class OTPVerifyIn(BaseModel):
    phone: str
    code: str = Field(..., min_length=4, max_length=4)
    challengeId: str


class CustomerBase(BaseModel):
    id: str
    phone: str
    name: Optional[str] = None
    email: Optional[str] = None


class OTPVerifyOut(BaseModel):
    accessToken: str
    token: str
    refreshToken: str
    phone: str
    customer: CustomerBase


class RefreshIn(BaseModel):
    refreshToken: str


class RefreshOut(BaseModel):
    accessToken: str
    refreshToken: str
    expiresIn: int


class LogoutIn(BaseModel):
    refreshToken: Optional[str] = None


# ─── 3. Storefront / Products ─────────────────────────────────────────────────

class SubcategoryOut(BaseModel):
    id: str
    name: str
    slug: Optional[str] = None


class CategoryOut(BaseModel):
    id: str
    name: str
    slug: Optional[str] = None
    description: Optional[str] = None
    imageUrl: Optional[str] = None
    imageMode: Optional[str] = None
    imagePosition: Optional[str] = None
    subcategories: List[SubcategoryOut] = []


class ProductImageOut(BaseModel):
    url: str
    mode: Optional[str] = None
    position: Optional[str] = None
    alt: Optional[str] = None


class ProductOut(BaseModel):
    id: str
    name: str
    categoryId: str
    categoryName: str
    subcategoryId: Optional[str] = None
    subcategoryName: Optional[str] = None
    price: float
    sellingPrice: float
    mrp: float
    currency: str = "INR"
    unit: str
    availableQuantity: int
    imageUrl: Optional[str] = None
    images: List[Any] = []
    imageAlt: Optional[str] = None
    imageMode: Optional[str] = None
    imagePosition: Optional[str] = None
    badge: Optional[str] = None
    description: Optional[str] = None
    rating: Optional[float] = None
    reviewCount: int = 0


class BannerOut(BaseModel):
    id: str
    imageUrl: str
    title: str
    subtitle: Optional[str] = None
    ctaLink: Optional[str] = None


class StoreOut(BaseModel):
    id: str
    name: str
    tagline: Optional[str] = None
    serviceArea: Optional[str] = None
    deliveryEstimate: str
    location: dict


class StorefrontOut(BaseModel):
    serviceable: bool
    unavailableReason: Optional[str] = None
    store: Optional[StoreOut] = None
    banners: List[BannerOut] = []
    categories: List[CategoryOut] = []
    products: List[ProductOut] = []


class ServiceabilityOut(BaseModel):
    serviceable: bool
    unavailableReason: Optional[str] = None
    store: Optional[dict] = None
    primaryStore: Optional[dict] = None
    servingMerchants: List[dict] = []


class ProductsOut(BaseModel):
    serviceable: bool
    storeId: Optional[str] = None
    items: List[ProductOut]
    nextCursor: Optional[str] = None
    total: int


class ReviewOut(BaseModel):
    id: str
    productId: str
    productName: Optional[str] = None
    orderId: Optional[str] = None
    customerName: str
    rating: int
    title: Optional[str] = None
    comment: str
    createdAt: str
    verifiedPurchase: bool


class ReviewsOut(BaseModel):
    productId: str
    averageRating: float
    totalReviews: int
    ratingCounts: dict
    reviews: List[ReviewOut]


class ReviewIn(BaseModel):
    orderId: str
    rating: int = Field(..., ge=1, le=5)
    comment: str = Field(..., min_length=5, max_length=1000)
    title: Optional[str] = None
    productName: Optional[str] = Field(None, max_length=120)


class ShoppingListMatchIn(BaseModel):
    lines: List[str] = Field(..., min_length=1, max_length=50)
    storeId: Optional[str] = None


# ─── 4. Customer Profile & Address ───────────────────────────────────────────

class ProfileOut(BaseModel):
    id: str
    phone: str
    name: Optional[str] = None
    email: Optional[str] = None
    createdAt: str


class ProfileUpdateIn(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=60)
    email: Optional[str] = None

    @field_validator("email")
    @classmethod
    def validate_email(cls, v):
        if v and not re.match(r'^[^\s@]+@[^\s@]+\.[^\s@]+$', v):
            raise ValueError("Invalid email format.")
        return v


class AddressOut(BaseModel):
    id: str
    label: str
    recipient: str
    phone: str
    line1: str
    line2: Optional[str] = None
    landmark: Optional[str] = None
    city: str
    state: str
    postalCode: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    placeId: Optional[str] = None
    isDefault: bool


class AddressIn(BaseModel):
    label: str = Field(..., pattern="^(Home|Work|Other)$")
    recipient: str = Field(..., min_length=1, max_length=60)
    phone: str
    line1: str = Field(..., min_length=5)
    line2: Optional[str] = None
    landmark: Optional[str] = None
    city: str
    state: str
    postalCode: str = Field(..., pattern=r"^\d{6}$")
    lat: Optional[float] = Field(None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(None, ge=-180.0, le=180.0)
    placeId: Optional[str] = None
    isDefault: bool = False

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        digits = re.sub(r'\D', '', v)
        if len(digits) < 10:
            raise ValueError("10-digit phone required.")
        return digits[-10:]


class AddressPatchIn(BaseModel):
    label: Optional[str] = Field(None, pattern="^(Home|Work|Other)$")
    recipient: Optional[str] = Field(None, min_length=1, max_length=60)
    phone: Optional[str] = None
    line1: Optional[str] = Field(None, min_length=5)
    line2: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    postalCode: Optional[str] = Field(None, pattern=r"^\d{6}$")
    lat: Optional[float] = Field(None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(None, ge=-180.0, le=180.0)
    placeId: Optional[str] = None
    isDefault: Optional[bool] = None


class ShoppingListOut(BaseModel):
    rawText: str
    items: List[dict]
    updatedAt: str


class ShoppingListIn(BaseModel):
    rawText: str = Field(..., max_length=10000)
    items: Optional[List[dict]] = Field(None, max_length=100)


class LocationSetIn(BaseModel):
    addressId: Optional[str] = None
    lat: Optional[float] = Field(None, ge=-90.0, le=90.0)
    lng: Optional[float] = Field(None, ge=-180.0, le=180.0)
    postalCode: Optional[str] = None
    city: Optional[str] = None
    line1: Optional[str] = None
    label: Optional[str] = None


# ─── 5. Coupons, Checkout, Payments, Orders ───────────────────────────────────

class CouponOut(BaseModel):
    code: str
    description: str
    discountType: str
    value: float
    minOrderValue: float
    maxDiscount: Optional[float] = None
    startsAt: str
    endsAt: str


class CartItemIn(BaseModel):
    productId: str
    quantity: int = Field(..., ge=1)


class CouponValidateIn(BaseModel):
    code: str
    storeId: Optional[str] = None
    items: List[CartItemIn]


class CouponValidateOut(BaseModel):
    valid: bool
    code: str
    discountType: Optional[str] = None
    discountAmount: float
    payableSubtotal: Optional[float] = None
    minOrderValue: Optional[float] = None
    reason: Optional[str] = None


class CheckoutIn(BaseModel):
    deliveryAddressId: str
    storeId: Optional[str] = None
    items: List[CartItemIn] = Field(..., min_length=1)
    couponCode: Optional[str] = None
    currency: Optional[str] = "INR"

    # New: Grocery / Restaurant checkout separation
    # Defaults to GROCERY for backward compatibility.
    businessModule: str = Field(
        default="GROCERY",
        pattern="^(GROCERY|RESTAURANT)$",
        description="Business module: GROCERY or RESTAURANT"
    )


class CheckoutOut(BaseModel):
    paymentSessionId: str
    orderId: str
    orderNumber: str
    amount: float
    currency: str
    redirectUrl: Optional[str] = None
    clientSecret: Optional[str] = None
    status: str


class OrderItemOut(BaseModel):
    id: str
    productId: str
    name: str
    price: float
    quantity: int
    unit: str
    imageUrl: Optional[str] = None


class OrderOut(BaseModel):
    id: str
    orderNumber: str
    status: str
    createdAt: str
    total: float
    subtotal: float
    deliveryFee: float
    discount: Optional[float] = None
    items: List[OrderItemOut]
    deliveryAddress: dict
    trackingAvailable: Optional[bool] = None
    statusHistory: Optional[List[dict]] = None
    cancellableUntil: Optional[str] = None


class OrdersListOut(BaseModel):
    items: List[OrderOut]
    nextCursor: Optional[str] = None


class CancelOrderIn(BaseModel):
    reason: str = Field(
        ...,
        pattern="^(ORDERED_BY_MISTAKE|CHANGE_ITEMS|WRONG_ADDRESS|TOO_LONG|OTHER)$"
    )


class CancelOrderOut(BaseModel):
    orderId: str
    status: str
    cancelledAt: str
    reason: str


# ─── 6. Issues & Refunds ──────────────────────────────────────────────────────

class IssueOut(BaseModel):
    id: str
    orderId: str
    reason: str
    description: Optional[str] = None
    status: str
    resolution: Optional[str] = None
    refundAmount: Optional[float] = None
    createdAt: str
    attachments: List[str] = []
    history: List[dict] = []


class RefundResolveIn(BaseModel):
    resolutionType: str = Field(
        ...,
        pattern="^(FULL_REFUND|PARTIAL_REFUND|REPLACEMENT)$"
    )
    refundAmount: Optional[float] = None
    notes: Optional[str] = None


class RefundRejectIn(BaseModel):
    rejectionNote: str = Field(..., min_length=15)


class MerchantNoteIn(BaseModel):
    note: str


# ─── 7. Order Again ───────────────────────────────────────────────────────────

class ReorderItemOut(BaseModel):
    productId: str
    name: str
    sellingPrice: float
    mrp: float
    unit: str
    availableQuantity: int
    inStock: bool
    totalTimesOrdered: int
    lastOrderedAt: str


class ReorderOut(BaseModel):
    availableItems: List[dict]
    unavailableItems: List[dict]


# ─── 8. Notify Me ─────────────────────────────────────────────────────────────

class NotifySubscribeIn(BaseModel):
    productId: str
    phone: str
    channel: str = Field("SMS", pattern="^SMS$")
    storeId: Optional[str] = "default"

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, v):
        digits = re.sub(r'\D', '', v)
        if len(digits) != 10:
            raise ValueError("Exact 10-digit mobile required.")
        return digits


class NotifySubscribeOut(BaseModel):
    subscriptionId: str
    status: str
    productId: str
    phone: str
    channel: str


# ─── 9. Support Ticket ────────────────────────────────────────────────────────

class SupportTicketIn(BaseModel):
    subject: str = Field(..., min_length=1, max_length=120)
    category: str = Field(
        ...,
        pattern="^(Order issue|Payment|Product or quality|Account or address|Other)$"
    )
    orderId: Optional[str] = None
    message: str = Field(..., min_length=10, max_length=2000)


class SupportTicketOut(BaseModel):
    ticket: dict


# ─── 10. Live Tracking ────────────────────────────────────────────────────────

class TrackingOut(BaseModel):
    orderId: str
    isDemo: bool
    status: str
    statusHistory: List[dict]
    placedAt: str
    cancellableUntil: Optional[str] = None
    store: dict
    customer: dict
    partner: Optional[dict] = None
    route: Optional[dict] = None
    eta: Optional[dict] = None
    partnerLocation: Optional[dict] = None
    items: List[dict]
    billing: dict
    paymentMethod: Optional[str] = None
    deliveryInstructions: List[str]
    tipAmount: float
    rated: bool


class CancelStatusOut(BaseModel):
    orderId: str
    status: str
    cancellable: bool
    cancellableUntil: str
    secondsLeft: int


class DeliveryInstructionsIn(BaseModel):
    instructions: List[str] = Field(
        ...,
        description="Allowed: NO_BELL, LEAVE_AT_DOOR, PET_AT_HOME, CALL_ON_ARRIVAL, GUARD"
    )


class TipIn(BaseModel):
    amount: int = Field(..., description="Allowed: 10, 20, 30, 50")


class RatingIn(BaseModel):
    partnerStars: int = Field(..., ge=1, le=5)
    tags: Optional[List[str]] = Field(None, max_length=6)


class RiderLocationIn(BaseModel):
    orderId: str
    riderId: str
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)
    accuracy: float
    heading: Optional[float] = Field(None, ge=0.0, le=360.0)
    speed: Optional[float] = None
    recordedAt: str
    seq: int


class AdvanceStatusIn(BaseModel):
    status: str
    partner: Optional[dict] = None


# ─── 11. Location Management ─────────────────────────────────────────────────

class ReverseGeocodeIn(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lng: float = Field(..., ge=-180.0, le=180.0)


class ServiceabilityCheckIn(BaseModel):
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    postalCode: Optional[str] = None
    city: Optional[str] = None
    storeId: Optional[str] = None


class ValidateLocationIn(BaseModel):
    location: dict
    items: List[dict]


class CategoryOut2(BaseModel):
    id: str
    name: str
    activeProductCount: int
    subcategories: List[dict] = []