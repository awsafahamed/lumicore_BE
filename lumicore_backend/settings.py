"""Django settings for the LumiCore data normalization backend."""
from __future__ import annotations

from pathlib import Path
import os

from dotenv import load_dotenv

# Load environment variables from .env if present for local development.
load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-secret-change-me")
DEBUG = os.environ.get("DJANGO_DEBUG", "true").lower() == "true"

ALLOWED_HOSTS = [host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "*").split(",") if host.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "core",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "lumicore_backend.urls"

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

WSGI_APPLICATION = "lumicore_backend.wsgi.application"
ASGI_APPLICATION = "lumicore_backend.asgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

# Keep a small in-memory cache for upstream batch payloads to reduce repeated
# calls to the rate-limited external API during local development.
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "lumicore-cache",
    }
}

AUTH_PASSWORD_VALIDATORS: list[dict[str, str]] = []

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}

CORS_ALLOWED_ORIGINS = [
    origin.strip()
    for origin in os.environ.get("CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if origin.strip()
]

CORS_ALLOW_CREDENTIALS = True

EXTERNAL_API_BASE_URL = os.environ.get(
    "EXTERNAL_API_BASE_URL", "https://fast-endpoint-production.up.railway.app"
)

CANDIDATE_ID = os.environ.get("CANDIDATE_ID", "candidate-your-name-random")

MAX_RETRIES = int(os.environ.get("EXTERNAL_API_MAX_RETRIES", "3"))
BACKOFF_FACTOR = float(os.environ.get("EXTERNAL_API_BACKOFF_FACTOR", "0.8"))
TIMEOUT_SECONDS = float(os.environ.get("EXTERNAL_API_TIMEOUT", "6"))
MAX_TOTAL_SECONDS = float(os.environ.get("EXTERNAL_API_MAX_TOTAL_SECONDS", "24"))

# Submission can tolerate a bit more retry/backoff than fetch to ride out short maintenance windows.
SUBMIT_MAX_RETRIES = int(os.environ.get("EXTERNAL_API_SUBMIT_MAX_RETRIES", "8"))
SUBMIT_BACKOFF_FACTOR = float(os.environ.get("EXTERNAL_API_SUBMIT_BACKOFF_FACTOR", "1.3"))
SUBMIT_TIMEOUT_SECONDS = float(os.environ.get("EXTERNAL_API_SUBMIT_TIMEOUT", "10"))
SUBMIT_MAX_TOTAL_SECONDS = float(os.environ.get("EXTERNAL_API_SUBMIT_MAX_TOTAL_SECONDS", "90"))
