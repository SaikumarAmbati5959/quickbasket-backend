from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    APP_NAME: str = "QuickBasket Unified API"
    APP_ENV: str = "development"
    DEBUG: bool = True
    API_V1_PREFIX: str = "/api/v1"

    # Admin (sync) DB / auth
    ADMIN_DATABASE_URL: str = "postgresql+psycopg://user:password@localhost:5432/quickbasket_db"
    JWT_SECRET_KEY: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Admin SMTP / password reset
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""
    SMTP_USE_TLS: bool = True
    PASSWORD_RESET_TOKEN_EXPIRE_MINUTES: int = 15
    PASSWORD_RESET_URL: str = "http://localhost:3000/reset-password"
    EMAIL_CHANGE_TOKEN_EXPIRE_MINUTES: int = 15
    EMAIL_CHANGE_VERIFICATION_URL: str = "http://localhost:3000/verify-email-change"

    # Mobile (sync) DB / auth
    MOBILE_DATABASE_URL: str = "postgresql+psycopg://user:password@localhost:5432/quickbasket_db"
    MOBILE_JWT_SECRET: str = "change-me-mobile"
    MOBILE_JWT_ALGORITHM: str = "HS256"
    MOBILE_ACCESS_TOKEN_MINUTES: int = 60
    MOBILE_REFRESH_TOKEN_DAYS: int = 30
    OTP_TTL_SECONDS: int = 300
    OTP_RESEND_SECONDS: int = 120
    OTP_DEV_CODE: str = "1234"
    DELIVERY_FEE: float = 15.0
    HANDLING_FEE: float = 4.0
    FREE_DELIVERY_MIN: float = 199.0
    FREE_GIFT_MIN: float = 499.0
    FREE_GIFT_NAME: str = "Gajar Halwa Kit"
    TAX_RATE: float = 0.0
    COD_MAX_AMOUNT: float = 5000.0
    MAX_COD_REFUSALS: int = 3
    GOOGLE_CLIENT_ID: str = ""
    RAZORPAY_KEY_ID: str = "rzp_live_xxx"
    RAZORPAY_KEY_SECRET: str = "dev_razorpay_secret"
    CDN_BASE_URL: str = "https://cdn.quickbasket.in"
    UPLOAD_DIR: str = "uploads"
    SUPPORT_PHONE: str = "+914000000000"
    SUPPORT_WHATSAPP: str = "+919000000000"
    SUPPORT_EMAIL: str = "help@quickbasket.in"
    ANDROID_MIN_VERSION: str = "1.0.0"
    ANDROID_LATEST_VERSION: str = "1.0.2"
    ANDROID_STORE_URL: str = "https://play.google.com/store/apps/details?id=in.quickbasket.app"
    IOS_MIN_VERSION: str = "1.0.0"
    IOS_LATEST_VERSION: str = "1.0.2"
    IOS_STORE_URL: str = "https://apps.apple.com/app/quickbasket/id000000000"
    WEB_MIN_VERSION: str = "1.0.0"
    WEB_LATEST_VERSION: str = "1.0.2"
    WEB_STORE_URL: str = "https://quickbasket.in"
    MAINTENANCE_ACTIVE: bool = False
    MAINTENANCE_MESSAGE: str | None = None

    # Web (async) DB / auth
    WEB_DATABASE_URL: str = "postgresql+asyncpg://user:password@localhost:5432/quickbasket_db"
    WEB_SYNC_DATABASE_URL: str = "postgresql://user:password@localhost:5432/quickbasket_db"
    WEB_JWT_SECRET: str = "change-me-web"
    WEB_JWT_ALGORITHM: str = "HS256"
    WEB_ACCESS_TOKEN_EXPIRE_SECONDS: int = 3600
    WEB_REFRESH_TOKEN_EXPIRE_SECONDS: int = 604800
    RIDER_KEY: str = "change-me-rider"
    ADMIN_KEY: str = "change-me-admin"
    CORS_ORIGINS: str = "http://localhost:3000,http://localhost:8080"
    OTP_MAX_REQUESTS_PER_WINDOW: int = 3
    OTP_WINDOW_SECONDS: int = 600
    OTP_MAX_ATTEMPTS: int = 5
    WEBHOOK_SECRET: str = ""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
