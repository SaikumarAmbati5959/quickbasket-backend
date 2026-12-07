from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError

from app.modules.mobile.config import settings
from app.modules.mobile.database import Base, engine
from app.modules.mobile.routers import (
    addresses,
    auth,
    cart,
    catalog,
    checkout,
    customer_extras,
    engagement,
    favourites,
    geo,
    home,
    payments,
    search,
    users,
    wallet,
)

app = FastAPI(
    title="Quickbasket Customer APIs",
    version="1.1.0",
    description="QuickBasket customer API.",
    openapi_tags=[
        {"name": "Authentication", "description": "Guest session and Google sign-in"},
        {"name": "Customer profile and service areas", "description": "Neighbourhood selection"},
        {"name": "Address Book & Location Helpers", "description": "Door photo, reverse geocoding, places search"},
        {"name": "Addresses", "description": "Default address selection"},
        {"name": "Home Feed & Catalogue Discovery", "description": "Home feed and seasonal store"},
        {"name": "Catalogue", "description": "Categories and product search"},
        {"name": "Search", "description": "Search suggestions and product search"},
        {"name": "Cart", "description": "Cart operations, delivery address, and coupons"},
        {"name": "Checkout & Payment (App Side)", "description": "Payment initiation, verification, polling, and methods"},
        {"name": "Promotions, checkout and orders", "description": "Promotion, checkout, order payment and rating"},
        {"name": "My Orders & After-Delivery", "description": "Invoices, refunds, and issue uploads"},
        {"name": "Wallet, Rewards, Gift Cards & Referral", "description": "Wallet, scratch cards, gift cards, and referrals"},
        {"name": "Favourites", "description": "Favourite products"},
        {"name": "Birthdays, Favourites & Back-in-Stock Alerts", "description": "Birthdays, customer favourites, and back-in-stock alerts"},
        {"name": "Push Notifications, Support & App Config", "description": "Devices, notifications, app config, and FAQs"},
        {"name": "System", "description": "Health check"},
    ],
)

_routers = [
    auth.router,
    users.router,
    geo.router,
    home.router,
    catalog.router,
    search.router,
    cart.router,
    addresses.router,
    favourites.router,
    payments.router,
    checkout.router,
    wallet.router,
    customer_extras.router,
    engagement.router,
]

api_v1 = APIRouter(prefix="/api/v1")
for r in _routers:
    app.include_router(r)
    api_v1.include_router(r, include_in_schema=False)
app.include_router(api_v1)


@app.on_event("startup")
def startup():
    if settings.environment == "development":
        Base.metadata.create_all(bind=engine)


@app.get("/health", tags=["System"], operation_id="health_check")
def health():
    return {"status": "ok", "service": "quickkart-mobile-api"}


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request, exc):
    return JSONResponse(
        status_code=409,
        content={"error": {"code": "CONFLICT", "message": "A record with these details already exists"}},
    )
