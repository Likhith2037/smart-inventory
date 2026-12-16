from uuid import uuid4
from django.utils import timezone
from django.db import models
from django.conf import settings

# Create your models here.
from django.db import models


class Product(models.Model):
    name = models.CharField(max_length=100)
    sku = models.CharField(max_length=30, unique=True) #name is the label people see, like Notebook. sku is the product code, like NB-001. unique=True prevents two products from sharing the same code.
    #description = models.TextField(blank=True)
    #price = models.DecimalField(max_digits=10, decimal_places=2)
    is_archived = models.BooleanField(default=False)
    version = models.PositiveIntegerField(default=1)
    image = models.FileField(upload_to="products/", blank=True)

    class Meta:
        indexes = [models.Index(fields=["name", "id"], name="product_name_id_idx")]

class Location(models.Model):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=20, unique=True)
    #For example, North is the name people see, and NORTH is the unique code the app uses to find that location.

class StockBalance(models.Model):
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    location = models.ForeignKey(Location, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField(default=0)
    reorder_threshold = models.PositiveIntegerField(default=5)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["product", "location"],
                name="unique_stock_balance_per_location",
            ),
        ]

class StockMovement(models.Model):
    class Type(models.TextChoices):
        ISSUE = "issue", "Issue"
        RECEIPT = "receipt", "Receipt"

    balance = models.ForeignKey(StockBalance, on_delete=models.PROTECT)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    movement_type = models.CharField(max_length=10, choices=Type.choices)
    quantity = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["balance", "-created_at"], name="movement_balance_time_idx")]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="stock_movement_quantity_gt_zero",
            ),
        ]
class LocationAssignment(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
    )
    location = models.ForeignKey(Location, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "location"],
                name="unique_user_location_assignment",
            ),
        ]


class StockReceiptImport(models.Model):
    reference = models.CharField(max_length=64, unique=True)
    content_digest = models.CharField(max_length=64)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    row_count = models.PositiveIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)


class PurchaseOrder(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending vendor"
        ACCEPTED = "accepted", "Accepted"
        DECLINED = "declined", "Declined"
        CANCELLED = "cancelled", "Cancelled"
        RECEIVED = "received", "Received"

    reference = models.UUIDField(unique=True)
    balance = models.ForeignKey(StockBalance, on_delete=models.PROTECT)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="managed_purchase_orders",
    )
    vendor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
        related_name="vendor_purchase_orders",
    )
    quantity = models.PositiveIntegerField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="purchase_order_quantity_gt_zero",
            ),
        ]


class AuthSession(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)


class RateBucket(models.Model):
    key = models.CharField(max_length=64, primary_key=True)
    hits = models.PositiveIntegerField(default=0)
    window = models.BigIntegerField()


class AuditEvent(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    target = models.CharField(max_length=200)
    location = models.ForeignKey(Location, null=True, on_delete=models.SET_NULL)
    outcome = models.CharField(max_length=30, default="success")
    request_id = models.CharField(max_length=36, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Notification(models.Model):
    key = models.CharField(max_length=200, unique=True)
    recipient = models.EmailField()
    subject = models.CharField(max_length=200)
    body = models.TextField()
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(default=timezone.now)
    lease_until = models.DateTimeField(null=True)
    sent_at = models.DateTimeField(null=True)
    failed = models.BooleanField(default=False)
    last_error = models.CharField(max_length=120, blank=True)

    class Meta:
        indexes = [models.Index(fields=["failed", "sent_at", "available_at"], name="notification_pending_idx")]


class ExternalSnapshot(models.Model):
    key = models.CharField(max_length=80, unique=True)
    payload = models.JSONField()
    fetched_at = models.DateTimeField(auto_now=True)


class StockOperation(models.Model):
    reference = models.UUIDField(unique=True)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    balance = models.ForeignKey(StockBalance, on_delete=models.PROTECT)
    movement = models.OneToOneField(StockMovement, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()
    kind = models.CharField(max_length=10)
