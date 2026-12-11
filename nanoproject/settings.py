"""Django sozlamalari. Asl Flask ilovasidagi app.config qiymatlari shu yerda
mos Django sozlamalariga o'girilgan (core.py dagi izohlarga qarang)."""
import os
from pathlib import Path

from school.core import init_db

BASE_DIR = Path(__file__).resolve().parent.parent

# Asl Flaskda: app.secret_key = os.environ.get("SECRET_KEY") or init_db()
# init_db() birinchi marta school.db'ni yaratadi va unga tasodifiy kalit yozib qo'yadi.
SECRET_KEY = os.environ.get("SECRET_KEY") or init_db()

DEBUG = os.environ.get("NANO_DEBUG", "1") == "1"

ALLOWED_HOSTS = ["*"]

INSTALLED_APPS = [
    "django.contrib.staticfiles",
    "django.contrib.sessions",
    "school",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    # Diqqat: asl Flask ilovasida hech qanday CSRF himoyasi yo'q edi (flask-wtf
    # ishlatilmagan), shu sababli shablonlarga hech narsa qo'shmaslik uchun
    # CsrfViewMiddleware ataylab qo'shilmadi — xatti-harakat asl nusxa bilan bir xil.
    "school.middleware.DbTeardownMiddleware",
    "school.middleware.AuthGuardMiddleware",
]

ROOT_URLCONF = "nanoproject.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.jinja2.Jinja2",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {
            "environment": "nanoproject.jinja2_env.environment",
            "context_processors": [
                "school.context_processors.nano_context",
            ],
        },
    },
]

WSGI_APPLICATION = "nanoproject.wsgi.application"

# Django'ning o'z ichki jadvallari (sessiyalar) uchun ALOHIDA, kichik baza.
# O'quv markazining asosiy ma'lumotlari (o'quvchilar, to'lovlar, ...) bunga
# tegmaydi — ular hamon school.db faylida, core.py orqali xom SQL bilan
# boshqariladi (asl Flask ilovasidagi kabi).
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "django_session.db",
    }
}

AUTH_PASSWORD_VALIDATORS = []

LANGUAGE_CODE = "uz"
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = False

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Asl: app.permanent_session_lifetime = timedelta(days=60)
SESSION_COOKIE_AGE = 60 * 24 * 60 * 60
# Asl Flaskda sessiya faqat session.permanent = True chaqirilganda shu muddatga ega
# bo'lardi (kirish() da PIN to'g'ri kiritilganda) — aks holda brauzer yopilganda tugaydi.
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SECURE = os.environ.get("NANO_HTTPS") == "1"

# Asl: app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024  (zaxira faylini yuklash uchun)
DATA_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 64 * 1024 * 1024
