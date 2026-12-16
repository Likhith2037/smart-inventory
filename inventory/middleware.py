import logging
from uuid import uuid4
from django.conf import settings
from django.db import DatabaseError
from django.http import HttpResponse
from django.utils.cache import patch_vary_headers
from .models import AuditEvent

logger = logging.getLogger("inventory.requests")


class RequestLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request_id = str(uuid4())
        request.request_id = request_id
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        logger.info("%s %s", request.method, request.path, extra={
            "request_id": request_id, "status": response.status_code,
        })
        if request.method in ("POST", "PATCH", "DELETE", "PUT"):
            user = getattr(request, "user", None)
            try:
                AuditEvent.objects.create(
                    actor=user if user and user.is_authenticated else None,
                    action=f"http.{request.method.lower()}",
                    target=request.path[:200],
                    outcome=str(response.status_code),
                    request_id=request_id,
                )
            except DatabaseError:
                logger.error("audit.write_failed", extra={"request_id": request_id, "status": response.status_code})
        return response


class CORSMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin")
        allowed = origin and origin in settings.CORS_ALLOWED_ORIGINS
        if request.method == "OPTIONS" and allowed:
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Access-Control-Allow-Headers"] = "Authorization, Content-Type, Idempotency-Key"
            response["Access-Control-Allow-Methods"] = "GET, POST, PATCH, DELETE, OPTIONS"
        if origin or settings.CORS_ALLOWED_ORIGINS:
            patch_vary_headers(response, ("Origin",))
        return response
