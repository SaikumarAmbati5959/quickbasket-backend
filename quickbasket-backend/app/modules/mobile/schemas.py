from typing import Literal, Optional
from pydantic import BaseModel, EmailStr, Field


class OTPRequest(BaseModel):
    phone: str = Field(pattern=r"^(\+91)?[6-9]\d{9}$")


class OTPVerify(BaseModel):
    challenge_id: str
    phone: str = Field(pattern=r"^(\+91)?[6-9]\d{9}$")
    otp: str = Field(pattern=r"^\d{4}$")


class GoogleAuthRequest(BaseModel):
    id_token: str = Field(min_length=1)
    device_id: str = Field(min_length=1)
    platform: Optional[Literal["ANDROID", "IOS", "WEB"]] = None
    guest_token: Optional[str] = None


class ProfileUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    email: Optional[EmailStr] = None


class NeighbourhoodSelect(BaseModel):
    neighbourhood_id: str


class AddressCreate(BaseModel):
    label: Literal["Home", "Work", "Other"] = "Home"
    recipient_name: str = Field(min_length=1, max_length=60)
    phone: str = Field(pattern=r"^(\+91)?[6-9]\d{9}$")
    address_line1: str = Field(min_length=5, max_length=255)
    address_line2: Optional[str] = None
    landmark: Optional[str] = None
    city: str
    state: str
    postal_code: str = Field(pattern=r"^\d{6}$")
    country: str = "IN"
    is_default: bool = False


class AddressUpdate(BaseModel):
    label: Optional[Literal["Home", "Work", "Other"]] = None
    recipient_name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    phone: Optional[str] = None
    address_line1: Optional[str] = Field(default=None, min_length=5)
    address_line2: Optional[str] = None
    landmark: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    postal_code: Optional[str] = Field(default=None, pattern=r"^\d{6}$")
    is_default: Optional[bool] = None


class CartItemCreate(BaseModel):
    product_id: str
    variant_id: str
    quantity: int = Field(ge=1)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=0)


class CartAddressSet(BaseModel):
    address_id: str


class CartCouponApply(BaseModel):
    code: str = Field(min_length=1)


class PromoValidate(BaseModel):
    code: str


class CheckoutQuote(BaseModel):
    address_id: str
    payment_method: Literal["cod", "upi", "card"] = "cod"
    promo_code: Optional[str] = None


class OrderCreate(CheckoutQuote):
    pass


class RatingCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: Optional[str] = Field(default=None, max_length=1000)


class PaymentInitiateRequest(BaseModel):
    order_id: str
    method: Optional[Literal["UPI", "CARD", "NETBANKING"]] = None


class PaymentVerifyRequest(BaseModel):
    provider_payment_id: str = Field(min_length=1)
    signature: str = Field(min_length=1)


class GiftCardRedeemRequest(BaseModel):
    code: str = Field(min_length=1)


class BirthdayCreate(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    relation: Literal["SELF", "FAMILY", "FRIEND", "OTHER"]
    day: int = Field(ge=1, le=31)
    month: int = Field(ge=1, le=12)
    year: Optional[int] = None
    reminder_days_before: int = Field(default=1, ge=0, le=7)


class NotifyMeRequest(BaseModel):
    store_id: str


class DeviceRegisterRequest(BaseModel):
    device_id: str = Field(min_length=1)
    platform: Literal["ANDROID", "IOS", "WEB"]
    push_token: str = Field(min_length=1)
    app_version: Optional[str] = None


class NotificationsReadRequest(BaseModel):
    ids: Optional[list[str]] = None
    all: Optional[bool] = False
