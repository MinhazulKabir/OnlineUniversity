import os
import secrets
import sys
from pathlib import Path
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent


def _environment_flag(name, default=False):
    return os.environ.get(name, "1" if default else "0").strip().lower() in {"1", "true", "yes", "on"}


def _secret_key():
    configured_key = os.environ.get("DJANGO_SECRET_KEY", "").strip()
    if configured_key:
        return configured_key

    key_path = BASE_DIR / ".django_secret_key"
    try:
        existing_key = key_path.read_text(encoding="utf-8").strip()
        if existing_key:
            return existing_key
    except FileNotFoundError:
        pass

    generated_key = secrets.token_urlsafe(64)
    try:
        descriptor = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as key_file:
            key_file.write(generated_key + "\n")
        return generated_key
    except FileExistsError:
        return key_path.read_text(encoding="utf-8").strip()


SECRET_KEY = _secret_key()
# Keep traceback pages disabled in every environment, including local runs.
DEBUG = False
ALLOWED_HOSTS = [host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if host.strip()]
if "test" in sys.argv and "testserver" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("testserver")
HTTPS_ENABLED = _environment_flag("DJANGO_HTTPS", default=False)

INSTALLED_APPS = [
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "learning.apps.LearningConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware", "django.middleware.csp.ContentSecurityPolicyMiddleware",
]
ROOT_URLCONF = "university.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True, "OPTIONS": {"context_processors": [
        "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "django.template.context_processors.csp",
    ]},
}]
WSGI_APPLICATION = "university.wsgi.application"
ASGI_APPLICATION = "university.asgi.application"

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "university.sqlite3"}}
DATABASE_ROUTERS = ["learning.db_router.DepartmentDatabaseRouter"]
AUTH_USER_MODEL = "learning.User"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Dhaka"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"
PRIVATE_UPLOAD_ROOT = BASE_DIR / "private_uploads"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "home"

# Secure defaults. HTTPS-only cookies and redirects are enabled explicitly for
# a TLS-terminated production deployment with DJANGO_HTTPS=1.
SECURE_SSL_REDIRECT = HTTPS_ENABLED
SESSION_COOKIE_SECURE = HTTPS_ENABLED
CSRF_COOKIE_SECURE = HTTPS_ENABLED
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
if HTTPS_ENABLED:
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = _environment_flag("DJANGO_HSTS_SUBDOMAINS", default=False)
    SECURE_HSTS_PRELOAD = _environment_flag("DJANGO_HSTS_PRELOAD", default=False)
    if _environment_flag("DJANGO_TRUST_PROXY_TLS", default=False):
        # Only enable this when the reverse proxy overwrites the forwarded
        # protocol header and direct access to Django is blocked.
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

SECURE_CSP = {
    "default-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "connect-src": [CSP.SELF],
    "font-src": [CSP.SELF, "https://fonts.gstatic.com"],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
    "img-src": [CSP.SELF, "data:"],
    "object-src": [CSP.NONE],
    "script-src": [CSP.SELF, CSP.NONCE, "https://cdn.jsdelivr.net"],
    "style-src": [CSP.SELF, CSP.NONCE, "https://cdn.jsdelivr.net", "https://fonts.googleapis.com"],
    # Quill uses style attributes for cursor and selection positioning.
    "style-src-attr": [CSP.UNSAFE_INLINE],
}

LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(mode=0o700, exist_ok=True)
os.chmod(LOG_DIR, 0o700)
LOGGING = {
    "version": 1, "disable_existing_loggers": False,
    "formatters": {"detailed": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"}},
    "handlers": {"errors": {"class": "learning.logging_handlers.TenDayFileHandler", "filename": LOG_DIR / "errors.log", "encoding": "utf-8", "formatter": "detailed"}},
    "loggers": {"django": {"handlers": ["errors"], "level": "ERROR", "propagate": True},
                "learning": {"handlers": ["errors"], "level": "ERROR", "propagate": False}},
}
