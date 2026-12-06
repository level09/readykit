import importlib.util
import os
from datetime import timedelta

from dotenv import load_dotenv

# Detect optional dependencies (installed via --extra full)
REDIS_AVAILABLE = importlib.util.find_spec("redis") is not None

os_env = os.environ
load_dotenv()

# Session configuration - computed at module level
_redis_url = os.environ.get("REDIS_URL") or os.environ.get("REDIS_SESSION")
if REDIS_AVAILABLE and _redis_url:
    import redis  # type: ignore[import-not-found]

    _SESSION_TYPE = "redis"
    _SESSION_REDIS = redis.from_url(_redis_url)
else:
    _SESSION_TYPE = "sqlalchemy"
    _SESSION_REDIS = None


def _credential(name):
    """Return a configured credential, treating blank and sample placeholders as unset."""
    value = (os.environ.get(name) or "").strip()
    return None if not value or value.startswith("your_") else value


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    if not SECRET_KEY:
        raise ValueError("SECRET_KEY environment variable is required")
    APP_DIR = os.path.abspath(os.path.dirname(__file__))  # This directory
    PROJECT_ROOT = os.path.abspath(os.path.join(APP_DIR, os.pardir))
    DEBUG_TB_ENABLED = os.environ.get("DEBUG_TB_ENABLED")
    DEBUG_TB_INTERCEPT_REDIRECTS = False
    CACHE_TYPE = "flask_caching.backends.SimpleCache"
    # Fly.io and Railway provide DATABASE_URL; Stripe Projects' Neon service provides
    # NEON_POSTGRES_CONNECTION_STRING.
    SQLALCHEMY_DATABASE_URI = (
        os.environ.get("SQLALCHEMY_DATABASE_URI")
        or os.environ.get("DATABASE_URL")
        or os.environ.get("NEON_POSTGRES_CONNECTION_STRING", "postgresql:///enferno")
    ).replace("postgres://", "postgresql://", 1)
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Celery configuration - only set if Redis available and configured
    CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL") if REDIS_AVAILABLE else None
    CELERY_RESULT_BACKEND = (
        os.environ.get("CELERY_RESULT_BACKEND") if REDIS_AVAILABLE else None
    )

    # security
    SECURITY_REGISTERABLE = (
        False  # OAuth-only self-service, admins create users manually
    )
    SECURITY_RECOVERABLE = False
    SECURITY_CONFIRMABLE = False
    SECURITY_CHANGEABLE = True  # Password changes allowed
    SECURITY_TRACKABLE = True

    # Disable email changes - critical for multi-tenant SaaS
    SECURITY_EMAIL_CHANGEABLE = False
    SECURITY_PASSWORD_HASH = "argon2"
    SECURITY_PASSWORD_SALT = os.environ.get("SECURITY_PASSWORD_SALT")
    if not SECURITY_PASSWORD_SALT:
        raise ValueError("SECURITY_PASSWORD_SALT environment variable is required")
    # Email-only login uses Flask-Security's default validating, case-insensitive mapper
    SECURITY_USERNAME_ENABLE = False  # Disable username completely

    SECURITY_POST_LOGIN_VIEW = "/dashboard"
    SECURITY_POST_CONFIRM_VIEW = "/dashboard"
    SECURITY_POST_REGISTER_VIEW = "/login"

    SECURITY_MULTI_FACTOR_RECOVERY_CODES = True
    SECURITY_MULTI_FACTOR_RECOVERY_CODES_N = 3
    SECURITY_MULTI_FACTOR_RECOVERY_CODES_KEYS = None
    SECURITY_MULTI_FACTOR_RECOVERY_CODE_TTL = None

    SECURITY_TWO_FACTOR_ENABLED_METHODS = ["authenticator"]
    SECURITY_TWO_FACTOR = True
    SECURITY_API_ENABLED_METHODS = ["session"]

    SECURITY_FRESHNESS = timedelta(minutes=60)
    SECURITY_FRESHNESS_GRACE_PERIOD = timedelta(minutes=60)
    SECURITY_PASSWORD_LENGTH_MIN = 12

    SECURITY_TOTP_SECRETS = {"1": os.environ.get("SECURITY_TOTP_SECRETS")}
    SECURITY_TOTP_ISSUER = "Enferno"

    SECURITY_WEBAUTHN = True
    SECURITY_WAN_ALLOW_AS_FIRST_FACTOR = True
    SECURITY_WAN_ALLOW_AS_MULTI_FACTOR = True
    SECURITY_WAN_ALLOW_AS_VERIFY = ["first", "secondary"]
    SECURITY_WAN_ALLOW_USER_HINTS = True

    SESSION_PROTECTION = "strong"

    # Session configuration - uses module-level computed values
    SESSION_TYPE = _SESSION_TYPE
    SESSION_REDIS = _SESSION_REDIS
    SESSION_SQLALCHEMY_TABLE = "sessions"
    SESSION_KEY_PREFIX = "session:"
    PERMANENT_SESSION_LIFETIME = 3600
    SESSION_COOKIE_SECURE = (
        os.environ.get("SESSION_COOKIE_SECURE", "False").lower() == "true"
    )
    SESSION_COOKIE_HTTPONLY = (
        os.environ.get("SESSION_COOKIE_HTTPONLY", "True").lower() == "true"
    )
    SESSION_COOKIE_SAMESITE = os.environ.get("SESSION_COOKIE_SAMESITE", "Lax")

    # Reverse proxies in front of the app whose X-Forwarded-For is trusted
    TRUSTED_PROXIES = int(os.environ.get("TRUSTED_PROXIES", 0))

    # Session management
    DISABLE_MULTIPLE_SESSIONS = (
        os.environ.get("DISABLE_MULTIPLE_SESSIONS", "False").lower() == "true"
    )

    # flask mail settings
    MAIL_SERVER = os.environ.get("MAIL_SERVER")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", 465))
    MAIL_USE_SSL = os.environ.get("MAIL_USE_SSL", "True").lower() == "true"
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "False").lower() == "true"
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    SECURITY_EMAIL_SENDER = os.environ.get("SECURITY_EMAIL_SENDER", "info@domain.com")
    SECURITY_SEND_PASSWORD_CHANGE_EMAIL = False

    # OAuth providers are enabled by setting both credentials.
    GOOGLE_OAUTH_CLIENT_ID = _credential("GOOGLE_OAUTH_CLIENT_ID")
    GOOGLE_OAUTH_CLIENT_SECRET = _credential("GOOGLE_OAUTH_CLIENT_SECRET")
    GOOGLE_AUTH_ENABLED = bool(GOOGLE_OAUTH_CLIENT_ID and GOOGLE_OAUTH_CLIENT_SECRET)
    GOOGLE_OAUTH_REDIRECT_URI = os.environ.get(
        "GOOGLE_OAUTH_REDIRECT_URI"
    )  # Let the OAuth handler construct it dynamically
    OAUTHLIB_INSECURE_TRANSPORT = os.environ.get("OAUTHLIB_INSECURE_TRANSPORT", "0")

    GITHUB_OAUTH_CLIENT_ID = _credential("GITHUB_OAUTH_CLIENT_ID")
    GITHUB_OAUTH_CLIENT_SECRET = _credential("GITHUB_OAUTH_CLIENT_SECRET")
    GITHUB_AUTH_ENABLED = bool(GITHUB_OAUTH_CLIENT_ID and GITHUB_OAUTH_CLIENT_SECRET)

    # Billing Provider: 'stripe' or 'chargebee'
    BILLING_PROVIDER = os.environ.get("BILLING_PROVIDER", "stripe")

    # Stripe Settings (if BILLING_PROVIDER=stripe)
    STRIPE_SECRET_KEY = os.environ.get("STRIPE_SECRET_KEY")
    STRIPE_PRO_PRICE_ID = os.environ.get("STRIPE_PRO_PRICE_ID")
    STRIPE_WEBHOOK_SECRET = os.environ.get("STRIPE_WEBHOOK_SECRET")

    # Chargebee Settings (if BILLING_PROVIDER=chargebee)
    CHARGEBEE_SITE = os.environ.get("CHARGEBEE_SITE")
    CHARGEBEE_API_KEY = os.environ.get("CHARGEBEE_API_KEY")
    CHARGEBEE_PRO_ITEM_PRICE_ID = os.environ.get("CHARGEBEE_PRO_ITEM_PRICE_ID")
    CHARGEBEE_WEBHOOK_USERNAME = os.environ.get("CHARGEBEE_WEBHOOK_USERNAME")
    CHARGEBEE_WEBHOOK_PASSWORD = os.environ.get("CHARGEBEE_WEBHOOK_PASSWORD")

    # Legal pages linked from sign-in; the notice is hidden until both are set.
    TERMS_URL = os.environ.get("TERMS_URL")
    PRIVACY_URL = os.environ.get("PRIVACY_URL")

    # Pricing Display (update when price changes)
    PRO_PRICE_DISPLAY = os.environ.get("PRO_PRICE_DISPLAY", "$29")
    PRO_PRICE_INTERVAL = os.environ.get("PRO_PRICE_INTERVAL", "month")
