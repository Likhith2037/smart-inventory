import json
from datetime import timedelta
from urllib.request import urlopen
from django.db import transaction
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from .access import require_role
from .models import ExternalSnapshot
from .reporting import report_rows


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def currency(request):
    require_role(request.user, "Manager")
    snapshot = ExternalSnapshot.objects.filter(key="USD-INR").first()
    if snapshot and timezone.now() - snapshot.fetched_at < timedelta(hours=1):
        return Response({**snapshot.payload, "stale": False, "cached": True})
    try:
        with urlopen("https://api.frankfurter.dev/v1/latest?base=USD&symbols=INR", timeout=3) as response:
            data = json.loads(response.read(32000))
        rate = float(data["rates"]["INR"])
        if not 0 < rate < 1000000:
            raise ValueError("Invalid rate")
        payload = {"rate": rate, "base": "USD", "quote": "INR",
                   "observed_date": data["date"], "provider": "Frankfurter",
                   "fetched_at": timezone.now().isoformat()}
        ExternalSnapshot.objects.update_or_create(key="USD-INR", defaults={"payload": payload})
        return Response({**payload, "stale": False, "cached": False})
    except Exception:
        if snapshot:
            return Response({**snapshot.payload, "stale": True, "cached": True})
        return Response({"detail": "Rate unavailable", "stale": True}, status=503)


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def stock_helper(request):
    """Read-only assistant. Every intent starts with the user's scoped queryset."""
    import re
    from django.db.models import Q
    from .access import location_ids
    from .models import StockBalance, Location
    require_role(request.user, "Storekeeper", "Manager")
    question = request.data.get("question", "") if isinstance(request.data, dict) else ""
    if not isinstance(question, str) or not question.strip() or len(question) > 500:
        return Response({"detail": "Enter a question of 1 to 500 characters."}, status=400)
    normalized = question.strip().lower().rstrip("?.!")
    rows = StockBalance.objects.filter(location_id__in=location_ids(request.user),
        product__is_archived=False).select_related("product", "location").order_by("product__sku", "location__code")
    result = {"mode": "local_helper", "ai_configured": False, "items": []}
    if normalized in ("what is low stock", "show low stock", "low stock"):
        from django.db.models import F
        rows = rows.filter(quantity__lte=F("reorder_threshold"))
        result["answer"] = "Low-stock items in your assigned locations."
    elif normalized in ("how many products", "count products"):
        result["answer"] = f"You can access {rows.values('product_id').distinct().count()} active products."
        return Response(result)
    elif normalized in ("my locations", "show my locations"):
        codes = Location.objects.filter(pk__in=location_ids(request.user)).order_by("code").values_list("code", flat=True)
        result["answer"] = "Your locations: " + (", ".join(codes) or "none")
        return Response(result)
    elif match := re.fullmatch(r"(?:stock of|stock for|quantity of) (.{1,100})", normalized):
        term = match.group(1)
        rows = rows.filter(Q(product__sku__iexact=term) | Q(product__name__icontains=term))
        result["answer"] = "Matching stock in your assigned locations."
    else:
        result["answer"] = "Ask 'show low stock', 'stock of YOUR-SKU', 'how many products', or 'my locations'."
        return Response(result)
    result["count"] = rows.count()
    result["items"] = [{"sku": b.product.sku, "location": b.location.code, "quantity": b.quantity} for b in rows[:50]]
    result["truncated"] = result["count"] > len(result["items"])
    if not result["items"]:
        result["answer"] = "No matching inventory in your assigned locations."
    return Response(result)
