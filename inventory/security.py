import hashlib
import logging
import math
import time
from django.conf import settings
from django.db import transaction
from rest_framework.throttling import BaseThrottle


class DatabaseThrottle(BaseThrottle):
    def allow_request(self, request, view):
        from .models import RateBucket
        if not settings.INVENTORY_THROTTLE_ENABLED:
            return True
        login = request.path.startswith("/api/auth/")
        limit = settings.LOGIN_RATE_LIMIT if login else settings.API_RATE_LIMIT
        window = math.floor(time.time() / 60)
        identity = str(request.user.pk) if request.user.is_authenticated else request.META.get("REMOTE_ADDR", "")
        key = hashlib.sha256(f"{identity}:{login}".encode()).hexdigest()
        with transaction.atomic():
            bucket, _ = RateBucket.objects.get_or_create(key=key, defaults={"window": window})
            bucket = RateBucket.objects.select_for_update().get(pk=key)
            if bucket.window != window:
                bucket.window, bucket.hits = window, 0
            allowed = bucket.hits < limit
            bucket.hits = min(bucket.hits + 1, limit)
            bucket.save(update_fields=["window", "hits"])
        return allowed

    def wait(self):
        return 60 - time.time() % 60


class RedactedJSONFormatter(logging.Formatter):
    def format(self, record):
        import json
        return json.dumps({
            "level": record.levelname,
            "event": record.getMessage(),
            "request_id": getattr(record, "request_id", ""),
            "status": getattr(record, "status", None),
        })
