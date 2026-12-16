"""Isolated settings for running the inventory test suite locally."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "django-insecure-local-test-only-key-0123456789")
os.environ.setdefault("INVENTORY_DB_PASSWORD", "unused-for-sqlite-tests")

from .settings import *  # noqa: E402,F403

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": ":memory:",
    },
}

INVENTORY_THROTTLE_ENABLED = False
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
