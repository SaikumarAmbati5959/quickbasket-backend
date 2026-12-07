# QuickBasket Unified DB Schema (consolidated)

Source of truth: merged from `admin_api`, `Customer_Mobile_API`, `customer_web_api` models.
Note: some table names appear in multiple services with **different columns** (marked CONFLICT). Resolve via migrations before production use.

## Table List

| # | Table | Present In | Notes |
|---|---|---|---|
| 1 | `addresses` | admin, mobile, web | CONFLICT: schemas differ across services |
| 2 | `audit_events` | admin |  |
| 3 | `auth_otp_challenges` | mobile |  |
| 4 | `back_in_stock_alerts` | mobile |  |
| 5 | `banners` | mobile, web | CONFLICT: schemas differ across services |
| 6 | `birthdays` | mobile |  |
| 7 | `cart_items` | mobile, web | CONFLICT: schemas differ across services |
| 8 | `carts` | mobile, web | CONFLICT: schemas differ across services |
| 9 | `categories` | admin, mobile, web | CONFLICT: schemas differ across services |
| 10 | `coupon_usages` | mobile |  |
| 11 | `coupons` | web |  |
| 12 | `customer_locations` | web |  |
| 13 | `customers` | admin, web | CONFLICT: schemas differ across services |
| 14 | `devices` | mobile |  |
| 15 | `email_change_tokens` | admin |  |
| 16 | `faqs` | mobile |  |
| 17 | `favourites` | mobile |  |
| 18 | `geo_cache` | mobile |  |
| 19 | `gift_card_attempts` | mobile |  |
| 20 | `gift_cards` | mobile |  |
| 21 | `guest_locations` | web |  |
| 22 | `idempotency_keys` | web |  |
| 23 | `issue_decisions` | admin |  |
| 24 | `issue_history` | admin |  |
| 25 | `issue_notes` | admin, web | CONFLICT: schemas differ across services |
| 26 | `issues` | admin, web | CONFLICT: schemas differ across services |
| 27 | `merchants` | admin |  |
| 28 | `neighbourhoods` | mobile |  |
| 29 | `notification_reads` | admin |  |
| 30 | `notifications` | admin, mobile | CONFLICT: schemas differ across services |
| 31 | `notify_subscriptions` | web |  |
| 32 | `order_fulfillments` | admin |  |
| 33 | `order_interventions` | admin |  |
| 34 | `order_items` | admin, mobile | CONFLICT: schemas differ across services |
| 35 | `order_ratings` | mobile |  |
| 36 | `order_status_history` | admin, mobile | CONFLICT: schemas differ across services |
| 37 | `orders` | admin, mobile, web | CONFLICT: schemas differ across services |
| 38 | `otp_challenges` | web |  |
| 39 | `password_reset_tokens` | admin |  |
| 40 | `payments` | mobile |  |
| 41 | `platform_settings` | admin |  |
| 42 | `product_reviews` | web |  |
| 43 | `product_variants` | mobile |  |
| 44 | `products` | admin, mobile, web | CONFLICT: schemas differ across services |
| 45 | `promotions` | mobile |  |
| 46 | `referrals` | mobile |  |
| 47 | `refresh_sessions` | admin |  |
| 48 | `refresh_tokens` | mobile, web | CONFLICT: schemas differ across services |
| 49 | `refunds` | mobile |  |
| 50 | `rider_complaint_history` | admin |  |
| 51 | `rider_complaints` | admin |  |
| 52 | `rider_locations` | web |  |
| 53 | `riders` | admin |  |
| 54 | `scratch_cards` | mobile |  |
| 55 | `search_query_logs` | mobile |  |
| 56 | `seasonal_kit_items` | mobile |  |
| 57 | `seasonal_kits` | mobile |  |
| 58 | `shopping_lists` | web |  |
| 59 | `store_delivery_zones` | web |  |
| 60 | `store_inventory` | mobile, web | CONFLICT: schemas differ across services |
| 61 | `stores` | mobile, web | CONFLICT: schemas differ across services |
| 62 | `subcategories` | web |  |
| 63 | `support_comments` | admin |  |
| 64 | `support_ticket_history` | admin |  |
| 65 | `support_tickets` | admin, web | CONFLICT: schemas differ across services |
| 66 | `uploads` | mobile |  |
| 67 | `users` | admin, mobile | CONFLICT: schemas differ across services |
| 68 | `wallet_transactions` | mobile |  |
| 69 | `wallets` | mobile |  |

## Table Structures

### `addresses`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True` |
| customer_id | str | `String, ForeignKey("customers.id", ondelete="CASCADE"), nullable=False,` |
| label | str | None | `String(10)` |
| recipient | str | None | `String(60)` |
| phone | str | None | `String(10)` |
| line1 | str | None | `String(255)` |
| line2 | str | None | `String(255)` |
| landmark | str | None | `String(120)` |
| city | str | None | `String(80)` |
| state | str | None | `String(80)` |
| postal_code | str | None | `String(6)` |
| lat | float | None | `Numeric(10, 7)` |
| lng | float | None | `Numeric(10, 7)` |
| place_id | str | None | `String(255)` |
| is_default | bool | None | `Boolean, server_default=text("false"), nullable=True` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| label | str | `String(20)` |
| recipient_name | str | `String(60)` |
| phone | str | `String(13)` |
| address_line1 | str | `String(255)` |
| address_line2 | str | None | `String(255), nullable=True` |
| landmark | str | None | `String(255), nullable=True` |
| city | str | `String(100)` |
| state | str | `String(100)` |
| postal_code | str | `String(6)` |
| country | str | `String(2), default="IN"` |
| latitude | float | None | `Float, nullable=True` |
| longitude | float | None | `Float, nullable=True` |
| door_photo_url | str | None | `String(500), nullable=True` |
| is_default | bool | `Boolean, default=False` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| customer_id | str | `ForeignKey("customers.id", ondelete="CASCADE"` |
| label | str | `String(10), nullable=False` |
| recipient | str | `String(60), nullable=False` |
| phone | str | `String(10), nullable=False` |
| line1 | str | `String(255), nullable=False` |
| city | str | `String(80), nullable=False` |
| state | str | `String(80), nullable=False` |
| postal_code | str | `String(6), nullable=False` |
| is_default | bool | `Boolean, default=False` |

