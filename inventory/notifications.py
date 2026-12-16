import hashlib
import json
from datetime import timedelta
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q, F
from django.utils import timezone
from .access import location_ids
from .models import Notification, StockBalance


def crossing_notifications(balance, movement, old_quantity):
    if not old_quantity > balance.reorder_threshold >= balance.quantity:
        return
    recipients = get_user_model().objects.filter(
        is_active=True, groups__name="Manager", locationassignment__location_id=balance.location_id
    ).exclude(email="").distinct()
    for manager in recipients:
        Notification.objects.get_or_create(
            key=f"crossing:{movement.pk}:{manager.pk}",
            defaults={
                "recipient": manager.email,
                "subject": "Inventory low-stock alert",
                "body": f"{balance.product.sku} at {balance.location.code}: {balance.quantity} units available, threshold {balance.reorder_threshold}.",
            },
        )


def queue_digest():
    today = timezone.now().astimezone(ZoneInfo(settings.DIGEST_TIME_ZONE)).date()
    managers = get_user_model().objects.filter(is_active=True, groups__name="Manager").exclude(email="").distinct()
    queued = 0
    for manager in managers:
        rows = StockBalance.objects.filter(
            location_id__in=location_ids(manager),
            product__is_archived=False, quantity__lte=F("reorder_threshold"),
        ).select_related("product", "location").order_by("location__code", "product__sku")
        body = "\n".join(
            f"{b.product.sku} / {b.location.code}: {b.quantity} (threshold {b.reorder_threshold})" for b in rows
        ) or "No low-stock items at your assigned locations."
        _, created = Notification.objects.get_or_create(
            key=f"digest:{today}:{settings.DIGEST_TIME_ZONE}:{manager.pk}",
            defaults={"recipient": manager.email, "subject": f"Daily inventory summary {today}", "body": body},
        )
        queued += int(created)
    return queued


def deliver(notification):
    if settings.EMAIL_API_KEY:
        payload = json.dumps({
            "from": settings.EMAIL_API_SENDER,
            "to": [notification.recipient], "subject": notification.subject, "text": notification.body,
        }).encode()
        key = hashlib.sha256(notification.key.encode()).hexdigest()
        request = Request("https://api.resend.com/emails", data=payload, headers={
            "Authorization": "Bearer " + settings.EMAIL_API_KEY,
            "Content-Type": "application/json", "Idempotency-Key": key, "User-Agent": "SmartInventory/1.0", "User-Agent": "SmartInventory/1.0",
        })
        with urlopen(request, timeout=10) as response:
            response.read(4096)
    else:
        count = send_mail(notification.subject, notification.body, settings.DEFAULT_FROM_EMAIL,
                          [notification.recipient], fail_silently=False)
        if count != 1:
            raise RuntimeError("Email backend did not accept the message.")


def process_notifications(limit=100):
    now = timezone.now()
    ids = list(Notification.objects.filter(
        sent_at__isnull=True, failed=False, available_at__lte=now,
    ).filter(Q(lease_until__isnull=True) | Q(lease_until__lt=now)).order_by("pk").values_list("pk", flat=True)[:limit])
    sent = 0
    for notification_id in ids:
        with transaction.atomic():
            notification = Notification.objects.select_for_update().get(pk=notification_id)
            now = timezone.now()
            if notification.sent_at or notification.failed or notification.available_at > now:
                continue
            if notification.lease_until and notification.lease_until > now:
                continue
            # Exhausted leases are ambiguous deliveries, requiring reconciliation after three tries.
            if notification.attempts >= 3:
                notification.failed = True
                notification.last_error = "Retry limit reached; reconcile provider delivery."
                notification.save()
                continue
            notification.attempts += 1
            notification.lease_until = now + timedelta(seconds=120)
            notification.save()
        try:
            deliver(notification)
        except Exception as exc:
            notification.failed = notification.attempts >= 3
            notification.last_error = type(exc).__name__
            notification.available_at = timezone.now() + timedelta(minutes=2 ** notification.attempts)
        else:
            notification.sent_at = timezone.now()
            notification.last_error = ""
            sent += 1
        notification.lease_until = None
        notification.save()
    return sent
