from app.config import settings as _s

class Settings:
    app_name = _s.APP_NAME
    environment = _s.APP_ENV
    database_url = _s.MOBILE_DATABASE_URL
    jwt_secret = _s.MOBILE_JWT_SECRET
    jwt_algorithm = _s.MOBILE_JWT_ALGORITHM
    access_token_minutes = _s.MOBILE_ACCESS_TOKEN_MINUTES
    refresh_token_days = _s.MOBILE_REFRESH_TOKEN_DAYS
    otp_ttl_seconds = _s.OTP_TTL_SECONDS
    otp_resend_seconds = _s.OTP_RESEND_SECONDS
    otp_dev_code = _s.OTP_DEV_CODE
    delivery_fee = _s.DELIVERY_FEE
    handling_fee = _s.HANDLING_FEE
    free_delivery_min = _s.FREE_DELIVERY_MIN
    free_gift_min = _s.FREE_GIFT_MIN
    free_gift_name = _s.FREE_GIFT_NAME
    tax_rate = _s.TAX_RATE
    cod_max_amount = _s.COD_MAX_AMOUNT
    max_cod_refusals = _s.MAX_COD_REFUSALS
    google_client_id = _s.GOOGLE_CLIENT_ID
    razorpay_key_id = _s.RAZORPAY_KEY_ID
    razorpay_key_secret = _s.RAZORPAY_KEY_SECRET
    cdn_base_url = _s.CDN_BASE_URL
    upload_dir = _s.UPLOAD_DIR
    support_phone = _s.SUPPORT_PHONE
    support_whatsapp = _s.SUPPORT_WHATSAPP
    support_email = _s.SUPPORT_EMAIL
    android_min_version = _s.ANDROID_MIN_VERSION
    android_latest_version = _s.ANDROID_LATEST_VERSION
    android_store_url = _s.ANDROID_STORE_URL
    ios_min_version = _s.IOS_MIN_VERSION
    ios_latest_version = _s.IOS_LATEST_VERSION
    ios_store_url = _s.IOS_STORE_URL
    web_min_version = _s.WEB_MIN_VERSION
    web_latest_version = _s.WEB_LATEST_VERSION
    web_store_url = _s.WEB_STORE_URL
    maintenance_active = _s.MAINTENANCE_ACTIVE
    maintenance_message = _s.MAINTENANCE_MESSAGE

settings = Settings()
