from django.db import transaction
from django.shortcuts import get_object_or_404
from django.db.models import Q, F
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from .access import require_role, location_ids, is_admin
from .models import StockBalance, Product, AuditEvent


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def stock_list(request):
    require_role(request.user, "Storekeeper", "Manager")
    rows = StockBalance.objects.filter(location_id__in=location_ids(request.user), product__is_archived=False).select_related("product","location")
    if request.query_params.get("search"):
        text = request.query_params["search"]
        rows = rows.filter(Q(product__name__icontains=text) | Q(product__sku__icontains=text))
    if request.query_params.get("location"):
        rows = rows.filter(location__code=request.query_params["location"])
    if request.query_params.get("low_stock") == "true":
        rows = rows.filter(quantity__lte=F("reorder_threshold"))
    order = request.query_params.get("ordering", "product__name")
    if order not in ("product__name","-product__name","quantity","-quantity"):
        raise serializers.ValidationError({"ordering":"Unsupported ordering."})
    rows = rows.order_by(order,"pk")
    pagination = PageNumberPagination()
    pagination.page_size = 20
    page = pagination.paginate_queryset(rows, request)
    return pagination.get_paginated_response([{
        "id": b.pk, "product_id": b.product_id, "sku": b.product.sku, "name": b.product.name,
        "location": b.location.code, "quantity": b.quantity, "threshold": b.reorder_threshold,
        "version": b.product.version,
    } for b in page])


@api_view(["DELETE"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def delete_product(request, product_id):
    require_role(request.user,"Manager")
    product = get_object_or_404(Product.objects.select_for_update(),pk=product_id)
    from .views import _check_product_edit_locations
    _check_product_edit_locations(request.user,product)
    balances = list(product.stockbalance_set.select_for_update().all())
    if any(b.quantity or b.stockmovement_set.exists() or b.purchaseorder_set.exists() for b in balances):
        return Response({"detail":"Archive products with stock, orders, or history."},status=409)
    photo_name, storage = product.image.name, product.image.storage
    product.stockbalance_set.all().delete()
    product.delete()
    AuditEvent.objects.create(actor=request.user,action="product.delete",target=str(product_id))
    if photo_name:
        transaction.on_commit(lambda: storage.delete(photo_name),robust=True)
    return Response(status=204)


class ThresholdInput(serializers.Serializer):
    reorder_threshold = serializers.IntegerField(min_value=0, max_value=2147483647)


@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def set_threshold(request, balance_id):
    require_role(request.user, "Manager")
    balance = get_object_or_404(
        StockBalance.objects.select_for_update().filter(location_id__in=location_ids(request.user)),
        pk=balance_id,
    )
    serializer = ThresholdInput(data=request.data)
    serializer.is_valid(raise_exception=True)
    if balance.product.is_archived:
        return Response({"detail": "Archived products cannot be changed."}, status=409)
    before = balance.reorder_threshold
    balance.reorder_threshold = serializer.validated_data["reorder_threshold"]
    balance.save(update_fields=["reorder_threshold"])
    AuditEvent.objects.create(actor=request.user, action="stock.threshold", target=str(balance.pk),
                              location=balance.location)
    return Response({"id": balance.pk, "previous_threshold": before,
                     "reorder_threshold": balance.reorder_threshold})
