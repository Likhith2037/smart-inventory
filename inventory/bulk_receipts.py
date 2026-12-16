import csv
import hashlib
import re
from io import StringIO

from django.db import transaction
from django.db.models import Q

from .models import LocationAssignment, Product, StockBalance, StockReceiptImport
from .access import location_ids
from .services import receive_stock


MAX_CSV_BYTES = 128 * 1024
MAX_CSV_ROWS = 200
MAX_QUANTITY = 2_147_483_647


class ReceiptImportError(ValueError):
    pass


class ReceiptImportConflict(ValueError):
    pass


def _parse_rows(raw):
    try:
        source = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ReceiptImportError("Save the CSV with UTF-8 encoding.") from exc

    reader = csv.reader(StringIO(source, newline=""), strict=True)
    rows = []
    try:
        header = [value.strip().lower() for value in next(reader, [])]
        if header != ["sku", "location", "quantity"]:
            raise ReceiptImportError("Use the CSV header sku,location,quantity.")

        for values in reader:
            row = reader.line_num
            if not values:
                continue
            if len(rows) >= MAX_CSV_ROWS:
                raise ReceiptImportError(f"Upload up to {MAX_CSV_ROWS} receipt rows at a time.")
            if len(values) != 3:
                raise ReceiptImportError(f"Row {row}: enter a SKU, location, and quantity.")

            sku, location, quantity = (value.strip() for value in values)
            if not sku or len(sku) > 30 or not location or len(location) > 20:
                raise ReceiptImportError(f"Row {row}: enter a valid SKU and location code.")
            if not re.fullmatch(r"[0-9]{1,10}", quantity) or not 1 <= int(quantity) <= MAX_QUANTITY:
                raise ReceiptImportError(f"Row {row}: enter a positive whole number for quantity.")

            rows.append((row, sku, location, int(quantity)))
    except csv.Error as exc:
        raise ReceiptImportError(f"Row {reader.line_num}: the CSV format is invalid.") from exc

    if not rows:
        raise ReceiptImportError("Add at least one receipt row.")
    return rows


@transaction.atomic
def import_receipts(*, reference, upload, actor):
    if not isinstance(reference, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", reference.strip()
    ):
        raise ReceiptImportError("Enter a delivery reference using letters, numbers, dots, dashes, or underscores.")

    reference = reference.strip().upper()
    raw = upload.read(MAX_CSV_BYTES + 1)
    if len(raw) > MAX_CSV_BYTES:
        raise ReceiptImportError("The CSV must be 128 KB or smaller.")

    rows = _parse_rows(raw)
    digest = hashlib.sha256(raw).hexdigest()
    batch, created = StockReceiptImport.objects.get_or_create(
        reference=reference,
        defaults={"content_digest": digest, "actor": actor, "row_count": len(rows)},
    )
    if not created:
        if batch.actor_id != actor.pk or batch.content_digest != digest:
            raise ReceiptImportConflict("This delivery reference is already in use.")
        return batch, False

    locations = location_ids(actor)
    list(Product.objects.filter(sku__in={sku for _, sku, _, _ in rows}).order_by("pk").select_for_update())
    requested = Q()
    for sku, location in {(sku, location) for _, sku, location, _ in rows}:
        requested |= Q(product__sku=sku, location__code=location)
    balances = (
        StockBalance.objects.filter(
            requested,
            location_id__in=locations,
            product__is_archived=False,
        )
        .order_by("pk")
        .select_for_update(of=("self",))
        .values_list("product__sku", "location__code", "pk")
    )
    balance_ids = {(sku, location): pk for sku, location, pk in balances}

    for row, sku, location, _ in rows:
        if (sku, location) not in balance_ids:
            raise ReceiptImportError(f"Row {row}: no active stock balance at an assigned location.")

    for row, sku, location, quantity in rows:
        try:
            receive_stock(
                balance_id=balance_ids[(sku, location)],
                quantity=quantity,
                actor=actor,
            )
        except ValueError as exc:
            raise ReceiptImportError(f"Row {row}: {exc}") from exc

    return batch, True
