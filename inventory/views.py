from functools import partial
from .access import has_role, is_admin, location_ids

from django.http import FileResponse
from django.shortcuts import get_object_or_404, render
from rest_framework import status
from rest_framework.decorators import api_view, parser_classes, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.filters import SearchFilter, OrderingFilter
from rest_framework.generics import ListCreateAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.db import transaction, IntegrityError
from .services import InsufficientStockError, issue_stock, receive_stock
from django.db.models import F
from django.urls import reverse

from .bulk_receipts import (
    ReceiptImportConflict,
    ReceiptImportError,
    import_receipts,
)
from .models import LocationAssignment, Product, StockBalance, AuditEvent, StockOperation
from .product_images import normalize_product_image
from .serializers import (
    LowStockSerializer,
    ProductCreateSerializer,
    ProductSerializer,
    ProductUpdateSerializer,
)
from .services import InsufficientStockError, issue_stock
from rest_framework.generics import ListAPIView, ListCreateAPIView










def _get_storekeeper_balance(user, balance_id):
    if not has_role(user, "Storekeeper", "Manager"):
        raise PermissionDenied("You must be a storekeeper to access stock.")

    balance = get_object_or_404(
        StockBalance.objects.select_related("product", "location"),
        pk=balance_id,
    )

    has_access = is_admin(user) or LocationAssignment.objects.filter(
        user=user, location_id=balance.location_id,
    ).exists()

    if not has_access:
        raise PermissionDenied("You are not assigned to this location.")

    return balance


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def stock_detail_view(request, balance_id):
    balance = _get_storekeeper_balance(request.user, balance_id)

    movements = (
        balance.stockmovement_set
        .order_by("-created_at", "-pk")
        .values("id", "movement_type", "quantity", "actor__username", "created_at")
    )[:20]

    return Response({
        "id": balance.pk,
        "product": balance.product.name,
        "sku": balance.product.sku,
        "location": balance.location.name,
        "quantity": balance.quantity,
        "image_url": reverse("product-image", args=[balance.product_id]) if balance.product.image else None,
        "movements": list(movements),
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def issue_stock_view(request, balance_id): 
    balance = _get_storekeeper_balance(request.user, balance_id)

    if not isinstance(request.data, dict):
        return Response(
            {"detail": "Send a JSON object with a quantity."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        updated, movement = _post_stock(
            request, balance, "issue", issue_stock
        )
    except IntegrityError:
        return Response({"detail": "Operation reference conflicts with another request."}, status=409)
    except InsufficientStockError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_409_CONFLICT,
        )
    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "remaining_quantity": updated.quantity,
            "movement_id": movement.pk,
            "issued_quantity": movement.quantity,
            "issued_by": request.user.get_username(),
            "issued_at": movement.created_at,
        },
        status=status.HTTP_201_CREATED,
    )

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def receive_stock_view(request, balance_id):
    balance = _get_storekeeper_balance(request.user, balance_id)

    if not isinstance(request.data, dict):
        return Response(
            {"detail": "Send a JSON object with a quantity."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    try:
        updated, movement = _post_stock(
            request, balance, "receipt", receive_stock
        )
    except IntegrityError:
        return Response({"detail": "Operation reference conflicts with another request."}, status=409)
    except InsufficientStockError as exc:
        return Response({"detail": str(exc)}, status=409)
    except ValueError as exc:
        return Response(
            {"detail": str(exc)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    return Response(
        {
            "remaining_quantity": updated.quantity,
            "received_quantity": movement.quantity,
            "movement_id": movement.pk,
        },
        status=status.HTTP_201_CREATED,
    )
def stock_page(request, balance_id):
    return render(request, "inventory/stock_page.html", {"balance_id": balance_id})
class ProductPagination(PageNumberPagination):
    page_size = 10
class LowStockListView(ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LowStockSerializer
    pagination_class = ProductPagination

    def get_queryset(self):
        user = self.request.user
        if not has_role(user, "Manager"):
            raise PermissionDenied("Only managers can view the low-stock dashboard.")

        allowed_locations = location_ids(user)
        return (
            StockBalance.objects.filter(
                location_id__in=allowed_locations,
                product__is_archived=False,
                quantity__lte=F("reorder_threshold"),
            )
            .select_related("product", "location")
            .order_by("quantity", "pk")
        )




class ProductListView(ListCreateAPIView):
    permission_classes = [IsAuthenticated]
    pagination_class = ProductPagination
    filter_backends = [SearchFilter, OrderingFilter]
    ordering_fields = ["name", "sku", "id"]
    ordering = ["name", "pk"]
    search_fields = ["name", "sku"]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ProductCreateSerializer
        return ProductSerializer

    def get_queryset(self):
        user = self.request.user
        if not has_role(user, "Storekeeper", "Manager"):
            raise PermissionDenied("You do not have access to the product catalog.")

        allowed_locations = location_ids(user)
        return (
            Product.objects.filter(
                is_archived=False,
                stockbalance__location_id__in=allowed_locations,
            )
            .distinct()
            .order_by("name", "pk")
        )

    def create(self, request, *args, **kwargs):
        if not has_role(request.user, "Manager"):
            raise PermissionDenied("Only managers can create products.")
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        if is_admin(self.request.user):
            from .models import Location
            location = get_object_or_404(Location, code=serializer.validated_data["location"])
            serializer.save(location=location)
            return
        assignment = (
            LocationAssignment.objects.select_related("location")
            .filter(
                user=self.request.user,
                location__code=serializer.validated_data["location"],
            )
            .first()
        )
        if assignment is None:
            raise PermissionDenied("You are not assigned to this location.")

        serializer.save(location=assignment.location)

@api_view(["PATCH"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def product_update_view(request, product_id):
    if not has_role(request.user, "Manager"):
        raise PermissionDenied("Only managers can edit products.")

    product = get_object_or_404(Product.objects.select_for_update(), pk=product_id)
    _check_product_edit_locations(request.user, product)

    if isinstance(request.data, dict) and "version" in request.data:
        if request.data["version"] != product.version:
            return Response({"detail": "This product was changed. Reload before editing."}, status=409)
    serializer = ProductUpdateSerializer(product, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save(version=product.version + 1)
    AuditEvent.objects.create(actor=request.user, action="product.update", target=str(product.pk))
    return Response(serializer.data)

@api_view(["POST"])
@permission_classes([IsAuthenticated])
@transaction.atomic
def product_archive_view(request, product_id):
    if not has_role(request.user, "Manager"):
        raise PermissionDenied("Only managers can archive products.")

    product = get_object_or_404(
        Product.objects.select_for_update(),
        pk=product_id,
    )
    balances = list(product.stockbalance_set.select_for_update().order_by("pk"))
    allowed_locations = {list(row.values())[0] for row in location_ids(request.user)}

    if not balances or any(
        balance.location_id not in allowed_locations for balance in balances
    ):
        raise PermissionDenied("You must manage every location carrying this product.")

    if any(balance.quantity != 0 for balance in balances):
        return Response(
            {"detail": "All stock balances must be zero before archiving."},
            status=status.HTTP_409_CONFLICT,
        )

    product.is_archived = True
    product.save(update_fields=["is_archived"])
    AuditEvent.objects.create(actor=request.user, action="product.archive", target=str(product.pk))
    return Response({"id": product.pk, "is_archived": True})


def _check_product_edit_locations(user, product):
    allowed_locations = location_ids(user)

    balances = product.stockbalance_set.all()
    if not balances.filter(location_id__in=allowed_locations).exists():
        raise PermissionDenied("This product is outside your assigned locations.")
    if balances.exclude(location_id__in=allowed_locations).exists():
        raise PermissionDenied("This product is also stocked at a location you do not manage.")


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def product_image_view(request, product_id):
    user = request.user
    if not has_role(user, "Storekeeper", "Manager"):
        raise PermissionDenied("You do not have access to the product catalog.")

    product = get_object_or_404(Product, pk=product_id)
    allowed_locations = location_ids(user)
    if not product.stockbalance_set.filter(location_id__in=allowed_locations).exists():
        raise PermissionDenied("This product is outside your assigned locations.")
    if not product.image:
        raise NotFound("This product has no photo.")

    try:
        image = product.image.open("rb")
    except FileNotFoundError as exc:
        raise NotFound("The product photo is unavailable.") from exc

    response = FileResponse(image, content_type="image/jpeg")
    response["Cache-Control"] = "private, no-store"
    return response


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser])
def product_image_upload_view(request):
    if not has_role(request.user, "Manager"):
        raise PermissionDenied("Only managers can upload product photos.")

    sku = request.data.get("sku")
    upload = request.FILES.get("image")
    if not isinstance(sku, str) or not sku.strip():
        raise ValidationError({"sku": "Enter the product SKU."})
    if upload is None:
        raise ValidationError({"image": "Choose a JPEG or PNG image."})

    new_name = None
    storage = Product._meta.get_field("image").storage
    try:
        with transaction.atomic():
            product = get_object_or_404(
                Product.objects.select_for_update(), sku=sku.strip(), is_archived=False
            )
            _check_product_edit_locations(request.user, product)
            image = normalize_product_image(upload)
            previous_name = product.image.name
            product.image.save(image.name, image, save=False)
            new_name = product.image.name
            product.save(update_fields=["image"])
            AuditEvent.objects.create(actor=request.user, action="product.photo", target=str(product.pk))
            if previous_name:
                transaction.on_commit(partial(storage.delete, previous_name), robust=True)
    except Exception:
        if new_name:
            storage.delete(new_name)
        raise

    return Response({
        "sku": product.sku,
        "image_url": reverse("product-image", args=[product.pk]),
    }, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@parser_classes([MultiPartParser])
def receipt_import_view(request):
    if not has_role(request.user, "Manager"):
        raise PermissionDenied("Only managers can import stock receipts.")

    csv_file = request.FILES.get("file")
    if csv_file is None:
        raise ValidationError({"detail": "Choose a CSV file."})

    try:
        batch, created = import_receipts(
            reference=request.data.get("reference"),
            upload=csv_file,
            actor=request.user,
        )
    except ReceiptImportConflict as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_409_CONFLICT)
    except ReceiptImportError as exc:
        raise ValidationError({"detail": str(exc)}) from exc

    return Response(
        {"reference": batch.reference, "rows_received": batch.row_count, "replayed": not created},
        status=status.HTTP_201_CREATED if created else status.HTTP_200_OK,
    )


@transaction.atomic
def _post_stock(request, balance, kind, service):
    reference = request.headers.get("Idempotency-Key")
    if not reference:
        return service(balance_id=balance.pk, quantity=request.data.get("quantity"), actor=request.user)
    from uuid import UUID
    try:
        reference = UUID(reference)
    except (ValueError, TypeError) as exc:
        raise ValueError("Use a UUID Idempotency-Key.") from exc
    Product.objects.select_for_update().get(pk=balance.product_id)
    existing = StockOperation.objects.filter(reference=reference).select_related("movement").first()
    if existing:
        if (existing.actor_id,existing.balance_id,existing.kind,existing.quantity) != (
            request.user.pk,balance.pk,kind,request.data.get("quantity")
        ):
            raise InsufficientStockError("Operation key already used for a different request.")
        balance.refresh_from_db()
        return balance,existing.movement
    updated,movement = service(balance_id=balance.pk,quantity=request.data.get("quantity"),actor=request.user)
    StockOperation.objects.create(reference=reference,actor=request.user,balance=balance,
                                 movement=movement,quantity=movement.quantity,kind=kind)
    return updated,movement
