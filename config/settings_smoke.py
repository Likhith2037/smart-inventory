"""Isolated file-backed SQLite for local smoke/browser checks only."""
import os
from .settings_test import *  # noqa: F403
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": os.environ.get("SMOKE_DATABASE_PATH", "/tmp/inventory-smoke.sqlite3")}}
DEBUG = True
ALLOWED_HOSTS = ["127.0.0.1", "localhost", "testserver"]
