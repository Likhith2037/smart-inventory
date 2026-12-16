from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import BigIntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import LocationAssignment, PurchaseOrder, StockBalance, StockMovement, AuditEvent
from .services import receive_stock
from .access import is_admin, location_ids


HISTORY_DAYS = 30
FORECAST_DAYS = 7
OPEN_STATUSES = (PurchaseOrder.Status.PENDING, PurchaseOrder.Status.ACCEPTED)
TRANSITIONS = {
    "accept": ({PurchaseOrder.Status.PENDING}, PurchaseOrder.Status.ACCEPTED),
    "decline": ({PurchaseOrder.Status.PENDING}, PurchaseOrder.Status.DECLINED),
    "cancel": (set(OPEN_STATUSES), PurchaseOrder.Status.CANCELLED),
    "receive": ({PurchaseOrder.Status.ACCEPTED}, PurchaseOrder.Status.RECEIVED),
}


class PurchasingPagination(PageNumberPagination):
    page_size = 10


class PurchaseOrderInput(serializers.Serializer):
    reference = serializers.UUIDField()
    balance_id = serializers.IntegerField(min_value=1, max_value=9_223_372_036_854_775_807)
    vendor = serializers.CharField(max_length=150)
    quantity = serializers.IntegerField(min_value=1, max_value=2_147_483_647)


class OrderActionInput(serializers.Serializer):
    action = serializers.ChoiceField(choices=list(TRANSITIONS))


def _roles(user):
    if is_admin(user):
        return {"Manager", "Admin"}
    return set(
        user.groups.filter(name__in=("Manager", "Vendor")).values_list("name", flat=True)
    )


def _locations(user):
    return location_ids(user)


def _allowed_actions(order, can_manage, is_vendor):
    actions = []
    if is_vendor and order.status == PurchaseOrder.Status.PENDING:
        actions += ["accept", "decline"]
    if can_manage and order.status in OPEN_STATUSES:
        actions.append("cancel")
    if can_manage and order.status == PurchaseOrder.Status.ACCEPTED:
        actions.append("receive")
    return actions


def _order_data(order, manager_locations, vendor_id):
    balance = order.balance
    return {
        "id": order.pk,
        "reference": str(order.reference),
        "product": balance.product.name,
        "sku": balance.product.sku,
        "location": balance.location.name,
        "vendor": order.vendor.get_username(),
        "quantity": order.quantity,
        "status": order.status,
        "actions": _allowed_actions(
            order, balance.location_id in manager_locations, order.vendor_id == vendor_id
        ),
    }


def _conflict(message):
    return Response({"detail": message}, status=status.HTTP_409_CONFLICT)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def forecast_view(request):
    if "Manager" not in _roles(request.user):
        raise PermissionDenied("Only managers can view stock forecasts.")

    issued_totals = (
        StockMovement.objects.filter(
            balance_id=OuterRef("pk"),
            movement_type=StockMovement.Type.ISSUE,
            created_at__gte=timezone.now() - timedelta(days=HISTORY_DAYS),
        )
        .order_by().values("balance_id").annotate(total=Sum("quantity")).values("total")
    )
    incoming_totals = (
        PurchaseOrder.objects.filter(balance_id=OuterRef("pk"), status__in=OPEN_STATUSES)
        .order_by().values("balance_id").annotate(total=Sum("quantity")).values("total")
    )
    balances = (
        StockBalance.objects.filter(
            location_id__in=_locations(request.user), product__is_archived=False
        )
        .select_related("product", "location")
        .annotate(
            issued_quantity=Coalesce(Subquery(issued_totals), Value(0), output_field=BigIntegerField()),
            incoming_quantity=Coalesce(Subquery(incoming_totals), Value(0), output_field=BigIntegerField()),
        )
        .order_by("product__name", "pk")
    )
    search = request.query_params.get("search", "").strip()
    if search:
        balances = balances.filter(Q(product__sku__icontains=search) | Q(product__name__icontains=search))
    pagination = PurchasingPagination()
    results = []
    for balance in pagination.paginate_queryset(balances, request):
        forecast = (balance.issued_quantity * FORECAST_DAYS + HISTORY_DAYS - 1) // HISTORY_DAYS
        results.append({
            "balance_id": balance.pk,
            "product": balance.product.name,
            "sku": balance.product.sku,
            "location": balance.location.name,
            "quantity": balance.quantity,
            "issued_30_days": balance.issued_quantity,
            "forecast_7_days": forecast,
            "incoming_quantity": balance.incoming_quantity,
            "recommended_quantity": max(
                0, forecast + balance.reorder_threshold - balance.quantity - balance.incoming_quantity
            ),
        })
    return pagination.get_paginated_response(results)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def purchase_orders_view(request):
    user = request.user
    roles = _roles(user)
    if not roles:
        raise PermissionDenied("Only managers and vendors can access purchase orders.")

    manager_locations = {list(row.values())[0] for row in location_ids(user)} if "Manager" in roles else set()
    vendor_id = user.pk if "Vendor" in roles else None

    if request.method == "POST":
        if "Manager" not in roles:
            raise PermissionDenied("Only managers can create purchase orders.")
        return _create_order(request, manager_locations)

    scope = Q(balance__location_id__in=manager_locations)
    if vendor_id is not None:
        scope |= Q(vendor_id=vendor_id)
    orders = (
        PurchaseOrder.objects.filter(scope)
        .select_related("balance__product", "balance__location", "vendor")
        .order_by("-created_at", "-pk")
    )
    pagination = PurchasingPagination()
    page = pagination.paginate_queryset(orders, request)
    return pagination.get_paginated_response([
        _order_data(order, manager_locations, vendor_id) for order in page
    ])


