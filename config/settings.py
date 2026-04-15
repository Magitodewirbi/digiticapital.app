"""
Configuración de digiticapital.pro backend.
Alineado con CS-SSD: secretos vía env, validación server-side, autorización backend.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Compat: .env puede usar DJANGO_* o los nombres clásicos SECRET_KEY / DEBUG
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY") or os.environ.get(
    "SECRET_KEY", "dev-key-change-in-production"
)
DEBUG = (os.environ.get("DJANGO_DEBUG") or os.environ.get("DEBUG", "false")).lower() == "true"
ALLOWED_HOSTS = os.environ.get("ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# Solo desarrollo: permite POST /api/auth/login/ con email+contraseña. Nunca en producción.
DEV_PASSWORD_LOGIN = os.environ.get("DEV_PASSWORD_LOGIN", "false").lower() == "true"

# Aplicaciones
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "accounts",
    "api",
    "content",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Base de datos: PostgreSQL en producción (DATABASE_URL) o SQLite en local
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
if DATABASE_URL:
    import dj_database_url

    DATABASES = {
        "default": dj_database_url.config(
            default=DATABASE_URL,
            conn_max_age=600,
            conn_health_checks=True,
        )
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# MongoDB (usado por content app vía PyMongo)
MONGODB_URI = os.environ.get("MONGODB_URI", "mongodb://localhost:27017/")
MONGODB_DB = os.environ.get("MONGODB_DB", "digiticapital")

# Auth: dominios permitidos para admin (CS-SSD)
ALLOWED_ADMIN_DOMAINS = [
    d.strip().lower()
    for d in os.environ.get("ALLOWED_ADMIN_DOMAINS", "wirbi.com,digiticapital.com").split(",")
    if d.strip()
]

# Newsletter (Resend)
RESEND_API_KEY = os.environ.get("RESEND_API_KEY", "")
NEWSLETTER_FROM_EMAIL = os.environ.get("NEWSLETTER_FROM_EMAIL", "newsletter@digiticapital.com")
BLOG_BASE_URL = os.environ.get("BLOG_BASE_URL", "https://digiticapital.com")

# Microsoft Entra ID — variables AZURE_AD_* o alias MS_* (mismo valor)
def _env_first(*keys: str, default: str = "") -> str:
    for k in keys:
        v = os.environ.get(k, "").strip()
        if v:
            return v
    return default


# Vacío = el redirect OAuth se calcula con el host de cada petición (evita AADSTS50011 localhost vs 127.0.0.1).
# En producción puedes fijar MS_REDIRECT_URI a la URL pública del API.
AZURE_AD_TENANT_ID = _env_first("AZURE_AD_TENANT_ID", "MS_TENANT_ID")
AZURE_AD_CLIENT_ID = _env_first("AZURE_AD_CLIENT_ID", "MS_CLIENT_ID")
AZURE_AD_CLIENT_SECRET = _env_first("AZURE_AD_CLIENT_SECRET", "MS_CLIENT_SECRET")
AZURE_AD_REDIRECT_URI = _env_first("AZURE_AD_REDIRECT_URI", "MS_REDIRECT_URI", default="")

# Activar: AZURE_AD_ENABLED / MS_AUTH_ENABLED / MS_OAUTH_ENABLED = true,
# o tener tenant+client+secret+redirect completos (sin AZURE_AD_ENABLED=false/MS_AUTH_ENABLED=false).
def _flag_false(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() == "false"


def _flag_true(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() == "true"


_ms_off = _flag_false("AZURE_AD_ENABLED") or _flag_false("MS_AUTH_ENABLED") or _flag_false(
    "MS_OAUTH_ENABLED"
)
_ms_on = (
    _flag_true("AZURE_AD_ENABLED")
    or _flag_true("MS_AUTH_ENABLED")
    or _flag_true("MS_OAUTH_ENABLED")
)
_ms_credentials_ok = bool(
    AZURE_AD_TENANT_ID and AZURE_AD_CLIENT_ID and AZURE_AD_CLIENT_SECRET
)
AZURE_AD_ENABLED = (not _ms_off) and (_ms_on or _ms_credentials_ok)

FRONTEND_URL = _env_first("FRONTEND_URL", "MS_FRONTEND_URL", default="http://localhost:5173")
# Ruta del panel donde el front recibe ?token= (React Router tiene /login)
FRONTEND_LOGIN_PATH = os.environ.get("FRONTEND_LOGIN_PATH", "/login").strip() or "/login"
if not FRONTEND_LOGIN_PATH.startswith("/"):
    FRONTEND_LOGIN_PATH = "/" + FRONTEND_LOGIN_PATH

# GCP (opcional en dev)
GCS_BUCKET = os.environ.get("GCS_BUCKET", "")
GCS_BASE_URL = os.environ.get("GCS_BASE_URL", "")
GOOGLE_APPLICATION_CREDENTIALS = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")

# Custom User + auth por email
AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = [
    "accounts.backends.EmailBackend",
    "django.contrib.auth.backends.ModelBackend",
]

# CORS
CORS_ALLOWED_ORIGINS = os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
CORS_ALLOW_CREDENTIALS = True

# DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.TokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "5/minute",
    },
}

# Password hashing (CS-SSD: bcrypt/Argon2)
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

# Internacionalización
LANGUAGE_CODE = "es"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
