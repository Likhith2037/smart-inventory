"""Disposable PostgreSQL settings for CI, with locmem email and disabled throttling."""
from .settings import *  # noqa: F403
INVENTORY_THROTTLE_ENABLED = False
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