@transaction.atomic
def _create_order(request, manager_locations):
    serializer = PurchaseOrderInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    balance = get_object_or_404(
        StockBalance.objects.select_for_update(of=("self",)).select_related("product", "location"),
        pk=data["balance_id"], location_id__in=manager_locations, product__is_archived=False,
    )
    vendor = get_user_model().objects.filter(
        username=data["vendor"],
        is_active=True,
        groups__name="Vendor",
        locationassignment__location_id=balance.location_id,
    ).first()
    if vendor is None:
        raise serializers.ValidationError({"vendor": "Choose an active vendor assigned to this location."})

    order, created = PurchaseOrder.objects.get_or_create(
        reference=data["reference"],
        defaults={
            "balance": balance, "manager": request.user,
            "vendor": vendor, "quantity": data["quantity"],
        },
    )
    if not created and (order.manager_id, order.balance_id, order.vendor_id, order.quantity) != (
        request.user.pk, balance.pk, vendor.pk, data["quantity"]
    ):
        return _conflict("This order reference is already in use.")

    if created:
        AuditEvent.objects.create(actor=request.user, action="purchase.create", target=str(order.pk), location_id=balance.location_id)
    return Response(
        _order_data(order, manager_locations, None),
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def order_action_view(request, order_id):
    user = request.user
    roles = _roles(user)
    if not roles:
        raise PermissionDenied("Only managers and vendors can access purchase orders.")

    serializer = OrderActionInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    action = serializer.validated_data["action"]
    manager_locations = {list(row.values())[0] for row in location_ids(user)} if "Manager" in roles else set()
    vendor_id = user.pk if "Vendor" in roles else None
    scope = Q(balance__location_id__in=manager_locations)
    if vendor_id is not None:
        scope |= Q(vendor_id=vendor_id)
    order = get_object_or_404(
        PurchaseOrder.objects.select_for_update(of=("self",))
        .select_related("balance__product", "balance__location", "vendor")
        .filter(scope),
        pk=order_id,
    )

    if action in ("accept", "decline"):
        if order.vendor_id != vendor_id:
            raise PermissionDenied("Only the vendor for this order can respond.")
    elif order.balance.location_id not in manager_locations:
        raise PermissionDenied("Only a manager at this location can complete this action.")

    allowed, target = TRANSITIONS[action]
    if order.status == target:
        return Response(_order_data(order, manager_locations, vendor_id))
    if order.status not in allowed:
        return _conflict("This action is unavailable for the current order status.")
    if action == "receive":
        try:
            receive_stock(balance_id=order.balance_id, quantity=order.quantity, actor=user)
        except ValueError as exc:
            return _conflict(str(exc))

    order.status = target
    order.save(update_fields=["status", "updated_at"])
    AuditEvent.objects.create(actor=user, action="purchase." + action, target=str(order.pk), location_id=order.balance.location_id)
    return Response(_order_data(order, manager_locations, vendor_id))
