"""Django settings for EthicalHub.

All secrets and environment-specific values come from environment variables.
Defaults are safe for local development only.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-change-me"
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off.")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
    "accounts",
    "catalog",
    "learning",
    "moderation",
]
if os.environ.get("POSTGRES_DB"):
    INSTALLED_APPS.append("django.contrib.postgres")  # Full-text search helpers.

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "accounts.middleware.TwoFactorEnforcementMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
                "moderation.context_processors.unread_notifications",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Database: SQLite locally, PostgreSQL when POSTGRES_DB is set.
if os.environ.get("POSTGRES_DB"):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ["POSTGRES_DB"],
            "USER": os.environ.get("POSTGRES_USER", "ethicalhub"),
            "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
            "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
            "PORT": os.environ.get("POSTGRES_PORT", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Cache is used for rate limiting. Use Redis in production (shared across workers).
if os.environ.get("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.environ["REDIS_URL"]}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "ethicalhub"}}

# Passwords: Argon2id first, PBKDF2 as fallback for existing hashes.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# Breached-password check (HIBP k-anonymity). Off by default in development to avoid network calls.
if env_bool("PWNED_PASSWORDS_CHECK", not DEBUG):
    AUTH_PASSWORD_VALIDATORS.append({"NAME": "accounts.validators.PwnedPasswordValidator"})
# Moderators, staff and superusers must use TOTP 2FA (on by default in production).
REQUIRE_2FA_FOR_MODERATORS = env_bool("REQUIRE_2FA_FOR_MODERATORS", not DEBUG)
PASSWORD_RESET_TIMEOUT = 60 * 60  # Reset links are valid for one hour.
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "catalog:tool_list"
LOGOUT_REDIRECT_URL = "core:home"

LANGUAGE_CODE = "nl-be"
TIME_ZONE = "Europe/Brussels"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Security hardening -------------------------------------------------------
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
DATA_UPLOAD_MAX_MEMORY_SIZE = 256 * 1024  # No file uploads; keep request bodies small.
FILE_UPLOAD_MAX_MEMORY_SIZE = 0

if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = False  # Enable deliberately once the domain is stable.
    if env_bool("DJANGO_BEHIND_PROXY", False):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Content-Security-Policy: no inline scripts or styles, no third-party assets.
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; "
    "base-uri 'none'; object-src 'none'"
)
if not DEBUG:
    CONTENT_SECURITY_POLICY += "; upgrade-insecure-requests"
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"

# --- Platform policy ----------------------------------------------------------
# Bump TERMS_VERSION whenever the terms change: every user must accept again.
TERMS_VERSION = os.environ.get("TERMS_VERSION", "2026-12-v1")
ADMIN_URL_PATH = os.environ.get("DJANGO_ADMIN_PATH", "beheer-admin/")
ABUSE_CONTACT = os.environ.get("ABUSE_CONTACT", "abuse@example.org")
SITE_NAME = "EthicalHub"

# Accounts younger than this cannot submit tools (slows down throwaway accounts).
SUBMIT_MIN_ACCOUNT_AGE_HOURS = int(os.environ.get("SUBMIT_MIN_ACCOUNT_AGE_HOURS", "0" if DEBUG else "24"))
# Successful submissions per user per 24 hours (failed form attempts do not count).
SUBMISSIONS_PER_DAY = int(os.environ.get("SUBMISSIONS_PER_DAY", "3"))
# Reputation tiers (see moderation/reputation.py).
TRUSTED_REPUTATION = int(os.environ.get("TRUSTED_REPUTATION", "30"))
TRUSTED_MIN_ACCOUNT_DAYS = int(os.environ.get("TRUSTED_MIN_ACCOUNT_DAYS", "30"))
TRUSTED_SUBMISSIONS_PER_DAY = int(os.environ.get("TRUSTED_SUBMISSIONS_PER_DAY", "10"))
# At or below this score a user is 'low reputation' (one rejection alone does not get you there).
LOW_REPUTATION_THRESHOLD = int(os.environ.get("LOW_REPUTATION_THRESHOLD", "-10"))
# Number of distinct reporters with a severe reason that hides a tool pending review.
REPORT_AUTO_HIDE_THRESHOLD = int(os.environ.get("REPORT_AUTO_HIDE_THRESHOLD", "3"))
# Only reports from accounts at least this old count towards auto-hide (anti-brigading).
REPORT_MIN_ACCOUNT_AGE_HOURS = int(os.environ.get("REPORT_MIN_ACCOUNT_AGE_HOURS", "0" if DEBUG else "72"))
# Pepper for hashing IP addresses in logs (never store raw IPs).
IP_HASH_SALT = os.environ.get("IP_HASH_SALT", SECRET_KEY)
# Number of reverse proxies in front of the app whose X-Forwarded-For you trust.
TRUSTED_PROXY_COUNT = int(os.environ.get("TRUSTED_PROXY_COUNT", "0"))

# Rate limits: scope -> (max requests, window in seconds).
RATE_LIMITS = {
    "login": (10, 15 * 60),
    "signup": (5, 60 * 60),
    "submit": (30, 24 * 60 * 60),  # Form attempts; successful ones are capped by SUBMISSIONS_PER_DAY.
    "report": (10, 24 * 60 * 60),
    "rate": (30, 60 * 60),
    "outbound": (60, 60 * 60),
    "search": (120, 60),
    "progress": (120, 60 * 60),
    "vote": (60, 60 * 60),
    "appeal": (3, 24 * 60 * 60),
    "2fa": (10, 15 * 60),
    "password_reset": (5, 60 * 60),
    "export": (5, 60 * 60),
    "account": (10, 60 * 60),  # E-mail change and account deletion attempts.
}

# E-mail (moderator digest). Console backend in development.
if DEBUG and not os.environ.get("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "EthicalHub <noreply@example.org>")
SITE_URL = os.environ.get("SITE_URL", "http://127.0.0.1:8000").rstrip("/")

# --- Privacy (AVG/GDPR) --------------------------------------------------------
# Shown in the privacy statement; fill in before going live.
CONTROLLER_NAME = os.environ.get("CONTROLLER_NAME", "")
CONTROLLER_ADDRESS = os.environ.get("CONTROLLER_ADDRESS", "")
PRIVACY_CONTACT = os.environ.get("PRIVACY_CONTACT", ABUSE_CONTACT)
PRIVACY_UPDATED = os.environ.get("PRIVACY_UPDATED", "2026-12-20")
# Retention in days, enforced by `python manage.py purge_data` (run daily). See core/retention.py.
RETENTION_DAYS = {
    "outbound_clicks": int(os.environ.get("RETENTION_CLICKS_DAYS", "90")),
    "terms_ip_hash": int(os.environ.get("RETENTION_TERMS_IP_DAYS", "365")),
    "read_notifications": int(os.environ.get("RETENTION_READ_NOTIFICATIONS_DAYS", "180")),
    "unread_notifications": int(os.environ.get("RETENTION_UNREAD_NOTIFICATIONS_DAYS", "365")),
    "used_recovery_codes": int(os.environ.get("RETENTION_USED_RECOVERY_CODES_DAYS", "30")),
    "unconfirmed_2fa": int(os.environ.get("RETENTION_UNCONFIRMED_2FA_DAYS", "1")),
    "digest_logs": int(os.environ.get("RETENTION_DIGEST_LOGS_DAYS", "90")),
}
# Database backups are pruned by deploy/backup.sh with the same variable; shown in the privacy statement.
BACKUP_KEEP_DAYS = int(os.environ.get("BACKUP_KEEP_DAYS", "14"))

# --- Operations: error reports, logging, monitoring ------------------------------
# DJANGO_ADMINS="Naam:adres@example.org,Ander:ander@example.org" receives server errors (HTTP 500) by e-mail.
ADMINS = [tuple(a.split(":", 1)) for a in os.environ.get("DJANGO_ADMINS", "").split(",") if ":" in a]
SERVER_EMAIL = os.environ.get("SERVER_EMAIL", DEFAULT_FROM_EMAIL)
# The health check must answer on plain HTTP inside the container network.
SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
# HSTS preload is a deliberate, hard-to-undo choice (see above); keep `check --deploy` clean without it.
SILENCED_SYSTEM_CHECKS = ["security.W021"]

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"require_debug_false": {"()": "django.utils.log.RequireDebugFalse"}},
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
        "mail_admins": {"class": "django.utils.log.AdminEmailHandler", "level": "ERROR", "filters": ["require_debug_false"]},
    },
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "security": {"handlers": ["console"], "level": "INFO", "propagate": False},
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.request": {"handlers": ["console", "mail_admins"], "level": "ERROR", "propagate": False},
    },
}

# Optional error monitoring with Sentry (or a compatible, self-hosted service such as GlitchTip).
# Privacy by default: no user identity, IP addresses, cookies, request bodies, query strings or local variables.
SENTRY_DSN = os.environ.get("SENTRY_DSN", "")
if SENTRY_DSN:
    import sentry_sdk

    def _scrub_event(event, hint):
        # Belt and braces on top of data_collection: never ship identity or the WSGI environment.
        event.pop("user", None)
        event.get("request", {}).pop("env", None)
        return event

    sentry_sdk.init(
        dsn=SENTRY_DSN,
        environment=os.environ.get("SENTRY_ENVIRONMENT", "production"),
        release=os.environ.get("APP_VERSION") or None,
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_headers": {"request": {"mode": "allowlist", "terms": ["content-type", "content-length", "user-agent"]}},
            "http_bodies": [],
            "url_query_params": {"mode": "off"},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        before_send=_scrub_event,
        traces_sample_rate=float(os.environ.get("SENTRY_TRACES_SAMPLE_RATE", "0")),
    )