### `audit_events`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| admin_user_id | int | `Integer, ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False,` |
| admin_name | str | `String(100), nullable=False,` |
| action | str | `String(100), nullable=False,` |
| module | str | `String(100), nullable=False,` |
| target_id | str | None | `String(100), nullable=True,` |
| summary | str | `Text, nullable=False,` |
| ip_address | str | None | `String(45), nullable=True,` |
| user_agent | str | None | `Text, nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |
| event_metadata | dict | None | `"metadata", JSON, nullable=True,` |

**Constraints/Indexes:**
- INDEX ("ix_audit_events_admin_user_id", "admin_user_id")
- INDEX ("ix_audit_events_action", "action")
- INDEX ("ix_audit_events_module", "module")
- INDEX ("ix_audit_events_created_at", "created_at")

### `auth_otp_challenges`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| phone | str | `String(13), index=True` |
| otp_hash | str | `String(255)` |
| expires_at | datetime | `DateTime(timezone=True)` |
| attempts | int | `Integer, default=0` |
| consumed | bool | `Boolean, default=False` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `back_in_stock_alerts`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| product_id | str | `ForeignKey("products.id"), index=True` |
| store_id | str | `ForeignKey("stores.id"), index=True` |
| is_active | bool | `Boolean, default=True` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

**Constraints/Indexes:**
- UNIQUE ("user_id", "product_id", "store_id")

### `banners`
**CONFLICT:** defined differently in Customer_Mobile_API, customer_web_api. Variants shown below.

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| image_url | str | `String(500)` |
| action_type | str | `String(40)` |
| action_value | str | `String(255)` |
| sort_order | int | `Integer, default=0` |
| is_active | bool | `Boolean, default=True` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| image_url | str | `String(500), nullable=False` |
| title | str | `String(120), nullable=False` |

### `birthdays`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| name | str | `String(40)` |
| relation | str | `String(20)) # SELF | FAMILY | FRIEND | OTHER day: Mapped[int] = mapped_column(Integer` |
| month | int | `Integer` |
| year | int | None | `Integer, nullable=True` |
| reminder_days_before | int | `Integer, default=1` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `cart_items`
**CONFLICT:** defined differently in Customer_Mobile_API, customer_web_api. Variants shown below.

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| cart_id | str | `ForeignKey("carts.id"), index=True` |
| product_id | str | `ForeignKey("products.id")` |
| variant_id | str | `ForeignKey("product_variants.id")` |
| quantity | int | `Integer` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| cart_id | str | `ForeignKey("carts.id", ondelete="CASCADE"), nullable=False` |
| item_id | str | `String(100), nullable=False` |
| quantity | int | `Integer, nullable=False, default=1` |
| item_snapshot | dict | `JSON, nullable=False` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |
| updated_at | datetime | `DateTime(timezone=True), server_default=func.now(), onupdate=func.now(` |

**Constraints/Indexes:**
- INDEX ("ix_cart_items_cart_id", "cart_id")
- UNIQUE (
            "cart_id",
            "item_id",
            name="uq_cart_item"
        )

### `carts`
**CONFLICT:** defined differently in Customer_Mobile_API, customer_web_api. Variants shown below.

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), unique=True, index=True` |
| store_id | str | None | `ForeignKey("stores.id"), nullable=True` |
| address_id | str | None | `ForeignKey("addresses.id"), nullable=True` |
| coupon_code | str | None | `String(40), nullable=True` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| customer_id | str | `ForeignKey("customers.id", ondelete="CASCADE"), nullable=False` |
| business_module | str | `String(20), default="GROCERY", server_default="GROCERY", nullable=False` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |
| updated_at | datetime | `DateTime(timezone=True), server_default=func.now(), onupdate=func.now(` |

**Constraints/Indexes:**
- INDEX ("ix_carts_customer_id", "customer_id")
- UNIQUE (
            "customer_id",
            "business_module",
            name="uq_cart_customer_module"
        )

### `categories`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| category_id | int | `Integer, primary_key=True, index=True` |
| merchant_id | int | `ForeignKey("merchants.merchant_id", ondelete="CASCADE"), nullable=False, index=True,` |
| parent_category_id | int | None | `ForeignKey("categories.category_id"), nullable=True,` |
| name | str | `String(150), nullable=False` |
| description | str | None | `Text, nullable=True` |
| is_active | bool | `Boolean, default=True, nullable=False` |
| created_at | datetime | `DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False,` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| name | str | `String(120)` |
| slug | str | `String(140), unique=True` |
| image_url | str | None | `String(500), nullable=True` |
| is_active | bool | `Boolean, default=True` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True` |
| name | str | `String(80), nullable=False` |
| sort_order | int | `Integer, default=0` |

**Constraints/Indexes:**
- UNIQUE (
            "merchant_id",
            "category_id",
            name="uq_categories_merchant_category",
        )

### `coupon_usages`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| promotion_id | str | `ForeignKey("promotions.id"), index=True` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| order_id | str | `ForeignKey("orders.id")` |
| used_at | datetime | `DateTime(timezone=True), default=now` |

**Constraints/Indexes:**
- UNIQUE ("promotion_id", "user_id")

### `coupons`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| code | str | `String(30), nullable=False` |
| business_module | str | `String(20), default="GROCERY", server_default="GROCERY", nullable=False` |
| description | str | `String(200), nullable=False` |
| discount_type | str | `String(10), nullable=False` |
| value | Decimal | `Numeric(12, 2), nullable=False` |
| min_order_value | Decimal | `Numeric(12, 2), default=0` |
| starts_at | str | `String(10), nullable=False` |
| ends_at | str | `String(10), nullable=False` |

**Constraints/Indexes:**
- INDEX (
            "ix_coupons_module_code",
            "business_module",
            "code"
        )
- UNIQUE (
            "code",
            "business_module",
            name="uq_coupon_code_module"
        )

### `customer_locations`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| customer_id | str | `ForeignKey("customers.id", ondelete="CASCADE"), primary_key=True` |
| data | dict | `JSON, default=dict` |
| updated_at | datetime | `DateTime(timezone=True), server_default=func.now(), onupdate=func.now(` |

### `customers`
**CONFLICT:** defined differently in admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True` |
| phone | str | `String(15), unique=True, nullable=False` |
| name | str | `String(60), nullable=False` |
| email | str | None | `String(120), nullable=True` |
| created_at | datetime | None | `DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=True,` |
| status | str | `String(20), nullable=False, server_default="ACTIVE",` |
| suspension_reason | str | None | `String(500), nullable=True,` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| phone | str | `String(15), unique=True, nullable=False, index=True` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

### `devices`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | None | `ForeignKey("users.id"), nullable=True, index=True` |
| device_id | str | `String(120), unique=True, index=True` |
| platform | str | `String(20)) # ANDROID | IOS | WEB push_token: Mapped[str] = mapped_column(String(500)` |
| app_version | str | None | `String(30), nullable=True` |
| is_active | bool | `Boolean, default=True` |
| updated_at | datetime | `DateTime(timezone=True), default=now, onupdate=now` |

