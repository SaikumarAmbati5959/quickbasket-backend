"""
Seed initial QuickBasket data if database is empty.
"""
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.modules.web.models import (
    Store, Category, Subcategory, Product, StoreInventory,
    Banner, Coupon, Customer, Address
)


async def seed_database(db: AsyncSession):
    existing = await db.execute(select(Store).limit(1))
    if existing.scalar_one_or_none():
        return

    # ── Stores ───────────────────────────────────────────────────────────────
    stores = [
        Store(
            id="store-blr-hsr",
            name="QuickBasket HSR Dark Store",
            tagline="Fresh groceries in 15 mins",
            service_area="Bengaluru · 560102",
            delivery_estimate="15–20 min",
            lat=12.9121,
            lng=77.6446,
            delivery_radius_km=4.0,
            min_order_free_delivery=499.0,
            delivery_fee=30.0,
            postal_codes=["560102", "560034", "560001"],
            is_open=True,
        ),
        Store(
            id="store-blr-ind",
            name="QuickBasket Indiranagar",
            tagline="Quick delivery near you",
            service_area="Bengaluru · 560038",
            delivery_estimate="10–15 min",
            lat=12.9784,
            lng=77.6408,
            delivery_radius_km=3.5,
            min_order_free_delivery=399.0,
            delivery_fee=25.0,
            postal_codes=["560038", "560008"],
            is_open=True,
        ),
        Store(
            id="store-ap-gnt",
            name="QuickBasket Guntur Hub",
            tagline="Fresh & fast",
            service_area="Guntur · 522001",
            delivery_estimate="20–25 min",
            lat=16.3067,
            lng=80.4365,
            delivery_radius_km=5.0,
            min_order_free_delivery=299.0,
            delivery_fee=20.0,
            postal_codes=["522001", "522002"],
            is_open=True,
        ),
    ]
    db.add_all(stores)

    # ── Categories & Subcategories ───────────────────────────────────────────
    cats = [
        Category(id="vegetables", name="Fruits & Vegetables", slug="fruits-vegetables",
                 description="Fresh produce daily", sort_order=1),
        Category(id="dairy", name="Dairy & Eggs", slug="dairy-eggs",
                 description="Milk, cheese, eggs and more", sort_order=2),
        Category(id="bakery", name="Bakery", slug="bakery",
                 description="Fresh breads and snacks", sort_order=3),
    ]
    subs = [
        Subcategory(id="fresh-vegetables", category_id="vegetables", name="Fresh Vegetables", slug="fresh-vegetables"),
        Subcategory(id="fresh-fruits", category_id="vegetables", name="Fresh Fruits", slug="fresh-fruits"),
        Subcategory(id="milk", category_id="dairy", name="Milk", slug="milk"),
        Subcategory(id="eggs", category_id="dairy", name="Eggs", slug="eggs"),
        Subcategory(id="bread", category_id="bakery", name="Bread", slug="bread"),
    ]
    db.add_all(cats + subs)

    # ── Products ─────────────────────────────────────────────────────────────
    products = [
        Product(
            id="test-organic-avocados",
            name="Organic Hass Avocado",
            category_id="vegetables",
            subcategory_id="fresh-fruits",
            selling_price=189.0,
            mrp=220.0,
            unit="1 pc",
            image_url="https://cdn.quickbasket.in/products/avocado.jpg",
            image_alt="Organic Hass Avocado",
            badge="Organic",
            description="Premium organic avocados sourced from Coorg farms.",
            rating=4.8,
            review_count=24,
        ),
        Product(
            id="tomatoes",
            name="Tomatoes",
            category_id="vegetables",
            subcategory_id="fresh-vegetables",
            selling_price=32.0,
            mrp=40.0,
            unit="500 g",
            image_url="https://cdn.quickbasket.in/products/tomato.jpg",
            image_alt="Fresh Tomatoes",
            badge="Farm fresh",
            description="Fresh, ripe local tomatoes.",
            rating=4.5,
            review_count=60,
        ),
        Product(
            id="milk-amul",
            name="Amul Taaza Full Cream Milk",
            category_id="dairy",
            subcategory_id="milk",
            selling_price=65.0,
            mrp=68.0,
            unit="1 L",
            image_url="https://cdn.quickbasket.in/products/milk.jpg",
            image_alt="Amul Taaza Milk",
            description="Pasteurised full cream milk.",
            rating=4.9,
            review_count=120,
        ),
        Product(
            id="bread",
            name="Whole wheat loaf",
            category_id="bakery",
            subcategory_id="bread",
            selling_price=45.0,
            mrp=50.0,
            unit="400 g",
            image_url="https://cdn.quickbasket.in/products/bread.jpg",
            image_alt="Whole wheat loaf",
            badge="Best seller",
            description="Freshly baked whole wheat bread.",
            rating=4.4,
            review_count=35,
        ),
    ]
    db.add_all(products)

    # ── Store Inventory ──────────────────────────────────────────────────────
    inventory = [
        StoreInventory(store_id="store-blr-hsr", product_id="test-organic-avocados", available_quantity=25),
        StoreInventory(store_id="store-blr-hsr", product_id="tomatoes", available_quantity=80),
        StoreInventory(store_id="store-blr-hsr", product_id="milk-amul", available_quantity=50),
        StoreInventory(store_id="store-blr-hsr", product_id="bread", available_quantity=12),

        StoreInventory(store_id="store-blr-ind", product_id="test-organic-avocados", available_quantity=15),
        StoreInventory(store_id="store-blr-ind", product_id="tomatoes", available_quantity=60),
        StoreInventory(store_id="store-blr-ind", product_id="milk-amul", available_quantity=40),
        StoreInventory(store_id="store-blr-ind", product_id="bread", available_quantity=12),

        StoreInventory(store_id="store-ap-gnt", product_id="tomatoes", available_quantity=15),
        StoreInventory(store_id="store-ap-gnt", product_id="milk-amul", available_quantity=30),
        StoreInventory(store_id="store-ap-gnt", product_id="bread", available_quantity=10),
    ]
    db.add_all(inventory)

    # ── Banners ──────────────────────────────────────────────────────────────
    banners = [
        Banner(
            id="ban_01",
            image_url="https://cdn.quickbasket.in/banners/fresh-veggies.jpg",
            title="Farm Fresh Vegetables",
            subtitle="Direct from farms in 15 mins",
            cta_link="/category/vegetables",
        ),
        Banner(
            id="ban_02",
            image_url="https://cdn.quickbasket.in/banners/dairy.jpg",
            title="Fresh Dairy Daily",
            subtitle="Delivered cold to your door",
            cta_link="/category/dairy",
        ),
    ]
    db.add_all(banners)

    # ── Coupons ──────────────────────────────────────────────────────────────
    coupons = [
        Coupon(
            code="FRESH10",
            description="10% off on orders above ₹299",
            discount_type="percentage",
            value=10.0,
            min_order_value=299.0,
            max_discount=100.0,
            starts_at="2026-01-01",
            ends_at="2027-12-31",
        ),
        Coupon(
            code="FLAT50",
            description="Flat ₹50 off on orders above ₹499",
            discount_type="flat",
            value=50.0,
            min_order_value=499.0,
            starts_at="2026-01-01",
            ends_at="2027-12-31",
        ),
    ]
    db.add_all(coupons)

    # ── Sample Customer ──────────────────────────────────────────────────────
    cust = Customer(
        id="cust_001",
        phone="+919876543210",
        name="Priya Sharma",
        email="priya@example.com",
    )
    addr = Address(
        id="addr_01",
        customer_id="cust_001",
        label="Home",
        recipient="Priya Sharma",
        phone="9876543210",
        line1="Flat 302, Green Glen Apartments",
        line2="HSR Layout Sector 1",
        landmark="Near BDA Complex",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560102",
        lat=12.9121,
        lng=77.6446,
        place_id="ChIJ_hsr_01",
        is_default=True,
    )
    db.add(cust)
    db.add(addr)

    await db.commit()
    print("✅ Seeded QuickBasket PostgreSQL database.")