### `email_change_tokens`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| token_id | int | `Integer, primary_key=True, autoincrement=True,` |
| user_id | int | `ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True,` |
| new_email | str | `String(255), nullable=False, index=True,` |
| token_hash | str | `String(64), nullable=False, unique=True, index=True,` |
| expires_at | datetime | `DateTime(timezone=True), nullable=False,` |
| used_at | datetime | None | `DateTime(timezone=True), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX (
            "ix_email_change_tokens_user_expiry",
            "user_id",
            "expires_at",
        )

### `faqs`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| topic | str | `String(120), index=True` |
| question | str | `String(500)` |
| answer | str | `Text` |
| sort_order | int | `Integer, default=0` |
| is_active | bool | `Boolean, default=True` |

### `favourites`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| product_id | str | `ForeignKey("products.id")` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

**Constraints/Indexes:**
- UNIQUE ("user_id", "product_id")

### `geo_cache`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| rounded_lat | float | `Float, index=True` |
| rounded_lng | float | `Float, index=True` |
| area | str | `String(120)` |
| city | str | `String(100)` |
| pincode | str | `String(10)` |
| formatted | str | `String(300)` |
| serviceable | bool | `Boolean, default=True` |
| expires_at | datetime | `DateTime(timezone=True)` |

**Constraints/Indexes:**
- UNIQUE ("rounded_lat", "rounded_lng")

### `gift_card_attempts`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| attempted_code | str | `String(40)` |
| success | bool | `Boolean, default=False` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `gift_cards`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| code | str | `String(40), unique=True, index=True` |
| amount | float | `Float` |
| is_redeemed | bool | `Boolean, default=False` |
| redeemed_by_user_id | str | None | `ForeignKey("users.id"), nullable=True` |
| redeemed_at | datetime | None | `DateTime(timezone=True), nullable=True` |

### `guest_locations`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| token | str | `String, primary_key=True` |
| data | dict | `JSON, default=dict` |
| expires_at | datetime | `DateTime(timezone=True` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

### `idempotency_keys`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| key | str | `String, primary_key=True` |
| response | dict | `JSON` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

### `issue_decisions`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| decision_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| issue_id | int | `BigInteger, ForeignKey("issues.issue_id", ondelete="CASCADE"), nullable=False,` |
| decision_by | str | `String(30), nullable=False,` |
| decision | str | `String(30), nullable=False,` |
| reason | str | None | `Text, nullable=True,` |
| amount | float | None | `Numeric(12, 2), nullable=True,` |
| decided_by_user_id | int | None | `BigInteger, nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX ("ix_issue_decisions_issue_id", "issue_id")

### `issue_history`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| history_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| issue_id | int | `BigInteger, ForeignKey("issues.issue_id", ondelete="CASCADE"), nullable=False,` |
| previous_status | str | None | `String(30), nullable=True,` |
| new_status | str | None | `String(30), nullable=True,` |
| action | str | `String(50), nullable=False,` |
| description | str | None | `Text, nullable=True,` |
| performed_by | int | `BigInteger, nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX ("ix_issue_history_issue_id", "issue_id")
- INDEX ("ix_issue_history_created_at", "created_at")

### `issue_notes`
**CONFLICT:** defined differently in admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| note_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| issue_id | int | `BigInteger, ForeignKey("issues.issue_id", ondelete="CASCADE"), nullable=False,` |
| note | str | `Text, nullable=False,` |
| created_by | int | `BigInteger, nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| issue_id | str | `ForeignKey("issues.id", ondelete="CASCADE"` |
| note | str | `Text, nullable=False` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

**Constraints/Indexes:**
- INDEX ("ix_issue_notes_issue_id", "issue_id")

### `issues`
**CONFLICT:** defined differently in admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| issue_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| issue_number | str | `String(50), unique=True, nullable=False, index=True,` |
| order_id | int | None | `BigInteger, nullable=True,` |
| customer_id | int | `BigInteger, nullable=False,` |
| merchant_id | int | None | `BigInteger, nullable=True,` |
| issue_type | str | `String(100), nullable=False,` |
| description | str | `Text, nullable=False,` |
| status | str | `String(30), default="open", nullable=False,` |
| merchant_decision | str | None | `String(30), nullable=True,` |
| is_high_value | bool | `Boolean, default=False, nullable=False,` |
| is_duplicate | bool | `Boolean, default=False, nullable=False,` |
| is_repeated_complaint | bool | `Boolean, default=False, nullable=False,` |
| evidence_photos | list | None | `JSONB, nullable=True,` |
| is_escalated | bool | `Boolean, default=False, nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |
| updated_at | datetime | `DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False,` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| order_id | str | `ForeignKey("orders.id", ondelete="CASCADE"` |
| customer_id | str | `ForeignKey("customers.id"` |
| reason | str | `String(50), nullable=False` |
| item_ids | list | `JSON, default=list` |
| attachments | list | `JSON, default=list` |
| status | str | `String(20), default="REQUESTED"` |
| history | list | `JSON, default=list` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

**Constraints/Indexes:**
- INDEX ("ix_issues_order_id", "order_id")
- INDEX ("ix_issues_customer_id", "customer_id")
- INDEX ("ix_issues_merchant_id", "merchant_id")
- INDEX ("ix_issues_status", "status")
- INDEX ("ix_issues_created_at", "created_at")

### `merchants`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| merchant_id | int | `Integer, primary_key=True, index=True` |
| user_id | int | `ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False` |
| merchant_code | str | `String(30), unique=True, nullable=False, index=True` |
| business_name | str | `String(200), nullable=False` |
| owner_name | str | `String(150), nullable=False` |
| city | str | `String(100), nullable=False` |
| status | str | `String(20), default="pending", nullable=False` |
| created_at | datetime | `DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False` |

### `neighbourhoods`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| name | str | `String(120), unique=True` |
| city | str | `String(100)` |
| state | str | `String(100)` |
| postal_code | str | None | `String(6), nullable=True` |
| is_active | bool | `Boolean, default=True` |
| is_serviceable | bool | `Boolean, default=True` |

### `notification_reads`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| read_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| notification_id | int | `BigInteger, ForeignKey("notifications.notification_id", ondelete="CASCADE"), nullable=False,` |
| admin_user_id | int | `Integer, ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False,` |
| read_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX (
            "ix_notification_reads_admin_user_id",
            "admin_user_id",
        )
- UNIQUE (
            "notification_id",
            "admin_user_id",
            name="uq_notification_read_admin",
        )

### `notifications`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| notification_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| title | str | `String(255), nullable=False,` |
| message | str | `Text, nullable=False,` |
| notification_type | str | `String(30), nullable=False,` |
| recipient_id | int | None | `ForeignKey("users.user_id", ondelete="CASCADE"), nullable=True,` |
| target_url | str | None | `String(500), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| type | str | `String(40)` |
| title | str | `String(200)` |
| body | str | `Text` |
| deep_link | str | None | `String(300), nullable=True` |
| read | bool | `Boolean, default=False` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

**Constraints/Indexes:**
- INDEX ("ix_notifications_recipient_id", "recipient_id")
- INDEX ("ix_notifications_type", "notification_type")
- INDEX ("ix_notifications_created_at", "created_at")

### `notify_subscriptions`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| product_id | str | `ForeignKey("products.id"` |
| phone | str | `String(10), nullable=False` |
| channel | str | `String(10), default="SMS"` |
| store_id | str | `String, default="default"` |
| status | str | `String(10), default="ACTIVE"` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

### `order_fulfillments`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| fulfillment_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| order_id | str | `String, nullable=False` |
| merchant_id | int | `BigInteger, nullable=False,` |
| status | str | `String(30), default="placed", nullable=False,` |
| subtotal | Decimal | `Numeric(12, 2), default=Decimal("0.00"), nullable=False,` |
| total_amount | Decimal | `Numeric(12, 2), default=Decimal("0.00"), nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |
| updated_at | datetime | `DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX ("ix_order_fulfillments_order_id", "order_id")
- INDEX ("ix_order_fulfillments_merchant_id", "merchant_id")
- INDEX ("ix_order_fulfillments_status", "status")

### `order_interventions`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| intervention_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| order_id | str | `String, nullable=False` |
| action | str | `String(30), nullable=False,` |
| reason | str | `Text, nullable=False,` |
| amount | Decimal | None | `Numeric(12, 2), nullable=True,` |
| admin_id | int | `BigInteger, nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX ("ix_order_interventions_order_id", "order_id")
- INDEX ("ix_order_interventions_admin_id", "admin_id")
- INDEX ("ix_order_interventions_action", "action")

### `order_items`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| order_item_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| fulfillment_id | int | `BigInteger, ForeignKey("order_fulfillments.fulfillment_id", ondelete="CASCADE"), nullable=False,` |
| product_id | int | `BigInteger, nullable=False,` |
| product_name | str | `String(250), nullable=False,` |
| product_sku | str | None | `String(100), nullable=True,` |
| quantity | int | `Integer, nullable=False,` |
| unit_price | Decimal | `Numeric(12, 2), nullable=False,` |
| total_price | Decimal | `Numeric(12, 2), nullable=False,` |
| product_snapshot | dict | None | `JSONB, nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| order_id | str | `ForeignKey("orders.id"), index=True` |
| product_id | str | `String` |
| variant_id | str | `String` |
| product_name | str | `String(200)` |
| unit | str | `String(50)` |
| unit_price | float | `Float` |
| quantity | int | `Integer` |
| line_total | float | `Float` |

**Constraints/Indexes:**
- INDEX ("ix_order_items_fulfillment_id", "fulfillment_id")
- INDEX ("ix_order_items_product_id", "product_id")

### `order_ratings`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| order_id | str | `ForeignKey("orders.id"), unique=True` |
| user_id | str | `ForeignKey("users.id")` |
| rating | int | `Integer` |
| comment | str | None | `Text, nullable=True` |

### `order_status_history`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| history_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| order_id | str | `String, nullable=False` |
| previous_status | str | None | `String(30), nullable=True,` |
| new_status | str | `String(30), nullable=False,` |
| changed_by | int | None | `BigInteger, nullable=True,` |
| change_reason | str | None | `Text, nullable=True,` |
| changed_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| order_id | str | `ForeignKey("orders.id"), index=True` |
| status | str | `String(30)` |
| note | str | None | `String(255), nullable=True` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

**Constraints/Indexes:**
- INDEX ("ix_order_status_history_order_id", "order_id")
- INDEX ("ix_order_status_history_changed_at", "changed_at")

### `orders`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True` |
| order_number | str | `String(20), unique=True, nullable=False` |
| customer_id | str | `String, nullable=False` |
| store_id | str | None | `String, nullable=True` |
| status | str | None | `String(20), nullable=True` |
| created_at | datetime | None | `DateTime(timezone=True), server_default=text("CURRENT_TIMESTAMP"), nullable=True` |
| total | Decimal | None | `Numeric(12, 2), nullable=True` |
| subtotal | Decimal | None | `Numeric(12, 2), nullable=True` |
| delivery_fee | Decimal | None | `Numeric(12, 2), nullable=True` |
| discount | Decimal | None | `Numeric(12, 2), nullable=True` |
| coupon_code | str | None | `String(30), nullable=True` |
| currency | str | None | `String(3), server_default=text("'INR'"), nullable=True` |
| items_snapshot | dict | list | None | `JSON, nullable=True` |
| delivery_address_snapshot | dict | None | `JSON, nullable=True` |
| payment_session_id | str | None | `String(80), nullable=True` |
| payment_method | str | None | `String(20), nullable=True` |
| status_history | list | dict | None | `JSON, nullable=True` |
| cancellable_until | datetime | None | `DateTime(timezone=True), nullable=True` |
| tracking_available | bool | None | `Boolean, server_default=text("false"), nullable=True` |
| delivery_instructions | dict | list | str | None | `JSON, nullable=True` |
| tip_amount | Decimal | None | `Numeric(12, 2), server_default=text("0"), nullable=True` |
| rated | bool | None | `Boolean, server_default=text("false"), nullable=True` |
| partner_id | str | None | `String, nullable=True` |
| partner_snapshot | dict | None | `JSON, nullable=True` |
| is_demo | bool | None | `Boolean, server_default=text("false"), nullable=True` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| order_number | str | `String(40), unique=True` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| address_id | str | `ForeignKey("addresses.id")` |
| store_id | str | None | `ForeignKey("stores.id"), nullable=True` |
| status | str | `String(30), default="confirmed"` |
| payment_method | str | `String(30), default="cod"` |
| payment_status | str | `String(30), default="pending"` |
| subtotal | float | `Float` |
| discount | float | `Float, default=0` |
| delivery_fee | float | `Float, default=0` |
| tax | float | `Float, default=0` |
| grand_total | float | `Float` |
| promo_code | str | None | `String(40), nullable=True` |
| invoice_url | str | None | `String(500), nullable=True` |
| delivered_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| idempotency_key | str | `String(100), unique=True` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| order_number | str | `String(20), unique=True, nullable=False` |
| customer_id | str | `ForeignKey("customers.id"` |
| store_id | str | `ForeignKey("stores.id"` |
| business_module | str | `String(20), default="GROCERY", server_default="GROCERY", nullable=False` |
| status | str | `String(20), default="PENDING_PAYMENT"` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |
| inventory_reservation_status | str | `String(20), default="NONE", server_default="NONE", nullable=False` |
| total | Decimal | `Numeric(12, 2), nullable=False` |
| subtotal | Decimal | `Numeric(12, 2), nullable=False` |
| delivery_fee | Decimal | `Numeric(12, 2), default=0` |
| discount | Decimal | `Numeric(12, 2), default=0` |
| currency | str | `String(3), default="INR"` |
| items_snapshot | list | `JSON, default=list` |
| delivery_address_snapshot | dict | `JSON, default=dict` |
| status_history | list | `JSON, default=list` |
| tracking_available | bool | `Boolean, default=False` |
| delivery_instructions | list | `JSON, default=list` |
| tip_amount | Decimal | `Numeric(12, 2), default=0` |
| rated | bool | `Boolean, default=False` |
| is_demo | bool | `Boolean, default=False` |

**Constraints/Indexes:**
- INDEX ("ix_orders_customer_id", "customer_id")
- INDEX ("ix_orders_status", "status")
- INDEX ("ix_orders_created_at", "created_at")

### `otp_challenges`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| phone | str | `String(15), nullable=False` |
| otp | str | `String(4), nullable=False` |
| expires_at | datetime | `DateTime(timezone=True), nullable=False` |
| resend_after | datetime | `DateTime(timezone=True), nullable=False` |
| used | bool | `Boolean, default=False` |
| attempts | int | `Integer, default=0` |

### `password_reset_tokens`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| token_id | int | `Integer, primary_key=True, autoincrement=True,` |
| user_id | int | `ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True,` |
| token_hash | str | `String(64), nullable=False, unique=True, index=True,` |
| expires_at | datetime | `DateTime(timezone=True), nullable=False,` |
| used_at | datetime | None | `DateTime(timezone=True), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX (
            "ix_password_reset_tokens_user_expiry",
            "user_id",
            "expires_at",
        )

### `payments`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| order_id | str | `ForeignKey("orders.id"), unique=True` |
| method | str | `String(30)` |
| amount | float | `Float` |
| status | str | `String(30), default="pending"` |
| provider | str | `String(30), default="RAZORPAY"` |
| provider_order_id | str | None | `String(120), nullable=True` |
| provider_payment_id | str | None | `String(120), nullable=True` |
| provider_reference | str | None | `String(120), nullable=True` |
| signature | str | None | `String(255), nullable=True` |
| idempotency_key | str | None | `String(100), unique=True, nullable=True` |
| expires_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `platform_settings`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| setting_id | int | `Integer, primary_key=True, index=True,` |
| setting_key | str | `String(100), unique=True, nullable=False, index=True,` |
| description | str | None | `String(255), nullable=True,` |
| updated_by | int | None | `ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(), nullable=False,` |
| updated_at | datetime | `DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False,` |

**Constraints/Indexes:**
- INDEX ("ix_platform_settings_updated_at", "updated_at")

### `product_reviews`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| product_id | str | `ForeignKey("products.id", ondelete="CASCADE"` |
| customer_id | str | `ForeignKey("customers.id", ondelete="CASCADE"` |
| rating | int | `Integer, nullable=False` |
| comment | str | `Text, nullable=False` |
| verified_purchase | bool | `Boolean, default=True` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

**Constraints/Indexes:**
- INDEX ("ix_product_reviews_product_id", "product_id")
- UNIQUE (
            "product_id",
            "customer_id",
            "order_id",
            name="uq_review_product_customer_order"
        )

### `product_variants`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| product_id | str | `ForeignKey("products.id"), index=True` |
| sku | str | `String(80), unique=True` |
| unit | str | `String(50)` |
| price | float | `Float` |
| mrp | float | `Float` |
| stock | int | `Integer, default=0` |
| max_qty | int | `Integer, default=6` |
| is_active | bool | `Boolean, default=True` |

### `products`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| product_id | int | `Integer, primary_key=True, index=True` |
| merchant_id | int | `ForeignKey("merchants.merchant_id", ondelete="CASCADE"), nullable=False, index=True` |
| category_id | int | `Integer, nullable=False, index=True` |
| product_name | str | `String(200), nullable=False` |
| description | str | None | `Text, nullable=True` |
| sku | str | `String(100), nullable=False` |
| price | Decimal | `Numeric(10, 2), nullable=False` |
| unit | str | `String(30), default="piece", nullable=False` |
| is_active | bool | `Boolean, default=True, nullable=False` |
| created_at | datetime | `DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| category_id | str | `ForeignKey("categories.id"), index=True` |
| name | str | `String(200), index=True` |
| brand | str | None | `String(120), nullable=True` |
| description | str | None | `Text, nullable=True` |
| keywords | str | None | `String(500), nullable=True` |
| synonyms | str | None | `String(500), nullable=True` |
| image_url | str | None | `String(500), nullable=True` |
| season_tag | str | None | `String(20), nullable=True) # SUMMER, MONSOON, WINTER seasonal_tab: Mapped[str | None] = mapped_column(String(40), nullable=True) # e.g. SOUPS is_deal_of_the_day: Mapped[bool] = mapped_column(Boolean, default=False` |
| deal_ends_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| popularity_score | int | `Integer, default=0` |
| is_active | bool | `Boolean, default=True` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| name | str | `String(120), nullable=False` |
| category_id | str | `ForeignKey("categories.id"` |
| selling_price | Decimal | `Numeric(12, 2), nullable=False` |
| mrp | Decimal | `Numeric(12, 2), nullable=False` |
| currency | str | `String(3), default="INR"` |
| unit | str | `String(20), nullable=False` |
| images | list | `JSON, default=list` |
| review_count | int | `Integer, default=0` |
| is_active | bool | `Boolean, default=True` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

**Constraints/Indexes:**
- UNIQUE (
            "merchant_id",
            "sku",
            name="uq_products_merchant_sku"
        )

### `promotions`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| code | str | `String(40), unique=True, index=True` |
| description | str | `String(255)` |
| discount_type | str | `String(20)` |
| value | float | `Float` |
| min_order_value | float | `Float, default=0` |
| max_discount | float | None | `Float, nullable=True` |
| expires_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| first_order_only | bool | `Boolean, default=False` |
| user_id | str | None | `ForeignKey("users.id"), nullable=True` |
| is_active | bool | `Boolean, default=True` |

### `referrals`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| referrer_id | str | `ForeignKey("users.id"), index=True` |
| referee_id | str | `ForeignKey("users.id"), unique=True` |
| status | str | `String(20), default="PENDING") # PENDING | COMPLETED reward_amount: Mapped[float] = mapped_column(Float, default=50.0` |
| created_at | datetime | `DateTime(timezone=True), default=now` |
| completed_at | datetime | None | `DateTime(timezone=True), nullable=True` |

### `refresh_sessions`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| session_id | int | `Integer, primary_key=True, index=True,` |
| user_id | int | `ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True,` |
| token_hash | str | `String(64), nullable=False, unique=True, index=True,` |
| expires_at | datetime | `DateTime(timezone=True), nullable=False,` |
| revoked_at | datetime | None | `DateTime(timezone=True), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), nullable=False,` |
| ip_address | str | None | `String(45), nullable=True,` |
| user_agent | str | None | `String(500), nullable=True,` |

**Constraints/Indexes:**
- INDEX (
            "ix_refresh_sessions_user_expiry",
            "user_id",
            "expires_at",
        )

### `refresh_tokens`
**CONFLICT:** defined differently in Customer_Mobile_API, customer_web_api. Variants shown below.

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| token_hash | str | `String(255), unique=True` |
| expires_at | datetime | `DateTime(timezone=True)` |
| revoked | bool | `Boolean, default=False` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| token | str | `String, primary_key=True` |
| customer_id | str | `ForeignKey("customers.id", ondelete="CASCADE"` |
| expires_at | datetime | `DateTime(timezone=True), nullable=False` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

### `refunds`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| order_id | str | `ForeignKey("orders.id"), index=True` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| amount | float | `Float` |
| method | str | `String(20), default="WALLET") # WALLET | SOURCE status: Mapped[str] = mapped_column(String(20), default="COMPLETED") # INITIATED | PROCESSING | COMPLETED | FAILED reason: Mapped[str] = mapped_column(String(255)` |
| created_at | datetime | `DateTime(timezone=True), default=now` |
| expected_by | datetime | None | `DateTime(timezone=True), nullable=True` |

### `rider_complaint_history`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| history_id | int | `BigInteger, primary_key=True, autoincrement=True` |
| complaint_id | int | `BigInteger, ForeignKey("rider_complaints.complaint_id", ondelete="CASCADE"), nullable=False,` |
| action | str | `String(255), nullable=False` |
| actor_id | int | `Integer, ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False,` |
| actor_name | str | `String(100), nullable=False` |
| reason | str | `Text, nullable=False` |
| previous_rider_status | str | None | `String(30), nullable=True` |
| new_rider_status | str | None | `String(30), nullable=True` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False` |

**Constraints/Indexes:**
- INDEX ("ix_rider_complaint_history_complaint_id", "complaint_id")
- INDEX ("ix_rider_complaint_history_created_at", "created_at")

### `rider_complaints`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| complaint_id | int | `BigInteger, primary_key=True, autoincrement=True` |
| complaint_number | str | `String(50), unique=True, nullable=False, index=True` |
| complaint_type | str | `String(30), nullable=False, default="rider"` |
| rider_id | int | `BigInteger, ForeignKey("riders.rider_id", ondelete="RESTRICT"), nullable=False,` |
| order_id | str | None | `String, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True,` |
| category | str | `String(100), nullable=False` |
| description | str | `Text, nullable=False` |
| status | str | `String(30), nullable=False, default="Pending"` |
| evidence | list | None | `JSONB, nullable=True` |
| resolution_action | str | None | `String(255), nullable=True` |
| admin_note | str | None | `Text, nullable=True` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False` |
| resolved_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| updated_at | datetime | `DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False,` |

**Constraints/Indexes:**
- INDEX ("ix_rider_complaints_rider_id", "rider_id")
- INDEX ("ix_rider_complaints_status", "status")
- INDEX ("ix_rider_complaints_created_at", "created_at")

### `rider_locations`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| order_id | str | `String, nullable=False, index=True` |
| rider_id | str | `String, nullable=False` |
| lat | float | `Float, nullable=False` |
| lng | float | `Float, nullable=False` |
| accuracy | float | `Float` |
| recorded_at | datetime | `DateTime(timezone=True` |
| seq | int | `Integer, nullable=False` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

### `riders`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| rider_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| name | str | `String(150), nullable=False` |
| phone | str | `String(20), nullable=False` |
| vehicle_type | str | `String(50), nullable=False` |
| vehicle_number | str | `String(30), nullable=False` |
| city | str | `String(100), nullable=False` |
| total_deliveries | int | `Integer, nullable=False,` |
| rating | Decimal | `Numeric(3, 2), nullable=False,` |
| status | str | `String(20), nullable=False,` |
| suspension_reason | str | None | `String(500), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), nullable=False,` |
| updated_at | datetime | `DateTime(timezone=True), nullable=False,` |

### `scratch_cards`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| order_id | str | `ForeignKey("orders.id"), index=True` |
| status | str | `String(20), default="UNSCRATCHED") # UNSCRATCHED | SCRATCHED reward_type: Mapped[str] = mapped_column(String(20), default="CASHBACK") # CASHBACK | COUPON reward_value: Mapped[float] = mapped_column(Float, default=15.0` |
| coupon_code | str | None | `String(40), nullable=True` |
| expires_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| scratched_at | datetime | None | `DateTime(timezone=True), nullable=True` |
| idempotency_key | str | None | `String(100), nullable=True` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `search_query_logs`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | None | `ForeignKey("users.id"), nullable=True` |
| store_id | str | `String, index=True` |
| query | str | `String(100), index=True` |
| result_type | str | `String(20)` |
| result_count | int | `Integer, default=0` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `seasonal_kit_items`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| kit_id | str | `ForeignKey("seasonal_kits.id"), index=True` |
| product_id | str | `ForeignKey("products.id")` |
| quantity | int | `Integer, default=1` |

### `seasonal_kits`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| name | str | `String(160)` |
| season_tag | str | `String(20)) # SUMMER, MONSOON, WINTER price: Mapped[float] = mapped_column(Float` |
| is_active | bool | `Boolean, default=True` |

### `shopping_lists`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| customer_id | str | `ForeignKey("customers.id", ondelete="CASCADE"), unique=True` |
| raw_text | str | `Text, default=""` |
| items | list | `JSON, default=list` |
| updated_at | datetime | `DateTime(timezone=True), server_default=func.now(), onupdate=func.now(` |

### `store_delivery_zones`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| store_id | str | `String, ForeignKey("stores.id", ondelete="CASCADE"), nullable=False` |
| name | str | `String(120), nullable=False` |
| boundary | object | `Geometry( geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False ), nullable=False` |
| is_active | bool | `Boolean, default=True, nullable=False` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(), nullable=False` |

**Constraints/Indexes:**
- INDEX (
            "ix_store_delivery_zones_boundary_gist",
            "boundary",
            postgresql_using="gist"
        )
- INDEX (
            "ix_store_delivery_zones_store_id",
            "store_id"
        )

### `store_inventory`
**CONFLICT:** defined differently in Customer_Mobile_API, customer_web_api. Variants shown below.

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| store_id | str | `ForeignKey("stores.id"), index=True` |
| product_id | str | `ForeignKey("products.id"), index=True` |
| variant_id | str | `ForeignKey("product_variants.id"), index=True` |
| price | float | None | `Float, nullable=True` |
| mrp | float | None | `Float, nullable=True` |
| stock | int | `Integer, default=0` |
| max_qty | int | `Integer, default=6` |
| is_active | bool | `Boolean, default=True` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| store_id | str | `ForeignKey("stores.id", ondelete="CASCADE"` |
| product_id | str | `ForeignKey("products.id", ondelete="CASCADE"` |
| available_quantity | int | `Integer, default=0` |

**Constraints/Indexes:**
- UNIQUE ("store_id", "variant_id")

### `stores`
**CONFLICT:** defined differently in Customer_Mobile_API, customer_web_api. Variants shown below.

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| name | str | `String(120)` |
| latitude | float | `Float` |
| longitude | float | `Float` |
| service_radius_km | float | `Float, default=5.0` |
| eta_minutes | int | `Integer, default=12` |
| is_active | bool | `Boolean, default=True` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True` |
| name | str | `String(120), nullable=False` |
| delivery_estimate | str | `String(30), nullable=False` |
| lat | Decimal | `Numeric(10, 7), nullable=False` |
| lng | Decimal | `Numeric(10, 7), nullable=False` |
| delivery_radius_km | Decimal | `Numeric(8, 3), default=4.0` |
| min_order_free_delivery | Decimal | `Numeric(12, 2), default=499.0` |
| delivery_fee | Decimal | `Numeric(12, 2), default=30.0` |
| postal_codes | list | `JSON, default=list` |
| is_open | bool | `Boolean, default=True` |

### `subcategories`
**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True` |
| category_id | str | `ForeignKey("categories.id", ondelete="CASCADE"` |
| name | str | `String(80), nullable=False` |

### `support_comments`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| comment_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| ticket_id | int | `ForeignKey("support_tickets.ticket_id", ondelete="CASCADE"), nullable=False, index=True,` |
| comment | str | `Text, nullable=False,` |
| is_internal | bool | `Boolean, default=False, nullable=False,` |
| created_by | int | None | `ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

### `support_ticket_history`
**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| history_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| ticket_id | int | `ForeignKey("support_tickets.ticket_id", ondelete="CASCADE"), nullable=False, index=True,` |
| previous_status | str | None | `String(30), nullable=True,` |
| new_status | str | None | `String(30), nullable=True,` |
| previous_assignee | int | None | `Integer, nullable=True,` |
| new_assignee | int | None | `Integer, nullable=True,` |
| action | str | `String(50), nullable=False,` |
| description | str | None | `Text, nullable=True,` |
| performed_by | int | `ForeignKey("users.user_id"), nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |

### `support_tickets`
**CONFLICT:** defined differently in admin_api, customer_web_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| ticket_id | int | `BigInteger, primary_key=True, autoincrement=True,` |
| ticket_number | str | `String(50), unique=True, nullable=False, index=True,` |
| customer_id | int | `BigInteger, nullable=False,` |
| order_id | int | None | `BigInteger, nullable=True,` |
| subject | str | `String(255), nullable=False,` |
| category | str | `String(100), nullable=False,` |
| description | str | `Text, nullable=False,` |
| status | str | `String(30), default="open", nullable=False,` |
| priority | str | `String(20), default="medium", nullable=False,` |
| assignee_id | int | None | `ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True,` |
| resolution_note | str | None | `Text, nullable=True,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |
| updated_at | datetime | `DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False,` |
| resolved_at | datetime | None | `DateTime(timezone=True), nullable=True,` |

**Source:** customer_web_api

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=gen_uuid` |
| ticket_number | str | `String(20), unique=True` |
| subject | str | `String(120), nullable=False` |
| category | str | `String(40), nullable=False` |
| message | str | `Text, nullable=False` |
| status | str | `String(20), default="Open"` |
| created_at | datetime | `DateTime(timezone=True), server_default=func.now(` |

**Constraints/Indexes:**
- INDEX ("ix_support_tickets_customer_id", "customer_id")
- INDEX ("ix_support_tickets_order_id", "order_id")
- INDEX ("ix_support_tickets_status", "status")
- INDEX ("ix_support_tickets_priority", "priority")
- INDEX ("ix_support_tickets_created_at", "created_at")

### `uploads`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| purpose | str | `String(40)) # ORDER_ISSUE url: Mapped[str] = mapped_column(String(500)` |
| content_type | str | `String(60)` |
| size_bytes | int | `Integer` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `users`
**CONFLICT:** defined differently in Customer_Mobile_API, admin_api. Variants shown below.

**Source:** admin_api

| Column | Type (hint) | Definition |
|---|---|---|
| user_id | int | `Integer, primary_key=True, index=True,` |
| name | str | `String(100), nullable=False,` |
| email | str | `String(255), unique=True, nullable=False, index=True,` |
| phone | str | None | `String(20), unique=True, nullable=True,` |
| avatar_url | str | None | `String(500), nullable=True,` |
| password_hash | str | `String(255), nullable=False,` |
| role | str | `String(20), nullable=False, index=True,` |
| is_active | bool | `Boolean, default=True, nullable=False,` |
| is_verified | bool | `Boolean, default=False, nullable=False,` |
| created_at | datetime | `DateTime(timezone=True), default=utc_now, nullable=False,` |
| updated_at | datetime | `DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False,` |

**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| name | str | None | `String(60), nullable=True` |
| email | str | None | `String(255), nullable=True` |
| google_sub | str | None | `String(120), unique=True, nullable=True` |
| phone_verified | bool | `Boolean, default=False` |
| timezone | str | `String(64), default="Asia/Kolkata"` |
| cod_refusals_count | int | `Integer, default=0` |
| referral_code | str | None | `String(32), unique=True, nullable=True` |
| referred_by_user_id | str | None | `ForeignKey("users.id"), nullable=True` |
| is_guest | bool | `Boolean, default=False` |
| is_active | bool | `Boolean, default=True` |
| created_at | datetime | `DateTime(timezone=True), default=now` |
| selected_neighbourhood_id | str | None | `ForeignKey("neighbourhoods.id"), nullable=True` |
| phone |  | `String(50), unique=True, nullable=True` |

### `wallet_transactions`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| wallet_id | str | `ForeignKey("wallets.id"), index=True` |
| user_id | str | `ForeignKey("users.id"), index=True` |
| type | str | `String(10)) # CREDIT | DEBIT amount: Mapped[float] = mapped_column(Float` |
| title | str | `String(255)` |
| created_at | datetime | `DateTime(timezone=True), default=now` |

### `wallets`
**Source:** Customer_Mobile_API

| Column | Type (hint) | Definition |
|---|---|---|
| id | str | `String, primary_key=True, default=uid` |
| user_id | str | `ForeignKey("users.id"), unique=True, index=True` |
| balance | float | `Float, default=0.0` |
| expiring_amount | float | `Float, default=0.0` |
| expires_at | datetime | None | `DateTime(timezone=True), nullable=True` |

## Recommended Canonical Consolidation (single DB)

Because the three services evolved separately, use these canonical rules before running one migration set:
- **customers**: one table. Use web/mobile base (`id`, `phone` unique, `name`, `email`, `created_at`) + admin fields `status` (default ACTIVE), `suspension_reason` nullable. Map admin `Customer` and web `Customer` to this.
- **users**: admin `users` = admin/staff accounts (integer `user_id` PK in current code). Mobile also defines a `users` table for consumers. **Do NOT merge.** Keep admin as `admin_users` (or existing `users`) and mobile consumer identity as `mobile_users` or converge mobile to `customers`. Update FKs accordingly in a migration.
- **addresses**: one canonical table. Superset: `id, customer_id/user_id, label, recipient/recipient_name, phone, line1/line2/landmark, city, state, postal_code, country, lat/lng, place_id, door_photo_url, is_default`. Admin model currently maps to `addresses` as `CustomerAddress`.
- **orders**: one canonical superset table (all three define it differently). Include: id/order_number, customer_id, store_id, status, subtotal/delivery_fee/discount/tax/total/currency, items_snapshot JSON, delivery_address_snapshot JSON, payment fields (session/method/status/provider ids), tip/rating/cancellable_until/tracking flags, rider/partner refs, status_history JSON or normalized table, created/updated timestamps.
- **order_items / order_status_history / carts / cart_items / store_inventory / categories / products / stores / banners / notifications / issues / issue_notes / support_tickets / refresh_tokens**: consolidate to superset schemas; keep a single owner per table.
- **Auth/session tables**: keep purpose-specific (`refresh_sessions` admin, `refresh_tokens` web/mobile, `auth_otp_challenges` mobile, `otp_challenges` web, `password_reset_tokens`/`email_change_tokens` admin). They use different semantics.
- **PostGIS**: web uses `geoalchemy2`/Geometry for delivery zones & locations; ensure `CREATE EXTENSION postgis;`.
- **No destructive migration**: do not drop existing tables/columns in prod; use additive Alembic migrations + data backfill.